#!/usr/bin/env python3
"""Exercise the project's checks through actual Git hooks and a disposable local remote."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
VALID = "refs: #123"


class GitHooks(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="harness-git-checks-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.local = self.directory / "local"
        self.remote = self.directory / "remote.git"
        self.local.mkdir()
        self.log = self.directory / "checks.jsonl"
        self.env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        for name in subprocess.check_output(
            ["git", "rev-parse", "--local-env-vars"],
            text=True,
        ).splitlines():
            self.env.pop(name, None)
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("remote", "add", "origin", str(self.remote))

        shutil.copytree(PROJECT / ".githooks", self.local / ".githooks")
        shutil.copytree(PROJECT / "scripts/checks", self.local / "scripts/checks")
        self.git("config", "core.hooksPath", ".githooks")
        self.checker = self.local / "scripts/checks/check_outgoing.py"
        self.checker.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            f"with open({str(self.log)!r}, 'a') as output:\n"
            "    paths = [os.fsdecode(p) for p in sys.stdin.buffer.read().split(b'\\0') if p]\n"
            "    print(json.dumps([sys.argv[1], paths]), file=output)\n",
            encoding="utf-8",
        )
        self.checker.chmod(0o755)

    def git(self, *args, cwd=None, ok=True):
        result = subprocess.run(
            ["git", *args],
            cwd=cwd or self.local,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def put(self, path, text):
        file = self.local / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def commit(self, path, text, subject="fix: update fixture"):
        self.put(path, text)
        self.git("add", "--", path)
        self.git("commit", "-qm", subject, "-m", VALID)

    def push(self, branch, *options, paths):
        self.log.unlink(missing_ok=True)
        self.git("push", "-q", *options, "origin", branch)
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        head = self.git("rev-parse", branch).stdout.strip()
        self.assertEqual([json.loads(line) for line in lines], [[head, sorted(paths)]] if paths else [])

    def seed(self):
        self.commit("src/base.go", "package fixture\n")
        self.push("main", paths=["src/base.go"])

    def test_commit_allows_no_tracker_and_validates_a_supplied_footer(self):
        self.put("README.md", "# Guide\n")
        self.git("add", "README.md")
        bad_footer = self.git("commit", "-qm", "docs: update guide", "-m", "refs: invalid", ok=False)
        self.assertIn("last paragraph", bad_footer.stderr)
        bad_subject = self.git("commit", "-qm", "Update guide", ok=False)
        self.assertIn("Conventional Commit", bad_subject.stderr)
        self.git("commit", "-qm", "docs: update guide")

    def test_precommit_formats_only_the_index_when_worktree_has_edits(self):
        ruff = Path(sys.executable).parent / "ruff"
        self.put(".venv/bin/.keep", "")
        (self.local / ".venv/bin/ruff").symlink_to(ruff)
        self.put("src/demo.py", "value=1\n")
        self.git("add", "src/demo.py")
        self.put("src/demo.py", "value=2\n")
        self.git("commit", "-qm", "fix: update fixture")
        self.assertEqual(self.git("show", "HEAD:src/demo.py").stdout, "value = 1\n")
        self.assertEqual((self.local / "src/demo.py").read_text(), "value=2\n")

    def test_first_and_subsequent_docs_push(self):
        self.seed()
        self.git("switch", "-qc", "docs")
        self.commit("notes/read me.md", "# Initial\n")
        self.put("src/base.go", "unstaged changes\n")
        self.push("docs", paths=["notes/read me.md"])
        self.commit("notes/read me.md", "# Updated\n")
        self.push("docs", paths=["notes/read me.md"])
        self.assertEqual((self.local / "src/base.go").read_text(), "unstaged changes\n")

    def test_fast_forward_to_already_published_commit(self):
        self.seed()
        self.git("switch", "-qc", "task")
        self.push("task", paths=[])
        self.git("switch", "main")
        self.commit("published.go", "package fixture\n")
        self.push("main", paths=["published.go"])
        self.git("switch", "task")
        self.git("merge", "--ff-only", "main")
        self.push("task", paths=[])

    def test_both_orders_of_published_merge_parents(self):
        self.seed()
        for name in ("left", "right"):
            self.git("switch", "-qc", name, "main")
            self.commit(f"{name}.go", "package fixture\n")
            self.push(name, paths=[f"{name}.go"])
        for first, second in (("left", "right"), ("right", "left")):
            branch = f"merge-{first}"
            self.git("switch", "-qc", branch, first)
            self.git("merge", "--no-ff", "-qm", "chore: combine branches", "-m", VALID, second)
            self.commit("task.md", "# Outgoing only\n")
            self.push(branch, paths=["task.md"])

    def test_new_change_in_merge_resolution(self):
        self.seed()
        for name in ("left", "right"):
            self.git("switch", "-qc", name, "main")
            self.commit("src/base.go", f"package {name}\n")
            self.commit(f"{name}.go", "package fixture\n")
            self.push(name, paths=[f"{name}.go", "src/base.go"])
        self.git("switch", "-qc", "resolution", "left")
        self.git("merge", "--no-commit", "right", ok=False)
        self.commit("src/base.go", "package resolved\n")
        self.push("resolution", paths=["src/base.go"])

    def test_forced_update_checks_destination_delta(self):
        self.seed()
        self.git("switch", "-qc", "task")
        self.commit("removed.go", "package fixture\n")
        self.push("task", paths=["removed.go"])
        self.git("switch", "--detach", "main")
        self.git("branch", "-f", "task", "main")
        self.push("task", "--force-with-lease", paths=["removed.go"])

    def test_checker_failure_blocks_the_push(self):
        self.seed()
        self.git("switch", "-qc", "blocked")
        self.commit("broken.go", "package fixture\n")
        self.checker.write_text("#!/bin/sh\necho checker-failed >&2\nexit 7\n")
        result = self.git("push", "-q", "origin", "blocked", ok=False)
        self.assertIn("checker-failed", result.stderr)
        self.assertFalse(self.git("ls-remote", "origin", "refs/heads/blocked").stdout)

    def test_reads_missing_published_objects_without_moving_local_refs(self):
        self.seed()
        peer = self.directory / "peer"
        self.git("clone", "-q", "--no-local", str(self.remote), str(peer))
        self.git("config", "user.name", "Fixture", cwd=peer)
        self.git("config", "user.email", "fixture@example.invalid", cwd=peer)
        self.git("switch", "-qc", "peer", cwd=peer)
        self.git("commit", "-q", "--allow-empty", "-m", "chore: move remote only", cwd=peer)
        peer_tip = self.git("rev-parse", "HEAD", cwd=peer).stdout.strip()
        self.git("push", "-q", "origin", "peer", cwd=peer)
        self.git("cat-file", "-e", peer_tip, ok=False)
        fetch_head = self.local / ".git/FETCH_HEAD"
        fetch_head.write_text("sentinel\n")

        self.git("switch", "-qc", "doc")
        self.commit("doc.md", "# Only this file\n")
        self.push("doc", paths=["doc.md"])
        self.git("cat-file", "-e", peer_tip)
        self.git("show-ref", "--verify", "refs/remotes/origin/peer", ok=False)
        self.assertEqual(fetch_head.read_text(), "sentinel\n")


if __name__ == "__main__":
    unittest.main()
