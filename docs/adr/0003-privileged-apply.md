# 0003. Make service apply a separate privileged transaction

Status: Accepted

## Context

Users can inspect, download, validate, and probe candidates without root
privileges. Replacing system configuration affects the installed tunnel and
requires a restart. A failed restart, failed health check, or concurrent
configuration change could otherwise leave the host disconnected.

## Decision

Compile, validate, and probe in the invoking user's context. For system changes,
send a payload to a privileged helper. Serialize system operations through a
lock, compare the expected live configuration, preserve the previous file and
permissions, and validate the staged system configuration. Install the replacement
atomically, restart the service, and check system HTTPS. On failure, restore the
previous configuration and attempt to restore the prior service state.

We considered performing the entire command as root and replacing the
configuration in place. Separating preparation and installation keeps ordinary
work in the user context and lets the privileged helper recheck the handoff.

## Consequences

Build and apply are distinct operations. Failed installation can still interrupt
traffic while the service restarts. Health checks establish reachability of the
configured test endpoint, and recovery failures are reported to the operator.

See [candidate preparation](../../src/sign_box/cli.py) and
[the system transaction](../../src/sign_box/service.py).
