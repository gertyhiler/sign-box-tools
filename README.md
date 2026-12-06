# signboxtools

Python CLI for managing sing-box profiles and subscriptions on Linux and WSL with systemd. Licensed under MIT.

## Install

Install `uv`, GNU Make, `sing-box`, and curl. Service changes also use sudo and the system Python 3 at `/usr/bin/python3`. Build on the target Linux machine or inside WSL.

```bash
make setup
make verify
make install
signboxtools --help
```

The executable defaults to `~/.local/bin/signboxtools`. Fish loads completions from its user completion directory. The build bundles Python for regular CLI commands.

## Terminal UI

Run `signboxtools` in an interactive terminal to open the full-screen interface.
The header shows the service state, public exit IP, HTTPS latency, active
VPN, and routing profile. Entries are grouped by subscription, with manual profiles grouped
under Local profiles. Without an interactive terminal, the command prints help.

| Key | Action |
| --- | --- |
| `j` / `↓`, `k` / `↑` | Select a row |
| `h` / `←`, `l` / `→` | Collapse or expand the group. From a profile, `h` returns to its group |
| `p` | Measure HTTPS time to first byte through the selected profile |
| `a` | Open the menu to add a subscription or a profile link |
| `Enter` | Confirm applying a profile or toggle a subscription group |
| `r` | Refresh the selected subscription |
| `t` | Choose a routing profile for the installed VPN |
| `s` | Stop the running service or start it with the installed profile (sudo) |
| `/` | Filter by name, ID, endpoint or subscription |
| `q`, `Esc` | Exit from the main screen |

The probe uses the same HTTPS endpoint as `status`. Results in the profile list
are kept for the current session. The installed profile is measured over the
running tunnel. Run `signboxtools probe-relay` once with sudo to test other
profiles while TUN is active. Setup adds an authenticated loopback-only SOCKS
listener with a direct route and briefly restarts sing-box. Once enabled,
TCP and UDP probes use that listener without sudo. Without the relay, the CLI
asks for setup instead of testing a candidate through the installed tunnel.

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
```

Use `false` to turn colors or icons off independently. Set `ip_url = ""` to
disable the public IP request. An HTTPS IP endpoint should return plain IPv4 or
IPv6 text. Nerd icons use the font selected in your terminal.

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

## Routing profiles

Save a named profile as `~/.config/sign-box/routing/work.json`. A private file can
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

Named profiles keep the base's sniffing, DNS interception, private-IP direct
rules and DNS configuration. The private set routes directly, followed by
public rules in the declared order. Public actions are `proxy` (default),
`direct`, or `reject`. Unmatched traffic goes through `proxy`. Choose the
built-in `base` profile to restore all original base routing rules, including
any UDP exceptions.

```bash
signboxtools routing list
signboxtools routing refresh work
signboxtools routing show work
signboxtools routing check work
signboxtools routing check work --vpn PROFILE_ID
signboxtools routing apply work
signboxtools apply PROFILE_ID --routing work
```

Refresh validates all public sets before committing the new cached versions.
Check validates the combined configuration without sudo. Apply uses the locally
available rule files, keeps the installed VPN when invoked as `routing apply`,
and uses the normal service rollback. An ordinary VPN switch selects the
currently applied routing profile and uses its current local and cached files.
The service uses copies of the rule sets from the last apply, so fetching new
versions has no immediate effect on routing.

## Configuration

| Default path | Contents |
| --- | --- |
| `~/.config/sign-box` | Optional `base.json`, `profiles/*.json`, `routing/*.json`, rules, and `subscriptions.conf` |
| `~/.cache/sign-box` | Downloaded catalogs, routing snapshots and exported JSON configs |
| `~/.local/state/sign-box` | User lock, last successful apply and private probe relay credentials |
| `/etc/sing-box/config.json` | Installed system config |
| `/etc/sing-box/00-signboxtools-probe.json` | Optional service-only probe relay fragment |
| `/var/lib/sign-box/rules` | Root-owned copies of local rule sets, with private sets readable by the service group |
| `/var/backups/sign-box` | System config backups and service lock |

The user directories retain the sign-box name from earlier versions and follow the corresponding XDG variables. Without a custom base, the bundled [example](src/sign_box/base.example.json) is used. Local rule paths in a custom base are relative to that base file. A manual profile is a JSON fragment with one outbound tagged `proxy`.

Keep environment-specific base files and rules in a private configuration repository. Keep subscription URLs, profile credentials, and downloaded catalogs out of Git. The installed sing-box service must read `/etc/sing-box/config.json` and have the permissions required for TUN.

`make help` lists development targets. Tests use temporary directories and a fake service. `make uninstall` removes the executable and Fish completion while preserving user data.
