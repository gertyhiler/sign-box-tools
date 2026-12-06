"""XDG paths and the local profile/subscription stores."""

import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from sign_box.subscriptions import LINK, catalog

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
ID = re.compile(r"[0-9a-f]{12}")
URL = re.compile(r'https://[^\s"\\\x00-\x1f\x7f]+')
DEFAULT_BASE = Path(__file__).with_name("base.example.json")


def atomic_write(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as file:
        staged = Path(file.name)
        try:
            file.write(content)
            file.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def read_json(path):
    return json.loads(path.read_bytes())


def validate_name(name):
    if not NAME.fullmatch(name):
        raise ValueError("Invalid name. Use lowercase letters, numbers and hyphens.")
    return name


@dataclass(frozen=True)
class Paths:
    config: Path
    cache: Path
    state: Path

    @classmethod
    def current(cls):
        def directory(variable, default):
            path = Path(os.environ.get(variable, ""))
            return (path if path.is_absolute() else Path.home() / default) / "sign-box"

        return cls(
            directory("XDG_CONFIG_HOME", ".config"),
            directory("XDG_CACHE_HOME", ".cache"),
            directory("XDG_STATE_HOME", ".local/state"),
        )

    @property
    def subscription_file(self):
        return self.config / "subscriptions.conf"

    @property
    def catalogs(self):
        return self.cache / "subscriptions"

    @property
    def base(self):
        custom = self.config / "base.json"
        return custom if custom.is_file() else DEFAULT_BASE

    @contextmanager
    def lock(self, name):
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.state / f"{name}.lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def subscription_lock(self):
        return self.lock("subscriptions")

    def subscriptions(self):
        entries = {}
        if not self.subscription_file.is_file():
            return entries
        for number, line in enumerate(self.subscription_file.read_text().splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split()
            if len(parts) != 2 or not NAME.fullmatch(parts[0]) or not URL.fullmatch(parts[1]):
                raise ValueError(f"Invalid subscription entry on line {number}.")
            entries[parts[0]] = parts[1]
        return entries

    def write_subscription(self, name, url):
        path = self.subscription_file
        lines = path.read_text().splitlines() if path.is_file() else []
        lines = [line for line in lines if (line.split() or [""])[0] != name]
        if url is not None:
            lines.append(f"{name} {url}")
        atomic_write(path, ("\n".join(lines) + "\n").encode())

    def update_subscription(self, name, url=None):
        with self.subscription_lock():
            entries = self.subscriptions()
            cached = self.catalogs / f"{name}.json"
            if url is None and name not in entries and not cached.is_file():
                raise ValueError(f"Unknown subscription: {name}")
            self.write_subscription(name, url)
            if url is None:
                cached.unlink(missing_ok=True)

    def add_subscription(self, url):
        try:
            parsed = urlsplit(url)
            host = (parsed.hostname or "").encode("idna").decode()
            port = parsed.port
        except ValueError:
            raise ValueError("Expected a valid HTTPS subscription URL.") from None
        if not URL.fullmatch(url) or not host or port == 0:
            raise ValueError("Expected a valid HTTPS subscription URL.")
        base = re.sub(r"[^a-z0-9]+", "-", host.lower()).strip("-")[:56].rstrip("-") or "subscription"
        with self.subscription_lock():
            entries = self.subscriptions()
            for name, existing in entries.items():
                if existing == url:
                    return name
            name = base
            suffix = 2
            while name in entries or (self.catalogs / f"{name}.json").exists():
                name = f"{base}-{suffix}"
                suffix += 1
            self.write_subscription(name, url)
            return name

    def add_profile(self, link):
        if not LINK.fullmatch(link):
            raise ValueError("Expected a single Hysteria2 or VLESS TCP profile link.")
        try:
            entries, _ = catalog(link.encode())
        except ValueError:
            raise ValueError("Invalid or unsupported profile link.") from None
        key, entry = next(iter(entries.items()))
        protocol = entry["config"]["outbounds"][0]["type"]
        identifier = f"{protocol}-{key}"
        path = self.config / "profiles" / f"{identifier}.json"
        with self.subscription_lock():
            if not path.is_file():
                atomic_write(path, json_bytes(entry))
            elif read_json(path).get("config") != entry["config"]:
                raise ValueError(f"A different local profile already uses ID {identifier}.")
        return identifier

    def profile(self, identifier):
        source, separator, key = identifier.partition("/")
        validate_name(source)
        if separator and not ID.fullmatch(key):
            raise ValueError(f"Invalid profile ID: {identifier}")
        try:
            if separator:
                return read_json(self.catalogs / f"{source}.json")[key]["config"]
            entry = read_json(self.config / "profiles" / f"{source}.json")
            return entry.get("config", entry)
        except (FileNotFoundError, KeyError):
            raise ValueError(f"Unknown profile: {identifier}") from None

    def profiles(self):
        for path in sorted((self.config / "profiles").glob("*.json")):
            if NAME.fullmatch(path.stem):
                entry = read_json(path)
                yield path.stem, entry.get("label", ""), entry.get("config", entry)
        for path in sorted(self.catalogs.glob("*.json")):
            if NAME.fullmatch(path.stem):
                for key, entry in sorted(read_json(path).items()):
                    if ID.fullmatch(key):
                        yield f"{path.stem}/{key}", entry["label"], entry["config"]
