#!/usr/bin/env python3
"""Check affected project files on the exact outgoing tree."""

import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from docs_links import is_project_document
from staged import ROOTS
from test_project import STANDARD_TESTS

SOURCE_TESTS = {
    "src/sign_box/ipcheck.py": ("test_ipcheck.py", "test_tui.py"),
    "src/sign_box/routing.py": ("test_routing.py", "test_tui.py"),
    "src/sign_box/tui.py": ("test_tui.py",),
}
TOOLCHAIN = {"pyproject.toml", "uv.lock", "Makefile"}


def run(*args, cwd=None, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def tests_for(paths):
    tests = set()
    for name in paths:
        if name in TOOLCHAIN:
            return STANDARD_TESTS
        if name.startswith("src/"):
            if name not in SOURCE_TESTS:
                return STANDARD_TESTS
            tests.update(SOURCE_TESTS[name])
        elif name.startswith("tests/") and name.endswith(".py"):
            tests.add(Path(name).name)
    return tuple(sorted(tests))


def check_dependencies(root, candidate):
    python = root / ".venv/bin/python"
    ruff = root / ".venv/bin/ruff"
    if (
        not python.is_file()
        or not ruff.is_file()
        or any(
            (root / file).read_bytes() != (candidate / file).read_bytes()
            for file in ("uv.lock", "pyproject.toml")
        )
        or subprocess.run(
            ["uv", "sync", "--locked", "--offline", "--check"], cwd=root, check=False
        ).returncode
    ):
        raise ValueError("Prepare the outgoing revision in its checkout with make setup.")
    return python, ruff


def check(root, candidate, paths):
    if any(is_project_document(name) or not (candidate / name).exists() for name in paths):
        run(sys.executable, "scripts/checks/docs_links.py", cwd=candidate)
    for name in sorted(paths):
        if not (candidate / name).is_file():
            continue
        if name.startswith(".githooks/") or (name.startswith("scripts/checks/") and name.endswith(".sh")):
            run("sh", "-n", name, cwd=candidate)
        elif name.startswith("completions/") and name.endswith(".fish"):
            if not shutil.which("fish"):
                raise ValueError("Install Fish to check the changed completion script.")
            run("fish", "-n", name, cwd=candidate)

    tests = tests_for(paths)
    hooks_changed = any(name.startswith((".githooks/", "scripts/checks/")) for name in paths)
    python_files = sorted(
        name
        for name in paths
        if name.endswith(".py") and name.startswith(ROOTS) and (candidate / name).is_file()
    )
    if not (tests or python_files or hooks_changed):
        return
    python, ruff = check_dependencies(root, candidate)
    if python_files:
        run(ruff, "format", "--check", "--", *python_files, cwd=candidate)
        run(ruff, "check", "--", *python_files, cwd=candidate)
    env = os.environ | {"PYTHONPATH": str(candidate / "src"), "PATH": f"{python.parent}:{os.environ['PATH']}"}
    if tests:
        run(python, "scripts/checks/test_project.py", *tests, cwd=candidate, env=env)
    if hooks_changed:
        run(python, "scripts/checks/test_hooks.py", cwd=candidate, env=env)


def main():
    if len(sys.argv) != 2:
        raise ValueError("Pass an outgoing revision and NUL-delimited paths on stdin.")
    paths = {os.fsdecode(item) for item in sys.stdin.buffer.read().split(b"\0") if item}
    if not paths:
        raise ValueError("No paths supplied. Pipe git diff --name-only -z BASE HEAD into this command.")
    root = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="signboxtools-outgoing-") as directory:
        candidate = Path(directory)
        archive = subprocess.check_output(["git", "archive", "--format=tar", sys.argv[1]])
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(candidate, filter="data")
        check(root, candidate, paths)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
