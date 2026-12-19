"""Portable CLI for bootstrapping and handing off GBC projects."""

import argparse
import datetime as dt
import importlib.resources as resources
import json
import pathlib
import shutil
import subprocess
import sys

from . import __version__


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
    if template not in ("basic", "empty"):
        raise SystemExit(f"Unknown template: {template}")
    if not name.strip() or name in (".", "..") or "/" in name or chr(92) in name:
        raise SystemExit("Use a single project name")
    dest = pathlib.Path(destination).expanduser().resolve() / name
    if dest.is_symlink():
        raise SystemExit("Refusing a symlink destination")
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"Refusing to overwrite non-empty directory: {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    base = _template_root()
    _copy_resource_tree(base.joinpath("project"), dest)
    if template == "basic":
        _copy_resource_tree(base.joinpath("basic"), dest)
    for file in dest.rglob("*"):
        if file.is_file() and file.suffix.lower() in (".md", ".txt"):
            file.write_text(file.read_text().replace("{{PROJECT_NAME}}", name))
    (dest / ".gitignore").write_text(
        ".env\n.env.*\n!.env.example\n*.pem\n*.key\n.venv/\n__pycache__/\n*.o\n*.gb\n*.gbc\nartifacts/\nbuild/\n.DS_Store\n"
    )
    print(dest)
    return dest


def _run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)


def doctor(project):
    checks = []
    for exe in ("git", "make"):
        path = shutil.which(exe)
        checks.append({"check": exe, "ok": path is not None, "path": path})
    gbdk = pathlib.Path(
        __import__("os").environ.get("GBDK_HOME", "/nonexistent")
    ).expanduser()
    lcc = gbdk / "bin" / ("lcc.exe" if sys.platform == "win32" else "lcc")
    checks.append(
        {
            "check": "GBDK compiler",
            "ok": lcc.is_file(),
            "path": str(lcc) if lcc.is_file() else None,
        }
    )
    for module, label in (("pyboy", "PyBoy"), ("mcp", "MCP SDK")):
        try:
            mod = __import__(module)
            checks.append(
                {
                    "check": label,
                    "ok": True,
                    "version": getattr(mod, "__version__", "installed"),
                }
            )
        except Exception as exc:
            checks.append({"check": label, "ok": False, "detail": str(exc)})
    required = ["AGENTS.md", "SKILL.md", "PROJECT_STATE.md", "HANDOFF.md"]
    checks.append(
        {
            "check": "project files",
            "ok": all((project / x).exists() for x in required),
            "missing": [x for x in required if not (project / x).exists()],
        }
    )
    print(json.dumps(checks, indent=2))
    return 0 if all(x["ok"] for x in checks) else 1


def _git(p, *args):
    return _run(["git", *args], cwd=p)


def handoff(project, agent, summary):
    hand = project / "HANDOFF.md"
    if not (project / "PROJECT_STATE.md").exists():
        raise SystemExit("PROJECT_STATE.md missing; initialize project first")
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    head = _git(project, "rev-parse", "--short", "HEAD")
    status = _git(project, "status", "--short")
    block = f"\n## Latest handoff — {now}\n\n- Last agent: {agent}\n- Summary: {summary}\n- Git HEAD: {head.stdout.strip() if head.returncode == 0 else 'not a git repository'}\n- Working tree:\n```text\n{status.stdout.strip() if status.returncode == 0 and status.stdout.strip() else ('clean' if status.returncode == 0 else 'not a git repository')}\n```\n- Validation: record only commands actually run in PROJECT_STATE.md.\n\n### Next agent checklist\n- Read AGENTS.md and SKILL.md.\n- Read PROJECT_STATE.md and this file.\n- Inspect Git status and recent commits.\n- Run `gbc-agent doctor`, build and tests as appropriate.\n- Preserve documented design decisions unless explicitly approved.\n"
    hand.write_text(
        (hand.read_text().rstrip() if hand.exists() else "# Agent Handoff")
        + "\n"
        + block
    )
    print(f"Updated {hand}")


def checkpoint(project, message):
    if not (project / ".git").exists():
        raise SystemExit("No Git repository. Run git init first.")
    add = _git(project, "add", "-A")
    if add.returncode:
        raise SystemExit(add.stderr)
    diff = _git(project, "diff", "--cached", "--quiet")
    if diff.returncode == 0:
        print("No changes to checkpoint.")
        return
    commit = _git(project, "commit", "-m", message)
    if commit.returncode:
        raise SystemExit(commit.stderr)
    print(commit.stdout)


def resume(project):
    for name in ("AGENTS.md", "SKILL.md", "PROJECT_STATE.md", "HANDOFF.md"):
        p = project / name
        print(
            f"\n===== {name} =====\n" + (p.read_text() if p.exists() else "[MISSING]")
        )
    head, status = (
        _git(project, "log", "-5", "--oneline"),
        _git(project, "status", "--short"),
    )
    print(
        "\n===== GIT =====\n"
        + (head.stdout if head.returncode == 0 else "No Git repository")
        + "\nSTATUS:\n"
        + (status.stdout if status.returncode == 0 else "")
    )


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="gbc-agent", description="Cross-agent GBC project workflow"
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("init")
    x.add_argument("name")
    x.add_argument("--destination", default=".")
    x.add_argument("--template", choices=("basic", "empty"), default="basic")
    for cmd in ("doctor", "resume"):
        x = sub.add_parser(cmd)
        x.add_argument("--project", default=".")
    x = sub.add_parser("handoff")
    x.add_argument("--project", default=".")
    x.add_argument("--agent", required=True)
    x.add_argument("--summary", required=True)
    x = sub.add_parser("checkpoint")
    x.add_argument("--project", default=".")
    x.add_argument("-m", "--message", default="chore: checkpoint before agent handoff")
    x = sub.add_parser("assets")
    x.add_argument("png")
    x.add_argument("--out", required=True)
    x.add_argument("--kind", choices=["bg", "obj"], default="bg")
    x.add_argument("--no-flips", action="store_true")
    x.add_argument("--budget", type=int, default=256)
    a = ap.parse_args(argv)
    if a.cmd == "assets":
        from .assets import export

        try:
            print(
                json.dumps(
                    export(a.png, a.out, a.kind, not a.no_flips, a.budget), indent=2
                )
            )
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        return 0
    if a.cmd == "init":
        init_project(a.name, a.destination, a.template)
        return 0
    p = pathlib.Path(a.project).expanduser().resolve()
    if a.cmd == "doctor":
        return doctor(p)
    if a.cmd == "handoff":
        handoff(p, a.agent, a.summary)
        return 0
    if a.cmd == "checkpoint":
        checkpoint(p, a.message)
        return 0
    if a.cmd == "resume":
        resume(p)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
