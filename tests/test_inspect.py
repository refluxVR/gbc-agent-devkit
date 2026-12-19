import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from devkit import inspect


class HeaderTests(unittest.TestCase):
    def test_short(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.gbc"
            p.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                inspect(p)

    def test_header(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.gbc"
            b = bytearray(32768)
            b[0x143] = 0x80
            b[0x14D] = (-sum(b[0x134:0x14D]) - 25) & 255
            p.write_bytes(b)
            r = inspect(p)
            self.assertEqual(
                r["errors"], ["Nintendo boot logo mismatch", "Global checksum mismatch"]
            )
            self.assertEqual(r["bytes"], 32768)


if __name__ == "__main__":
    unittest.main()
