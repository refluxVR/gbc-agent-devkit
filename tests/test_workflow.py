import tempfile
import unittest
from pathlib import Path

from gbc_agent_devkit.build import _regions, build
from gbc_agent_devkit.cli import init_project, limits
from gbc_agent_devkit.memory import condition, read, resolve


class WorkflowTests(unittest.TestCase):
    def test_minimal_new_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = init_project("TestGame", tmp)
            self.assertEqual(
                {f.name for f in p.iterdir()},
                {"AGENTS.md", ".gitignore", "README.md", "Makefile", "src"},
            )
            self.assertIn("TestGame", (p / "README.md").read_text())
            with self.assertRaises(ValueError):
                init_project("TestGame", tmp)

    def test_reject_unrelated_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build(tmp, "../outside.gbc")
            path = Path(tmp) / "game.build.json"
            path.write_text("{}")
            with self.assertRaises(ValueError):
                build(tmp)
            self.assertEqual(path.read_text(), "{}")

    def test_unchanged_output_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "game.sym").write_bytes(b"stale")
            (root / "Makefile").write_text("all:\n\t@echo data > game.gbc\n")
            with self.assertRaisesRegex(ValueError, "stale sym"):
                build(tmp)
            self.assertFalse((root / "game.build.json").exists())

    def test_limits(self):
        self.assertEqual(limits(["ROM_0=90", "WRAM_LO=0"]), {"ROM_0": 90, "WRAM_LO": 0})
        for bad in (["A=101"], ["A=1", "A=2"], ["A=-1"], ["%"], ["A=1.1"]):
            with self.assertRaises(ValueError):
                limits(bad)
        for raw in (b"{}", b'{"banks":[]}', b"invalid", b'{"banks":[{}]}'):
            with self.assertRaises(ValueError):
                _regions(raw)


class MemoryTests(unittest.TestCase):
    def test_range_and_little_endian(self):
        mem = bytearray(65536)
        mem[0xC001:0xC003] = bytes([0x34, 0x12])
        spec = dict(type="u16_le", gt=0x1233, lte=0x1234)
        for key in ("0xc001", "_score"):
            self.assertEqual(
                read(mem, key, spec, {"_score": 0xC001}), (4660, 4660, 4660)
            )
        self.assertEqual(condition("_x", {"lt": 5, "gte": 2}), ("u8", 2, 4))
        with self.assertRaises(ValueError):
            read(mem, "_score", spec, {"_score": 0xCFFF})

    def test_invalid_conditions(self):
        for spec in (
            {},
            True,
            -1,
            256,
            {"gte": False},
            {"type": "u8"},
            {"type": "u16_le", "eq": 65536},
            {"type": "float", "eq": 1},
            {"min": 12},
            {"gt": 2, "lt": 3},
            {"gt": 23, "eq": 5},
        ):
            with self.assertRaises(ValueError):
                condition("_x", spec)
        with self.assertRaises(ValueError):
            condition("0xffff", {"type": "u16_le", "eq": 0})

    def test_fixed_ram_only(self):
        routes = [{"steps": [{"check": {"memory": {"_x": 1}}}]}]
        ok = b"00:C202 _x ; state\n"
        self.assertEqual(resolve(routes, ok), {"_x": 0xC202})
        for raw in (ok + ok, b"", b"01:C202 _x", b"00:D100 _x", b"00:4000 _x"):
            with self.assertRaises(ValueError):
                resolve(routes, raw)
