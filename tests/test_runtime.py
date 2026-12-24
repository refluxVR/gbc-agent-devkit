import tempfile
import unittest
from pathlib import Path

from gbc_agent_devkit.cadence import Cadence, validate
from gbc_agent_devkit.memory import condition, read, resolve
from gbc_agent_devkit.sheets import scene


class MemoryTests(unittest.TestCase):
    def test_bank_resolution(self):
        plan = [{"steps": [{"check": {"memory": {"_item": 1}}}]}]
        for raw in (b"08:D100 _item", b"01:FF80 _item", b"00:FFFF _item"):
            with self.assertRaises(ValueError):
                resolve(plan, raw)
        ram = bytearray(65536)
        ram[0xD100] = 27
        bank = resolve(plan, b"03:D100 _item")
        ram[0xFF70] = 0xFB
        self.assertEqual(read(ram, "_item", 27, bank)[0], 27)
        ram[0xFF70] = 0xF8
        with self.assertRaisesRegex(ValueError, "active bank"):
            read(ram, "_item", 27, bank)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            read(ram, "_item", {"bank": 1, "eq": 27}, bank)
        self.assertEqual(read(ram, "0xd100", {"bank": 1, "eq": 27}, {})[0], 27)
        for invalid in (True, 0, 8, 1.0):
            with self.assertRaises(ValueError):
                condition("_item", dict(bank=invalid, eq=1))

    def test_edges(self):
        plan = [{"steps": [{"check": {"memory": {"_item": 1}}}]}]
        for addr in (0xFF80, 0xFFFE):
            self.assertEqual(
                resolve(plan, f"00:{addr:X} _item".encode())["_item"], addr
            )
        ram = bytearray(65536)
        for key in ("0xcfff", "0xdfff", "0xfffe"):
            with self.assertRaises(ValueError):
                read(ram, key, dict(type="u16_le", gte=0), {})
        with self.assertRaises(ValueError):
            read(ram, "0xff80", dict(bank=1, eq=0), {})


class CounterTests(unittest.TestCase):
    def test_rollover_and_jump(self):
        ram = bytearray(65536)
        ram[0xC000] = 255
        watch = Cadence(dict(symbol="0xc000", max_missed_updates=1), ram, {})
        ram[0xC000] = 0
        watch.sample(41)
        watch.sample(42)
        r, e = watch.result()
        self.assertEqual(e, [])
        self.assertEqual((r["updates"], r["first_missed_frame"]), (1, 42))
        ram[0xC000] = 4
        watch.sample(43)
        self.assertIn("jumped", watch.result()[1][0])

    def test_clock_and_pause(self):
        ram = bytearray(65536)
        watch = Cadence(dict(symbol="0xc000", vblank="0xc001", pause="0xc002"), ram, {})
        ram[0xC002] = 1
        watch.sample(1)
        self.assertIn("Insufficient", watch.result()[1][0])
        ram[0xC002] = 0
        ram[0xC000] = 1
        watch.sample(2)
        self.assertIn("VBlank", watch.result()[1][0])

    def test_validate_options(self):
        for spec in (
            {},
            dict(symbol=True),
            dict(symbol="x", expected_interval=0),
            dict(symbol="x", max_missed_updates=-1),
            dict(symbol="x", pause=[]),
            dict(symbol="x", vblank=0),
            dict(symbol="x", extra=2),
        ):
            with self.assertRaises(ValueError):
                validate(spec, 40)

    def test_report_paths(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "layout.json"
            p.write_text('[{"report":"../outside","tile":0,"palette":0,"bank":1}]')
            with self.assertRaises(ValueError):
                scene(p)
