# Architecture

`signboxtools` is the command. The Python package and XDG namespace retain the
name `sign_box` and `sign-box` respectively. Interactive invocation starts
Textual. Subcommands perform one operation and use the same storage and runtime
logic as the TUI.

| Component | Responsibility |
| --- | --- |
| [cli.py](../src/sign_box/cli.py), [tui.py](../src/sign_box/tui.py) | Command parsing, interactive workflow and result reporting |
| [storage.py](../src/sign_box/storage.py), [subscriptions.py](../src/sign_box/subscriptions.py) | XDG locations, atomic catalog updates and URI parsing |
| [routing.py](../src/sign_box/routing.py) | Combine enabled groups in priority order and resolve local rule snapshots |
| [runtime.py](../src/sign_box/runtime.py), [ipcheck.py](../src/sign_box/ipcheck.py) | Compile with sing-box and probe the current route or a temporary SOCKS client |
| [service.py](../src/sign_box/service.py) | Root-side configuration transaction and systemd lifecycle |

## From a profile to the running service

```mermaid
flowchart LR
  B["Base configuration"] --> C["Compile and validate"]
  G["Enabled routing groups"] --> C
  V["Selected VPN outbound"] --> C
  C --> P["Probe candidate"]
  P --> A["Privileged install and restart"]
  A --> H["HTTPS health check"]
  H -->|Failure| R["Restore prior config and service state"]
```

The base owns TUN, DNS and the final outbound. Enabled groups insert their rules
at the configured marker and retain a stable order by numeric priority and name.
Subscribe, refresh, build and probe use user permissions. Apply takes the
validated contents and local rule snapshots into the service transaction.
The transaction checks that the installed configuration is still the expected
version, installs the replacement atomically and restores the prior state if the
post-restart probe fails.

The active VPN is measured through the current network path. A candidate uses
a temporary SOCKS instance. Under an active TUN, the authenticated loopback
relay gives the candidate server connection a direct system route. IPv4
diagnostics compare providers against the same sampled address. A country
disagreement, multiple observed exits and an HTTP response are separate
observations.
