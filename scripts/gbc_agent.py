"""Run the package implementation from a source checkout."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gbc_agent_devkit.cli import handoff, init_project, main  # noqa: E402,F401

if __name__ == "__main__":
    raise SystemExit(main())
