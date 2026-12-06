# signboxtools

[![Verify and build](https://github.com/gertyhiler/sign-box-tools/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/gertyhiler/sign-box-tools/actions/workflows/verify.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-38a3a5)](LICENSE)
[![Linux and WSL](https://img.shields.io/badge/runtime-Linux%20%2F%20WSL-514fe1)](docs/runbooks/wsl.md)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-306998)](pyproject.toml)

**English** · [Русский](README.ru.md)

A command-line and terminal UI for managing **sing-box** on Linux and WSL
with systemd. Switch VPN profiles, compose routing groups, diagnose IPv4 egress,
and roll back a configuration if the post-apply HTTPS check fails.

![signboxtools terminal demo showing profile navigation, routing and IPv4 diagnostics](docs/media/demo.webp)

[Download the MP4](https://raw.githubusercontent.com/gertyhiler/sign-box-tools/main/docs/media/demo.mp4) · [Reproduce the demo](docs/media/README.md)

[Install](#install) · [Terminal UI](#terminal-ui) · [Routing groups](#routing-groups) · [Documentation](docs/README.md)

## Install

Install `uv`, Python 3.11+, GNU Make, `sing-box`, and curl. Service changes also use sudo and the system Python 3 at `/usr/bin/python3`. Build on the target Linux machine or inside WSL.

```bash
git clone https://github.com/gertyhiler/sign-box-tools.git
cd sign-box-tools
make setup
make verify
make install
signboxtools --help
```

The executable defaults to `~/.local/bin/signboxtools`. Add `~/.local/bin` to
your PATH when needed. Fish loads completions from its user completion directory. The build bundles Python for regular CLI commands.

## Terminal UI

Run `signboxtools` in an interactive terminal to open the full-screen interface.
The header shows the service state, public exit IP, HTTPS latency, active
VPN, and applied routing groups. Entries are grouped by subscription, with manual profiles grouped
under Local profiles. Without an interactive terminal, the command prints help.

| Key | Action |
| --- | --- |
| `j` / `↓`, `k` / `↑` | Select a row |
| `h` / `←`, `l` / `→` | Collapse or expand the group. From a profile, `h` returns to its group |
| `p` | Measure HTTPS time to first byte through the selected profile |
| `i` | Check IPv4 for the selected profile, or the current system route on a group row |
| `a` | Open the menu to add a subscription or a profile link |
| `Enter` | Open the apply confirmation for a profile or toggle a subscription group |
| `r` | Refresh the selected subscription |
| `t` | Toggle routing groups and apply them with the installed VPN |
| `s` | Stop the running service or start it with the installed profile (sudo) |
| `/` | Filter by name, ID, endpoint or subscription |
| `q`, `Esc` | Exit from the main screen |

The probe uses the same HTTPS endpoint as `status`. Results in the profile list
are kept for the current session. The installed profile is measured over the
running tunnel. Run `signboxtools probe-relay` once with sudo to test other
profiles while TUN is active. Setup adds an authenticated loopback-only SOCKS
listener with a direct route and briefly restarts sing-box. It requires a
running systemd service whose command reads the `/etc/sing-box` directory.
The relay carries the candidate connection for subsequent HTTPS tests without
sudo. See the [WSL runbook](docs/runbooks/wsl.md) for setup.

### IPv4 diagnostics

```bash
signboxtools ip check
signboxtools ip check PROFILE_ID
```

The check takes fresh IPv4 samples from ipify and AWS Check IP. It compares
GeoJS and ipapi.is for the first successful address and flags differences in
observed addresses and country results.

To check additional domains, set `endpoints` in
`~/.config/sign-box/ip-check.toml` (or the equivalent XDG config path). The CLI
and TUI use the same list. Each entry accepts a domain or an HTTPS URL with an
optional path. The report shows the HTTP status or connection error for each
endpoint. An empty list or a missing file leaves the report focused on IPv4.

```toml
endpoints = ["example.com", "https://example.org/health"]
```

The command without a profile uses the current machine's network path and
applied routing policy. A candidate uses one temporary SOCKS session, with the
existing probe relay when TUN is active. For IPv4-only checks curl resolves
public endpoint names locally and sends the HTTPS connections through SOCKS.
Run the check from the OS whose network path you want to evaluate.

During apply and service control the normal terminal is available for sudo. The existing rollback
restores the previous config and service state if switching fails.

Optional settings in `~/.config/sign-box/tui.toml` (the usual XDG config path):

```toml
colors = true
nerd_icons = true
ip_url = "https://api.ipify.org/"

[palette]
accent = "#89b4fa"
success = "#a6e3a1"
error = "#f38ba8"
pending = "#f9e2af"

[icons]
status = "●"
group_open = "▾"
group_closed = "▸"
```

Set `colors = false` for monochrome output. Set `nerd_icons = false` to use
plain defaults for icons without an override. Each optional `[icons]` entry
sets its own glyph in either mode: `status` precedes the status label, and
`group_open` and `group_closed` mark expanded and collapsed groups. Set an
entry to `""` to hide it. The selected terminal font must render the glyphs.
Restart the TUI after editing the file.

Set `ip_url = ""` to disable the public IP request. An HTTPS IP endpoint should
return plain IPv4 or IPv6 text.

## Profiles and subscriptions

```bash
signboxtools add sub 'https://provider.example/feed'
signboxtools sync provider-example
signboxtools add config 'hy2://password@proxy.example:443#Example'
signboxtools list "example city"
signboxtools test PROFILE_ID
signboxtools build PROFILE_ID
signboxtools apply PROFILE_ID
signboxtools status
```

The `add` commands save the link and print its subscription name or profile ID. Use `sync` separately to fetch a feed. In the TUI, the link field is masked and adding a subscription queues a refresh. The legacy `subscription add NAME` accepts a URL piped on stdin. `sync` accepts HTTPS feeds or a local file with `--from FILE` (use `-` for standard input). Plain text and Base64 feeds containing Hysteria2 and VLESS TCP URIs are supported. Invalid updates leave the previous cache in place.

`test` measures the installed profile through its live route and candidates through a temporary SOCKS without sudo. For a candidate with TUN active, enable the probe relay first. `apply` validates the config, tests the candidate, starts the service, and checks HTTPS. On failure it restores the previous config and service state. `start` and `stop` manage the service using the installed config.

## Routing groups

Save a named group as `~/.config/sign-box/routing/work.json`. A private file can
live in a separate checkout. Relative paths are resolved from the routing file.

```json
{
  "private": { "path": "/path/to/private-checkout/domains.json" },
  "rules": [
    {
      "tag": "geosite-github",
      "url": "https://raw.githubusercontent.com/SagerNet/sing-geosite/rule-set/geosite-github.srs",
      "action": "proxy"
    }
  ]
}
```

Both fields are optional. Use sing-box source JSON or binary `.srs` rule sets.
If the source has no recognized extension, set `"format": "source"` or
`"format": "binary"`. For example, a private source file can contain
`{"version": 3, "rules": [{"domain_suffix": ["work.example"]}]}`.

Every configuration uses the same base, including its DNS, TUN settings, route
rules and default outbound. Place the following entry in the base's
`route.rules` where all enabled groups should be inserted. If omitted, groups
are appended to the base rules.

```json
{"signboxtools": "routing-groups"}
```

Groups run in ascending `priority` order, with ties broken alphabetically.
Groups with a private file default to priority `0`, public-only groups default
to `100`. Within a group, the private set routes directly first, followed by
the public sets in the declared order. Public actions are `proxy` (default),
`direct`, or `reject`. The built-in `udp-direct` group runs at priority
`10000` and is off by default.

```bash
signboxtools routing list
signboxtools routing refresh work
signboxtools routing show work
signboxtools routing enable work
signboxtools routing check
signboxtools routing check --vpn PROFILE_ID
signboxtools routing apply
signboxtools routing disable udp-direct
```

Enable and disable save the selection without sudo. Apply installs all enabled
groups together, with the installed VPN. Applying a different VPN also uses the
saved selection. In the TUI press `t`, toggle groups with Enter or Space, then
press `a` to review and confirm the change. Check validates the combined config
without sudo. Refresh validates all public sets before committing the new cache.

When upgrading from 0.4, the previous applied routing name becomes the initial
selection. Move any base rules you want to toggle into groups, and put the
insertion entry at the matching position. Custom base files are user-managed.

## Configuration

| Default path | Contents |
| --- | --- |
| `~/.config/sign-box` | Optional `base.json`, `profiles/*.json`, `routing/*.json`, rules, `subscriptions.conf`, `ip-check.toml` and `tui.toml` |
| `~/.cache/sign-box` | Downloaded catalogs, routing snapshots and exported JSON configs |
| `~/.local/state/sign-box` | Enabled routing groups, last successful apply, locks and private probe relay credentials |
| `/etc/sing-box/config.json` | Installed system config |
| `/etc/sing-box/00-signboxtools-probe.json` | Optional service-only probe relay fragment |
| `/var/lib/sign-box/rules` | Root-owned copies of local rule sets, with private sets readable by the service group |
| `/var/backups/sign-box` | System config backups and service lock |

The user directories retain the sign-box name from earlier versions and follow the corresponding XDG variables. Without a custom base, the bundled [example](src/sign_box/base.example.json) is used. Local rule paths in a custom base are relative to that base file. A manual profile is a JSON fragment with one outbound tagged `proxy`.

Keep environment-specific base files and rules in a private configuration repository. Keep subscription URLs, profile credentials, and downloaded catalogs out of Git. The installed sing-box service must read `/etc/sing-box/config.json` and have the permissions required for TUN.

`make uninstall` removes the executable and Fish completion while preserving user data.

## Development

Run `make setup` to synchronize dependencies and enable Git hooks, then
`make doctor` and `make verify`. See `make help` for every target and the
[WSL runbook](docs/runbooks/wsl.md) for staging a Linux build.

- [Documentation index](docs/README.md)
- [Glossary](GLOSSARY.md) and [architecture decision records](docs/adr/README.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Coding standards](docs/CODING_STANDARDS.md)
- [Testing](docs/TESTING.md)
- [Delivery](docs/workflows/delivery.md)
- [Agent instructions](AGENTS.md)

[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md)

The development workflow follows [project-harness](https://github.com/gertyhiler/project-harness).
