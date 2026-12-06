# Agent layer

The [root instructions](../AGENTS.md) define project scope and required checks.
Keep machine-specific inputs in `local/`, scratch outputs in `tmp/` and handoff
notes in `work/`. These directories preserve their README files in Git.
Recurring prompts and agent tools belong in `prompts/` and `scripts/`; Git
quality checks live in [scripts/checks](../scripts/checks).

[SkillsX](https://github.com/gertyhiler/skillsx) manages the
[project registry](skills.registry.json) and the canonical skill files. Use
`skillsx verify` (verified with SkillsX 0.2.2) after changing the inventory.
The registry includes the mandatory catalog for this project. See the
[harness workflow](../docs/workflows/harness.md) for provenance and pinned dependencies. Run `setup-workflows` to audit project documentation
contracts. Project formatters and unit discovery exclude the skill payloads.

The [Codex roles](../.codex/agents) cover codebase exploration, implementation,
small reviews, single review directions and design advice. Follow the active
session's delegation settings and give each delegated task a bounded scope.

The installed `code-review` dependency is from Matt Pocock's skill repository.
Its [MIT notice](LICENSE-MATT-POCOCK) accompanies the vendored files.
