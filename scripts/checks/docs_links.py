"""Check relative links in the project's Markdown documentation."""

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

DESTINATION = r"(?:<([^>\n]+)>|([^\s)]+))"
LINK = re.compile(r"\]\(" + DESTINATION)
REFERENCE = re.compile(r"^ {0,3}\[[^\]\n]+\]:[ \t]*" + DESTINATION)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def is_project_document(name):
    file = Path(name)
    return file.suffix == ".md" and (
        len(file.parts) == 1
        or file.parts[0] in {"docs", ".github"}
        or name == ".agents/AGENTS.md"
        or name.startswith((".agents/prompts/", ".agents/scripts/"))
    )


class MediaLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "img", "picture", "video", "source", "track"}:
            self.links.extend(
                (self.getpos()[0], value)
                for key, value in attrs
                if key in {"href", "poster", "src"} and value
            )


def destinations(document):
    parser = MediaLinks()
    fence = ""
    for number, line in enumerate(document.splitlines(), 1):
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            parser.feed("\n")
            continue
        if marker:
            fence = marker[1]
            parser.feed("\n")
            continue
        parser.feed(line + "\n")
        for match in LINK.finditer(line):
            yield number, match[1] or match[2]
        if match := REFERENCE.match(line):
            yield number, match[1] or match[2]
    yield from parser.links


def main():
    files = {
        Path("README.md"),
        Path("AGENTS.md"),
        Path(".agents/AGENTS.md"),
        *Path().glob("*.md"),
        *Path("docs").rglob("*.md"),
        *Path(".github").rglob("*.md"),
        *Path(".agents/prompts").rglob("*.md"),
        *Path(".agents/scripts").rglob("*.md"),
    }
    errors = []
    for file in sorted(files):
        if not file.is_file():
            errors.append(f"{file}: required documentation is missing")
            continue
        for number, url in destinations(file.read_text(encoding="utf-8")):
            target = urlsplit(url)
            if target.scheme or target.netloc or not target.path:
                continue
            if not (file.parent / unquote(target.path)).exists():
                errors.append(f"{file}:{number}: missing link target {target.path}")
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
