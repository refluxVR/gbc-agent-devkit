import hashlib
import pathlib


def inspect(path):
    return inspect_bytes(pathlib.Path(path).read_bytes())


def inspect_bytes(b):
    if len(b) < 0x150:
        raise ValueError("ROM too short")
    c = 0
    for x in b[0x134:0x14D]:
        c = (c - x - 1) & 255
    sizes = {
        **{i: 32768 << i for i in range(9)},
        0x52: 72 * 16384,
        0x53: 80 * 16384,
        0x54: 96 * 16384,
    }
    expected = sizes.get(b[0x148])
    errors = []
    if expected != len(b):
        errors.append("ROM size mismatch or unknown size code")
    if c != b[0x14D]:
        errors.append("Header checksum mismatch")
    if b[0x143] not in (0x80, 0xC0):
        errors.append("Not marked CGB compatible")
    logo = bytes.fromhex(
        "CEED6666CC0D000B03730083000C000D0008111F8889000EDCCC6EE6DDDDD999BBBB67636E0EECCCDDDC999FBBB9333E"
    )
    if b[0x104:0x134] != logo:
        errors.append("Nintendo boot logo mismatch")
    valid = ((sum(b) - b[0x14E] - b[0x14F]) & 65535) == int.from_bytes(
        b[0x14E:0x150], "big"
    )
    if not valid:
        errors.append("Global checksum mismatch")
    return dict(
        bytes=len(b),
        sha256=hashlib.sha256(b).hexdigest(),
        cgb_flag=hex(b[0x143]),
        mapper=hex(b[0x147]),
        ram_code=hex(b[0x149]),
        global_checksum_ok=valid,
        errors=errors,
    )


def test(path, frames=600, output="artifacts", inputs=""):
    from pyboy import PyBoy

    if not 1 <= frames <= 36000:
        raise ValueError("frames out of range")
    trace = []
    for item in filter(None, inputs.split(",")):
        key, n = item.split(":")
        n = int(n)
        if (
            key
            not in ("none", "up", "down", "left", "right", "a", "b", "start", "select")
            or n < 1
        ):
            raise ValueError("Invalid input trace")
        trace.append((key, n))
    if sum(n for _, n in trace) > frames:
        raise ValueError("Trace exceeds frame budget")
    import shutil
    import tempfile

    root = pathlib.Path(output)
    root.mkdir(parents=True, exist_ok=True)
    out = root / pathlib.Path(tempfile.mkdtemp(prefix="test-", dir=root)).name

    with tempfile.TemporaryDirectory() as tmp:
        rom = pathlib.Path(tmp) / "test.gbc"
        shutil.copyfile(path, rom)
        p = PyBoy(str(rom), window="null", sound_emulated=False)
        p.set_emulation_speed(0)
        elapsed = 0
        shots = []
        try:
            for key, n in trace + [("none", frames - sum(n for _, n in trace))]:
                if not n:
                    continue
                if key != "none":
                    p.button_press(key)
                if not p.tick(n, render=True):
                    raise RuntimeError("Emulator stopped early")
                elapsed += n
                if key != "none":
                    p.button_release(key)
                shot = out / f"frame-{elapsed:06}.png"
                p.screen.image.save(shot)
                shots.append(str(shot))
        finally:
            p.stop(save=False)
    return dict(
        status="CAPTURED",
        frames=elapsed,
        screenshots=shots,
        scope="smoke test only; no gameplay assertions",
    )
