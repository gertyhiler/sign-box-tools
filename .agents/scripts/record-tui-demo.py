"""Render the project's TUI demo with synthetic data and simulated network responses.

Run from the project root with uv, rsvg-convert, FFmpeg and img2webp.
"""

import asyncio
import os
import shutil
import subprocess
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from sign_box import ipcheck, routing, runtime
from sign_box.storage import Paths, atomic_write, json_bytes
from sign_box.tui import IPCheckDialog, RoutingChoice, Settings, SignBoxApp

OUTPUT = Path("docs/media")
EXIT_IPV4 = "198.51.100.24"
LOCATIONS = (
    ("Helsinki", "hysteria2", 42),
    ("Amsterdam", "vless", 48),
    ("Paris", "hysteria2", 52),
    ("Stockholm", "vless", 36),
    ("Tallinn", "hysteria2", 38),
    ("Vilnius", "vless", 58),
    ("Warsaw", "vless", 47),
)


def seed(paths):
    paths.update_subscription("sample-servers", "https://example.com/subscription")
    catalog = {}
    for index, (label, protocol, _latency) in enumerate(LOCATIONS, 1):
        outbound = {
            "type": protocol,
            "tag": "proxy",
            "server": f"{label.lower()}.example.net",
            "server_port": 443,
        }
        catalog[f"{index:02x}c497b17d26"] = {"label": label, "config": {"outbounds": [outbound]}}
    atomic_write(paths.catalogs / "sample-servers.json", json_bytes(catalog))
    atomic_write(
        paths.config / "profiles/lab-relay.json",
        json_bytes(
            {
                "label": "Lab relay",
                "config": {
                    "outbounds": [
                        {"type": "hysteria2", "tag": "proxy", "server": "lab.example.net", "server_port": 443}
                    ]
                },
            }
        ),
    )
    for group in ("local-services", "regional-domains"):
        atomic_write(paths.config / "routing" / f"{group}.json", b"{}\n")
    routing.save_selection(paths, ("local-services",))
    atomic_write(paths.config / "ip-check.toml", b'endpoints = ["example.org"]\n')


def probe(_paths, profile):
    server = runtime.outbound(profile)["server"]
    milliseconds = next((ping for city, _, ping in LOCATIONS if server.startswith(city.lower() + ".")), 32)
    return runtime.ProbeResult("ok", milliseconds)


def request(url, _proxy, head=False):
    if head:
        return b"200", ""
    if url.startswith("https://get.geojs.io/"):
        return json_bytes({"ip": EXIT_IPV4, "country": "Netherlands", "city": "Amsterdam"}), ""
    if url.startswith("https://api.ipapi.is/"):
        return json_bytes({"ip": EXIT_IPV4, "location": {"country": "Netherlands", "city": "Amsterdam"}}), ""
    return EXIT_IPV4.encode(), ""


async def capture(directory):
    paths = Paths(directory / "config", directory / "cache", directory / "state")
    seed(paths)
    settings = Settings(nerd_icons=False, icons={"status": "●", "group_open": "▾", "group_closed": "▸"})
    app = SignBoxApp(paths, settings)
    frames = []

    def save(title, seconds):
        file = directory / f"frame-{len(frames)}.svg"
        picture = app.export_screenshot(title=f"signboxtools  ·  {title}")
        file.write_text(picture, encoding="utf-8")
        frames.append((file, seconds))

    amsterdam = "sample-servers/02c497b17d26"
    with (
        patch.object(
            app,
            "system_status",
            return_value=(
                "active",
                runtime.outbound(paths.profile("sample-servers/06c497b17d26")),
                runtime.ProbeResult("ok", 58),
            ),
        ),
        patch("sign_box.tui.runtime.public_ip", return_value="203.0.113.42"),
        patch("sign_box.tui.current_routing", return_value=("local-services",)),
        patch("sign_box.tui.runtime.profile_probe", side_effect=probe),
        patch("sign_box.ipcheck.runtime.profile_route", return_value=("socks", None)),
        patch(
            "sign_box.ipcheck.runtime.socks_connection", return_value=nullcontext("socks5://127.0.0.1:1080")
        ),
        patch.object(ipcheck, "request", side_effect=request),
    ):
        async with app.run_test(size=(92, 26)) as pilot:
            await pilot.pause()
            for profile in ("lab-relay", "sample-servers/06c497b17d26"):
                app.render_profiles(profile)
                await pilot.press("p")
                await pilot.pause()
            app.render_profiles(amsterdam)
            app.notice("")
            await pilot.pause()
            save("Profiles and tunnel status", 2.8)

            await pilot.press("p")
            await pilot.pause()
            assert app.table.get_cell(amsterdam, "ping").plain == "48 ms"
            save("Test the selected profile [p]", 2.2)

            await pilot.press("/", "a", "m", "s")
            await pilot.pause()
            assert app.table.row_count == 2
            save("Filter profiles [/]", 1.8)

            await pilot.press("escape", "t")
            assert isinstance(app.screen, RoutingChoice)
            await pilot.press("j", "space")
            await pilot.pause()
            assert app.screen.selected == {"local-services", "regional-domains"}
            save("Combine routing groups [t]", 2.8)

            await pilot.press("escape")
            app.render_profiles(amsterdam)
            await pilot.press("i")
            await pilot.pause()
            assert isinstance(app.screen, IPCheckDialog)
            assert "Amsterdam" in str(app.screen.query_one("#ip-report").content)
            save("Inspect the IPv4 exit [i]", 4)
    return frames


def encode(frames, directory):
    images = []
    for picture, seconds in frames:
        image = picture.with_suffix(".png")
        subprocess.run(["rsvg-convert", "-o", image, picture], check=True)
        images.append((image, seconds))

    timeline = directory / "frames.txt"
    with timeline.open("w", encoding="utf-8") as file:
        for image, seconds in images:
            file.write(f"file '{image.name}'\nduration {seconds}\n")
        file.write(f"file '{images[-1][0].name}'\n")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(images[0][0], OUTPUT / "demo-poster.png")
    webp = ["img2webp", "-loop", "0", "-lossless"]
    for image, seconds in images:
        webp.extend(("-d", str(round(seconds * 1000)), os.fspath(image)))
    subprocess.run([*webp, "-o", OUTPUT / "demo.webp"], check=True)
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            timeline,
            "-t",
            str(sum(seconds for _, seconds in images)),
            "-vf",
            "fps=25,pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-movflags",
            "+faststart",
            OUTPUT / "demo.mp4",
        ],
        check=True,
    )


def main():
    os.environ.pop("NO_COLOR", None)
    os.environ.update(TERM="xterm-256color", COLORTERM="truecolor")
    with tempfile.TemporaryDirectory(prefix="signboxtools-demo-") as temporary:
        directory = Path(temporary)
        encode(asyncio.run(capture(directory)), directory)


if __name__ == "__main__":
    main()
