"""Optional local stdout benchmark. Install tiktoken separately for this test."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from importlib.metadata import version
from pathlib import Path

import tiktoken
from paired import PLAN, fixture

from gbc_agent_devkit.reporting import render


def measure(root):
    os.chdir(root)
    enc = tiktoken.get_encoding("o200k_base")
    rows = []

    def case(name, cmd, *args, exit_code=0):
        proc = subprocess.run(["gbc-agent", cmd, *args], text=True, capture_output=True)
        assert proc.returncode == exit_code, (name, proc.returncode)
        r = json.loads(proc.stdout)
        assert proc.stdout == render(cmd, r, False) + "\n"
        # One decision and one set of paths for all three output formats.
        compact = json.dumps(r, separators=(",", ":")) + "\n"
        small = render(cmd, r, True) + "\n"
        view = json.loads(small)
        for key in (
            "status",
            "schema_version",
            "code",
            "first_failure",
            "passed",
            "failed",
            "captured",
            "frames",
            "approved_digest_match",
            "findings",
        ):
            if key in r:
                assert view[key] == r[key], (name, key)
        for key in ("errors", "warnings", "required_routes"):
            assert view.get(key) == r.get(key) or not (r.get(key) or view.get(key))
        if view.get("report"):
            detail = json.loads(Path(view["report"]).read_text())
            assert detail["status"] == r["status"]
        if name == "qa-pair-regression":
            assert view["first_diff"]["oam"]["frame"] == 167
            assert view["first_diff"]["rgb"]["frame"] == 168
        counts = [len(enc.encode_ordinary(s)) for s in (proc.stdout, compact, small)]
        rows.append(
            dict(
                case=name,
                status=r["status"],
                exit_code=exit_code,
                default=counts[0],
                minified=counts[1],
                brief=counts[2],
            )
        )

    ref = fixture(root, "ref", 512)
    ok = fixture(root, "ok", 256)
    bad = fixture(
        root, "err", 256, ("move_sprite(0,x,y)", "move_sprite(0,x==95?96:x,y)")
    )
    case("build", "build", "--project", "ok")
    case("inspect", "inspect", ok)
    case(
        "capture",
        "test",
        ok,
        "--frames",
        "222",
        "--inputs",
        "none:150,right:30,none:6,left:30,none:6",
    )
    case("qa-single", "qa", ok, PLAN, "--require-assertions")
    args = ("--compare", ref, "--require-assertions")
    case("qa-pair", "qa", ok, PLAN, *args)
    routes = []
    for n in (6, 12, 18, 24, 30, 36):
        route = json.loads(PLAN.read_text())[0]
        route["name"] = f"right {n} and return"
        route["steps"][1]["frames"] = route["steps"][3]["frames"] = n
        route["steps"][2]["check"]["memory"] = {"_player_x": 80 + n, "0xfe01": 80 + n}
        routes.append(route)
    Path("six.json").write_text(json.dumps(routes))
    case("qa-pair-six", "qa", ok, "six.json", *args)
    case("qa-pair-regression", "qa", bad, PLAN, *args, exit_code=1)
    case("budget-pair", "budget", ok, "--compare", ref, "--reserve-kib", "64")
    case("budget-over", "budget", ok, "--max", "ROM_0=0", exit_code=1)
    shutil.copyfile(ok, "dump.gbc")
    with zipfile.ZipFile("release.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(ok, "game.gbc")
    case(
        "cart-release",
        "cart-check",
        ok,
        "--expected-sha256",
        hashlib.sha256(ok.read_bytes()).hexdigest(),
        "--release",
        "release.zip",
        "--member",
        "game.gbc",
        "--readback",
        "dump.gbc",
    )
    Path("Makefile").write_text(
        "all:\n\t@echo 'fixture.c:98: error 20: diagnostic' >&2\n\t@false\n"
    )
    case("build-error", "build", exit_code=2)
    total = {k: sum(r[k] for r in rows) for k in ("default", "minified", "brief")}
    for r in [*rows, total]:
        for k in ("default", "minified"):
            r[f"saved_vs_{k}_pct"] = round(100 * (1 - r["brief"] / r[k]), 1)
    return dict(
        scope="CLI stdout including final newline, one execution per case",
        versions={p: version(p) for p in ("gbc-agent-devkit", "pyboy")},
        tokenizer="tiktoken " + version("tiktoken"),
        encoding=enc.name,
        rows=rows,
        total=total,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            print(json.dumps(measure(Path(tmp)), indent=2))
        finally:
            os.chdir(cwd)
