"""Optional muted-channel driver test, plus default timing and route checks."""

import json
import os
import tempfile
from pathlib import Path

from boundary import build
from paired import run


def cadence_test(root):
    src = """
    volatile uint16_t logic_tick, blanks;
    volatile uint8_t paused, scanline;
    void count(void) NONBANKED { ++blanks; }
    void main(void) {
        uint8_t phase=0;
        CRITICAL {add_VBL(count);}
        logic_tick=65500;
        while(1){
            paused=(joypad()&J_START)!=0 || ((joypad()&J_B) && (phase&4));
            ++phase;
            if(!paused && (COND)) ++logic_tick;
            scanline=LY_REG;
            vsync();
        }
    }
    """
    fast = build(root, "fast", src.replace("COND", "1"))
    slow = build(root, "slow", src.replace("COND", "phase&1"))
    spec = dict(
        symbol="_logic_tick",
        type="u16_le",
        vblank="_blanks",
        pause="_paused",
        ly="_scanline",
    )
    step = dict(frames=40, watch=dict(cadence=spec))
    plan = root / "runtime.json"

    def write():
        plan.write_text(
            json.dumps(
                [
                    dict(name="normal", steps=[dict(frames=150), step]),
                    dict(
                        name="menu",
                        steps=[
                            dict(frames=150, keys=["start"]),
                            dict(step, keys=["start"]),
                        ],
                    ),
                ]
            )
        )

    write()
    args = [plan, "--route", "normal", "--require-assertions", "--brief"]
    r = run(root, "qa", slow, *args, "--compare", fast, code=1)
    assert not any(r["diff_frames"].values())
    assert (
        r["cadence"]["baseline"]["updates"] == 40
        and r["cadence"]["candidate"]["updates"] == 20
    )
    assert r["cadence"]["delta"]["missed_updates"] == 20
    details = json.loads((root / r["report"]).read_text())["routes"][0]["watches"][0][
        "cadence"
    ]
    assert details["first_missed_frame"] in (151, 152) and details["vblank_ticks"] == 40
    assert 0 <= details["max_sampled_ly"] <= 153
    assert (
        run(root, "qa", fast, *args, "--require-route", "menu", code=1)[
            "required_routes"
        ]["menu"]
        == "NOT_RUN"
    )
    run(root, "qa", fast, plan, "--route", "unknown", code=2)
    run(root, "qa", fast, plan, "--route", "menu", code=1)
    spec["expected_interval"] = 2
    write()
    run(root, "qa", slow, *args)
    plan.write_text(
        json.dumps(
            [
                dict(
                    name="normal",
                    steps=[dict(frames=150), dict(step, keys=["b"]), step],
                )
            ]
        )
    )
    r = run(root, "qa", fast, *args)
    assert 18 <= r["cadence"]["candidate"]["paused_frames"] <= 22
    print(
        "PASS: paired counters 40 vs 20, VBlank, sampled LY, intentional half rate, pauses, coverage"
    )


def save_pair(root):
    # Equivalent state in two incompatible offsets and SRAM sizes.
    src = """
    volatile uint8_t observed;
    void main(void) {
        ENABLE_RAM;
        observed=*(volatile uint8_t *)SLOT;
        *(volatile uint8_t *)SLOT=0;
        while(1) vsync();
    }"""
    old = build(root, "old", src.replace("SLOT", "0xa000"), "-Wm-yt0x1B -Wm-ya1")
    new = build(root, "new", src.replace("SLOT", "0xa008"), "-Wm-yt0x1B -Wm-ya4")
    a, b = root / "old.sav", root / "new.sav"
    a.write_bytes(bytes([42]) + bytes(8191))
    b.write_bytes(bytes(8) + bytes([42]) + bytes(32759))
    original = (a.read_bytes(), b.read_bytes())
    plan = root / "saves.json"
    plan.write_text(
        json.dumps(
            [
                dict(
                    name=str(i),
                    steps=[dict(frames=150, check=dict(memory={"_observed": 42}))],
                )
                for i in range(2)
            ]
        )
    )
    args = ("qa", new, plan, "--compare", old, "--save", b, "--brief")
    run(root, *args, code=2)
    r = run(root, *args, "--baseline-save", a)
    assert (
        r["separate_saves"]
        and r["passed"] == 2
        and original == (a.read_bytes(), b.read_bytes())
    )
    b.write_bytes(bytes(32768))
    assert run(root, *args, "--baseline-save", a, code=1)["diff_frames"]["memory"] == 2
    print("PASS: separate 8 and 32 KiB SRAM layouts, repeated boots and lost state")


def driver(root):
    # Use only the driver state API. No music or sample bank is needed.
    src = """
    #include <hUGEDriver.h>
    void main(void) {
        hUGE_mute_mask=0;
        while(1) {
            if(joypad() & J_A) hUGE_mute_channel(HT_CH2,HT_CH_MUTE);
            RELEASE
            vsync();
        }
    }
    """
    import shutil

    for restore in (True, False):
        name = "restore" if restore else "stuck"
        game = root / name
        game.mkdir()
        shutil.copyfile(os.environ["HUGE_OBJECT"], game / "driver.o")
        shutil.copyfile(
            Path(os.environ["HUGE_INCLUDE"]) / "hUGEDriver.h", game / "hUGEDriver.h"
        )
        (game / "main.c").write_text(
            src.replace(
                "RELEASE",
                "else hUGE_mute_channel(HT_CH2,HT_CH_PLAY);" if restore else "",
            )
        )
        (game / "Makefile").write_text(
            'all:\n\t"$(GBDK_HOME)/bin/lcc" -I. -Wl-m -Wl-j -Wm-yS -Wm-yC -o game.gbc main.c driver.o\n'
        )
        run(root, "build", "--project", name)
        plan = [
            dict(
                name="channel",
                steps=[
                    dict(frames=n, keys=k, check={"memory": {"_hUGE_mute_mask": val}})
                    for n, k, val in [(150, [], 0), (10, ["a"], 2), (10, [], 0)]
                ],
            )
        ]
        (game / "driver.json").write_text(json.dumps(plan))
        r = run(
            game,
            "qa",
            "game.gbc",
            "driver.json",
            "--require-assertions",
            "--brief",
            code=0 if restore else 1,
        )
        if not restore:
            assert "Frame 170" in r["first_failure"]["reason"]
    print("PASS: hUGEDriver channel 2 mute mask 0/2/0 and stuck-channel regression")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cadence_test(root)
        save_pair(root)
        if os.getenv("HUGE_OBJECT"):
            driver(root)
        else:
            print("SKIP: optional hUGEDriver")
