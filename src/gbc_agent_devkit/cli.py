"""Command line for GBC builds, budgets and automated checks."""

import argparse
import pathlib
import re
import shutil
import subprocess
import sys
from importlib import resources

from . import __version__
from .build import budget, build, gbdk
from .reporting import classify, render


def _template_root():
    return resources.files("gbc_agent_devkit").joinpath("templates")


def _copy_resource_tree(src, dst):
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        target = dst / item.name
        if item.is_dir():
            _copy_resource_tree(item, target)
        else:
            target.write_bytes(item.read_bytes())


def init_project(name, destination, template="basic"):
    if template not in ("basic", "empty", "render"):
        raise SystemExit(f"Unknown template: {template}")
    if not name.strip() or name in (".", "..") or "/" in name or chr(92) in name:
        raise ValueError("Use a single project name")
    dest = pathlib.Path(destination).expanduser().resolve() / name
    if dest.is_symlink():
        raise ValueError("Refusing a symlink destination")
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("Refusing to overwrite non-empty directory")
    dest.mkdir(parents=True, exist_ok=True)
    base = _template_root()
    _copy_resource_tree(base.joinpath("project"), dest)
    if template != "empty":
        _copy_resource_tree(base.joinpath(template), dest)
    for file in dest.rglob("*"):
        if file.is_file() and file.suffix.lower() in (".md", ".txt"):
            file.write_text(file.read_text().replace("{{PROJECT_NAME}}", name))
    (dest / ".gitignore").write_text(
        ".env\n.env.*\n!.env.example\n*.pem\n*.key\n.venv/\n__pycache__/\n*.o\n*.gb\n*.gbc\n*.sym\n*.map\n*.noi\n*.build.json\n*.sav\n*.ram\n*.ihx\n*.cdb\nPROJECT_STATE.md\nHANDOFF.md\nartifacts/\nbuild/\n.DS_Store\n"
    )
    return dest


def doctor():
    from importlib import metadata

    tools = {name: bool(shutil.which(name)) for name in ("git", "make")}
    tools.update(
        {name: (gbdk() / "bin" / name).is_file() for name in ("lcc", "romusage")}
    )
    try:
        import pyboy

        emulator = metadata.version("pyboy") if pyboy.PyBoy else None
    except (ImportError, metadata.PackageNotFoundError, OSError):
        emulator = None
    return dict(
        tools=tools, pyboy=emulator, errors=[k for k, v in tools.items() if not v]
    )


