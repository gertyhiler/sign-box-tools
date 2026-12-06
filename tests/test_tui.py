import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from textual.widgets import Input, Static

from sign_box import ipcheck, runtime
from sign_box.cli import VERSION
from sign_box.storage import Paths, atomic_write, json_bytes
from sign_box.tui import AddChoice, AddLink, ApplyConfirm, IPCheckDialog, RoutingChoice, Settings, SignBoxApp


class TerminalTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.paths = Paths(root / "config", root / "cache", root / "state")
        self.paths.update_subscription("provider", "https://example.com/feed")
        self.first = "provider/f00000000001"
        self.second = "provider/f00000000002"
        proxy = {"type": "vless", "tag": "proxy", "server": "example.com", "server_port": 443}
        atomic_write(
            self.paths.catalogs / "provider.json",
            json_bytes(
                {
                    self.first.split("/")[1]: {"label": "Vilnius", "config": {"outbounds": [proxy]}},
                    self.second.split("/")[1]: {
                        "label": "Warsaw",
                        "config": {"outbounds": [proxy | {"server": "example.net"}]},
                    },
                }
            ),
        )
        self.app = SignBoxApp(self.paths, Settings(colors=False, nerd_icons=False, ip_url=""))
        manager = patch.object(
            self.app,
            "system_status",
            return_value=(
                "active",
                proxy,
                runtime.ProbeResult("ok", 120),
            ),
        )
        manager.start()
        self.addCleanup(manager.stop)

    async def test_navigation_search_and_ping(self):
        with patch("sign_box.tui.runtime.profile_probe", return_value=runtime.ProbeResult("ok", 46)):
            async with self.app.run_test(size=(100, 26)) as pilot:
                await pilot.pause()
                self.assertEqual(self.app.selected(), "group:provider")
                footer = self.app.query_one("#footer")
                version = self.app.query_one("#version", Static)
                self.assertEqual(version.content, f"v{VERSION}")
                self.assertEqual(version.region.right, footer.region.right - 1)
                self.assertTrue(self.app.no_color)
                self.assertIn("[-]", self.app.table.get_row("group:provider")[0].plain)
                self.assertIn("active", self.app.table.get_row(self.first)[0].plain)
                await pilot.press("left")
                self.assertEqual(self.app.table.row_count, 1)
                await pilot.press("l", "down", "p")
                await pilot.pause()
                self.assertEqual(self.app.table.get_cell(self.first, "ping").plain, "46 ms")
                await pilot.press("/", "w", "a", "r")
                self.assertEqual(self.app.query_one("#search", Input).value, "war")
                self.assertEqual(self.app.table.row_count, 2)
                await pilot.press("enter", "j")
                self.assertEqual(self.app.selected(), self.second)
                await pilot.press("escape")

    async def test_refresh_and_apply_confirmation(self):
        with (
            patch("sign_box.tui.sync") as refresh,
            patch("sign_box.tui.prepare_apply", return_value={"fake": True}) as prepare,
            patch("sign_box.tui.finish_apply", return_value=0) as finish,
            patch.object(self.app, "suspend") as suspend,
        ):
            async with self.app.run_test() as pilot:
                await pilot.press("r")
                await pilot.pause()
                self.assertEqual(refresh.call_args.args[:3], (self.paths, "provider", None))
                await pilot.press("j", "enter")
                self.assertIsInstance(self.app.screen, ApplyConfirm)
                await pilot.press("escape")
                self.assertNotIsInstance(self.app.screen, ApplyConfirm)
                prepare.assert_not_called()
                await pilot.press("enter", "y")
                await pilot.pause()
                prepare.assert_called_once_with(self.paths, self.first)
                finish.assert_called_once_with(self.paths, self.first, {"fake": True})
                suspend.assert_called_once()
                self.assertIn("Applied", str(self.app.query_one("#notice", Static).content))

    async def test_service_toggle_and_search_input(self):
        with (
            patch("sign_box.tui.runtime.service_state", side_effect=["active", "inactive", "activating"]),
            patch("sign_box.tui.runtime.privileged", return_value=0) as privileged,
            patch.object(self.app, "suspend") as suspend,
        ):
            async with self.app.run_test() as pilot:
                await pilot.press("/", "s")
                self.assertEqual(self.app.query_one("#search", Input).value, "s")
                privileged.assert_not_called()
                await pilot.press("escape", "s")
                self.assertEqual(privileged.call_args.args, ("stop",))
                await pilot.press("s")
                self.assertEqual(privileged.call_args.args, ("start",))
                await pilot.press("s")
                self.assertEqual(privileged.call_count, 2)
                self.assertEqual(suspend.call_count, 2)

    async def test_add_menu_imports_a_profile_and_preserves_apply_binding(self):
        async with self.app.run_test() as pilot:
            await pilot.press("enter")
            self.assertEqual(self.app.table.row_count, 1)
            await pilot.press("enter", "a")
            self.assertIsInstance(self.app.screen, AddChoice)
            await pilot.press("j", "enter")
            self.assertIsInstance(self.app.screen, AddLink)
            field = self.app.screen.query_one(Input)
            self.assertTrue(field.password)
            field.value = "unrecognized"
            await pilot.press("enter")
            await pilot.pause()
            self.assertIn("Expected", str(self.app.screen.query_one("#add-result", Static).content))
            field.value = "hy2://pass@example.com:443#Imported"
            await pilot.press("enter")
            await pilot.pause()
            self.assertNotIsInstance(self.app.screen, AddLink)
            identifier = self.app.selected()
            self.assertTrue(identifier.startswith("hysteria2-"))
            self.assertIn("Imported", self.app.table.get_row(identifier)[0].plain)
            await pilot.press("enter")
            self.assertIsInstance(self.app.screen, ApplyConfirm)

    async def test_add_subscription_queues_a_refresh(self):
        with patch("sign_box.tui.sync") as refresh:
            async with self.app.run_test() as pilot:
                await pilot.press("a", "enter")
                self.assertIsInstance(self.app.screen, AddLink)
                self.app.screen.query_one(Input).value = "https://feed.example/path"
                await pilot.press("enter")
                await pilot.pause()
                self.assertEqual(self.app.selected(), "group:feed-example")
                self.assertIn("feed-example", self.paths.subscriptions())
                self.assertEqual(refresh.call_args.args[:3], (self.paths, "feed-example", None))

    async def test_choose_routing_keeps_the_installed_vpn(self):
        atomic_write(self.paths.config / "routing/work.json", b"{}")
        with (
            patch("sign_box.tui.prepare_apply", return_value={"fake": True}) as prepare,
            patch("sign_box.tui.finish_apply", return_value=0) as finish,
            patch.object(self.app, "suspend"),
        ):
            async with self.app.run_test() as pilot:
                await pilot.press("t")
                self.assertIsInstance(self.app.screen, RoutingChoice)
                await pilot.press("space", "j", "enter", "a")
                self.assertIsInstance(self.app.screen, ApplyConfirm)
                await pilot.press("y")
                await pilot.pause()
                prepare.assert_called_once_with(self.paths, None, ("udp-direct", "work"))
                finish.assert_called_once_with(self.paths, None, {"fake": True})

    async def test_ip_check_opens_scrollable_report_for_selected_vpn(self):
        report = ipcheck.Report(("IPv4 diagnostics",) * 18 + ("Claude: HTTP 403",), True)
        with patch("sign_box.tui.ipcheck.check", return_value=report) as check:
            async with self.app.run_test(size=(40, 15)) as pilot:
                await pilot.press("j", "i")
                await pilot.pause()
                self.assertIsInstance(self.app.screen, IPCheckDialog)
                self.assertEqual(check.call_args.args[1], self.first)
                self.assertIn(
                    "Claude: HTTP 403", str(self.app.screen.query_one("#ip-report", Static).content)
                )
                self.assertGreater(self.app.screen.query_one("#ip-scroll").max_scroll_y, 0)
                await pilot.press("escape")
                self.assertNotIsInstance(self.app.screen, IPCheckDialog)

    def test_xdg_settings(self):
        self.assertTrue(Settings.load(self.paths).nerd_icons)
        atomic_write(
            self.paths.config / "tui.toml",
            b'colors = false\nnerd_icons = false\nip_url = ""\n[palette]\naccent = "#abc123"\n',
        )
        settings = Settings.load(self.paths)
        self.assertFalse(settings.colors)
        self.assertFalse(settings.nerd_icons)
        self.assertEqual(settings.ip_url, "")
        self.assertEqual(settings.palette, {"accent": "#abc123"})

    async def test_configured_icons_render_and_can_be_hidden(self):
        atomic_write(
            self.paths.config / "tui.toml",
            'nerd_icons = false\nip_url = ""\n[icons]\nstatus = "●"\ngroup_closed = ""\n'.encode(),
        )
        self.app.settings = Settings.load(self.paths)
        async with self.app.run_test() as pilot:
            overview = self.app.query_one("#overview", Static)
            self.assertIn("● Status", str(overview.content))
            self.assertEqual(self.app.table.get_row("group:provider")[0].plain, "[-] provider")
            await pilot.press("h")
            self.assertEqual(self.app.table.get_row("group:provider")[0].plain, "provider")

    def test_icon_settings_reject_control_characters(self):
        atomic_write(self.paths.config / "tui.toml", b'[icons]\nstatus = "bad\\nline"\n')
        with self.assertRaisesRegex(ValueError, "icons accepts single-line strings"):
            Settings.load(self.paths)
