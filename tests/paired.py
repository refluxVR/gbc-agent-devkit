"""Compile independent ROMs and exercise CLI comparisons. No user games required."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

PLAN = Path(__file__).resolve().parents[1] / "docs/qa-symbols.json"


def run(root, *args, code=0):
    p = subprocess.run(["gbc-agent", *args], cwd=root, capture_output=True)
    assert p.returncode == code, (args, p.returncode, p.stdout, p.stderr)
    result = json.loads(p.stdout)
    assert result["schema_version"] == 1
    assert (result["status"] in ("PASS", "CAPTURED")) == (code == 0)
    if code:
        assert result["code"]
    return result


def fixture(root, name, banks, change=None, template="basic"):
    run(root, "init", name, "--template", template)
    game = root / name
    makefile = game / "Makefile"
    flags = "-Wm-yC" if template == "render" else "-Wm-yc"
    makefile.write_text(
        makefile.read_text().replace(flags, f"{flags} -Wm-yt0x19 -Wm-yo{banks}")
    )
    src = game / "src/main.c"
    if change:
        original = src.read_text()
        modified = original.replace(*change)
        assert original != modified
        src.write_text(modified)
    b = run(root, "build", "--project", name)
    assert b["rom_bytes"] == banks * 16384
    return game / "game.gbc"


def pair_test(root):
    baseline = fixture(root, "ref", 512)
    good = fixture(root, "ok", 256)
    bad = fixture(
        root, "err", 256, ("move_sprite(0,x,y)", "move_sprite(0,x==95?96:x,y)")
    )
    moved = fixture(
        root,
        "shift",
        256,
        (
            "volatile uint8_t player_x;",
            "volatile uint8_t pad[17]; volatile uint8_t player_x;",
        ),
    )
    state = fixture(root, "state", 256, ("player_x=x;", "player_x=x+1;"))
    args = (PLAN, "--compare", baseline, "--require-assertions")
    clean = run(root, "qa", good, *args)
    assert clean["passed"] == 1 and clean["frames"] == 222
    assert clean["comparison"][0]["first_frame"] is None
    moved_result = run(root, "qa", moved, *args)
    archived = json.loads((root / moved_result["report"]).read_text())
    assert archived["sym_sha256"] != archived["baseline"]["sym_sha256"]
    assert run(root, "qa", bad, PLAN)["passed"] == 1
    mismatch = run(root, "qa", bad, *args, code=1)
    c = mismatch["comparison"][0]
    assert c["oam"]["examples"] == [167, 203] and c["rgb"]["examples"] == [168, 204]
    assert c["oam"]["first"]["expected"] == 95 and c["oam"]["first"]["actual"] == 96
    assert c["memory"]["count"] == 0 and mismatch["code"] == "QA_DIFFERENCE"
    file = root / mismatch["report"]
    detail = json.loads(file.read_text())["routes"][0]["comparison"]
    assert set(detail["evidence"]) == {"166", "167", "168", "169"}
    with Image.open(file.parent / detail["rgb"]["first"]["image"]) as image:
        assert image.getbbox() == (87, 56, 96, 64)
    assert all(
        (file.parent / path).exists()
        for pair in detail["evidence"].values()
        for path in pair.values()
    )
    short = run(root, "qa", bad, *args, "--brief", code=1)
    assert short["first_diff"]["oam"] == c["oam"]["first"]
    assert short["diff_frames"] == {"oam": 2, "rgb": 2, "memory": 0}
    assert short["code"] == mismatch["code"] and short["failed"] == 1
    assert (root / short["report"]).is_file()
    assert str(root) not in json.dumps(short)
    # A wide range passes individually, but the actual state still differs.
    (root / "range.json").write_text(
        json.dumps(
            [
                {
                    "name": "state",
                    "steps": [
                        {
                            "frames": 150,
                            "check": {"memory": {"_player_x": {"gte": 80, "lt": 85}}},
                        }
                    ],
                }
            ]
        )
    )
    state_diff = run(root, "qa", state, "range.json", "--compare", good, code=1)[
        "comparison"
    ][0]
    assert state_diff["memory"]["first"] == {
        "frame": 150,
        "key": "_player_x",
        "expected": 80,
        "actual": 81,
    }
    assert state_diff["rgb"]["count"] == state_diff["oam"]["count"] == 0
    baseline_bad = run(root, "qa", good, PLAN, "--compare", state, "--brief", code=1)
    assert baseline_bad["first_failure"]["side"] == "baseline"
    assert (
        run(root, "qa", good, *args, "--require-route", "missing", "--brief", code=1)[
            "required_routes"
        ]["missing"]
        == "NOT_RUN"
    )
    # No hidden reuse of the other ROM's symbols.
    moved.with_suffix(".sym").write_text("00:C000 _player_x")
    assert (
        run(root, "qa", good, PLAN, "--compare", moved, "--brief", code=2)["code"]
        == "QA_ERROR"
    )
    print(
        "PASS: paired ROMs, state drift, baseline failure, shifted/stale symbols, OAM 167/203 and RGB 168/204"
    )
    storage_test(root, good, baseline)
    first = fixture(root, "large", 512, template="render")
    second = fixture(root, "small", 256, template="render")
    stress = run(
        root,
        "qa",
        second,
        PLAN.with_name("qa-render.json"),
        "--compare",
        first,
        "--require-assertions",
        "--brief",
    )
    assert (
        stress["frames"] == 5270
        and stress["passed"] == 1
        and not any(stress["diff_frames"].values())
    )
    print("PASS: 5270 frames of paired render and scroll checks at 8 and 4 MiB")


def storage_test(root, good, baseline):
    args = ("budget", good, "--compare", baseline, "--reserve-kib", "64")
    b = run(root, *args)
    assert b["delta"]["capacity_bytes"] == -4194304
    assert b["delta"]["linked_rom_bytes"] == 0 and b["delta"]["packing_bytes"] is None
    assert b["highest_used_bank"] == 0 and b["warnings"]
    short = run(root, *args, "--brief")
    assert (
        short["warnings"] == b["warnings"]
        and json.loads((root / short["report"]).read_text()) == b
    )
    assert (
        run(root, *args, "--max", "ROM_0=0", "--brief", code=1)["code"] == "BUDGET_FAIL"
    )
    for file, key, n in (("left.json", baseline, 512), ("right.json", good, 256)):
        (root / file).write_text(
            json.dumps(
                dict(
                    rom_sha256=hashlib.sha256(key.read_bytes()).hexdigest(),
                    tiles=n,
                    indices=8,
                    commands=16,
                    alignment=0,
                    decoder_buffer=128,
                )
            )
        )
    packed = run(
        root, *args, "--packing", "right.json", "--baseline-packing", "left.json"
    )
    assert packed["delta"]["packing_bytes"]["stored_bytes"] == -256
    assert packed["packing"]["stored_bytes"] == 280
    run(root, *args, "--packing", "left.json", code=2)
    source = good.read_bytes()
    approved = hashlib.sha256(source).hexdigest()
    readback = root / "readback.gbc"
    shutil.copyfile(good, readback)
    publish = root / "player.zip"
    with zipfile.ZipFile(publish, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("play/game.gbc", source)
        z.writestr("bad.gbc", source[:-1] + bytes([source[-1] ^ 1]))
    checks = (
        "cart-check",
        good,
        "--release",
        publish,
        "--readback",
        readback,
        "--expected-sha256",
        approved,
    )
    success = run(root, *checks, "--member", "play/game.gbc", "--brief")
    assert (
        success["release"] == success["readback"] == "PASS"
        and success["approved_digest_match"]
    )
    changed = run(root, *checks, "--member", "bad.gbc", "--brief", code=1)
    assert (
        changed["release"]["first_offset"] == 4194303 and changed["readback"] == "PASS"
    )
    assert (
        run(root, "cart-check", good, "--expected-sha256", "0" * 64, code=1)[
            "approved_digest_match"
        ]
        is False
    )
    run(root, *checks, "--member", "absent", code=2)
    readback.write_bytes(source[:1] + b"\x01" + source[2:])
    changed = run(root, *checks, "--member", "play/game.gbc", code=1)
    assert (
        changed["readback"]["first_offset"] == 1
        and changed["release"]["first_offset"] is None
    )
    assert good.read_bytes() == source
    print(
        "PASS: capacity vs linked use, packing, reserve, independent archive/readback and digest gates"
    )


def compiler_test(root):
    f = root / "Makefile"
    f.write_text(
        "all:\n\t@echo 'fixture.c:98: error 20: sensitive-diagnostic' >&2\n\t@false\n"
    )
    r = run(root, "build", "--brief", code=2)
    assert r["code"] == "BUILD_FAILED" and "98" in r["errors"][0]
    assert "sensitive-diagnostic" not in json.dumps(r)
    assert "sensitive-diagnostic" in (root / r["log"]).read_text()
    if os.name == "posix":
        assert (root / r["log"]).parent.stat().st_mode & 0o077 == 0
    print("PASS: redacted compiler summary and local evidence")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory() as folder:
        pair_test(Path(folder))
        compiler_test(Path(folder))
