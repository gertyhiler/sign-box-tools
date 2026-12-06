import json
import subprocess
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from sign_box import ipcheck
from sign_box.storage import Paths

ENDPOINTS = ("https://example.com", "https://example.net/health")


class IPCheckTests(unittest.TestCase):
    def test_same_ipv4_is_looked_up_and_conflicting_results_are_shown(self):
        first, second = "198.51.100.8", "203.0.113.9"

        def request(url, proxy, head=False):
            self.assertEqual(proxy, "socks5h://127.0.0.1:8080")
            if url == ipcheck.IPIFY:
                return first.encode(), ""
            if "amazonaws.com" in url:
                return second.encode(), ""
            if url.startswith("https://get.geojs.io/"):
                self.assertTrue(url.endswith(f"/{first}.json"))
                return json.dumps({"ip": first, "country": "Lithuania"}).encode(), ""
            if url.startswith("https://api.ipapi.is/"):
                self.assertTrue(url.endswith(f"?q={first}"))
                return json.dumps(
                    {"ip": first, "location": {"country": "Armenia", "city": "Yerevan"}}
                ).encode(), ""
            self.assertTrue(head)
            return (b"403" if "example.com" in url else b"200"), ""

        profile, relay = {"outbounds": []}, {"port": 8081}
        with (
            patch("sign_box.ipcheck.load_endpoints", return_value=ENDPOINTS),
            patch("sign_box.ipcheck.runtime.profile_route", return_value=("socks", relay)),
            patch(
                "sign_box.ipcheck.runtime.socks_connection",
                return_value=nullcontext("socks5h://127.0.0.1:8080"),
            ) as session,
            patch("sign_box.ipcheck.request", side_effect=request),
        ):
            result = ipcheck.check(None, "example", profile)
        session.assert_called_once_with(profile, relay)
        self.assertTrue(result.has_ipv4)
        self.assertIn("2 distinct IPv4 addresses", str(result))
        self.assertIn(f"Geolocation of {first}", str(result))
        self.assertIn("GeoJS: Lithuania", str(result))
        self.assertIn("ipapi.is: Armenia, Yerevan", str(result))
        self.assertIn("Country results differ", str(result))
        self.assertIn("example.com: HTTP 403 · endpoint responded", str(result))
        self.assertIn("example.net/health: HTTP 200 · reachable", str(result))

    def test_missing_ipv4_still_reports_https_without_geolocation(self):
        def request(url, proxy, head=False):
            self.assertFalse(proxy)
            if head:
                return (b"301", "") if "example.com" in url else (b"", "timeout")
            return b"2001:db8::1", ""

        with patch("sign_box.ipcheck.request", side_effect=request):
            report = ipcheck.diagnose("Current connection", "system", "", ENDPOINTS)
        self.assertFalse(report.has_ipv4)
        self.assertIn("Egress changes unknown", str(report))
        self.assertIn("example.com: HTTP 301 · redirect", str(report))
        self.assertIn("example.net/health: timeout", str(report))
        self.assertNotIn("Geolocation of", str(report))

    def test_missing_file_and_empty_endpoints_skip_service_requests(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch("sign_box.ipcheck.runtime.profile_route", return_value=("system", None)),
            patch("sign_box.ipcheck.request", return_value=(b"", "timeout")) as request,
        ):
            folder = Path(temporary)
            paths = Paths(folder, folder, folder)
            self.assertNotIn("HTTPS endpoints", str(ipcheck.check(paths)))
            (folder / "ip-check.toml").write_text("endpoints = []\n")
            self.assertNotIn("HTTPS endpoints", str(ipcheck.check(paths)))
        self.assertTrue(all(not call.kwargs.get("head") for call in request.call_args_list))

    def test_loads_domains_and_https_paths_from_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            paths = Paths(folder, folder, folder)
            config = folder / "ip-check.toml"
            config.write_text('endpoints = ["example.com", "https://example.net/health"]\n')
            self.assertEqual(ipcheck.load_endpoints(paths), ENDPOINTS)
            config.write_text('endpoints = ["http://example.com"]\n')
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                ipcheck.load_endpoints(paths)

    def test_ignores_geo_response_for_a_different_ip(self):
        data = b'{"ip":"203.0.113.9","country":"Lithuania"}'
        with patch("sign_box.ipcheck.request", return_value=(data, "")):
            self.assertEqual(
                ipcheck.lookup("https://example.com/", "", "198.51.100.8"),
                ("", "", "response did not identify the requested IPv4"),
            )

    def test_socks_requests_force_ipv4_and_do_not_follow_redirects(self):
        with patch(
            "sign_box.ipcheck.subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"302")
        ) as curl:
            self.assertEqual(
                ipcheck.service_status("https://example.com/", "socks5h://127.0.0.1:8080"),
                "HTTP 302 · redirect",
            )
        argv = curl.call_args.args[0]
        self.assertIn("--ipv4", argv)
        self.assertEqual(argv[argv.index("--proxy") + 1], "socks5://127.0.0.1:8080")
        self.assertNotIn("--location", argv)
        self.assertNotIn("--max-filesize", argv)
