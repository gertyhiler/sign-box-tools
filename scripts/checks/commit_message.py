"""Validate Conventional Commit subjects and any optional issue references."""

import re
import sys
from pathlib import Path

SUBJECT = re.compile(r"[a-z][a-z0-9-]*(?:\([\w./-]+\))?!?: \S.*")
REFS = re.compile(r"refs: #[1-9][0-9]*(?:, #[1-9][0-9]*)*")


def main(file):
    lines = Path(file).read_text(encoding="utf-8").strip().splitlines()
    subject = lines[0] if lines else ""
    if not (SUBJECT.fullmatch(subject) or subject.startswith(("Merge ", "Revert ", "fixup! ", "squash! "))):
        print("Expected a Conventional Commit subject, for example: docs: update setup.", file=sys.stderr)
        return 1
    for index, line in enumerate(lines):
        if line.startswith("refs:") and (
            not REFS.fullmatch(line) or index != len(lines) - 1 or index < 2 or lines[index - 1]
        ):
            print("Put issue references in their own last paragraph: refs: #123.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
