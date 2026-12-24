import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gbc_agent_devkit.bootstrap import bootstrap

REV = "a" * 40


class Bootstrap(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_minimal(self):
        p = self.root
        (p / "README.md").write_text("Existing readme")
        preview = bootstrap(p, "generic", REV, True)
        self.assertEqual(len(list(p.iterdir())), 1)
        result = bootstrap(p, revision=REV)
        self.assertEqual(preview["planned"], result["created"])
        self.assertEqual((p / "README.md").read_text(), "Existing readme")
        self.assertIn(REV, (p / "scripts/gbc.sh").read_text())
        self.assertTrue((p / "src/main.c").exists())
        self.assertFalse((p / ".git").exists())
        self.assertEqual(bootstrap(p, revision=REV)["created"], [])
        self.assertFalse((p / ".agents").exists())

    def test_platforms(self):
        for platform, path in [
            ("claude", ".claude"),
            ("grok", ".grok"),
            ("codex", ".agents"),
            ("antigravity", ".agents"),
            ("cursor", ".cursor"),
        ]:
            p = self.root / platform
            p.mkdir()
            bootstrap(p, platform, REV)
            if platform == "cursor":
                self.assertTrue((p / path / "rules/gbc.mdc").exists())
            else:
                self.assertTrue((p / path / "skills/gbc-development/SKILL.md").exists())
            if platform == "antigravity":
                self.assertEqual(
                    json.loads((p / path / "environment.json").read_text())["install"],
                    "bash scripts/gbc.sh setup",
                )
            self.assertEqual(
                [f.name for f in p.iterdir() if f.is_dir() and f.name.startswith(".")],
                [path],
            )

    def test_pin_update_and_rollback(self):
        p = self.root
        bootstrap(p, revision=REV)
        alt = "b" * 40
        launch = p / "scripts/gbc.sh"
        game = p / "src/main.c"
        game.write_text("local changes")
        with self.assertRaises(ValueError):
            bootstrap(p, revision=alt)
        preview = bootstrap(p, revision=alt, update=True, dry_run=True)
        self.assertEqual(preview["planned"], ["scripts/gbc.sh"])
        self.assertIn(REV, launch.read_text())
        bootstrap(p, revision=alt, update=True)
        self.assertIn(alt, launch.read_text())
        bootstrap(p, revision=REV, update=True)
        self.assertIn(REV, launch.read_text())
        self.assertEqual(game.read_text(), "local changes")
        launch.write_text(launch.read_text() + "# user edit")
        with self.assertRaises(ValueError):
            bootstrap(p, revision=alt, update=True)
        self.assertTrue(launch.read_text().endswith("# user edit"))

    def test_preserve(self):
        p = self.root
        (p / "AGENTS.md").write_text("rules")
        (p / "game.asm").write_text("game")
        result = bootstrap(p, "generic", REV)
        self.assertIn("AGENTS.md", result["preserved"])
        self.assertEqual((p / "AGENTS.md").read_text(), "rules")
        self.assertFalse((p / "Makefile").exists())
        self.assertFalse((p / "src").exists())

    def test_config_collision(self):
        p = self.root
        (p / ".agents").mkdir()
        (p / ".agents/environment.json").write_text("{}")
        with self.assertRaises(ValueError):
            bootstrap(p, "antigravity", REV)
        self.assertFalse((p / "AGENTS.md").exists())

    def test_symlink(self):
        (self.root / "scripts").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            bootstrap(self.root, "generic", REV)
        self.assertFalse((self.root / "gbc.sh").exists())

    def test_bad_pin(self):
        with self.assertRaises(ValueError):
            bootstrap(self.root, "generic", "main")

    def test_initial_index_and_private_records(self):
        import subprocess

        from gbc_agent_devkit.privacy import check

        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True)

        bootstrap(self.root, "generic", REV)
        git("init", "-q")
        git("config", "user.name", "Sample")
        git("config", "user.email", "sample@users.noreply.github.com")
        git("add", ".")
        self.assertTrue(check(self.root, staged=True, hooks=True)["ok"])
        hook = self.root / ".git/hooks/pre-commit"
        subprocess.run([hook], cwd=self.root, check=True)
        (self.root / "HANDOFF.md").write_text("Internal")
        git("add", "-f", "HANDOFF.md")
        denied = subprocess.run([hook], cwd=self.root, capture_output=True)
        self.assertEqual(denied.returncode, 1)
        self.assertNotIn(b"HANDOFF.md", denied.stderr)
