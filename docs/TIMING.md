# Optional device-oriented tests

## SameBoy LCD write probe

Use a trusted local [SameBoy v1.0.2](https://github.com/LIJI32/SameBoy/releases/tag/v1.0.2) source tree and RGBDS 0.9.4. No commercial boot image is needed. This Linux recipe uses the open fast CGB boot ROM from SameBoy. Run in a DevKit source checkout. Set SB to the absolute SameBoy source directory with RGBDS on PATH.

```sh
make -C "$SB" CC=gcc CONF=release lib build/bin/BootROMs/cgb_boot_fast.bin
mkdir -p build
gcc -O2 -I"$SB/Core" scripts/sameboy-probe.c "$SB/build/lib/libsameboy.a" -lm -o build/sameboy-probe
export GBC_SAMEBOY="$PWD/build/sameboy-probe"
export GBC_CGB_BOOT="$SB/build/bin/BootROMs/cgb_boot_fast.bin"
python tests/second_emulator.py
gbc-agent verify-timing game.gbc routes.json --brief
```

The explicit helper path runs native code. Only use a helper you trust. Keep binaries, generated images and private game evidence out of source control. Missing optional files return UNSUPPORTED with exit 2. A probe failure also returns nonzero. The ordinary QA command remains independent of this setup.

- This secondary run consumes the route buttons, durations and checkpoint regions. Run normal QA separately for assertions, saves, counters and audio. The probe uses a clean boot per route. Supply at least one checkpoint per route and at most 512 total. Allow both machines to boot before issuing input.
- After the boot ROM unmaps, SameBoy's write callback observes attempts at 8000–9FFF in LCD mode 3 and FE00–FE9F in modes 2 or 3 while the display is enabled. These fail the probe with exit 1 and include the first frame, address, mode and LY. This is a STAT-based warning about access windows. It cannot determine all edge-cycle effects, DMA behavior, STAT races or hardware compatibility.
- At the same numbered frames, PyBoy and SameBoy (CGB E, color correction disabled) capture raw RGB. Differences give CAPTURED unless --strict-rgb requests failure. The report records the first pair of differing images and their difference per route. Layout comparison labels colors by first occurrence in each crop, ignoring a one-to-one palette substitution. It cannot certify color accuracy. Startup timing and color conversion differ. Review the first divergence before diagnosing a fault. There is no automatic frame shifting.
- Reports include hashes of the ROM, plan, helper and boot image. A passing probe covers only the observations above. Verify critical behavior on a physical device.

## Driver channel state

The optional case in [tests/runtime.py](../tests/runtime.py) checks the mute mask of an actual hUGEDriver object before, during and after reserving channel 2. A broken version leaves the channel muted and must fail. It needs no song data and measures no sound quality.

Tested with [hUGEDriver](https://github.com/SuperDisk/hUGEDriver/tree/d6863d29472e1e2fa75e75c3c826cda7e70b0c8e) and RGBDS 0.7.0 for the driver's object converter. The newer RGBDS object revisions used for the SameBoy build are incompatible with this converter. Set DRIVER to the absolute driver source directory and RGBASM07 to the matching assembler executable.

```sh
mkdir -p build
export HUGE_INCLUDE="$DRIVER/include"
export HUGE_OBJECT="$PWD/build/driver.o"
(
  cd "$DRIVER" || exit 1
  "$RGBASM07" -DGBDK -o "$HUGE_OBJECT.obj" hUGEDriver.asm &&
  python tools/rgb2sdas.py -b 0 -o "$HUGE_OBJECT" "$HUGE_OBJECT.obj"
)
python tests/runtime.py
```

The tests skip a missing optional driver and report the skip. The DevKit ships no emulator or driver binaries.
