# Shared project instructions
Read `SKILL.md`, `PROJECT_STATE.md`, and `HANDOFF.md` before making changes.

## Rules
- Treat this directory as the source of truth; chat history is not project memory.
- Preserve gameplay feel, technical decisions, and compatibility constraints documented in PROJECT_STATE.md.
- Before editing, inspect `git status`, recent commits, build scripts, and existing tests.
- Make small, reviewable changes. Do not silently rewrite architecture or replace assets.
- Run build, ROM inspection, and emulator tests when tools are available. Clearly distinguish PASS, FAIL, NOT RUN, and NOT APPLICABLE.
- Never claim real-hardware validation unless a physical device was actually tested.
- At the end, update PROJECT_STATE.md and HANDOFF.md; report changed files, tests, risks, and next steps.
- Do not commit, push, publish, or delete user work unless explicitly requested.

## Switching agents
Run `gbc-agent relay` or inspect get_project_context.relay before editing. Review changed inputs, read legacy notes when necessary and reproduce the baseline. Update PROJECT_STATE.md before recording a handoff with --next-task, --acceptance and --validation. Keep local paths and credentials out of notes.
