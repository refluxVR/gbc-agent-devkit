# GBC Agent DevKit v0.1.0
Independent open-source starter kit, not affiliated with ModRetro or OpenAI. No flashing or proprietary plugin APIs. Python 3.10+ and GBDK-2020 required; make and a trusted local project are needed for builds.

## Setup
Install GBDK from https://github.com/gbdk-2020/gbdk-2020/releases and set GBDK_HOME to its installation directory. Create a virtual environment (`python3 -m venv .venv`), activate it, then `pip install -r requirements.txt`. Copy templates/basic to a working project and run `make GBDK_HOME=/absolute/path/to/gbdk` there. From the kit root run `python scripts/devkit.py inspect /path/to/game.gbc` and `python scripts/devkit.py test /path/to/game.gbc --inputs right:60,a:1`. Inspect screenshots in artifacts. Run `python -m unittest discover -s tests` for static checker tests.

## Agent integration
Supply SKILL.md to an agent with shell and filesystem access. AGENTS.md, CLAUDE.md and GEMINI.md are entry points; support varies by client. For MCP clients use stdio configuration (adapt to client):
```json
{"mcpServers":{"gbc":{"command":"/absolute/kit/.venv/bin/python","args":["/absolute/kit/scripts/server.py","--root","/absolute/trusted/project"]}}}
```
Export GBDK_HOME in the MCP process environment. Build executes the project's Makefile with your local privileges; use only trusted projects or an isolated sandbox. Root checks constrain file arguments, not arbitrary Makefile execution. MCP exposes build_project, inspect_rom, smoke_test. No remote server or credentials needed. Screenshots are saved locally, not transmitted as MCP image content.

## Status
Starter release: ROM inspection, deterministic input smoke-test implementation, one minimal C template and stdio MCP adapter. No bundled ROM, browser emulator, advanced engine, asset conversion wrapper or hardware validation. GBDK, PyBoy and MCP integration require validation on a machine with dependencies installed. Static header tests are not emulator tests. See SKILL.md for advanced development requirements and references/resources.md for upstream documentation.
