# Issue tracker

Public issues for this repository live in
[gertyhiler/sign-box-tools](https://github.com/gertyhiler/sign-box-tools/issues).
Use the current request or a supplied issue as the source of scope and
acceptance criteria. Check the destination with `gh repo view --json nameWithOwner`
before creating or editing an issue. Record its number only when one exists.

- Read with `gh issue view NUMBER --json number,title,body,labels,comments`.
- List with `gh issue list --state open` and the relevant `--label` filters.
- When publication is requested, send multi-line issue bodies with
  `gh issue create --body-file FILE`. Use GitHub's native issue relationships
  for sub-issues and dependencies where supported.

**PRs as a request surface: no.** Review PRs through the
[delivery workflow](../workflows/delivery.md). Apply the
[triage label vocabulary](triage-labels.md) to public issues. Use the
[private reporting channel](../../SECURITY.md) for security reports.
