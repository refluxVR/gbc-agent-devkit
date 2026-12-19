# Connect a game repository

Keep the game repository and the toolkit separate. Bootstrap once per game. Commit the generated configuration after review. A new machine or cloud session only needs setup. No access token, subscription or remote MCP host is required by the toolkit.

## Give this instruction to a coding agent

> From the game repository root, follow the bootstrap instructions in https://github.com/refluxVR/gbc-agent-devkit/blob/main/docs/BOOTSTRAP.md using platform all. Use a separate temporary DevKit checkout. Preview changes, preserve existing files and report any conflicts. Provision the environment, verify the disposable probe, and separately build and inspect the game if its build instructions are trusted. Show the results and changed files without committing or publishing.

## First setup

Use a trusted workspace with Bash, Git, Make, tar, curl, and CPython 3.12 with venv and pip. The launcher targets Linux and macOS. Windows users can use an appropriate Linux environment. Run these commands from the game directory. For a reproducible first install, check out the reviewed full DevKit commit in the temporary clone before bootstrap.

```bash
kit=$(mktemp -d)
git clone --depth 1 https://github.com/refluxVR/gbc-agent-devkit.git "$kit"
python3 "$kit/scripts/gbc_agent.py" bootstrap --platform all --dry-run
python3 "$kit/scripts/gbc_agent.py" bootstrap --platform all --setup
```

The checkout supplies the commit ID automatically. With an installed wheel lacking Git metadata, supply `--revision` and the matching full 40-character upstream SHA. The generated launcher pins that revision for subsequent sessions. Run setup from only one session at a time. An interrupted installation can be retried with `bash scripts/gbc.sh setup`.

## Choose a platform

| Flag | Added to the shared project files |
|---|---|
| all | All of the following integrations, including automatic Antigravity setup |
| antigravity | .agents/environment.json runs the launcher on cloud setup |
| claude | .claude/skills/gbc-development/SKILL.md |
| grok | .grok/skills/gbc-development/SKILL.md for CLI use |
| cursor | .cursor/rules/gbc.mdc |
| codex or generic | Shared files only |
| auto | Best-effort environment and project markers, falling back to generic |

Every profile supplies .agents/skills/gbc-development/SKILL.md, root instructions, project state, handoff notes and scripts/gbc.sh if absent. Explicit flags override marker detection. A plain chat without repository access or a shell can read instructions but cannot run this toolchain.

On Antigravity Web, merge the generated files into the game branch used for new conversations. In the current conversation run setup directly. If a pre-existing environment.json conflicts, keep its existing commands and integrate the setup command manually after review. Use a generic profile to create only the shared files. Reopen your agent session after adding project skills if needed.

## Useful checks

```bash
bash scripts/gbc.sh doctor
bash scripts/gbc.sh verify
bash scripts/gbc.sh make
bash scripts/gbc.sh inspect game.gbc
bash scripts/gbc.sh test game.gbc --frames 222 --inputs none:150,right:30,none:6,left:30,none:6
bash scripts/gbc.sh resume
```

Setup verifies an isolated ROM and never runs the game's Makefile. The make, inspect and test examples above assume the starter layout. Adapt them to an existing game. For handoffs use the [relay protocol](AGENT-HANDOFF.md) with `bash scripts/gbc.sh` in place of `gbc-agent`.

## Optional local MCP

After setup register the following stdio command in a client supporting local processes. Use a private client configuration for the absolute path.

```json
{"mcpServers":{"gbc":{"command":"bash","args":["/absolute/game/scripts/gbc.sh","mcp"]}}}
```

The wrapper sets the working directory and compiler environment. It exposes the same six tools as the original server. Do not expose a build-capable server to the public internet.

## Scope and safety

- No git init, commit or push in the game. Existing files stay intact. Conflicting launchers, environment files or managed skills fail preflight. Review preserved instructions and .gitignore yourself. Only blank or metadata-only folders receive the basic C source and Makefile.
- Runtime files live under the user cache in gbc-agent/<revision>. Keep XDG_CACHE_HOME outside the game. The first setup needs HTTPS access to GitHub, its release assets and PyPI. GBC_SOURCE can identify a trusted local DevKit checkout and GBC_ARCHIVE an absolute GBDK archive for local mirrors.
- GBDK 4.6.0 archives are SHA-256 checked. Linux x86-64 uses hashed CPython 3.12 wheels. Other targets use exact Python package versions without wheel hashes. The lock covers the toolkit environment, not arbitrary game dependencies.
- To update, use a new reviewed checkout in a temporary copy of your game, compare generated configuration and merge deliberately. Bootstrap refuses to replace a differently pinned launcher. No automatic upgrades.
