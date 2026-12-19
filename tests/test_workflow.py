import importlib.util
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).parents[1] / "scripts" / "gbc_agent.py"
spec = importlib.util.spec_from_file_location("gbc_agent", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class WorkflowTests(unittest.TestCase):
    def test_init_creates_shared_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod.init_project("TestGame", tmp)
            p = pathlib.Path(tmp) / "TestGame"
            for f in (
                "AGENTS.md",
                "GEMINI.md",
                "CLAUDE.md",
                "SKILL.md",
                "PROJECT_STATE.md",
                "HANDOFF.md",
            ):
                self.assertTrue((p / f).exists(), f)
            self.assertIn("TestGame", (p / "PROJECT_STATE.md").read_text())

    def test_handoff_appends(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "PROJECT_STATE.md").write_text("# State\n")
            mod.handoff(p, "Codex", "Implemented menu")
            text = (p / "HANDOFF.md").read_text()
            self.assertIn("Codex", text)
            self.assertIn("Implemented menu", text)


if __name__ == "__main__":
    unittest.main()
