"""Small root transaction passed to the system Python by the CLI."""

import base64
import fcntl
import grp
import hashlib
import json
import os
import pwd
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LIVE = Path("/etc/sing-box/config.json")
BACKUPS = Path("/var/backups/sign-box")
RULES = Path("/var/lib/sign-box/rules")
SERVICE = "sing-box"
PROBE = "https://example.com/"


def write_atomic(path, content, mode, owner=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as file:
        staged = Path(file.name)
        try:
            if owner is not None:
                os.fchown(file.fileno(), *owner)
            os.fchmod(file.fileno(), mode)
            file.write(content)
            file.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def systemctl(action):
    subprocess.run(["systemctl", action, SERVICE], check=True, timeout=30)


def service_property(name):
    return subprocess.check_output(
        ["systemctl", "show", "-p", name, "--value", SERVICE],
        text=True,
        timeout=10,
    ).strip()


def active_state():
    return service_property("ActiveState")


def new_config_owner():
    group = service_property("Group")
    user = service_property("User")
    if group:
        return 0, int(group) if group.isdecimal() else grp.getgrnam(group).gr_gid
    if user:
        return 0, (pwd.getpwuid(int(user)) if user.isdecimal() else pwd.getpwnam(user)).pw_gid
    return 0, 0


def stat_guard(path):
    info = path.stat()
    return [info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size]


def healthy():
    for _ in range(3):
        if active_state() == "active":
            result = subprocess.run(
                [
                    "curl",
                    "-q",
                    "-fs",
                    "--noproxy",
                    "*",
                    "--connect-timeout",
                    "5",
                    "--max-time",
                    "8",
                    "-o",
                    "/dev/null",
                    "-w",
                    "%{http_code}",
                    PROBE,
                ],
                stdout=subprocess.PIPE,
                timeout=10,
                check=False,
            )
            if result.returncode == 0 and result.stdout.startswith(b"2"):
                return True
        time.sleep(1)
    return False


def materialize(config, assets):
    for rule in config.get("route", {}).get("rule_set", []):
        if rule.get("type") != "local":
            continue
        key = rule.get("path", "")
        if not re.fullmatch(r"[0-9a-f]{64}\.(json|srs)", key) or key not in assets:
            raise ValueError("Missing local rule set.")
        content = base64.b64decode(assets[key], validate=True)
        if hashlib.sha256(content).hexdigest() != key.split(".")[0]:
            raise ValueError("Local rule set checksum mismatch.")
        mask = os.umask(0o022)
        try:
            RULES.mkdir(mode=0o755, parents=True, exist_ok=True)
        finally:
            os.umask(mask)
        target = RULES / key
        if not target.exists():
            write_atomic(target, content, 0o644)
        rule["path"] = str(target)


def apply(payload):
    original = LIVE.read_bytes() if LIVE.exists() else None
    expected = payload["expected"]
    if original is None:
        current = None
    elif expected is not None and "stat" in expected:
        current = {"stat": stat_guard(LIVE)}
    else:
        current = {"sha256": hashlib.sha256(original).hexdigest()}
    if current != expected:
        raise ValueError("The system configuration changed. Run apply again.")
    previous_state = active_state()
    if previous_state not in {"active", "inactive", "failed"}:
        raise ValueError("The service is changing state. Run apply again.")
    config = payload["config"]
    materialize(config, payload["assets"])
    candidate = (json.dumps(config, indent=2) + "\n").encode()
    if original is not None:
        info = LIVE.stat()
        mode, owner = info.st_mode & 0o777, (info.st_uid, info.st_gid)
    else:
        mode, owner = 0o640, new_config_owner()
    backup = None
    if original is not None:
        with tempfile.NamedTemporaryFile(dir=BACKUPS, prefix="config.", delete=False) as file:
            file.write(original)
            backup = file.name
    with tempfile.NamedTemporaryFile(dir=LIVE.parent, prefix=".sign-box-check.") as file:
        file.write(candidate)
        file.flush()
        result = subprocess.run(
            ["sing-box", "check", "-c", file.name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        if result.returncode:
            raise ValueError("The system configuration failed validation.")
    try:
        write_atomic(LIVE, candidate, mode, owner)
        systemctl("restart")
        if not healthy():
            raise ValueError("System HTTPS check failed.")
    except BaseException:
        try:
            if original is None:
                LIVE.unlink(missing_ok=True)
            else:
                write_atomic(LIVE, original, mode, owner)
            systemctl("restart" if previous_state == "active" else "stop")
        except (OSError, subprocess.SubprocessError):
            print(f"Rollback failed. Backup: {backup}", file=sys.stderr)
        else:
            print("Previous configuration and service state restored.", file=sys.stderr)
        raise
    print(f"Applied. Previous configuration: {backup}" if backup else "Applied.")


def main():
    os.umask(0o077)
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, interrupt)
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with (BACKUPS / "lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            action = sys.argv[1]
            if action in {"start", "stop"}:
                systemctl(action)
            elif action == "apply":
                apply(json.load(sys.stdin))
            else:
                return 2
    except (ValueError, OSError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        print(str(error) or "Interrupted.", file=sys.stderr)
        return 1
    return 0


def interrupt(signum, frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    raise SystemExit(main())
