# Agent Handoff Protocol

## Canonical files
- `AGENTS.md`: rules applying to every agent.
- `SKILL.md`: GBC-specific engineering workflow.
- `PROJECT_STATE.md`: current design, architecture, constraints, resource budgets and validation ledger.
- `HANDOFF.md`: latest work summary and next-agent instructions.

## Handoff sequence
1. Finish or explicitly list unfinished work; do not leave ambiguous half-applied changes.
2. Run the relevant build, ROM inspection and emulator tests. Record exact commands and outcomes.
3. Update PROJECT_STATE.md, especially decisions, known issues, validation ledger and next priorities.
4. Run `gbc-agent handoff --agent <name> --summary "..."`.
5. Review `git status`; remove secrets and unrelated files. Commit a checkpoint if appropriate.
6. The receiving agent reads the four canonical files, inspects Git status/history, independently verifies the build baseline, then proceeds.

## Concurrent agents
Never let multiple agents edit the same working tree simultaneously. Use `git worktree add ../game-agent-name -b agent/name` for isolated work. Integrate via reviewed commits and run regression tests after merging.

## Evidence labels
Use only: PASS (command executed and passed), FAIL (executed and failed), NOT RUN, NOT APPLICABLE. Distinguish emulator results from physical hardware results. Include tool versions and commands where practical.
