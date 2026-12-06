# signboxtools

This checkout contains the MIT-licensed Python CLI and Textual TUI. Linux and
WSL with systemd are the runtime targets. macOS supports development and local
checks. Use English for canonical public docs, keep `README.ru.md` aligned
with the English README, and write status reports to the owner in Russian.

- Keep VPN credentials, subscription URLs, private routing data and live
  configuration in user-owned XDG directories. Use synthetic fixtures here.
- Run `make verify` before declaring an implementation ready. For changes to
  networking, packaging or service control, follow the WSL checks in
  [Testing](docs/TESTING.md). Report skipped checks with the reason.
- Treat service install, restart, configuration apply, push and release as
  separate actions covered by the current request.

| Work | Entry point |
| --- | --- |
| CLI, TUI and routing behavior | [README](README.md), [Architecture](docs/ARCHITECTURE.md) |
| Code changes | [Coding standards](docs/CODING_STANDARDS.md), [Testing](docs/TESTING.md) |
| Verification and live diagnosis | [Agent verification](docs/agents/workflows/verification.md), [WSL runbook](docs/runbooks/wsl.md) |
| Review and release | [Agent review](docs/agents/workflows/review.md), [Delivery](docs/workflows/delivery.md) |
| Skills, roles and local artifacts | [Agent layer](.agents/AGENTS.md) |

## Agent skills

### Issue tracker

Use the repository's public GitHub Issues for authorized tracker work. See
[Issue tracker](docs/agents/issue-tracker.md).

### Triage labels

Use the five roles in [Triage labels](docs/agents/triage-labels.md) when triaging.

### Domain docs

This is a single-context project. Start at [Domain docs](docs/agents/domain.md)
for the glossary and applicable ADRs.
