"""Real SameBoy backend smoke test, using an open CGB boot image."""

import json
import os
import tempfile
from pathlib import Path

from boundary import build
from paired import PLAN, run


def probe(root):
    run(root, "init", "Demo")
    run(root, "build", "--project", "Demo")
    cmd = ["verify-timing", "Demo/game.gbc", PLAN]
    keys = ["GBC_CGB_BOOT", "GBC_SAMEBOY"]
    if not all(os.getenv(key) for key in keys):
        assert run(root, *cmd, code=2)["status"] == "UNSUPPORTED"
        print("PASS: missing backend returns UNSUPPORTED. SKIP: optional SameBoy")
        return
    clean = run(root, *cmd, "--brief")
    assert clean["restricted_writes"] == 0 and clean["checkpoints"] == 3
    if clean["rgb_differences"]:
        assert clean["status"] == "CAPTURED"
        run(root, *cmd, "--strict-rgb", code=1)
    src = """
    void main(void) {
        volatile uint8_t *tile=(volatile uint8_t *)0x8000;
        volatile uint8_t *sprite=(volatile uint8_t *)0xfe00;
        DISPLAY_OFF;
        *tile=3; *sprite=3;
        DISPLAY_ON;
        while(1){ *tile=0; *sprite=0; }
    }"""
    bad = build(root, "bad", src)
    r = run(root, "verify-timing", bad, PLAN, "--brief", code=1)
    detail = json.loads((root / r["report"]).read_text())["routes"][0]["bus"]
    assert detail["oam"] > 0 and detail["vram"] > 0
    assert r["first_write"]["mode"] in (2, 3)
    assert r["first_write"]["frame"] > 0
    print(
        "PASS: SameBoy vs PyBoy",
        clean["checkpoints"],
        "checkpoints, RGB differences",
        clean["rgb_differences"],
        "layout differences",
        clean["layout_differences"],
        "restricted VRAM/OAM writes",
        detail["vram"],
        detail["oam"],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory() as tmp:
        probe(Path(tmp))
