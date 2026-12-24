# GBC Agent DevKit 0.7.2

Build and verify Game Boy Color ROMs with a command line for developers, automation and coding agents. Replay inputs, check game state, inspect linker budgets and compare cartridge dumps offline. MIT licensed. Independent of Nintendo, ModRetro and AI providers.

## Try a real ROM

Use Python 3.10+, Make and [GBDK-2020](https://github.com/gbdk-2020/gbdk-2020/releases) 4.6.0 on Linux or macOS. Run from the toolkit checkout with GBDK_HOME pointing to the directory containing bin/lcc.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ".[emulator]"
gbc-agent doctor
gbc-agent verify
demo="$(mktemp -d)/Demo"
gbc-agent init Demo --destination "$(dirname "$demo")"
gbc-agent build --project "$demo"
gbc-agent inspect "$demo/game.gbc"
gbc-agent budget "$demo/game.gbc" --max ROM_0=90
gbc-agent qa "$demo/game.gbc" docs/qa-symbols.json --require-assertions
```

The last command checks that pressing Right moves a sprite from x=80 to 110 in OAM coordinates and that Left restores its starting position. The plan checks the linked variable and the sprite. Break the input handler and run build and qa again to see the failure.

## Use your own game

No template or project metadata is required for an existing ROM. Install with `python -m pip install .` for offline inspection, budget analysis and PNG tools. Add the emulator extra for test, qa and verify. Run Make and setup only in trusted projects.

```sh
gbc-agent inspect game.gbc
gbc-agent test game.gbc --frames 180 --inputs none:150,right:30
gbc-agent qa game.gbc routes.json --require-route "start game"
gbc-agent budget game.map
gbc-agent cart-check game.gbc --readback dump.gbc
```

A smoke test captures screenshots. A regression gate needs assertions. Use `--require-assertions` for every route or repeat `--require-route NAME` for mandatory cases. The [QA guide](docs/QA.md) covers variable names, fixed addresses, scroll checks, sample saves and limitations. Emulation cannot certify hardware timing, sound quality or physical saves.

- [CLI and build evidence](docs/CLI.md) covers Make integration, limits and exit codes.
- [Optional project launcher](docs/BOOTSTRAP.md) pins a revision and can install one platform profile.
- [Asset checks and conversion](docs/ASSETS.md) cover tile and palette limits.
- [Privacy](docs/PRIVACY.md) covers local hooks, history checks and redaction.
- [Orbit](examples/orbit/main.c) exercises perspective and held inputs. Run `make -C examples/orbit` and `gbc-agent qa examples/orbit/game.gbc examples/orbit/routes.json --require-assertions`.
- Use `gbc-agent init Drive --template render` with [the road plan](docs/qa-render.json) to check per-line scroll, the boundary and animated particles independently.

## Compare two builds

Keep each ROM beside its own build manifest and linker outputs. From a game checkout, run

```sh
gbc-agent budget game.gbc --compare previous/game.gbc --brief
gbc-agent qa game.gbc routes.json --compare previous/game.gbc --require-assertions --brief
gbc-agent cart-check game.gbc --release player.zip --member game.gbc --brief
```

These measure different things. The budget compares linked bytes and image sizes. QA checks every RGB and OAM frame and the specified memory checkpoints. The release check reads the named ZIP member and requires byte equality. Use [brief output](docs/CLI.md#brief-output) for routine checks and keep full reports local.

## Target larger games

- Set `--max-rom-kib 4096` on budget and cart-check when your cartridge requires it. See [MBC5 boundaries](docs/CLI.md#capacity-policy-and-mbc5-addressing).
- Select `qa --route NAME` for a short run. Check HRAM, mapped WRAM, separate save layouts and [update cadence](docs/QA.md#game-update-cadence).
- Use [GBDK png2asset and scene budgets](docs/ASSETS.md#optional-gbdk-conversion) for larger sheets and metasprites.
- Optionally run [an independent SameBoy timing probe](docs/TIMING.md). The default installation stays independent of SameBoy and audio drivers.

## Verify the toolkit

After installing the emulator extra, run `python -m unittest discover -s tests -v`, `python tests/integration.py` and `python tests/paired.py`. The integration suite compiles disposable ROMs and checks deliberately broken versions. No device access or flashing. See the [changelog](CHANGELOG.md).

Run `python tests/boundary.py`, `python tests/runtime.py`, `python tests/sheets.py` and `python tests/second_emulator.py` for the extended suite. Missing optional backends are reported explicitly.
