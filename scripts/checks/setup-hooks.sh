#!/bin/sh
set -eu
current=$(git config --get core.hooksPath || :)
case "$current" in
  ''|.githooks) git config --local core.hooksPath .githooks ;;
  *) echo 'An existing Git hooks path is configured. Integrate .githooks with that chain before running setup.' >&2; exit 1 ;;
esac
