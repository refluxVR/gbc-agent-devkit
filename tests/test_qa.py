import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock

from PIL import Image

from gbc_agent_devkit.cartridge import BANK, cart_check
from gbc_agent_devkit.qa import _play, line_peak, validate
from gbc_agent_devkit.watch import Watch


class CartridgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rom = Path(tmp.name) / "original.gbc"
        self.dump = Path(tmp.name) / "readback.gbc"
        self.data = bytes(BANK) + bytes([255]) * BANK
        self.rom.write_bytes(self.data)

    def test_release_requires_unique_member(self):
        archive = self.dump.with_suffix(".zip")
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("game.gbc", self.data)
            with self.assertWarns(UserWarning):
                z.writestr("game.gbc", self.data)
        with self.assertRaises(ValueError):
            cart_check(self.rom, release=archive, member="game.gbc")
        with self.assertRaises(ValueError):
            cart_check(self.rom, release=self.rom)
        with self.assertRaises(ValueError):
            cart_check(self.rom, member="game.gbc")
        with self.assertRaises(ValueError):
            cart_check(self.rom, release=archive, readback=archive)
        with self.assertRaises(ValueError):
            cart_check(self.rom, expected_sha256="aa")

    def test_frame_diff_bounded_at_route_edges(self):
        from gbc_agent_devkit.compare import FrameDiff

        left, right = Mock(), Mock()
        left.screen.image = Image.new("RGB", (160, 144))
        right.screen.image = Image.new("RGB", (160, 144), "red")
        diff = FrameDiff(self.rom.parent, 1)
        for n in range(1, 51):
            diff.sample(
                left,
                right,
                (n, bytes(160), {"x": 1}),
                (n, bytes(160), {"x": int(n != 50)}),
            )
        r = diff.result()
        self.assertEqual(r["rgb"]["count"], 50)
        self.assertEqual(r["rgb"]["examples"], list(range(1, 9)))
        self.assertEqual(r["memory"]["first"]["frame"], 50)
        self.assertEqual(set(r["evidence"]), {1, 2, 49, 50})

    def test_tail_policy_is_opt_in(self):
        self.assertIsNone(cart_check(self.rom)["reserve"])
        self.assertEqual(
            cart_check(self.rom, reserve_kib=16)["reserve"]["non_fill_banks"], []
        )
        r = cart_check(self.rom, reserve_kib=16, fill=0)
        self.assertEqual(r["reserve"]["non_fill_banks"], [1])
        self.assertIn("Reserved tail contains non-fill bytes", r["errors"])
        for n in (-16, 1, 32):
            with self.assertRaises(ValueError):
                cart_check(self.rom, reserve_kib=n)

    def test_readback_boundaries(self):
        for size in [
            0,
            1,
            BANK,
            BANK + 1,
            2 * BANK - 1,
            2 * BANK,
            2 * BANK + 1,
            3 * BANK + 1,
        ]:
            with self.subTest(size=size):
                self.dump.write_bytes(self.data[:size].ljust(size, b"x"))
                r = cart_check(self.rom, self.dump)
                lo, hi = sorted([size, len(self.data)])
                self.assertEqual(r["readback"]["first_offset"], lo if lo < hi else None)
                self.assertEqual(
                    r["readback"]["different_banks"],
                    list(range(lo // BANK, (hi + BANK - 1) // BANK)),
                )
                self.assertEqual("Readback differs from ROM" in r["errors"], lo < hi)
                self.assertIn("Nintendo boot logo mismatch", r["errors"])

    def test_high_banks(self):
        data = bytearray([255]) * (512 * BANK)
        data[510 * BANK + 8] = 1
        self.rom.write_bytes(data)
        data[510 * BANK + 8] = 255
        data[-1] = 42
        self.dump.write_bytes(data)
        r = cart_check(self.rom, self.dump, 64)
        self.assertEqual(r["reserve"]["non_fill_banks"], [510])
        self.assertEqual(r["readback"]["different_banks"], [510, 511])
        self.assertEqual(r["readback"]["first_offset"], 510 * BANK + 8)

    def test_self_comparison(self):
        with self.assertRaises(ValueError):
            cart_check(self.rom, self.rom)


class RouteTests(unittest.TestCase):
    def test_y_selection_and_sprite_size(self):
        oam = bytes([16, 0, 0, 0] * 10 + [24, 0, 0, 0] + [0, 0, 0, 0] * 29)
        self.assertEqual(line_peak(oam, 0x82), (10, 0))
        self.assertEqual(line_peak(oam, 0x86), (11, 8))
        self.assertEqual(line_peak(oam, 0x80), (0, None))
        self.assertEqual(line_peak(bytes([9, 0, 0, 0, 160, 0, 0, 0]), 0x82), (1, 0))

    def test_hold_across_steps_and_line_failure(self):
        p = Mock()
        p.memory = bytearray(65536)
        p.memory[0xFF40] = 0x82
        p.memory[0xFE00 : 0xFE00 + 44 : 4] = bytes([17]) * 11
        r = _play(
            p,
            {
                "name": "test",
                "max_line": 10,
                "steps": [
                    {"frames": 1, "keys": ["a"]},
                    {"frames": 2, "keys": ["a", "left"]},
                    {"frames": 1, "keys": ["left"]},
                ],
            },
            None,
            1,
        )
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["over_limit_frames"], 4)
        self.assertEqual(r["oam_peak"], {"count": 11, "frame": 1, "line": 1})
        self.assertEqual(p.button_press.call_count, 2)
        p.button_release.assert_called_once_with("a")

    def test_visual_window_failures(self):
        p = Mock()
        p.screen.image = Image.new("RGB", (160, 144))
        watch = Watch(
            {"max_unchanged": 1, "first_change_by": 2, "sequence_sha256": "0" * 64},
            p,
            20,
            None,
        )
        watch.sample(p, 21)
        watch.sample(p, 22)
        p.screen.image.putpixel((1, 1), (255, 255, 255))
        watch.sample(p, 23)
        report = watch.result(23)
        self.assertEqual(len(report["errors"]), 3)
        self.assertEqual(report["first_change_after"], 3)
        self.assertEqual(report["longest_unchanged"], 2)
        frozen = Watch({"stable": True}, p, 23, None)
        p.screen.image.putpixel((1, 1), (0, 0, 0))
        frozen.sample(p, 24)
        self.assertTrue(frozen.result(24)["errors"])

    def test_invalid_plans(self):
        valid = {"name": "x", "steps": [{"frames": 1, "check": {}}]}
        for plan in [
            [],
            {},
            [valid, valid],
            [{**valid, "max_line": 11}],
            [{**valid, "steps": [{"frames": 2}]}],
        ]:
            with self.assertRaises(ValueError):
                validate(plan)
        for item in [
            {"watch": {"stable": True, "max_unchanged": 1}},
            {"watch": {"first_change_by": 2}},
            {"watch": {"audio": "loud"}},
            {"frames": True},
            {"frames": 0},
            {"keys": ["a", "a"]},
            {"keys": ["A"]},
            {"check": {"region": [159, 0, 2, 1]}},
            {"check": {"memory": {"0xc000": 256}}},
            {"check": {"rgb_sha256": "abc"}},
            {"check": {"rgb_sha256": 10**63}},
            {"check": {"typo": 1}},
        ]:
            with self.assertRaises(ValueError):
                validate([{"name": "x", "steps": [{"frames": 1, "check": {}, **item}]}])

    def test_particle_motion_cannot_hide_stalled_scroll(self):
        p = Mock()
        p.screen.image = Image.new("RGB", (160, 144))
        p.screen.tilemap_position_list = [[254, 0]]
        spec = {"max_unchanged": 0, "scroll_x": {"line": 0, "delta": 2}}
        watch = Watch(spec, p, 10, None)
        for frame in (11, 12):
            p.screen.tilemap_position_list[0][0] = 0
            p.screen.image.putpixel((frame, 1), (255, 255, 255))
            watch.sample(p, frame)
        result = watch.result(12)
        self.assertEqual(result["changed_frames"], 2)
        self.assertEqual(
            result["scroll_x"]["first_mismatch"], {"frame": 12, "actual": 0}
        )
        self.assertEqual(len(result["errors"]), 1)
        for invalid in ({}, {"line": 144, "delta": 1}, {"line": 0, "delta": True}):
            with self.assertRaises(ValueError):
                validate(
                    [
                        {
                            "name": "scroll",
                            "steps": [{"frames": 1, "watch": {"scroll_x": invalid}}],
                        }
                    ]
                )
