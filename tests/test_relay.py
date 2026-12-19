import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gbc_agent_devkit.relay import latest, record


class Relay(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        (self.root / "PROJECT_STATE.md").write_text("保持手感")

    def test_drift(self):
        p = self.root
        self.assertEqual(latest(p)["status"], "legacy_or_missing")
        record(p, "A", "菜单")
        self.assertEqual(latest(p)["status"], "incomplete")
        record(p, "B", "移动", "回归", "回原点")
        (p / "game.gbc").write_bytes(b"")
        self.assertEqual(latest(p)["status"], "ready")
        (p / "src").mkdir()
        (p / "src" / "main.c").write_text("changed")
        self.assertEqual(latest(p)["status"], "changed")

    def test_invalid(self):
        (self.root / "HANDOFF.md").write_text("<!-- gbc-handoff-v1 -->\n```json\n{")
        self.assertEqual(latest(self.root)["status"], "invalid")
