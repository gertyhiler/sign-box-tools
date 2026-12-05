"""XDG paths and the local profile/subscription stores."""

import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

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
    def subscription_lock(self):
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.state / "subscriptions.lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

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

    def update_subscription(self, name, url=None):
        path = self.subscription_file
        with self.subscription_lock():
            entries = self.subscriptions()
            catalog = self.catalogs / f"{name}.json"
            if url is None and name not in entries and not catalog.is_file():
                raise ValueError(f"Unknown subscription: {name}")
            lines = path.read_text().splitlines() if path.is_file() else []
            lines = [line for line in lines if (line.split() or [""])[0] != name]
            if url is not None:
                lines.append(f"{name} {url}")
            atomic_write(path, ("\n".join(lines) + "\n").encode())
            if url is None:
                catalog.unlink(missing_ok=True)

    def profile(self, identifier):
        source, separator, key = identifier.partition("/")
        validate_name(source)
        if separator and not ID.fullmatch(key):
            raise ValueError(f"Invalid profile ID: {identifier}")
        try:
            if separator:
                return read_json(self.catalogs / f"{source}.json")[key]["config"]
            return read_json(self.config / "profiles" / f"{source}.json")
        except (FileNotFoundError, KeyError):
            raise ValueError(f"Unknown profile: {identifier}") from None

    def profiles(self):
        for path in sorted((self.config / "profiles").glob("*.json")):
            if NAME.fullmatch(path.stem):
                yield path.stem, "", read_json(path)
        for path in sorted(self.catalogs.glob("*.json")):
            if NAME.fullmatch(path.stem):
                for key, entry in sorted(read_json(path).items()):
                    if ID.fullmatch(key):
                        yield f"{path.stem}/{key}", entry["label"], entry["config"]
