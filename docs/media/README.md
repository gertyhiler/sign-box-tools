# Terminal demo

[Download the video](https://raw.githubusercontent.com/gertyhiler/sign-box-tools/main/docs/media/demo.mp4)
or [view the animated preview](demo.webp).
These captures come from the Textual TUI. The profiles, routes, IPs,
timings and responses use synthetic data.

To regenerate the files, install `rsvg-convert` from librsvg, FFmpeg with
`libx264`, and `img2webp` from libwebp. Then run this command from the
repository root after `make setup`:

```bash
uv run --locked python .agents/scripts/record-tui-demo.py
```

The script captures the profile list, latency test, search, routing group
selection and IPv4 report. It uses a temporary configuration and simulated
network probes.
