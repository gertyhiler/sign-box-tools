"""Read a proxy subscription and emit a JSON catalog of outbound profiles."""

import base64
import hashlib
import json
import re
from urllib.parse import parse_qs, parse_qsl, unquote, urlsplit

LIMIT = 2 * 1024 * 1024
LINK = re.compile(r"^(?:hysteria2|hy2|vless)://\S+$")


def hysteria(link):
    parts = urlsplit(link)
    auth, sep, _ = parts.netloc.rpartition("@")
    if not sep or not auth or not parts.hostname or parts.path not in ("", "/"):
        raise ValueError("invalid Hysteria2 URI")
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    query = dict(query_pairs)
    if len(query) != len(query_pairs) or {"pinSHA256", "ech", "realm"}.intersection(query):
        raise ValueError("unsupported Hysteria2 options")
    if query.get("insecure", "0") not in ("0", "1"):
        raise ValueError("invalid TLS option")
    port = parts.port if parts.port is not None else 443
    if port <= 0:
        raise ValueError("invalid port")
    outbound = {
        "type": "hysteria2",
        "tag": "proxy",
        "server": parts.hostname,
        "server_port": port,
        "password": unquote(auth),
        "tls": {"enabled": True, "server_name": query.get("sni") or parts.hostname},
    }
    if query.get("insecure") == "1":
        outbound["tls"]["insecure"] = True
    if query.get("obfs") or query.get("obfs-password"):
        if query.get("obfs") != "salamander" or not query.get("obfs-password"):
            raise ValueError("unsupported Hysteria2 obfuscation")
        outbound["obfs"] = {"type": "salamander", "password": query["obfs-password"]}
    return outbound


def vless(link):
    parts = urlsplit(link)
    query = {key: values[0] for key, values in parse_qs(parts.query).items()}
    if not parts.hostname or not parts.port or not parts.username:
        raise ValueError("invalid VLESS URI")
    if query.get("type", "tcp").lower() != "tcp":
        raise ValueError("unsupported VLESS transport")
    outbound = {
        "type": "vless",
        "tag": "proxy",
        "server": parts.hostname,
        "server_port": parts.port,
        "uuid": parts.username,
        "network": "tcp",
        "domain_resolver": {"server": "local"},
        "tls": {
            "enabled": True,
            "server_name": query.get("sni") or parts.hostname,
            "utls": {"enabled": True, "fingerprint": query.get("fp") or "chrome"},
        },
    }
    if query.get("flow"):
        outbound["flow"] = query["flow"]
    if query.get("pbk") or query.get("sid"):
        outbound["tls"]["reality"] = {
            "enabled": True,
            "public_key": query.get("pbk", ""),
            "short_id": query.get("sid", ""),
        }
    return outbound


def catalog(raw):
    if len(raw) > LIMIT:
        raise ValueError("subscription exceeds size limit")
    text = raw.decode("utf-8-sig")
    if not any(LINK.fullmatch(line.strip()) for line in text.splitlines()):
        encoded = "".join(text.split()).encode("ascii")
        text = base64.b64decode(encoded + b"=" * (-len(encoded) % 4), altchars=b"-_", validate=True).decode(
            "utf-8-sig"
        )

    profiles = {}
    skipped = 0
    for line in text.splitlines():
        link = line.strip()
        if not LINK.fullmatch(link):
            if "://" in link and not link.startswith("#"):
                skipped += 1
            continue
        try:
            outbound = vless(link) if link.startswith("vless://") else hysteria(link)
            label = unquote(urlsplit(link).fragment) or outbound["server"]
        except ValueError:
            skipped += 1
            continue
        label = "".join(c for c in label if c.isprintable()).strip()[:100]
        key = hashlib.sha256(json.dumps(outbound, sort_keys=True).encode()).hexdigest()[:12]
        profiles[key] = {"label": label, "config": {"outbounds": [outbound]}}
    if not profiles:
        raise ValueError("no supported profiles")
    return profiles, skipped
