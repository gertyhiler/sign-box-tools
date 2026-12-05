"""Compile sing-box settings and exercise the unprivileged SOCKS client."""

import copy
import hashlib
import json
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from sign_box.storage import json_bytes, read_json

LIVE = Path("/etc/sing-box/config.json")
PROBE_URL = "https://example.com/"


def service_state():
    return subprocess.check_output(
        ["systemctl", "show", "-p", "ActiveState", "--value", "sing-box"],
        text=True,
        timeout=10,
    ).strip()


def outbound(config):
    return next((entry for entry in config.get("outbounds", []) if entry.get("tag") == "proxy"), {})


def probe(proxy=""):
    result = subprocess.run(
        [
            "curl",
            "-q",
            "-fsS",
            "--noproxy",
            "",
            "--proxy",
            proxy,
            "--connect-timeout",
            "8",
            "--max-time",
            "12",
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            PROBE_URL,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=14,
        check=False,
    )
    return result.returncode == 0 and result.stdout.startswith(b"2")


def checked_sing_box(*arguments):
    result = subprocess.run(
        ["sing-box", *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=15,
        check=False,
    )
    if result.returncode:
        raise ValueError(f"sing-box {arguments[0]} failed. Check the base, profile and rule files.")


def compile_config(base, profile, work):
    config = read_json(base)
    for rule in config.get("route", {}).get("rule_set", []):
        if rule.get("type") == "local" and rule.get("path"):
            rule["path"] = str((base.parent / rule["path"]).resolve())
    base_file, profile_file, compiled = (work / name for name in ("base.json", "profile.json", "config.json"))
    base_file.write_bytes(json_bytes(config))
    profile_file.write_bytes(json_bytes(profile))
    checked_sing_box("merge", str(compiled), "-c", str(base_file), "-c", str(profile_file))
    checked_sing_box("check", "-c", str(compiled))
    return read_json(compiled)


def rule_content(config, assets=None):
    """Replace local paths by content digests, keeping exports portable across directories."""
    normalized = copy.deepcopy(config)
    for rule in normalized.get("route", {}).get("rule_set", []):
        if rule.get("type") != "local" or not rule.get("path"):
            continue
        path = Path(rule["path"])
        content = path.read_bytes()
        suffix = ".json" if rule.get("format") == "source" or path.suffix == ".json" else ".srs"
        key = hashlib.sha256(content).hexdigest() + suffix
        if assets is not None:
            assets[key] = content
        rule["path"] = key
    return normalized


def same_config(candidate, installed):
    try:
        return rule_content(candidate) == rule_content(installed)
    except OSError:
        return candidate == installed


def socks_probe(profile):
    with tempfile.TemporaryDirectory(prefix="sign-box-probe-") as directory:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        test = {
            "log": {"level": "warn"},
            "dns": {"servers": [{"type": "local", "tag": "local"}]},
            "inbounds": [{"type": "socks", "listen": "127.0.0.1", "listen_port": port}],
            "outbounds": profile["outbounds"],
            "route": {"final": "proxy", "default_domain_resolver": "local", "auto_detect_interface": True},
        }
        path = Path(directory) / "socks.json"
        path.write_bytes(json_bytes(test))
        checked_sing_box("check", "-c", str(path))
        with subprocess.Popen(
            ["sing-box", "run", "-c", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as process:
            try:
                deadline = time.monotonic() + 3
                while process.poll() is None and time.monotonic() < deadline:
                    try:
                        with socket.create_connection(("127.0.0.1", port), 0.1):
                            return process.poll() is None and probe(f"socks5h://127.0.0.1:{port}")
                    except ConnectionRefusedError:
                        time.sleep(0.1)
                return False
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()


def privileged(action, payload=None):
    source = Path(__file__).with_name("service.py").read_text()
    result = subprocess.run(
        ["sudo", "/usr/bin/python3", "-I", "-c", source, action],
        input=json.dumps(payload).encode() if payload is not None else b"",
        check=False,
    )
    return result.returncode
