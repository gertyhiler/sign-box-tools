#!/bin/sh
set -eu
status=0
for program in git uv python3 curl; do
  if command -v "$program" >/dev/null; then
    printf '%s available\n' "$program"
  else
    printf 'Install %s to prepare this checkout.\n' "$program"
    status=1
  fi
done
if command -v uv >/dev/null && ! uv sync --locked --offline --check; then
  printf 'Run make setup to synchronize this checkout.\n'
  status=1
fi
if [ "$(git config --get core.hooksPath || :)" != .githooks ]; then
  printf 'Run make setup to activate the repository hooks.\n'
  status=1
fi
if ! command -v sing-box >/dev/null; then
  printf 'Install sing-box on Linux or WSL to include real sing-box integration tests.\n'
fi
exit "$status"
