# 0002. Compose enabled routing groups with the base

Status: Accepted

## Context

A VPN profile selects the server connection. An operator may also want several
routing policies, each with its own exception or rule list. Earlier versions
selected a named routing profile as a unit. Shared TUN and DNS settings and
private routes need stable ownership across changes in VPN and policy.

## Decision

Maintain a base configuration, a selected VPN profile, and an independently
enabled set of routing groups. Insert group rules at the base marker, or append
them when no marker exists. Order groups by ascending priority and then name.
For public rule sets, validate refreshed content before updating the manifest
that identifies the usable snapshot. Private rule sets read from local files.

The earlier single-profile model grouped exceptions behind a mutual selection.
Composable groups let operators enable independent rules without cloning the
base or multiplying VPN profiles.

## Consequences

The base owns common TUN, DNS, and fallback routing. A VPN change can reuse the
routing selection. Group precedence is observable in the compiled result, and
users must refresh a new or updated public source before applying it. An
opt-in `udp-direct` group changes handling of unmatched UDP where its rule wins.

See [rule composition and refresh](../../src/sign_box/routing.py) and
[configuration compilation](../../src/sign_box/runtime.py).
