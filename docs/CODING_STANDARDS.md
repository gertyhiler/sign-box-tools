# Coding standards

Target Python 3.11 or newer and keep dependencies in `pyproject.toml` and
`uv.lock`. Use `make fmt` for Python and `make check` before committing.
Keep CLI/TUI presentation separate from shared storage, routing and runtime
operations. Put new behavior at the normal entry point and keep release
artifacts compatible with that entry point.

Use pathlib, argument vectors for subprocesses and bounded waits for network
or service operations. Keep configuration mutations atomic and preserve
existing data when an operation fails. Preserve user-owned permissions and
the root-side rollback contract. Put fabricated endpoints and credentials
in tests and examples. Project scope and public documentation use the
[agent entry point](../AGENTS.md).

## Git conventions

Use Conventional Commit subjects, such as `fix: preserve routing selection`.
When a tracked issue exists, the optional last paragraph can be
`refs: #123` or `refs: #123, #456`. Use native Git merge and revert subjects
for those operations. See [Delivery](workflows/delivery.md) for release gates.
