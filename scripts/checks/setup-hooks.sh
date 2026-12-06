#!/bin/sh
set -eu
current=$(git config --get core.hooksPath || :)
case "$current" in
  '')
    previous=$(git rev-parse --git-path hooks)
    for hook in "$previous"/*; do
      case "$hook" in *.sample) continue ;; esac
      if [ -f "$hook" ] && [ -x "$hook" ]; then
        printf 'An existing hook is active at %s. Integrate .githooks with that chain before running setup.\n' "$hook" >&2
        exit 1
      fi
    done
    git config --local core.hooksPath .githooks
    ;;
  .githooks) git config --local core.hooksPath .githooks ;;
  *) echo 'An existing Git hooks path is configured. Integrate .githooks with that chain before running setup.' >&2; exit 1 ;;
esac
