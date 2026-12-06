"""Check relative links in the project's Markdown documentation."""

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

LINK = re.compile(r"\[[^\]\n]*\]\(([^)\n]+)\)")


def main():
    files = [Path("README.md"), Path("AGENTS.md"), Path(".agents/AGENTS.md"), *Path("docs").rglob("*.md")]
    errors = []
    for file in files:
        fenced = False
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            for match in LINK.finditer(line):
                target = urlsplit(match[1])
                if target.scheme or target.netloc or not target.path:
                    continue
                if not (file.parent / unquote(target.path)).exists():
                    errors.append(f"{file}:{number}: missing link target {target.path}")
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
