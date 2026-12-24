# Optional pinned launcher

Existing games can use the installed CLI directly. For a repeatable cloud checkout, run the following in a separate trusted DevKit Git checkout. Use Bash, Git, tar, curl, Make and CPython 3.12 with venv.

```sh
game=/path/to/game
pin="$(git rev-parse HEAD)"
gbc-agent bootstrap --project "$game" --revision "$pin" --dry-run
gbc-agent bootstrap --project "$game" --revision "$pin" --setup
cd "$game"
bash scripts/gbc.sh build
bash scripts/gbc.sh budget game.gbc
```

Use a full commit ID available from the configured source. The default source is the public DevKit Git repository. Set GBC_SOURCE to a trusted Git mirror or absolute local repository and GBC_ARCHIVE to a matching GBDK archive for local setup. Changes still in your working tree cannot be fetched by commit ID. For those changes use a local install directly. A package installed from an archive needs an explicit revision.

The default generic profile writes a launcher and project instructions if absent. Existing games keep their code, Makefile and instructions. An empty project gets the basic source, Makefile and ignore rules. If you have your own ignore file, exclude generated ROMs, symbols, maps, .noi, .build.json, saves and artifacts before staging. Set up [Git privacy hooks](PRIVACY.md) separately for each clone.

Select one optional profile with `--platform codex`, `claude`, `grok`, `cursor` or `antigravity`. This generates the relevant skill or editor rule. The antigravity profile also writes .agents/environment.json for setup. The project does not register or configure external accounts.

Run `bash scripts/gbc.sh setup` in a new session. Setup downloads a checksum-pinned GBDK archive, installs dependencies and runs a disposable probe. Linux x86-64 uses a hashed wheel lock. Linux arm64 and macOS profiles use version pins and require compatible wheels. Cached environments are separated by revision outside the project. The launcher forwards CLI subcommands and provides `make` for custom targets.

## Change or restore the pin

Re-run bootstrap with the desired full revision, `--update --dry-run`, then `--update`. Setup after changing the pin. The update replaces only an unmodified launcher matching the current template apart from its revision. A different launcher body, symlinks or conflicting platform settings stop the operation for review. No automatic edits to existing game code or user-written instructions.
