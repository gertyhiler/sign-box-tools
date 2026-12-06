"""Installed entry point for signboxtools."""

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from sign_box import routing, runtime
from sign_box.service import render_installed, stat_guard
from sign_box.storage import URL, Paths, atomic_write, json_bytes, read_json, validate_name
from sign_box.subscriptions import LIMIT, catalog

VERSION = version("sign-box")

HELP = """Run without arguments in a terminal to open the interactive TUI.

Examples:
  signboxtools add sub 'https://provider.example/feed'
  signboxtools sync provider-example
  signboxtools add config 'hy2://password@proxy.example:443#Example'
  signboxtools list "example city"
  signboxtools test ID
  signboxtools apply ID
  signboxtools routing check NAME
  signboxtools routing apply NAME
  signboxtools status

Use probe-relay once to enable direct candidate tests while TUN is active.
If switching fails, apply restores the previous config and service
state. Fish can complete commands, subscription names and profile IDs."""


def arguments():
    parser = argparse.ArgumentParser(
        prog="signboxtools",
        description="Manage sing-box profiles and subscriptions.",
        epilog=HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"signboxtools {VERSION}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    commands.add_parser("help", help="show this help")
    commands.add_parser("status", help="show the installed profile and verify HTTPS")
    commands.add_parser(
        "probe-relay", help="enable the loopback relay for testing while TUN runs (sudo once)"
    )
    commands.add_parser("start", help="start the installed config (sudo)")
    commands.add_parser("stop", help="stop the system service (sudo)")
    commands.add_parser("list", help="list or filter profiles").add_argument("filter", nargs="?", default="")
    for name, description in (
        ("build", "export a validated JSON config"),
        ("apply", "validate and apply (sudo)"),
    ):
        command = commands.add_parser(name, help=description)
        command.add_argument("id")
        command.add_argument("--routing", metavar="NAME", help="use the named routing profile")
    routes = commands.add_parser("routing", help="manage routing profiles")
    actions = routes.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="print routing profile names")
    for name, description in (
        ("show", "show rule order, actions and cached versions"),
        ("refresh", "download and validate public rule sets"),
        ("check", "validate with the installed VPN without sudo"),
        ("apply", "apply routing with the installed VPN (sudo)"),
    ):
        action = actions.add_parser(name, help=description)
        action.add_argument("name")
        if name == "check":
            action.add_argument("--vpn", metavar="ID", help="validate with a different VPN profile")
    test = commands.add_parser("test", help="check via temporary SOCKS without sudo")
    targets = test.add_mutually_exclusive_group(required=True)
    targets.add_argument("id", nargs="?")
    targets.add_argument("--all", action="store_true")
    sync = commands.add_parser("sync", help="refresh subscriptions")
    sync.add_argument("name", nargs="?")
    sync.add_argument("--from", dest="source", metavar="FILE", help="'-' reads the feed from stdin")
    add = commands.add_parser("add", help="save one subscription or profile link")
    kinds = add.add_subparsers(dest="kind", required=True)
    kinds.add_parser("sub", help="save a subscription URL").add_argument("link", metavar="URL")
    kinds.add_parser("config", help="import a single profile URI").add_argument("link", metavar="URI")
    subscription = commands.add_parser("subscription", help="manage subscription URLs")
    actions = subscription.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="print subscription names")
    for name in ("add", "remove"):
        actions.add_parser(name).add_argument("name")
    return parser


def rows(paths):
    for identifier, label, config in paths.profiles():
        proxy = runtime.outbound(config)
        kind = proxy.get("type", "")
        endpoint = f"{proxy.get('server', '')}:{proxy.get('server_port', '')}"
        yield identifier, kind, endpoint, label


def manage_subscription(paths, args):
    if args.action == "list":
        for name in paths.subscriptions():
            print(name)
        return
    name = validate_name(args.name)
    url = None
    if args.action == "add":
        if sys.stdin.isatty():
            raise ValueError("Pipe the URL to this command or use signboxtools add sub URL.")
        url = sys.stdin.readline().strip()
        if not URL.fullmatch(url):
            raise ValueError("Expected an HTTPS subscription URL.")
    paths.update_subscription(name, url)
    print(f"{name}: saved" if url else f"{name}: removed")


def read_feed(url, source, limit=LIMIT):
    if source is not None:
        if source == "-":
            return sys.stdin.buffer.read(limit + 1)
        with Path(source).open("rb") as file:
            return file.read(limit + 1)
    result = subprocess.run(
        [
            "curl",
            "-q",
            "--config",
            "-",
            "-fsL",
            "--proto",
            "=https",
            "--proto-redir",
            "=https",
            "--max-redirs",
            "4",
            "--connect-timeout",
            "8",
            "--max-time",
            "20",
            "--max-filesize",
            str(limit),
            "-A",
            "sing-box",
        ],
        input=f'url = "{url}"\n'.encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=22,
        check=False,
    )
    if result.returncode:
        raise ValueError(f"Download failed (curl exit {result.returncode}).")
    return result.stdout


