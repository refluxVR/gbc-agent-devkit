---
name: gbc-development
description: Compile and verify a Game Boy Color game with the project launcher.
---
Read the game's rules and Makefile. From the project root run
`bash scripts/gbc.sh setup` once in a trusted checkout. Use that launcher with
`build`, `inspect game.gbc`, `budget game.gbc` and
`qa game.gbc routes.json --require-assertions` as applicable.
Append `--brief` for routine runs. Inspect local evidence on failure.
For equivalent builds add `--compare old/game.gbc` to qa and budget.
Check each game's controls with state and visible evidence. Report untested
hardware behavior explicitly. Keep dumps and saves private. Run the launcher's
`privacy-check --staged` before committing and check outgoing history before pushing.
Use qa --route NAME for focused iteration. Restore the full suite before release.
A ROM size check cannot verify runtime bank switching. Assert loaded data too.
