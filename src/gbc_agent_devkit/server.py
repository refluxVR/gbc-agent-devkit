"""Optional MCP stdio server. Restrict it to a trusted local project directory."""

import argparse
import pathlib
import subprocess

from mcp.server.fastmcp import FastMCP

from .devkit import inspect, test
from .relay import latest, record


def create_server(root: pathlib.Path):
    root = root.resolve(strict=True)
    app = FastMCP("gbc-agent-devkit")

    def scoped(relative: str):
        result = (root / relative).resolve()
        if not result.is_relative_to(root):
            raise ValueError("Path outside project")
        return result

    def git(*args):
        if not (root / ".git").exists():
            return ""
        return subprocess.run(
            ["git", *args], cwd=root, text=True, capture_output=True
        ).stdout

    @app.tool()
    def get_project_context() -> dict:
        """Read canonical project context and handoff status."""
        files = {}
        for name in ("AGENTS.md", "SKILL.md", "PROJECT_STATE.md", "HANDOFF.md"):
            p = scoped(name)
            files[name] = p.read_text() if p.exists() else None
        return {
            "files": files,
            "relay": latest(root),
            "git_status": git("status", "--short"),
            "recent_commits": git("log", "-5", "--oneline"),
        }

    @app.tool()
    def prepare_handoff(
        agent: str,
        summary: str,
        next_task: str = "",
        acceptance: str = "",
        validation: str = "NOT RUN",
    ) -> dict:
        """Append a portable handoff with explicit acceptance criteria."""
        return {
            **record(root, agent, summary, next_task, acceptance, validation),
            "git_status": git("status", "--short"),
        }

    @app.tool()
    def privacy_check(staged: bool = False, base: str | None = None) -> dict:
        """Read-only Git privacy audit. Findings omit paths, identities and matched values."""
        from .privacy import ScanError, check

        try:
            if staged and base is not None:
                raise ScanError("Choose staged or base.")
            return check(root, staged=staged, base=base)
        except (OSError, ValueError, ScanError):
            raise ValueError(
                "Privacy inspection incomplete. Check repository and revision."
            ) from None

    @app.tool()
    def inspect_rom(rom: str) -> dict:
        """Inspect ROM header, declared size, CGB flag and checksums."""
        return inspect(scoped(rom))

    @app.tool()
    def smoke_test(rom: str, frames: int = 600, inputs: str = "") -> dict:
        """Run deterministic emulator input and save screenshots under artifacts."""
        return test(scoped(rom), frames, scoped("artifacts"), inputs)

    @app.tool(name="cart_check")
    def check_cart(
        rom: str, readback: str | None = None, reserve_kib: int = 0, fill: int = 255
    ) -> dict:
        """Check ROM integrity, optional reserved tail and exact offline dump."""
        from .cartridge import cart_check

        return cart_check(
            scoped(rom),
            scoped(readback) if readback is not None else None,
            reserve_kib,
            fill,
        )

    @app.tool()
    def run_qa(rom: str, plan: str, save: str | None = None) -> dict:
        """Replay project JSON routes with optional raw SRAM. Inspect failed and captured counts."""
        from .qa import run_suite

        return run_suite(
            scoped(rom),
            scoped(plan),
            scoped("artifacts"),
            scoped(save) if save is not None else None,
        )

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
