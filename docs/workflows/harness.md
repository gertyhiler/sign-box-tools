# Project harness

The source is [project-harness at 82cfd81](https://github.com/gertyhiler/project-harness/tree/82cfd81c18d0f81a6f678e663a591074965d6b00).
Use its [audit](https://github.com/gertyhiler/project-harness/blob/82cfd81c18d0f81a6f678e663a591074965d6b00/audit.md)
and [application checklist](https://github.com/gertyhiler/project-harness/blob/82cfd81c18d0f81a6f678e663a591074965d6b00/checklist.md)
for future updates. Apply one change at a time against project sources and record
which checks ran on the resulting candidate.

| Harness area | Project application |
| --- | --- |
| Agent entry, registry, projections and roles | [AGENTS.md](../../AGENTS.md), [agent layer](../../.agents/AGENTS.md), [SkillsX registry](../../.agents/skills.registry.json), [five Codex roles](../../.codex/agents) |
| Commands and worktrees | [Makefile](../../Makefile), [worktree setup](../agents/workflows/worktrees.md) |
| Quality gates | [Git hooks](../../.githooks), [outgoing checks and tests](../../scripts/checks), [Linux CI](../../.github/workflows/verify.yml) |
| Domain and documentation | [Documentation index](../README.md), [glossary](../../GLOSSARY.md), [ADRs](../adr/README.md), [issue tracker](../agents/issue-tracker.md), [triage roles](../agents/triage-labels.md) |
| Delivery | [Project workflow](delivery.md), [agent workflow](../agents/workflows/delivery.md), [WSL runbook](../runbooks/wsl.md) |

This project targets Codex for agent work and a Python/Textual terminal app for
users. Web frontend capability templates and projections for other agent
runtimes are outside the supported scope here. The commit hook validates
Conventional Commit subjects and validates any supplied `refs:` footer.
A maintenance change can have no issue number.

The registry records the complete mandatory catalog. A transitive dependency
may retain an older revision when its owner pins it. In this inventory that
applies to `code-review` and `review-compatibility`; update the owner and its
dependency together when changing those pins.

Verify a harness update with `make verify` and `make check-harness`. The second
command verifies SkillsX and runs the
[workflow audit](../../.agents/skills/processes/setup-workflows/scripts/audit.py).
Use a fresh worktree and a disposable remote for Git fixtures, and Linux or WSL
for the required integration and build checks.
