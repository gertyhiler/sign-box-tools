# Delivery

This repository builds a Linux executable for installation in the user's path.
For local work, record the candidate revision, run the applicable checks in
[Testing](../TESTING.md) and preserve the verification output. The public
repository is [gertyhiler/sign-box-tools](https://github.com/gertyhiler/sign-box-tools).

The first publication seeds `main` from the reviewed local history. For
subsequent changes targeting `main`, prepare a draft pull request when
publication is in scope, record the actual target revision, and run the
[verification workflow](../../.github/workflows/verify.yml). Keep the pull
request in Draft until the candidate has been reviewed, the required checks
have passed, and the owner has approved the exact candidate SHA and target
revision. If either changes, return it to Draft, refresh affected evidence and
obtain approval again. Carry approval and checks through to the tree that will
be merged. Report publication, installation and live behavior separately.

The Git hooks format only staged project Python, validate commit messages, and
run checks against outgoing branch trees. Start with `make setup` in the
checkout that contains the candidate's dependency inputs. Manual push check
from the repository root:

```bash
git diff --name-only --no-renames -z BASE HEAD | python3 scripts/checks/check_outgoing.py HEAD
```

For a fresh Git worktree, `make worktree-setup` creates its own environment from
that tree's lockfile. Application settings stay in the user's XDG directories.
