# Testing

Run `make setup`, `make doctor` and `make verify` from the checkout. The
standard run performs Ruff lint and format checks, validates tracked project
document links, checks hook shell syntax, runs Python tests and exercises real
Git hooks against temporary local remotes. Fish syntax is checked when Fish
is available. The Linux CI workflow installs Fish and sing-box and runs
`make verify REQUIRE_INTEGRATION=1`. It also runs `make check-harness` with
Node.js to verify the vendored skills and their documentation contracts.

## Source-to-test map

| Change | Associated tests |
| --- | --- |
| IPv4 reporting and endpoint settings | `test_ipcheck.py`, `test_tui.py` |
| Routing groups and rule snapshots | `test_routing.py`, `test_tui.py` |
| TUI interaction | `test_tui.py` |
| Runtime, service, CLI, storage, subscriptions or build inputs | Full application suite |
| A test module only | That module |
| Hooks and check scripts | `scripts/checks/test_hooks.py` and the affected checks |

A required module with zero discovered tests fails the push. The check
adapter reads the outgoing candidate and verifies it with dependencies
prepared from the same lockfile and package metadata. Markdown-only changes
run the document link checks. Run `make verify` for the complete local result.

## Runtime evidence

The test suite uses temporary paths, synthetic data and mocked service
operations. The real SOCKS and configuration integration cases require
sing-box and curl. A run on macOS without them reports skips. Confirm these
cases with `make verify REQUIRE_INTEGRATION=1` on Linux or WSL before delivering
changes to integration behavior. This mode fails for missing integration
tools, missing integration cases, or any skipped test.

For packaging or runtime changes, build with `make build` on Linux or WSL
and smoke-test `dist/signboxtools --version` and `--help`. Stage installation
with `DESTDIR` when validating packaging. Use the [WSL runbook](runbooks/wsl.md)
for functional probes and service evidence. Report the tested revision and
distinguish test fixtures, live probes and an actual installed change.
