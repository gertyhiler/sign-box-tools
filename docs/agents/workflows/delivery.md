# Agent delivery

The [project workflow](../../workflows/delivery.md) governs publication, owner
approval and installation. Read [Access](access.md#hosting) and
[Worktrees](worktrees.md) to locate the candidate.

## Compatibility

Review configuration already present in user XDG paths, the CLI and TUI entry
points, and the installed systemd service and executable. Check the package
version, supported Python and sing-box versions, and behavior of existing
commands or old configuration.

## Evidence

Tie the diff, review findings, Actions run, artifact smoke test and runtime
observations to the candidate SHA and target revision. Record which checks ran,
failures and skips. A workflow definition or a successful job on a different
commit is evidence about that configuration or commit only.

## Non-production

Use disposable XDG paths, a test remote and `make install DESTDIR=...` for
verification. Test sing-box integration in Linux or WSL. See the
[local runbook](../../runbooks/wsl.md).

## Production

Publishing a release or installing on the working WSL environment requires
the owner's authorization for the reviewed candidate. Verify the installed
version and, when relevant, the live config digest, service state and HTTPS.
Record release publication and installation separately.