def limits(values):
    result = {}
    for value in values:
        match = re.fullmatch(r"([A-Za-z0-9_]+)=(\d{1,3})", value)
        if not match or int(match[2]) > 100 or match[1] in result:
            raise ValueError("Use unique REGION=PERCENT limits in 0..100")
        result[match[1]] = int(match[2])
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="gbc-agent", description="Build and verify Game Boy Color ROMs"
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument(
        "--brief", action="store_true", help="Compact JSON with local evidence"
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("init")
    x.add_argument("name")
    x.add_argument("--destination", default=".")
    x.add_argument("--template", choices=("basic", "empty", "render"), default="basic")
    sub.add_parser("doctor")
    x = sub.add_parser("build", help="Run make -B and bind fresh outputs")
    x.add_argument("--project", default=".")
    x.add_argument("--rom", default="game.gbc")
    x = sub.add_parser("budget")
    x.add_argument("source", help="Built ROM or linker map")
    x.add_argument("--compare", metavar="BASELINE")
    x.add_argument("--packing", metavar="JSON")
    x.add_argument("--baseline-packing", metavar="JSON")
    x.add_argument(
        "--max-rom-kib", type=int, help="Fail if the candidate ROM exceeds this size"
    )
    x.add_argument("--reserve-kib", type=int, default=0)
    x.add_argument("--fill", type=lambda n: int(n, 0), default=255)
    x.add_argument(
        "--max", dest="limits", action="append", default=[], metavar="REGION=PCT"
    )
    x = sub.add_parser("inspect")
    x.add_argument("rom")
    x = sub.add_parser("test", help="Capture a smoke test")
    x.add_argument("rom")
    x.add_argument("--frames", type=int, default=600)
    x.add_argument("--output", default="artifacts")
    x.add_argument("--inputs", default="")
    x = sub.add_parser(
        "scene-budget", help="Check simultaneous physical tile and palette allocations"
    )
    x.add_argument("plan")
    x = sub.add_parser("assets")
    x.add_argument("png")
    mode = x.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out")
    mode.add_argument(
        "--png2asset", metavar="OUT", help="Convert with GBDK into a new directory"
    )
    x.add_argument("--frame", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"))
    x.add_argument("--sprite-height", choices=(8, 16), type=int)
    mode.add_argument(
        "--audit", action="store_true", help="Check the sheet without writing files"
    )
    x.add_argument("--kind", choices=["bg", "obj"], default="bg")
    x.add_argument("--name", default="art")
    x.add_argument("--no-flips", action="store_true")
    x.add_argument("--budget", type=int, default=256)
    x = sub.add_parser("bootstrap")
    x.add_argument("--project", default=".")
    x.add_argument(
        "--platform",
        choices=[
            "generic",
            "antigravity",
            "cursor",
            "claude",
            "grok",
            "codex",
        ],
        default="generic",
    )
    x.add_argument("--revision")
    x.add_argument(
        "--update", action="store_true", help="Replace an unchanged generated pin"
    )
    opts = x.add_mutually_exclusive_group()
    opts.add_argument("--dry-run", action="store_true")
    opts.add_argument("--setup", action="store_true")
    sub.add_parser("verify")
    x = sub.add_parser("cart-check", help="Check a ROM, reserved tail and offline dump")
    x.add_argument("rom")
    x.add_argument("--readback")
    x.add_argument("--release", help="Independent release ROM or ZIP")
    x.add_argument("--member", help="Exact ROM path inside the ZIP")
    x.add_argument("--expected-sha256", help="Digest of the previously approved ROM")
    x.add_argument(
        "--max-rom-kib", type=int, help="Fail if the candidate ROM exceeds this size"
    )
    x.add_argument("--reserve-kib", type=int, default=0)
    x.add_argument("--fill", type=lambda n: int(n, 0), default=255)
    x = sub.add_parser(
        "verify-timing",
        help="Optional SameBoy LCD write probe and PyBoy checkpoint comparison",
    )
    x.add_argument("rom")
    x.add_argument("plan")
    x.add_argument("--strict-rgb", action="store_true")
    x = sub.add_parser("qa", help="Replay a JSON suite of PyBoy routes")
    x.add_argument("rom")
    x.add_argument("plan")
    x.add_argument(
        "--compare",
        metavar="BASELINE",
        help="Replay both ROMs and compare every RGB and OAM frame",
    )
    x.add_argument("--output", default="artifacts")
    x.add_argument(
        "--require-assertions",
        action="store_true",
        help="Fail on any capture-only route",
    )
    x.add_argument(
        "--require-route",
        action="append",
        default=[],
        metavar="NAME",
        help="Require a named route to pass",
    )
    x.add_argument(
        "--route",
        action="append",
        default=[],
        help="Only replay this named route (repeatable)",
    )
    x.add_argument(
        "--baseline-save", help="Separate SRAM fixture for --compare with --save"
    )
    x.add_argument("--save", help="Existing raw battery SRAM fixture")
    x = sub.add_parser(
        "privacy-check", help="Scan Git identities, index and outgoing history offline"
    )
    x.add_argument("--project", default=".")
    mode = x.add_mutually_exclusive_group()
    mode.add_argument(
        "--staged", action="store_true", help="Only effective identity and index"
    )
    mode.add_argument("--base", help="Limit committed history to BASE..HEAD")
    x.add_argument(
        "--install-hooks", action="store_true", help="Install local Git guards"
    )
    for child in sub.choices.values():
        child.add_argument(
            "--brief",
            action="store_true",
            default=argparse.SUPPRESS,
            help="Compact JSON with local evidence",
        )
    a = ap.parse_args(argv)
    try:
        result = dispatch(a)
        if a.cmd == "bootstrap" and a.setup:
            proc = subprocess.run(
                ["bash", "scripts/gbc.sh", "setup"],
                cwd=a.project,
                stdout=sys.stderr,
                check=False,
            )
            result["setup"] = "FAIL" if proc.returncode else "PASS"
            if proc.returncode:
                result["errors"] = ["Project setup failed"]
    except (
        ValueError,
        OSError,
        ImportError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        message = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        if a.cmd == "privacy-check":
            message = "Privacy inspection incomplete. Check Git data, permissions and existing hooks."
        if isinstance(exc, ImportError):
            message = "Missing dependency. Install the required extra for this command."
        result = dict(
            status="UNSUPPORTED"
            if isinstance(exc, (ImportError, NotImplementedError))
            else "ERROR",
            errors=[str(exc) if isinstance(exc, NotImplementedError) else message],
        )
    result.setdefault(
        "status",
        "FAIL" if result.get("errors") or result.get("ok") is False else "PASS",
    )
    result.update(schema_version=1, devkit=__version__)
    classify(a.cmd, result)
    try:
        text = render(a.cmd, result, a.brief)
    except (ValueError, OSError):
        print('{"status":"ERROR","code":"REPORT_WRITE_ERROR","schema_version":1}')
        return 2
    print(text, flush=True)
    if result["status"] in ("ERROR", "UNSUPPORTED"):
        return 2
    if result["status"] == "FAIL":
        return 1
    return 0


def dispatch(a):
    if a.cmd == "privacy-check":
        from .privacy import ScanError, check

        try:
            return check(a.project, staged=a.staged, base=a.base, hooks=a.install_hooks)
        except ScanError as exc:
            raise ValueError("Privacy check incomplete") from exc
    if a.cmd == "doctor":
        return doctor()
    if a.cmd == "init":
        init_project(a.name, a.destination, a.template)
        return dict(template=a.template)
    if a.cmd == "build":
        return build(a.project, a.rom)
    if a.cmd == "budget":
        return budget(
            a.source,
            limits(a.limits),
            compare=a.compare,
            reserve_kib=a.reserve_kib,
            fill=a.fill,
            max_rom_kib=a.max_rom_kib,
            packing=a.packing,
            baseline_packing=a.baseline_packing,
        )
    if a.cmd == "inspect":
        from .devkit import inspect

        return inspect(a.rom)
    if a.cmd == "test":
        from .devkit import test

        return test(a.rom, a.frames, a.output, a.inputs)
    if a.cmd == "cart-check":
        from .cartridge import cart_check

        return cart_check(
            a.rom,
            a.readback,
            a.reserve_kib,
            a.fill,
            max_rom_kib=a.max_rom_kib,
            release=a.release,
            member=a.member,
            expected_sha256=a.expected_sha256,
        )
    if a.cmd == "verify-timing":
        from .timing import verify_timing

        return verify_timing(a.rom, a.plan, a.strict_rgb)
    if a.cmd == "qa":
        from .qa import run_suite

        return run_suite(
            a.rom,
            a.plan,
            a.output,
            a.save,
            require_assertions=a.require_assertions,
            required=a.require_route,
            selected=a.route,
            baseline_save=a.baseline_save,
            compare=a.compare,
        )
    if a.cmd == "verify":
        from .bootstrap import verify

        return verify()
    if a.cmd == "bootstrap":
        from .bootstrap import bootstrap

        return bootstrap(a.project, a.platform, a.revision, a.dry_run, a.update)
    if a.cmd == "scene-budget":
        from .sheets import scene

        return scene(a.plan)
    if a.cmd == "assets":
        if a.png2asset is not None:
            from .sheets import convert

            return convert(
                a.png,
                a.png2asset,
                a.kind,
                a.name,
                a.budget,
                not a.no_flips,
                a.frame,
                a.sprite_height,
            )
        if a.frame or a.sprite_height:
            raise ValueError("Sprite frame options require --png2asset")
        from .assets import audit, export

        if a.audit:
            return audit(a.png, a.kind, not a.no_flips, a.budget, a.name)

        return export(a.png, a.out, a.kind, not a.no_flips, a.budget, a.name)
    raise ValueError("Unknown command")


if __name__ == "__main__":
    raise SystemExit(main())
