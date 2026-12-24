import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from gbc_agent_devkit.privacy import ScanError, check


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "game"
        self.root.mkdir()
        self.git("init", "-q")
        self.address = "sample@users.noreply.github.com"
        for key, value in (
            ("user.name", "Sample"),
            ("user.email", self.address),
            ("gbcPrivacy.name", "Sample"),
            ("gbcPrivacy.email", self.address),
            ("gbcPrivacy.term", "ExampleIsland"),
        ):
            self.git("config", "--local", key, value)
        self.stage("main.c", "int main(void) {}\n")
        self.commit()

    def git(self, *args, fail=False, **env):
        result = subprocess.run(
            ["git", *args],
            cwd=self.root,
            capture_output=True,
            env={**os.environ, **env},
            check=False,
        )
        self.assertEqual(
            result.returncode != 0, fail, result.stderr.decode(errors="replace")
        )
        return result.stderr if fail else result.stdout.strip()

    def stage(self, name, content):
        (self.root / name).write_bytes(
            content if isinstance(content, bytes) else content.encode()
        )
        self.git("add", "-f", "--", name)

    def commit(self, message="ok", **options):
        return self.git("commit", "-q", "--allow-empty", "-m", message, **options)

    def test_index_not_worktree_and_redaction(self):
        name = "ExampleIsland.txt"
        address = "person" + "@example.invalid"
        key = "ghp_" + "Z" * 30
        self.stage(
            name, address + "\n" + key + "\n" + "/" + "Users/" + "Person/Desktop\n"
        )
        (self.root / name).write_text("clean")
        r = check(self.root, staged=True)
        self.assertEqual(
            {f["rule"] for f in r["findings"]},
            {"email", "private-term", "possible-credential", "personal-path-or-link"},
        )
        for value in (name, address, key, "Person"):
            self.assertNotIn(value, json.dumps(r))
        self.stage(name, "clean")
        self.assertFalse(check(self.root, staged=True)["ok"])

    def test_brief_preserves_masked_findings(self):
        from contextlib import redirect_stdout
        from io import StringIO

        from gbc_agent_devkit.cli import main

        self.stage("ExampleIsland.txt", "fixture")
        views = []
        for flags in ([], ["--brief"]):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(
                    main(
                        [
                            *flags,
                            "privacy-check",
                            "--project",
                            str(self.root),
                            "--staged",
                        ]
                    ),
                    1,
                )
            self.assertNotIn("ExampleIsland", output.getvalue())
            views.append(json.loads(output.getvalue()))
        self.assertTrue(views[0]["findings"])
        self.assertEqual(*views)
        self.assertFalse((self.root / "artifacts").exists())

    def test_artifacts_and_nontext(self):
        self.stage("save.sav", b"\0\1")
        self.stage("HANDOFF.md", "discussion")
        self.stage(".env", "data")
        self.stage("notes.txt", b"\xff")
        report = check(self.root)
        self.assertEqual(report["total"], 5)
        self.assertIn("binary-review", str(report))
        self.assertIn("encoding-review", str(report))
        blob = self.git("rev-parse", ":save.sav").decode()
        self.git("config", "--local", "gbcPrivacy.reviewedBlob", blob)
        self.assertEqual(check(self.root)["total"], 3)
        self.stage("save.sav", b"\0\2")
        self.assertEqual(check(self.root)["total"], 5)

    def test_history_checks_removed_content_and_both_identities(self):
        base = self.git("rev-parse", "HEAD").decode()
        self.stage("file", "API_KEY" + "=" + "secretvalue")
        self.commit(
            "ExampleIsland",
            GIT_AUTHOR_EMAIL="user" + "@example.invalid",
            GIT_COMMITTER_EMAIL="other@users.noreply.github.com",
        )
        self.stage("file", "clean")
        self.commit()
        self.assertTrue(check(self.root, staged=True)["ok"])
        r = check(self.root, base=base)
        self.assertEqual(r["commits"], 2)
        self.assertEqual(
            sorted(f["rule"] for f in r["findings"]),
            [
                "possible-credential",
                "private-term",
                "unapproved-email",
                "unapproved-email",
            ],
        )
        with self.assertRaises(ScanError):
            check(self.root, base="--all")

    def test_real_commit_guards(self):
        self.assertTrue(check(self.root, hooks=True)["ok"])
        self.assertTrue(check(self.root, hooks=True)["ok"])
        self.commit("safe")
        self.commit(fail=True, GIT_AUTHOR_EMAIL="private" + "@example.invalid")
        self.commit(fail=True, GIT_COMMITTER_NAME="Unexpected")
        err = self.commit("ExampleIsland", fail=True)
        self.assertNotIn(b"ExampleIsland", err)
        self.stage("test.gbc", "x")
        self.assertIn(b"private-file-or-artifact", self.commit(fail=True))

    def test_existing_hooks_preserved(self):
        folder = self.root / ".git/hooks"
        folder.mkdir(exist_ok=True)
        path = folder / "pre-push"
        path.write_text("existing")
        with self.assertRaises(ScanError):
            check(self.root, hooks=True)
        self.assertEqual(path.read_text(), "existing")
        self.assertFalse((folder / "pre-commit").exists())
        self.git("config", "core.hooksPath", "custom")
        with self.assertRaises(ScanError):
            check(self.root, hooks=True)

    def test_local_push_checks_all_commits_and_new_refs(self):
        remote = str(self.root.parent / "remote.git")
        self.git("init", "-q", "--bare", remote)
        check(self.root, hooks=True)
        self.git("push", remote, "HEAD:refs/heads/main")
        self.git("push", remote, "HEAD:refs/heads/ExampleIsland", fail=True)
        self.git("commit", "--allow-empty", "--no-verify", "-m", "ExampleIsland")
        self.commit()
        for branch in ("main", "new"):
            err = self.git("push", remote, "HEAD:refs/heads/" + branch, fail=True)
            self.assertIn(b"private-term", err)
            self.assertNotIn(b"ExampleIsland", err)
