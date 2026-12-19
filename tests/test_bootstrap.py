import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gbc_agent_devkit.bootstrap import bootstrap

REV = "a" * 40


class Bootstrap(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_all(self):
        p = self.root
        (p / "README.md").write_text("Existing readme")
        preview = bootstrap(p, "all", REV, True)
        self.assertEqual(len(list(p.iterdir())), 1)
        result = bootstrap(p, "all", REV)
        self.assertEqual(preview["planned"], result["created"])
        self.assertEqual((p / "README.md").read_text(), "Existing readme")
        self.assertEqual(
            json.loads((p / ".agents/environment.json").read_text())["install"],
            "bash scripts/gbc.sh setup",
        )
        for name in (".agents", ".claude", ".grok"):
            skill = (p / name / "skills/gbc-development/SKILL.md").read_text()
            self.assertTrue(skill.startswith("---\nname: gbc-development"))
            self.assertNotIn("scripts/devkit.py", skill)
        self.assertTrue((p / ".cursor/rules/gbc.mdc").exists())
        self.assertIn(REV, (p / "scripts/gbc.sh").read_text())
        self.assertTrue((p / "src/main.c").exists())
        self.assertFalse((p / ".git").exists())
        self.assertEqual(bootstrap(p, "all", REV)["created"], [])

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

    def test_detect(self):
        with patch.dict(os.environ, {"CLAUDECODE": "1"}, clear=True):
            self.assertEqual(
                bootstrap(self.root, "auto", REV, True)["platform"], "claude"
            )

    def test_bad_pin(self):
        with self.assertRaises(ValueError):
            bootstrap(self.root, "generic", "main")
