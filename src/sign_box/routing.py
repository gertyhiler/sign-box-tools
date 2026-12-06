"""Named routing policies and snapshots of sing-box rule sets."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from sign_box.service import PRIVATE_RULE_TAG
from sign_box.storage import NAME, URL, atomic_write, json_bytes, read_json, validate_name

BASE = "base"
UDP_DIRECT = "udp-direct"
INSERT_GROUPS = {"signboxtools": "routing-groups"}
LIMIT = 16 * 1024 * 1024
FORMATS = {".json": "source", ".srs": "binary"}


def digest(content):
    return hashlib.sha256(content).hexdigest()


def names(paths):
    directory = paths.config / "routing"
    return sorted(
        {UDP_DIRECT} | {p.stem for p in directory.glob("*.json") if p.stem != BASE and NAME.fullmatch(p.stem)}
    )


def active(paths, installed, stamp=None):
    if installed is not None or stamp is not None:
        try:
            record = read_json(paths.state / "last-applied.json")
            matches = (
                record.get("sha256") == digest(installed)
                if installed is not None
                else record.get("stat") == stamp
            )
            if matches:
                groups = record.get("routing", [])
                if isinstance(groups, str):
                    groups = [] if groups == BASE else [groups]
                return group_names(groups)
        except (OSError, ValueError, AttributeError):
            pass
    return ()


def group_names(groups):
    if not isinstance(groups, list) or any(
        not isinstance(name, str) or name == BASE or not NAME.fullmatch(name) for name in groups
    ):
        raise ValueError("Expected a list of routing group names.")
    return tuple(sorted(set(groups)))


def selected(paths, fallback):
    try:
        return group_names(read_json(paths.state / "enabled-routing.json"))
    except FileNotFoundError:
        return fallback


def save_selection(paths, groups):
    atomic_write(paths.state / "enabled-routing.json", json_bytes(sorted(set(groups))))


def label(groups):
    return ", ".join(groups) if groups else BASE


@dataclass(frozen=True)
class RuleSet:
    tag: str
    source: str
    action: str
    format: str
    path: Path | None = None

    @property
    def suffix(self):
        return ".srs" if self.format == "binary" else ".json"

    def definition(self, path):
        return {"type": "local", "tag": self.tag, "format": self.format, "path": str(path)}

    def rule(self):
        rule = {"rule_set": self.tag, "action": "reject" if self.action == "reject" else "route"}
        if self.action != "reject":
            rule["outbound"] = self.action
        return rule


def parse_rule(entry, directory, private=False):
    if not isinstance(entry, dict):
        raise ValueError("Expected a rule set object.")  # noqa: TRY004
    if private:
        if set(entry) - {"path", "format"}:
            raise ValueError("The private rule set requires a local path.")
        tag, action = PRIVATE_RULE_TAG, "direct"
    else:
        if set(entry) - {"tag", "url", "format", "action"} or not isinstance(entry.get("tag"), str):
            raise ValueError("A public rule set requires a tag and HTTPS URL.")
        tag = "sbt-routing-" + validate_name(entry["tag"])
        if tag == PRIVATE_RULE_TAG:
            raise ValueError("The rule set tag 'private' is reserved.")
        action = entry.get("action", "proxy")
        if action not in ("direct", "proxy", "reject"):
            raise ValueError(f"{tag}: expected direct, proxy or reject.")
    source = entry.get("path" if private else "url")
    if not isinstance(source, str) or not source:
        raise ValueError(f"{tag}: missing rule set source.")
    path = None
    if private:
        path = directory / Path(source).expanduser()
        suffix = path.suffix
    else:
        parsed = urlsplit(source)
        if not URL.fullmatch(source) or not parsed.hostname or parsed.username is not None:
            raise ValueError(f"{tag}: expected an HTTPS URL without credentials.")
        suffix = Path(parsed.path).suffix
    format = entry.get("format", FORMATS.get(suffix))
    if format not in ("source", "binary"):
        raise ValueError(f"{tag}: expected a .json/.srs file or an explicit format.")
    return RuleSet(tag, source, action, format, path)


def read_limited(path):
    with path.open("rb") as file:
        return file.read(LIMIT + 1)


def private_content(rule):
    try:
        data = read_limited(rule.path)
    except OSError:
        raise ValueError(f"{rule.tag}: the private rule file could not be read.") from None
    if not data or len(data) > LIMIT:
        raise ValueError(f"{rule.tag}: expected 1 to {LIMIT} bytes.")
    return data


@dataclass(frozen=True)
class Profile:
    name: str
    cache: Path
    rules: tuple[RuleSet, ...]
    priority: int

    @classmethod
    def load(cls, paths, name):
        validate_name(name)
        cache = paths.cache / "routing" / name
        if name == BASE:
            raise ValueError("The base is always used. Enable or disable a routing group by name.")
        if name == UDP_DIRECT:
            return cls(name, cache, (), 10_000)
        file = paths.config / "routing" / f"{name}.json"
        try:
            config = read_json(file)
        except FileNotFoundError:
            raise ValueError(f"Unknown routing profile: {name}") from None
        if not isinstance(config, dict) or set(config) - {"private", "rules", "priority"}:
            raise ValueError(f"{name}: expected private, rules or priority.")
        priority = config.get("priority", 0 if "private" in config else 100)
        if type(priority) is not int:
            raise ValueError(f"{name}: priority must be an integer.")
        public = config.get("rules", [])
        if not isinstance(public, list):
            raise ValueError(f"{name}: rules must be a list.")  # noqa: TRY004
        rules = [parse_rule(entry, file.parent) for entry in public]
        if "private" in config:
            rules.insert(0, parse_rule(config["private"], file.parent, private=True))
        if len({rule.tag for rule in rules}) != len(rules):
            raise ValueError(f"{name}: duplicate rule set tags.")
        return cls(name, cache, tuple(rules), priority)

    def snapshot(self, rule, data):
        if not data or len(data) > LIMIT:
            raise ValueError(f"{rule.tag}: expected 1 to {LIMIT} bytes.")
        path = self.cache / "files" / (digest(data) + rule.suffix)
        if not path.is_file() or read_limited(path) != data:
            atomic_write(path, data)
        return path

    def manifest(self):
        try:
            return read_json(self.cache / "sources.json")
        except FileNotFoundError:
            return {}

    def file(self, rule, manifest):
        if rule.path is not None:
            return self.snapshot(rule, private_content(rule))
        entry = manifest.get(rule.tag, {})
        key = entry.get("sha256", "")
        if entry.get("source") == digest(rule.source.encode()) and len(key) == 64:
            path = self.cache / "files" / (key + rule.suffix)
            if (
                all(char in "0123456789abcdef" for char in key)
                and path.is_file()
                and digest(read_limited(path)) == key
            ):
                return path
        raise ValueError(f"{rule.tag}: run signboxtools routing refresh {self.name}.")

    def revision(self, rule, manifest):
        return digest(private_content(rule)) if rule.path is not None else self.file(rule, manifest).stem

    def refresh(self, download, check):
        manifest = {}
        for rule in self.rules:
            if rule.path is not None:
                continue
            try:
                path = self.snapshot(rule, download(rule.source))
                check(rule, path)
            except (OSError, ValueError) as error:
                raise ValueError(f"{rule.tag}: {error}") from None
            manifest[rule.tag] = {"sha256": path.stem, "source": digest(rule.source.encode())}
        if manifest:
            atomic_write(self.cache / "sources.json", json_bytes(manifest))
        return len(manifest)


def compose(config, profiles):
    route = config.get("route")
    if route is None:
        if not profiles:
            return
        route = config.setdefault("route", {})
    base_rules = route.get("rules", [])
    if base_rules.count(INSERT_GROUPS) > 1:
        raise ValueError("The base must have at most one routing-groups insertion point.")
    index = base_rules.index(INSERT_GROUPS) if INSERT_GROUPS in base_rules else len(base_rules)
    rules = []
    definitions = list(route.get("rule_set", []))
    tags = {definition["tag"] for definition in definitions}
    for profile in sorted(profiles, key=lambda group: (group.priority, group.name)):
        manifest = profile.manifest()
        for rule in profile.rules:
            tag = (
                PRIVATE_RULE_TAG
                if rule.path is not None and PRIVATE_RULE_TAG not in tags
                else f"{rule.tag}:{profile.name}"
            )
            if tag in tags:
                raise ValueError(f"Duplicate rule set tag: {tag}")
            tags.add(tag)
            definitions.append(rule.definition(profile.file(rule, manifest)) | {"tag": tag})
            rules.append(rule.rule() | {"rule_set": tag})
        if profile.name == UDP_DIRECT:
            rules.append({"network": "udp", "action": "route", "outbound": "direct"})
    if "rules" in route or rules:
        route["rules"] = base_rules[:index] + rules + base_rules[index + 1 :]
    if definitions:
        route["rule_set"] = definitions
