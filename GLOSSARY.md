# Glossary

| Term | Meaning in signboxtools |
| --- | --- |
| **Base configuration** | The shared sing-box JSON input. It defines such things as the TUN inbound, DNS, direct outbound and final route. The bundled [example](src/sign_box/base.example.json) is the fallback for an installation without a custom base. |
| **Profile** | A VPN connection configuration. Applying a profile supplies the `proxy` outbound and combines it with the base and enabled routing groups. Profiles can come from a subscription or a local import. |
| **Profile ID** | The identifier accepted by CLI commands. Subscription entries use `subscription/id`; local entries use one name. The display label can contain spaces and symbols independently of the ID. |
| **Subscription** | A named feed from which `sync` extracts supported Hysteria2 or VLESS TCP links. `add sub` saves the source and `sync` refreshes its catalog. |
| **Catalog** | The cached set of usable profiles from one subscription. A successful refresh replaces the prior catalog. |
| **Routing group** | A named collection of routing rules that can be enabled alongside other groups. Groups sort by numeric priority, then by name. |
| **Rule set** | Match data consumed by sing-box in source JSON or binary SRS format. A group can combine public HTTPS sources with a private local file. |
| **Rule snapshot** | The local copy of a rule set indexed by its content digest. Public rules use the last successfully refreshed snapshot. |
| **Routing selection** | The groups saved for use on the next apply. The applied groups are determined from the current installed configuration and the last successful apply record. |
| **Installed configuration** | The host configuration used by the sing-box system service. Building a candidate leaves this file intact. |
| **TUN** | The virtual network interface that can route traffic from the host through the active sing-box configuration. |
| **Temporary SOCKS client** | A short-lived, loopback-bound sing-box process that tests a candidate VPN before installing it. |
| **Probe relay** | An authenticated SOCKS relay on loopback in the active service. It gives a candidate server connection a direct route outside the current TUN tunnel. |
| **Exit IPv4** | The public source address observed by an external endpoint. Reports compare samples and show which geolocation source reported each country. |
| **Apply** | Build and validate a candidate, probe it, then use the privileged transaction to install it and check system health. |
| **Rollback** | Restore the previous installed configuration and service state when the installation or health check fails. |
| **XDG paths** | Per-user configuration, cache, and state paths controlled by `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`, and `XDG_STATE_HOME`. Project data uses the `sign-box` namespace. |

See [Architecture](docs/ARCHITECTURE.md) for component boundaries and [decisions](docs/adr/README.md)
for the reasoning behind them.
