"""Small root transaction passed to the system Python by the CLI."""

import base64
import copy
import fcntl
import grp
import hashlib
import json
import os
import pwd
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LIVE = Path("/etc/sing-box/config.json")
RELAY_NAME = "00-signboxtools-probe.json"
RELAY_TAG = "signboxtools-probe"
BACKUPS = Path("/var/backups/sign-box")
RULES = Path("/var/lib/sign-box/rules")
PRIVATE_RULE_TAG = "sbt-routing-private"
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
        target = rule_path(rule)
        if private_rule(rule):
            owner = new_config_owner()
            target.parent.mkdir(mode=0o750, exist_ok=True)
            os.chown(target.parent, *owner)
            os.chmod(target.parent, 0o750)
            write_atomic(target, content, 0o640, owner)
        elif not target.exists():
            write_atomic(target, content, 0o644)


def rule_path(rule):
    directory = RULES / "private" if private_rule(rule) else RULES
    return directory / rule["path"]


def private_rule(rule):
    tag = rule.get("tag", "")
    return tag == PRIVATE_RULE_TAG or tag.startswith(PRIVATE_RULE_TAG + ":")


def render_installed(config):
    installed = copy.deepcopy(config)
    for rule in installed.get("route", {}).get("rule_set", []):
        if rule.get("type") == "local":
            rule["path"] = str(rule_path(rule))
    return (json.dumps(installed, indent=2) + "\n").encode()


def relay_config(credentials):
    port, password = credentials.get("port"), credentials.get("password", "")
    if type(port) is not int or not 1024 <= port <= 65535 or not re.fullmatch(r"[0-9a-f]{48}", password):
        raise ValueError("Invalid probe relay credentials.")
    return {
        "inbounds": [
            {
                "type": "socks",
                "tag": RELAY_TAG,
                "listen": "127.0.0.1",
                "listen_port": port,
                "users": [{"username": RELAY_TAG, "password": password}],
            }
        ],
        "route": {"rules": [{"inbound": [RELAY_TAG], "action": "route", "outbound": "direct"}]},
    }


def relay_ready(credentials):
    password = credentials["password"].encode()
    try:
        with (
            socket.create_connection(("127.0.0.1", credentials["port"]), 2) as connection,
            connection.makefile("rb") as response,
        ):
            connection.sendall(b"\x05\x01\x02")
            if response.read(2) != b"\x05\x02":
                return False
            username = RELAY_TAG.encode()
            connection.sendall(
                b"\x01" + bytes([len(username)]) + username + bytes([len(password)]) + password
            )
            return response.read(2) == b"\x01\x00"
    except OSError:
        return False


def install_relay(credentials):
    expected = relay_config(credentials)
    if active_state() != "active":
        raise ValueError("Start sing-box before enabling the probe relay.")
    config_dir = LIVE.parent
    exec_start = service_property("ExecStart")
    if not re.search(rf"(?:-C|--config-directory) {re.escape(str(config_dir))}(?:[ ;]|$)", exec_start):
        raise ValueError("The sing-box service must read its configuration directory with -C.")
    path = config_dir / RELAY_NAME
    if path.exists():
        if json.loads(path.read_bytes()) != expected:
            raise ValueError("A different probe relay is already installed.")
        if not relay_ready(credentials):
            raise ValueError("The installed probe relay did not authenticate.")
        print("Probe relay is already enabled.")
        return

    write_atomic(path, (json.dumps(expected, indent=2) + "\n").encode(), 0o640, new_config_owner())
    restarted = False
    try:
        with tempfile.TemporaryDirectory(prefix="signboxtools-relay-") as temp:
            merged = Path(temp) / "merged.json"
            subprocess.run(
                ["sing-box", "merge", str(merged), "-C", str(config_dir)],
                check=True,
                timeout=15,
                stdout=subprocess.DEVNULL,
            )
            config = json.loads(merged.read_bytes())
            routes = config.get("route", {}).get("rules", [])
            if not routes:
                raise ValueError("The probe route must appear before the system routing rules.")
            first = routes[0]
            if first.get("inbound") not in (RELAY_TAG, [RELAY_TAG]) or first.get("outbound") != "direct":
                raise ValueError("The probe route must appear before the system routing rules.")
            outbounds = config.get("outbounds", [])
            if not any(entry.get("tag") == "direct" and entry.get("type") == "direct" for entry in outbounds):
                raise ValueError("The system config needs an outbound of type direct with tag direct.")
            subprocess.run(["sing-box", "check", "-c", str(merged)], check=True, timeout=15)
        restarted = True
        systemctl("restart")
        if not healthy() or not relay_ready(credentials):
            raise ValueError("The system HTTPS check or probe relay authentication failed.")
    except BaseException:
        path.unlink(missing_ok=True)
        if restarted:
            systemctl("restart")
        raise
    print("Probe relay enabled.")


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
    candidate = render_installed(config)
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
        relay_file = LIVE.parent / RELAY_NAME
        options = ["-c", str(relay_file)] if relay_file.is_file() else []
        result = subprocess.run(
            ["sing-box", "check", *options, "-c", file.name],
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
            elif action == "probe-relay":
                install_relay(json.load(sys.stdin))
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
