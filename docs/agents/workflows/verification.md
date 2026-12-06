# Agent verification

<a id="checks"></a>

## Checks

State the baseline and candidate SHA or the exact working-tree scope. Select
checks using [Testing](../../TESTING.md) and run `make verify` for the complete
local result. Capture a separate Linux or WSL result when sing-box integration
or Linux packaging is affected. See the [WSL runbook](../../runbooks/wsl.md) for
read-only probes and privileged boundaries.

Report the actual command, result, skipped cases and the reason. For a failure,
compare with the baseline when needed to identify a regression. Tie each
result to the candidate tested and describe live behavior only when observed.
Use [Delivery](../../workflows/delivery.md) for publication and installation.
