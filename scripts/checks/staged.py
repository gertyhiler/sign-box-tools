"""Format staged Python blobs while preserving unstaged changes."""

import os
import subprocess
import sys
from pathlib import Path

ROOTS = ("src/", "tests/", "scripts/", ".agents/scripts/")
RUFF = Path(".venv/bin/ruff")


def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data)


def main():
    changed = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "--no-renames", "-z")
    paths = [
        name
        for item in changed.split(b"\0")
        if (name := os.fsdecode(item)).endswith(".py") and name.startswith(ROOTS)
    ]
    if paths and not RUFF.is_file():
        print("Ruff is unavailable. Run make setup.", file=sys.stderr)
        return 1
    for name in paths:
        mode = git("ls-files", "--stage", "--", name).split(maxsplit=1)[0]
        if mode not in (b"100644", b"100755"):
            continue
        original = git("show", f":{name}")
        formatted = subprocess.check_output([RUFF, "format", "--stdin-filename", name, "-"], input=original)
        if formatted == original:
            continue
        blob = git("hash-object", "-w", "--stdin", data=formatted).strip().decode("ascii")
        path = Path(name)
        if path.is_file() and not path.is_symlink() and path.read_bytes() == original:
            path.write_bytes(formatted)
        git("update-index", "--cacheinfo", mode.decode("ascii"), blob, name)
        print(f"Formatted staged {name}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
