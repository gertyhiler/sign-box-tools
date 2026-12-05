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

## Profiles and subscriptions

```bash
signboxtools subscription add provider
signboxtools sync provider
signboxtools list "example city"
signboxtools test PROFILE_ID
signboxtools build PROFILE_ID
signboxtools apply PROFILE_ID
signboxtools status
```

Paste the subscription URL at the hidden prompt. `sync` accepts HTTPS feeds or a local file with `--from FILE` (use `-` for standard input). Plain text and Base64 feeds containing Hysteria2 and VLESS TCP URIs are supported. Invalid updates leave the previous cache in place.

`test` uses a temporary SOCKS proxy without sudo. A running system TUN may intercept its upstream connections. Use `status` to verify the installed tunnel. `apply` validates the config, tests the candidate, starts the service, and checks HTTPS. On failure it restores the previous config and service state. `start` and `stop` manage the service using the installed config.

## Configuration

| Default path | Contents |
| --- | --- |
| `~/.config/sign-box` | Optional `base.json`, `profiles/*.json`, rules, and `subscriptions.conf` |
| `~/.cache/sign-box` | Downloaded catalogs and exported JSON configs |
| `~/.local/state/sign-box` | User lock and last successful apply |
| `/etc/sing-box/config.json` | Installed system config |
| `/var/lib/sign-box/rules` | Root-owned copies of local rule sets used by the service |
| `/var/backups/sign-box` | System config backups and service lock |

The user directories retain the sign-box name from earlier versions and follow the corresponding XDG variables. Without a custom base, the bundled [example](src/sign_box/base.example.json) is used. Local rule paths in a custom base are relative to that base file. A manual profile is a JSON fragment with one outbound tagged `proxy`.

Keep environment-specific base files and rules in a private configuration repository. Keep subscription URLs, profile credentials, and downloaded catalogs out of Git. The installed sing-box service must read `/etc/sing-box/config.json` and have the permissions required for TUN.

`make help` lists development targets. Tests use temporary directories and a fake service. `make uninstall` removes the executable and Fish completion while preserving user data.