def report(message, error=False):
    print(message, file=sys.stderr if error else sys.stdout)


def sync(paths, name, source, report=report):
    result = 0
    if name:
        validate_name(name)
    with paths.subscription_lock():
        if source is not None:
            if name is None:
                raise ValueError("An offline import requires a subscription name.")
            entries = {name: None}
        else:
            entries = paths.subscriptions()
            if name:
                entries = {name: entries[name]} if name in entries else {}
            if not entries:
                raise ValueError("No matching subscriptions.")
        for key, url in entries.items():
            try:
                raw = read_feed(url, source)
                try:
                    profiles, skipped = catalog(raw)
                except ValueError:
                    raise ValueError("No readable Hysteria2 or VLESS TCP profiles.") from None
                atomic_write(paths.catalogs / f"{key}.json", json_bytes(profiles))
                report(f"{key}: {len(profiles)} profile(s), {skipped} skipped")
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                report(f"{key}: {error}", error=True)
                result = 1
    return result


def probe_failure(result):
    if result.status == "relay-required":
        return "TUN is active. Run signboxtools probe-relay once to enable direct tests."
    if result.status == "relay-unavailable":
        return "The configured probe relay did not authenticate. Check signboxtools probe-relay."
    if result.status == "timeout":
        return "HTTPS probe timed out."
    return "SOCKS/HTTPS check failed."


def test_profile(paths, identifier, profile):
    result = runtime.profile_probe(paths, profile)
    if result.ok:
        print(f"{identifier}: OK ({result.milliseconds} ms HTTPS)")
    else:
        print(f"{identifier}: {probe_failure(result)}", file=sys.stderr)
    return result.ok


def installed_bytes():
    try:
        return runtime.LIVE.read_bytes()
    except (FileNotFoundError, PermissionError):
        return None


def current_routing(paths):
    try:
        return routing.active(paths, runtime.LIVE.read_bytes())
    except FileNotFoundError:
        return routing.BASE
    except PermissionError:
        try:
            return routing.active(paths, None, stat_guard(runtime.LIVE))
        except FileNotFoundError:
            return routing.BASE


def installed_vpn(original):
    proxy = runtime.outbound({} if original is None else json.loads(original))
    if not proxy:
        raise ValueError(
            "No readable installed VPN. Use apply ID --routing NAME or routing check NAME --vpn ID."
        )
    return {"outbounds": [proxy]}


def compile_profile(paths, profile, routing_name):
    with tempfile.TemporaryDirectory(prefix="sign-box-build-") as directory:
        return runtime.compile_config(
            paths.base, profile, Path(directory), routing.Profile.load(paths, routing_name)
        )


def prepare_apply(paths, identifier, routing_name=None):
    original = expected = None
    try:
        original = runtime.LIVE.read_bytes()
    except PermissionError:
        expected = {"stat": stat_guard(runtime.LIVE)}
    except FileNotFoundError:
        pass
    else:
        expected = {"sha256": hashlib.sha256(original).hexdigest()}

    profile = installed_vpn(original) if identifier is None else paths.profile(identifier)
    routing_name = routing_name or routing.active(paths, original, (expected or {}).get("stat"))
    config = compile_profile(paths, profile, routing_name)
    assets = {}
    config_with_digests = runtime.rule_content(config, assets)
    sha256 = routing.digest(render_installed(config_with_digests))
    unchanged = original is not None and (
        expected["sha256"] == sha256 or runtime.same_config(config, json.loads(original))
    )
    if unchanged and runtime.service_state() == "active":
        if not runtime.probe():
            raise ValueError("Profile is already applied, but system HTTPS failed.")
        return {"unchanged": True, "routing": routing_name, "sha256": expected["sha256"]}

    result = runtime.profile_probe(paths, profile)
    if not result.ok:
        raise ValueError(probe_failure(result))

    return {
        "expected": expected,
        "config": config_with_digests,
        "assets": {key: base64.b64encode(data).decode() for key, data in assets.items()},
        "routing": routing_name,
        "sha256": sha256,
    }


def finish_apply(paths, identifier, payload):
    with paths.lock("apply"):
        if payload.get("unchanged"):
            installed = installed_bytes()
            if installed is None or routing.digest(installed) != payload["sha256"]:
                raise ValueError("The system configuration changed. Run apply again.")
        else:
            status = runtime.privileged("apply", payload)
            if status:
                return status
        record = {
            "id": identifier,
            "routing": payload["routing"],
            "sha256": payload["sha256"],
            "at": datetime.now(UTC).isoformat(),
        }
        try:
            record["stat"] = stat_guard(runtime.LIVE)
            atomic_write(paths.state / "last-applied.json", json_bytes(record))
        except OSError:
            print("Profile applied. Could not save local history.", file=sys.stderr)
    return 0


