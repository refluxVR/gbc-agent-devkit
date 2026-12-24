"""Bootstrap without importing any third-party dependencies."""

import io
import json
import os
import re
import subprocess
import tempfile
from contextlib import redirect_stdout
from importlib import metadata, resources
from pathlib import Path


def pinned_revision(value):
    if not value:
        source = Path(__file__).resolve().parents[2]
        if (source / ".git").exists() and (source / "src/gbc_agent_devkit").is_dir():
            if subprocess.check_output(
                ["git", "status", "--porcelain", "--", "src", "pyproject.toml"],
                cwd=source,
            ):
                raise ValueError(
                    "Uncommitted toolkit changes cannot be pinned. Install locally or specify a published --revision."
                )
            value = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=source, text=True
            ).strip()
        else:
            try:
                direct = metadata.distribution("gbc-agent-devkit").read_text(
                    "direct_url.json"
                )
                value = json.loads(direct or "{}").get("vcs_info", {}).get("commit_id")
            except metadata.PackageNotFoundError:
                pass
    if not re.fullmatch("[a-f0-9]{40}", value or ""):
        raise ValueError("Provide --revision with a full DevKit Git commit SHA")
    return value


def bootstrap(project, platform="generic", revision=None, dry_run=False, update=False):
    from .cli import init_project

    root = Path(project).resolve(strict=True)
    if not root.is_dir() or (root / "src/gbc_agent_devkit").exists():
        raise ValueError("Choose a game directory outside the toolkit")
    revision = pinned_revision(revision)
    cloud = resources.files("gbc_agent_devkit").joinpath("cloud")
    wrapper = cloud.joinpath("gbc.sh").read_text(encoding="utf8")
    launcher = "scripts/gbc.sh"
    files = {launcher: wrapper.replace("__REVISION__", revision)}
    if platform in ("antigravity", "codex", "claude", "grok"):
        folder = {"claude": ".claude", "grok": ".grok"}.get(platform, ".agents")
        files[f"{folder}/skills/gbc-development/SKILL.md"] = cloud.joinpath(
            "SKILL.md"
        ).read_text(encoding="utf8")
        if platform == "antigravity":
            files[".agents/environment.json"] = (
                json.dumps({"install": "bash scripts/gbc.sh setup"}, indent=2) + "\n"
            )
    elif platform == "cursor":
        files[".cursor/rules/gbc.mdc"] = (
            "---\ndescription: GBC development\nalwaysApply: true\n---\n"
            "Read AGENTS.md. Use bash scripts/gbc.sh for DevKit commands.\n"
        )
    elif platform != "generic":
        raise ValueError("Select one supported platform")
    files["AGENTS.md"] = (
        "# Game Boy Color development\n\n"
        "Use bash scripts/gbc.sh setup in a trusted checkout. Run the launcher with "
        "build, inspect, budget and qa as applicable. Protect local saves, test evidence "
        "and private notes. Check staged files and outgoing history with privacy-check.\n"
    )
    # Treat existing build inputs as one unit. Never graft sample code onto a game.
    if not any(
        p.name.lower()
        not in {
            ".git",
            ".github",
            ".gitignore",
            "readme",
            "readme.md",
            "license",
            "license.md",
            "license.txt",
            ".ds_store",
            ".gitattributes",
        }
        for p in root.iterdir()
    ):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()):
            tmp = init_project("Game", d)
            for path in ("Makefile", "src/main.c", ".gitignore"):
                files[path] = (tmp / path).read_text(encoding="utf8")
    replacement = None
    pending = []
    preserved = []
    for name, body in files.items():
        target = root / name
        for part in target.relative_to(root).parents:
            parent = root / part
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                raise ValueError("Unsafe parent for " + name)
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError("Expected regular file at " + name)
        if target.exists():
            current = target.read_bytes()
            if current != body.encode():
                if name == launcher and update:
                    match = re.search(rb"(?m)^revision=([a-f0-9]{40})$", current)
                    if (
                        match
                        and current
                        == wrapper.replace("__REVISION__", match[1].decode()).encode()
                    ):
                        replacement = current
                        continue
                if (
                    name in ("scripts/gbc.sh", ".agents/environment.json")
                    or "/skills/" in name
                    or name.endswith(".mdc")
                ):
                    raise ValueError(
                        "Configuration conflict at "
                        + name
                        + ". Review manually. No files written."
                    )
                preserved.append(name)
        else:
            pending.append(name)
    if not dry_run:
        if replacement is not None:
            target = root / launcher
            with tempfile.TemporaryDirectory(dir=target.parent) as temp:
                new = Path(temp) / "launcher"
                new.write_bytes(files[launcher].encode())
                new.chmod(target.stat().st_mode & 0o777)
                if target.is_symlink() or target.read_bytes() != replacement:
                    raise ValueError("Launcher changed during update")
                os.replace(new, target)
        for name in pending:
            target = root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("x", encoding="utf8", newline="\n") as f:
                f.write(files[name])
    return dict(
        platform=platform,
        revision=revision,
        dry_run=dry_run,
        planned=(pending + ([launcher] if replacement else [])) if dry_run else [],
        updated=[launcher] if replacement and not dry_run else [],
        created=[] if dry_run else pending,
        preserved=preserved,
    )


def verify():
    from PIL import Image

    from .cli import init_project
    from .devkit import inspect, test

    with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
        game = init_project("Probe", tmp)
        subprocess.run(
            ["make"], cwd=game, check=True, timeout=120, stdout=subprocess.PIPE
        )
        rom = game / "game.gbc"
        meta = inspect(rom)
        if meta["errors"]:
            raise ValueError(str(meta["errors"]))
        trace = test(
            rom, 222, game / "artifacts", "none:150,right:30,none:6,left:30,none:6"
        )
        coords = []
        for shot in trace["screenshots"][::2]:
            with Image.open(shot) as im:
                coords.append(
                    min(
                        (
                            x
                            for x in range(160)
                            for y in range(144)
                            if im.getpixel((x, y)) != im.getpixel((0, 0))
                        ),
                        default=-1,
                    )
                )
        if coords != [72, 102, 72]:
            raise ValueError("Motion mismatch " + str(coords))
        return dict(
            probe="PASS",
            rom_bytes=meta["bytes"],
            frames=222,
            sprite_x=coords,
        )
