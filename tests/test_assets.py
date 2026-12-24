import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gbc_agent_devkit.assets import export


class Assets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.png = Path(tmp.name) / "a.png"
        self.out = self.png.parent / "export"

    def test_obj(self):
        im = Image.new("RGBA", (8, 8))
        im.putpixel((0, 0), (255, 0, 0, 255))
        im.save(self.png)
        export(self.png, self.out, "obj")
        self.assertEqual((self.out / "tiles.bin").read_bytes(), bytes([128] + [0] * 15))
        self.assertEqual((self.out / "pal.bin").read_bytes()[2:4], b"\x1f\0")
        with self.assertRaises(ValueError):
            export(self.png, self.out, "obj")

    def test_alpha(self):
        for a, k in [(0, "bg"), (128, "obj")]:
            Image.new("RGBA", (8, 8), (0, 0, 0, a)).save(self.png)
            with self.assertRaisesRegex(ValueError, "alpha"):
                export(self.png, self.out, k)

    def test_limits(self):
        for size, n, reason in [
            ((7, 8), 0, "PNG"),
            ((8, 8), 5, "opaque"),
            ((72, 8), 3, "palettes"),
        ]:
            im = Image.new("RGB", size)
            for i in range(size[0] // 8):
                for j in range(n):
                    im.putpixel((8 * i + j, 0), (8 * (j + 1), 8 * i, 0))
            im.save(self.png)
            with self.assertRaisesRegex(ValueError, reason):
                export(self.png, self.out)
            self.assertFalse(self.out.exists())

    def test_flip_budget(self):
        im = Image.new("RGB", (32, 8))
        for i in range(4):
            im.putpixel((8 * i + (i % 2) * 7, (i // 2) * 7), (0, 0, 255))
        im.save(self.png)
        with self.assertRaisesRegex(ValueError, "budget"):
            export(self.png, self.out, flips=False, budget=1)
        self.assertEqual(export(self.png, self.out, budget=1)["saved_bytes"], 48)
        self.assertEqual(list((self.out / "attr.bin").read_bytes()), [0, 32, 64, 96])

    def test_named_sheet(self):
        Image.new("RGB", (8, 8)).save(self.png)
        for invalid in ("", "3name", "x-y", "Macro", "x\n"):
            with self.assertRaises(ValueError):
                export(self.png, self.out, name=invalid)
        export(self.png, self.out, name="sky")
        header = (self.out / "art.h").read_text()
        for identifier in ("GBC_SKY_H", "sky_tiles", "sky_map", "SKY_PALETTES"):
            self.assertIn(identifier, header)
