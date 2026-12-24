# {{PROJECT_NAME}}

Set GBDK_HOME to your GBDK-2020 installation. Run `make` to build the ROM.
With the DevKit installed, use `gbc-agent build` to also bind symbols and the
linker map to this build. Run `gbc-agent inspect game.gbc`, then
`gbc-agent budget game.gbc` and `gbc-agent qa game.gbc routes.json --require-assertions`
with a game-specific route file. Keep generated files local.
