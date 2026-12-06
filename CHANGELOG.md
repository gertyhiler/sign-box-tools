# Changelog

This file tracks user-visible changes by source package version. The repository's
[GitHub Releases](https://github.com/gertyhiler/sign-box-tools/releases) page
records separately published releases.

## Unreleased

- Add a bilingual project README and a terminal demo.
- Document contributor conduct, private vulnerability reporting, and the
  project's terminology and architectural decisions.

## 0.6.2

- Customize the status glyph and expanded and collapsed group markers in
  `tui.toml`. An empty value hides that marker.

## 0.6.1

- Make HTTPS endpoint probes in IPv4 diagnostics opt-in through
  `ip-check.toml`.

## 0.6.0

- Add the `ip check` subcommand and the TUI IPv4 diagnostics dialog. Report
  observed exit addresses, geolocation per provider, and country disagreements.

## 0.5.0

- Apply multiple enabled routing groups together with the base configuration.
  Keep common routing rules and offer `udp-direct` as an opt-in group.
- Add routing group controls to the TUI and keep the selected VPN when applying
  the routing selection alone.

## 0.4.1

- Label the TUI link import action “Config from link.”

## 0.4.0

- Add named routing profiles, private rule-set inputs, public rule-set refresh,
  and local snapshots for applying a known rule revision.

## 0.3.2

- Make the TUI dialogs more compact.

## 0.3.1

- Show the build version in the TUI footer.

## 0.3.0

- Add CLI and TUI actions for saving subscriptions and importing profile links.

## 0.2.2

- Add start and stop controls to the TUI.

## 0.2.1

- Add a direct probe relay option for testing candidate profiles while a TUN
  tunnel is active.

## 0.2.0

- Add the interactive terminal UI for browsing, filtering, probing, and applying
  profiles.

## 0.1.1

- Rename the installed command to `signboxtools`.

## 0.1.0

- Add the Python CLI for importing and syncing subscriptions, compiling and
  testing profiles, and applying a sing-box configuration with rollback.
