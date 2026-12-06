import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sign_box import runtime, service
from sign_box.storage import Paths, atomic_write
from sign_box.subscriptions import catalog

LINK = b"hy2://secret@example.com:443?sni=example.com#Example"


class CatalogTests(unittest.TestCase):
    def test_plain_encoded_and_stable_id(self):
        entries, skipped = catalog(LINK + b"\nunknown://example")
        self.assertEqual(skipped, 1)
        self.assertEqual(entries, catalog(base64.urlsafe_b64encode(LINK).rstrip(b"="))[0])
        self.assertEqual(list(entries), ["42800cad442c"])

    def test_unsupported_feed(self):
        with self.assertRaises(ValueError):
            catalog(b"vless://x@example.com:443?type=ws")

    def test_xdg_and_offline_cache_integrity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = os.environ | {f"XDG_{kind}_HOME": str(root / kind) for kind in ("CONFIG", "CACHE", "STATE")}
            cli = ["python", "-m", "sign_box"]
            subprocess.run(cli + ["sync", "fixture", "--from", "-"], input=LINK, env=env, check=True)
            cached = root / "CACHE/sign-box/subscriptions/fixture.json"
            original = cached.read_bytes()
            failed = subprocess.run(
                cli + ["sync", "fixture", "--from", "-"],
                input=b"<html>",
                env=env,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(cached.read_bytes(), original)
            subprocess.run(
                cli + ["subscription", "add", "fixture"],
                input=b"https://example.com/feed",
                env=env,
                check=True,
            )
            path = root / "CONFIG/sign-box/subscriptions.conf"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(Paths.current().subscriptions(), {"fixture": "https://example.com/feed"})

    def test_add_sub_and_config_are_noninteractive_and_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = os.environ | {f"XDG_{kind}_HOME": str(root / kind) for kind in ("CONFIG", "CACHE", "STATE")}
            cli = ["python", "-m", "sign_box"]
            url = "https://provider.example/private-token"
            name = subprocess.check_output(
                cli + ["add", "sub", url],
                env=env,
                stdin=subprocess.DEVNULL,
                text=True,
            ).strip()
            self.assertEqual(name, "provider-example")
            self.assertFalse((root / "CACHE").exists())
            link = LINK.decode()
            identifier = subprocess.check_output(
                cli + ["add", "config", link],
                env=env,
                stdin=subprocess.DEVNULL,
                text=True,
            ).strip()
            self.assertEqual(identifier, "hysteria2-42800cad442c")
            with patch.dict(os.environ, env, clear=True):
                paths = Paths.current()
                self.assertEqual(paths.add_subscription(url), name)
                self.assertEqual(paths.add_profile(link.replace("#Example", "#New")), identifier)
                self.assertEqual(len(list(paths.profiles())), 1)
                self.assertEqual(next(paths.profiles())[1], "Example")
                self.assertEqual(paths.profile(identifier)["outbounds"][0]["type"], "hysteria2")
                self.assertEqual(
                    paths.add_subscription("https://provider.example/another"), "provider-example-2"
                )

    @unittest.skipUnless(shutil.which("sing-box") and shutil.which("curl"), "requires sing-box and curl")
    def test_real_socks_probe_with_local_http(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Thread

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/"
                with patch.object(runtime, "PROBE_URL", url):
                    self.assertTrue(runtime.socks_probe({"outbounds": [{"type": "direct", "tag": "proxy"}]}))
            finally:
                server.shutdown()


class ServiceTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.live = root / "config.json"
        self.backups = root / "backups"
        self.backups.mkdir()
        self.rules = root / "rules"
        for name, path in (("LIVE", self.live), ("BACKUPS", self.backups), ("RULES", self.rules)):
            mock = patch.object(service, name, path)
            mock.start()
            self.addCleanup(mock.stop)
        mock = patch.object(service.subprocess, "run", return_value=subprocess.CompletedProcess([], 0))
        mock.start()
        self.addCleanup(mock.stop)
        self.original = b'{"outbounds": []}\n'
        atomic_write(self.live, self.original)
        self.expected = {"sha256": hashlib.sha256(self.original).hexdigest()}

    def test_rollback_restores_config_and_previous_runtime(self):
        for state, restoration in (("inactive", "stop"), ("active", "restart")):
            with (
                self.subTest(state=state),
                patch.object(service, "active_state", return_value=state),
                patch.object(service, "systemctl") as manager,
                patch.object(service, "healthy", return_value=False),
            ):
                with self.assertRaisesRegex(ValueError, "System HTTPS"):
                    service.apply({"expected": self.expected, "config": {}, "assets": {}})
                self.assertEqual(self.live.read_bytes(), self.original)
                self.assertEqual([call.args[0] for call in manager.call_args_list], ["restart", restoration])

    def test_rule_materialization_and_changed_config_guard(self):
        rule = self.live.parent / "example.json"
        rule.write_text('{"version": 3, "rules": []}')
        config = {"route": {"rule_set": [{"type": "local", "path": str(rule)}]}}
        assets = {}
        normalized = runtime.rule_content(config, assets)
        payload = {
            "expected": {"stat": service.stat_guard(self.live)},
            "config": normalized,
            "assets": {key: base64.b64encode(value).decode() for key, value in assets.items()},
        }
        with (
            patch.object(service, "active_state", return_value="inactive"),
            patch.object(service, "systemctl"),
            patch.object(service, "healthy", return_value=True),
        ):
            service.apply(payload)
            installed = json.loads(self.live.read_bytes())
            self.assertTrue(runtime.same_config(config, installed))
            installed_path = Path(installed["route"]["rule_set"][0]["path"])
            self.assertEqual(installed_path.parent, self.rules)
            self.assertEqual(installed_path.stat().st_mode & 0o777, 0o644)
            with self.assertRaisesRegex(ValueError, "changed"):
                service.apply(payload)


class ProbeRoutingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.paths = Paths(root / "config", root / "cache", root / "state")
        self.active = {"type": "vless", "tag": "proxy", "server": "example.com", "domain_resolver": "local"}
        self.candidate = {"type": "hysteria2", "tag": "proxy", "server": "example.net"}
        live = root / "config.json"
        atomic_write(live, json.dumps({"inbounds": [{"type": "tun"}], "outbounds": [self.active]}).encode())
        for target, value in (("LIVE", live), ("service_state", lambda: "active")):
            manager = patch.object(runtime, target, value)
            manager.start()
            self.addCleanup(manager.stop)

    def test_active_profile_uses_running_tunnel(self):
        profile = {"outbounds": [self.active | {"domain_resolver": {"server": "local"}}]}
        result = runtime.ProbeResult("ok", 75)
        with (
            patch.object(runtime, "timed_probe", return_value=result) as live,
            patch.object(runtime, "timed_socks_probe") as socks,
        ):
            self.assertEqual(runtime.profile_probe(self.paths, profile), result)
            live.assert_called_once_with()
            socks.assert_not_called()

    def test_active_tun_uses_authenticated_relay_for_candidate(self):
        profile = {"outbounds": [self.candidate]}
        with patch.object(runtime, "timed_socks_probe", return_value=runtime.ProbeResult("ok", 42)) as socks:
            self.assertEqual(runtime.profile_probe(self.paths, profile).status, "relay-required")
            socks.assert_not_called()
            credentials = runtime.configure_probe_relay(self.paths)
            self.assertEqual(runtime.relay_credentials(self.paths).stat().st_mode & 0o777, 0o600)
            self.assertEqual(runtime.configure_probe_relay(self.paths), credentials)
            with patch.object(runtime, "relay_ready", return_value=False):
                self.assertEqual(runtime.profile_probe(self.paths, profile).status, "relay-unavailable")
            with patch.object(runtime, "relay_ready", return_value=True):
                self.assertEqual(runtime.profile_probe(self.paths, profile).milliseconds, 42)
            socks.assert_called_once_with(profile, credentials)
