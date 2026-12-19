"""Optional MCP stdio server. Restrict it to a trusted local project directory."""

import argparse
import datetime as dt
import pathlib
import subprocess

from mcp.server.fastmcp import FastMCP

from .devkit import inspect, test


def create_server(root: pathlib.Path):
    root = root.resolve(strict=True)
    app = FastMCP("gbc-agent-devkit")

    def scoped(relative: str):
        result = (root / relative).resolve()
        if not result.is_relative_to(root):
            raise ValueError("Path outside project")
        return result

    @app.tool()
    def get_project_context() -> dict:
        """Read canonical project context and Git status."""
        files = {}
        for name in ("AGENTS.md", "SKILL.md", "PROJECT_STATE.md", "HANDOFF.md"):
            p = scoped(name)
            files[name] = p.read_text() if p.exists() else None
        status = subprocess.run(
            ["git", "status", "--short"], cwd=root, capture_output=True, text=True
        )
        log = subprocess.run(
            ["git", "log", "-5", "--oneline"], cwd=root, capture_output=True, text=True
        )
        return {
            "files": files,
            "git_status": status.stdout
            if status.returncode == 0
            else "not a git repository",
            "recent_commits": log.stdout if log.returncode == 0 else "",
        }

    @app.tool()
    def prepare_handoff(agent: str, summary: str) -> dict:
        """Append a handoff note; never commits, pushes, or publishes."""
        p, state = scoped("HANDOFF.md"), scoped("PROJECT_STATE.md")
        if not state.exists():
            raise ValueError("PROJECT_STATE.md is missing")
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
        )
        status = subprocess.run(
            ["git", "status", "--short"], cwd=root, capture_output=True, text=True
        )
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        block = f"\n## Latest handoff — {stamp}\n\n- Last agent: {agent}\n- Summary: {summary}\n- Git HEAD: {head.stdout.strip() if head.returncode == 0 else 'not a git repository'}\n- Working tree: {status.stdout.strip() if status.stdout.strip() else 'clean'}\n- Validation: record only commands actually run in PROJECT_STATE.md.\n"
        p.write_text(
            (p.read_text().rstrip() if p.exists() else "# Agent Handoff") + "\n" + block
        )
        return {"updated": "HANDOFF.md", "git_status": status.stdout}

    @app.tool()
    def inspect_rom(rom: str) -> dict:
        """Inspect ROM header, declared size, CGB flag and checksums."""
        return inspect(scoped(rom))

    @app.tool()
    def smoke_test(rom: str, frames: int = 600, inputs: str = "") -> dict:
        """Run deterministic emulator input and save screenshots under artifacts."""
        return test(scoped(rom), frames, scoped("artifacts"), inputs)

    @app.tool()
    def build_project() -> dict:
        """Run make in the trusted project root; executes project build commands."""
        result = subprocess.run(
            ["make"], cwd=root, capture_output=True, text=True, timeout=120
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout[-12000:],
            "stderr": result.stderr[-12000:],
        }

    @app.tool()
    def export_assets(
        png: str, output: str, kind: str = "bg", flips: bool = True, budget: int = 256
    ) -> dict:
        """Convert a project PNG into 2bpp tiles, palette, attributes, map and C header."""
        from .assets import export

        return export(scoped(png), scoped(output), kind, flips, budget)

    return app


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    args = parser.parse_args(argv)
    create_server(pathlib.Path(args.root)).run(transport="stdio")


if __name__ == "__main__":
    main()
