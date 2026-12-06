import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from sign_box import cli, routing, runtime, service
from sign_box.storage import Paths, atomic_write, json_bytes, read_json

PRIVATE = {"version": 3, "rules": [{"domain_suffix": ["work.example"]}]}
PUBLIC = {"version": 3, "rules": [{"domain_suffix": ["work.example", "public.example"]}]}
PROXY = {
    "type": "vless",
    "tag": "proxy",
    "server": "vpn.example",
    "server_port": 443,
    "uuid": "12345678-1234-1234-1234-123456789abc",
}


class RoutingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.paths = Paths(root / "config", root / "cache", root / "state")
        self.live = root / "installed.json"
        self.rules = root / "rules"
        self.manifest = self.paths.config / "routing/work.json"
        atomic_write(root / "private.json", json_bytes(PRIVATE))
        atomic_write(
            self.manifest,
            json_bytes(
                {
                    "rules": [
                        {"tag": "public", "url": "https://example.com/set.json", "action": "reject"},
                        {"tag": "more", "url": "https://example.com/more.json"},
                    ],
                    "private": {"path": str(root / "private.json")},
                }
            ),
        )
        self.profile = routing.Profile.load(self.paths, "work")

    def refresh(self):
        self.profile.refresh(lambda _: json_bytes(PUBLIC), lambda *_: None)

    def test_groups_use_the_base_insertion_point_and_keep_surrounding_rules(self):
        self.refresh()
        base = read_json(self.paths.base)
        tail = {"domain_suffix": ["fallback.example"], "outbound": "direct"}
        base["route"]["rules"].append(tail)
        base["route"]["final"] = "direct"
        udp = routing.Profile.load(self.paths, routing.UDP_DIRECT)
        routing.compose(base, [udp, self.profile])
        self.assertEqual(base["dns"], read_json(self.paths.base)["dns"])
        rules = base["route"]["rules"]
        self.assertEqual([item["action"] for item in rules[:2]], ["sniff", "hijack-dns"])
        self.assertEqual(rules[2], {"ip_is_private": True, "outbound": "direct"})
        self.assertEqual(
            rules[3], {"rule_set": service.PRIVATE_RULE_TAG, "action": "route", "outbound": "direct"}
        )
        self.assertEqual(rules[4], {"rule_set": "sbt-routing-public:work", "action": "reject"})
        self.assertEqual(rules[5]["outbound"], "proxy")
        self.assertEqual(rules[6]["network"], "udp")
        self.assertEqual(rules[7], tail)
        self.assertEqual(base["route"]["final"], "direct")
        legacy = read_json(self.paths.base)
        legacy["route"]["rules"].remove(routing.INSERT_GROUPS)
        expected = json_bytes(legacy)
        routing.compose(legacy, [])
        self.assertEqual(json_bytes(legacy), expected)

    def test_failed_refresh_retains_all_cached_revisions(self):
        self.refresh()
        original = self.profile.manifest()

        def download(url):
            if url.endswith("/more.json"):
                raise ValueError("Unavailable")
            return json_bytes(PRIVATE)

        with self.assertRaisesRegex(ValueError, "sbt-routing-more"):
            self.profile.refresh(download, lambda *_: None)
        self.assertEqual(self.profile.manifest(), original)
        config = {}
        routing.compose(config, [self.profile])
        self.assertEqual(read_json(Path(config["route"]["rule_set"][1]["path"])), PUBLIC)

    @unittest.skipUnless(shutil.which("sing-box"), "requires sing-box")
    def test_check_apply_and_keep_routing_on_vpn_switch(self):
        atomic_write(self.live, json_bytes({"outbounds": [PROXY]}))
        atomic_write(
            self.paths.config / "profiles/other.json",
            json_bytes({"outbounds": [PROXY | {"server": "other.example"}]}),
        )
        with (
            patch.object(runtime, "LIVE", self.live),
            patch.object(service, "LIVE", self.live),
            patch.object(service, "BACKUPS", self.live.parent),
            patch.object(service, "RULES", self.rules),
            patch.object(service, "new_config_owner", return_value=(os.getuid(), os.getgid())),
            patch.object(service, "active_state", return_value="active"),
            patch.object(service, "systemctl"),
            patch.object(service, "healthy", return_value=True),
            patch.object(runtime, "profile_probe", return_value=runtime.ProbeResult("ok", 20)),
            patch.object(runtime, "timed_probe", return_value=runtime.ProbeResult("ok", 20)),
            patch.object(runtime, "service_state", return_value="active"),
            patch.object(cli, "read_feed", return_value=json_bytes(PUBLIC)) as download,
            patch.object(
                runtime, "privileged", side_effect=lambda _, payload: service.apply(payload) or 0
            ) as apply,
            redirect_stdout(io.StringIO()) as output,
        ):
            parser = cli.arguments()

            def command(*args):
                return cli.dispatch(parser, parser.parse_args(args), self.paths)

            self.assertEqual(command("routing", "refresh", "work"), 0)
            self.assertEqual(command("routing", "check", "work"), 0)
            self.assertEqual(command("routing", "show", "work"), 0)
            self.assertIn("priority 0", output.getvalue())
            apply.assert_not_called()
            download.return_value = b"invalid rules"
            manifest = self.profile.manifest()
            with self.assertRaisesRegex(ValueError, "sbt-routing-public"):
                command("routing", "refresh", "work")
            self.assertEqual(self.profile.manifest(), manifest)
            self.assertEqual(command("routing", "enable", "work"), 0)
            self.assertEqual(command("routing", "enable", "udp-direct"), 0)
            self.assertEqual(command("routing", "list"), 0)
            self.assertIn("udp-direct\ton, pending", output.getvalue())
            self.assertEqual(command("routing", "apply"), 0)
            installed = read_json(self.live)
            self.assertEqual(runtime.outbound(installed), PROXY)
            path = Path(installed["route"]["rule_set"][0]["path"])
            self.assertEqual(path.parent, self.rules / "private")
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            self.assertTrue(any(rule.get("network") == "udp" for rule in installed["route"]["rules"]))
            self.assertEqual(routing.active(self.paths, self.live.read_bytes()), ("udp-direct", "work"))
            self.assertEqual(command("routing", "apply"), 0)
            apply.assert_called_once()
            self.assertEqual(command("apply", "other"), 0)
            self.assertEqual(runtime.outbound(read_json(self.live))["server"], "other.example")
            self.assertEqual(routing.active(self.paths, self.live.read_bytes()), ("udp-direct", "work"))
            self.assertEqual(command("routing", "disable", "udp-direct"), 0)
            self.assertEqual(command("routing", "apply"), 0)
            installed = read_json(self.live)
            self.assertFalse(any(rule.get("network") == "udp" for rule in installed["route"]["rules"]))
            self.assertEqual(routing.active(self.paths, self.live.read_bytes()), ("work",))
