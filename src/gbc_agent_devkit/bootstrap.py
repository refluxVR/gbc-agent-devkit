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


def detect(root):
    for env, folder, platform in [
        ("ANTIGRAVITY_AGENT", ".agents/environment.json", "antigravity"),
        ("CLAUDECODE", ".claude", "claude"),
        ("CURSOR_AGENT", ".cursor", "cursor"),
        ("CODEX_THREAD_ID", ".codex", "codex"),
        ("GROK_AGENT", ".grok", "grok"),
    ]:
        if env in os.environ or (root / folder).exists():
            return platform
    return "generic"


def pinned_revision(value):
    if not value:
        source = Path(__file__).resolve().parents[2]
        if (source / ".git").exists() and (source / "src/gbc_agent_devkit").is_dir():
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


def bootstrap(project, platform="auto", revision=None, dry_run=False):
    from .cli import init_project

    root = Path(project).resolve(strict=True)
    if not root.is_dir() or (root / "src/gbc_agent_devkit").exists():
        raise ValueError("Choose a game directory outside the toolkit")
    revision = pinned_revision(revision)
    if platform == "auto":
        platform = detect(root)
    cloud = resources.files("gbc_agent_devkit").joinpath("cloud")
    with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()):
        tmp = init_project("Game", d)
        files = {
            p.relative_to(tmp).as_posix(): p.read_text(encoding="utf8")
            for p in tmp.rglob("*")
            if p.is_file()
        }
    files.pop("README.md")
    files["scripts/gbc.sh"] = (
        cloud.joinpath("gbc.sh")
        .read_text(encoding="utf8")
        .replace("__REVISION__", revision)
    )
    skill = cloud.joinpath("SKILL.md").read_text(encoding="utf8")
    files["SKILL.md"] = skill
    files[".agents/skills/gbc-development/SKILL.md"] = skill
    if platform in ("all", "antigravity"):
        files[".agents/environment.json"] = (
            json.dumps({"install": "bash scripts/gbc.sh setup"}, indent=2) + "\n"
        )
    if platform in ("all", "claude"):
        files[".claude/skills/gbc-development/SKILL.md"] = skill
    if platform in ("all", "grok"):
        files[".grok/skills/gbc-development/SKILL.md"] = skill
    if platform in ("all", "cursor"):
        files[".cursor/rules/gbc.mdc"] = (
            "---\ndescription: GBC development\nalwaysApply: true\n---\nRead AGENTS.md and .agents/skills/gbc-development/SKILL.md before editing.\n"
        )
    files["AGENTS.md"] += (
        "\nUse bash scripts/gbc.sh for DevKit commands. Read .agents/skills/gbc-development/SKILL.md.\n"
    )
    # Treat existing build inputs as one unit. Never graft sample code onto a game.
    if any(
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
        files.pop("Makefile")
        files.pop("src/main.c")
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
            if target.read_bytes() != body.encode():
                if (
                    name in ("scripts/gbc.sh", ".agents/environment.json")
                    or "/skills/" in name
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
        for name in pending:
            target = root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("x", encoding="utf8", newline="\n") as f:
                f.write(files[name])
    return dict(
        platform=platform,
        revision=revision,
        dry_run=dry_run,
        planned=pending if dry_run else [],
        created=[] if dry_run else pending,
        preserved=preserved,
    )


def verify():
    from mcp.server.fastmcp import FastMCP
    from PIL import Image

    from .cli import init_project
    from .devkit import inspect, test
    from .relay import latest, record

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
        record(game, "Probe", "Movement", "Return", "Origin")
        if latest(game)["status"] != "ready":
            raise ValueError("Relay failed")
        return dict(
            probe="PASS",
            rom_bytes=meta["bytes"],
            frames=222,
            sprite_x=coords,
            relay="ready",
            mcp_import=FastMCP.__name__,
        )
