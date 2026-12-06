# Agent review

<a id="directions"></a>

## Review directions

Name the exact reviewed tree, comparison base and agreed behavior. Review
implementation correctness against the CLI and TUI entry points, testing
against the [source-to-test map](../../TESTING.md#source-to-test-map), and
compatibility against persisted XDG configuration and the service transaction.
For documentation changes, verify commands, paths and claims against the
[architecture](../../ARCHITECTURE.md) and [WSL runbook](../../runbooks/wsl.md).

Follow the session's permissions for independent review. Keep evidence tied to
the checked candidate, record findings with conditions and locations, and
distinguish confirmed issues from coverage gaps. Release follows
[Delivery](../../workflows/delivery.md).

<a id="spec"></a>

## Specification and standards

Compare the change with the supplied request and
[agent coding standards](../coding-standards.md). Use precise evidence for
changed behavior and flag unclear acceptance criteria separately.

<a id="implementation"></a>

## Implementation correctness

Trace the affected command and interactive entry point, confirm failures keep
state consistent, and check the transition between unprivileged configuration
preparation and root-side service operations where applicable.

## Documentation

Compare English and Russian public instructions with the actual CLI, TUI and
config paths. Resolve local links and anchors, confirm demo fixtures are
synthetic, and distinguish source versions, CI runs and published releases.
Use the [documentation index](../../README.md) to check discoverability.