def build_or_apply(paths, command, identifier, routing_name=None):
    if command == "build":
        routing_name = routing_name or current_routing(paths)
        config = compile_profile(paths, paths.profile(identifier), routing_name)
        target = paths.cache / "generated" / f"{identifier}.json"
        atomic_write(target, json_bytes(config))
        print(target)
        return 0
    payload = prepare_apply(paths, identifier, routing_name)
    if payload.get("unchanged"):
        print(f"{identifier or routing_name}: already applied; system HTTPS OK.")
    return finish_apply(paths, identifier, payload)


def check_rule(rule, path):
    with tempfile.TemporaryDirectory(prefix="sign-box-rule-") as directory:
        file = Path(directory) / "config.json"
        file.write_bytes(json_bytes({"route": {"rule_set": [rule.definition(path)]}}))
        runtime.checked_sing_box("check", "-c", str(file))


def manage_routing(paths, args):
    if args.action == "list":
        for name in routing.names(paths):
            print(name)
        return 0
    if args.action == "apply":
        return build_or_apply(paths, "apply", None, args.name)
    profile = routing.Profile.load(paths, args.name)
    if args.action == "refresh":
        with paths.lock("routing"):
            count = profile.refresh(lambda url: read_feed(url, None, routing.LIMIT), check_rule)
        print(f"{profile.name}: {count} public rule set(s) refreshed")
    elif args.action == "check":
        vpn = paths.profile(args.vpn) if args.vpn else installed_vpn(installed_bytes())
        compile_profile(paths, vpn, profile.name)
        print(f"{profile.name}: configuration valid")
    elif profile.name == routing.BASE:
        print(f"base: {paths.base}")
    else:
        print(profile.name)
        manifest = profile.manifest()
        for index, rule in enumerate(profile.rules, 1):
            try:
                revision = profile.revision(rule, manifest)[:12]
            except ValueError:
                revision = "unavailable"
            print(f"{index}. {rule.tag} → {rule.action} [{revision}]")
        print("Default → proxy")
    return 0


def dispatch(parser, args, paths):
    command = args.command
    if command in {None, "help"}:
        parser.print_help()
    elif command == "status":
        state = runtime.service_state()
        print(state)
        try:
            proxy = runtime.outbound(read_json(runtime.LIVE))
        except FileNotFoundError:
            proxy = {}
        except PermissionError:
            proxy = {}
            print("The system config is readable by the service owner.")
        if proxy:
            print(f"{proxy['type']} {proxy.get('server', '')}:{proxy.get('server_port', '')}")
        print(f"Routing: {current_routing(paths)}")
        label = "System HTTPS" if state == "active" else "HTTPS with sing-box stopped"
        healthy = runtime.probe()
        print(f"{label}: {'OK' if healthy else 'FAIL'}")
        return int(not healthy)
    elif command == "probe-relay":
        return runtime.privileged("probe-relay", runtime.configure_probe_relay(paths))
    elif command in {"start", "stop"}:
        status = runtime.privileged(command)
        if status == 0:
            print(runtime.service_state())
        return status
    elif command == "add":
        print(paths.add_subscription(args.link) if args.kind == "sub" else paths.add_profile(args.link))
    elif command == "subscription":
        manage_subscription(paths, args)
    elif command == "routing":
        return manage_routing(paths, args)
    elif command == "sync":
        return sync(paths, args.name, args.source)
    elif command == "list":
        for identifier, kind, endpoint, label in rows(paths):
            if args.filter.casefold() in f"{identifier} {kind} {endpoint} {label}".casefold():
                print(f"{identifier:29} {kind:9} {endpoint:32} {label}")
    elif command == "test":
        if args.all:
            success = False
            for identifier, _, profile in paths.profiles():
                success = test_profile(paths, identifier, profile) or success
            return int(not success)
        return int(not test_profile(paths, args.id, paths.profile(args.id)))
    else:
        return build_or_apply(paths, command, args.id, args.routing)
    return 0


def main(argv=None):
    os.umask(0o077)
    if getattr(sys, "frozen", False):
        original_library_path = os.environ.get("LD_LIBRARY_PATH_ORIG")
        if original_library_path is None:
            os.environ.pop("LD_LIBRARY_PATH", None)
        else:
            os.environ["LD_LIBRARY_PATH"] = original_library_path
    argv = sys.argv[1:] if argv is None else argv
    try:
        paths = Paths.current()
        if argv == ["__profile-rows"]:
            for row in rows(paths):
                print("\t".join(row))
            return 0
        if not argv and sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
            from sign_box.tui import run

            run(paths)
            return 0
        parser = arguments()
        return dispatch(parser, parser.parse_args(argv), paths)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"signboxtools: {error}", file=sys.stderr)
        return 1
