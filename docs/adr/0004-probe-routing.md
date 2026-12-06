# 0004. Probe the installed route and candidate separately

Status: Accepted

## Context

Testing a new VPN while TUN is active can accidentally send the candidate
connection through the installed tunnel. This would measure a nested path and
could hide a problem with the candidate's own route. Restarting the service for
each test would interrupt existing traffic.

## Decision

Measure the installed profile through the current system route. Start a separate
loopback SOCKS client for an unapplied profile. When the active service has a
TUN inbound, require the authenticated probe relay before testing the candidate.
The relay gives this candidate connection a direct outbound. Verify that a newly
installed relay is ordered before ordinary routes and stays available after the
service restart.

## Consequences

Candidate tests can run while the current VPN keeps serving traffic. A host
that uses TUN must install the probe relay once before candidate tests can
measure the intended path. The installation requires sudo and a service restart.
Diagnostics show sampled addresses and per-endpoint responses, which can vary
between service destinations.

See [probe routing](../../src/sign_box/runtime.py),
[relay configuration](../../src/sign_box/service.py), and the
[WSL runbook](../runbooks/wsl.md).
