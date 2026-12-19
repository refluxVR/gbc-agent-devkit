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

## Structured handoff in 0.4

Update PROJECT_STATE.md first. In the game folder run:

```sh
gbc-agent handoff --agent Builder --summary "Added night lighting" \
  --next-task "Check the return trip" --acceptance "Starting and final pixels match" \
  --validation "NOT RUN"
gbc-agent relay
```

MCP prepare_handoff takes agent, summary, next_task, acceptance and validation. Read get_project_context.relay on the receiving side. The CLI prints the same object as JSON. The latest block is authoritative for the task. Older prose is retained.

Only ready exits zero. It means the task and acceptance text are present and inputs match. Validation is self-reported and defaults to NOT RUN. Rebuild independently. If changed, review the diff and recheck assumptions. If incomplete, invalid or legacy_or_missing, read the original notes and fill in gaps before relying on them.

The digest covers Makefile, PROJECT_STATE.md, src/, include/, assets/ and art/, skipping .o, .rel and .pyc. It does not cover external dependencies, arbitrary paths or build flags in the environment. Use local files without symlinks. A digest detects changes, not authorship. Review free text for private details before sharing.

## Comparing agents

Start from the same commit in isolated copies with identical dependencies and limits. Exchange only project files. Run both directions and a same-agent control. Repeat each task at least three times.

1. Rebuild the untouched project and reproduce the reference screenshot.
2. Change only the trail from six to four particles. Verify unchanged idle pixels, reduced OAM peak and correct reverse scrolling.
3. Hand off an unfinished palette change. Require the receiver to detect an intervening source edit and preserve it.

Record first successful build time, total elapsed time, human interventions, acceptance failures, regressions, and blind ratings of feel and readability separately. Compare medians per task. Do not infer model parity from a transport test.
