GBDK_HOME ?= /opt/gbdk
LCC = $(GBDK_HOME)/bin/lcc
all: game.gbc
game.gbc: src/main.c $(wildcard src/*.h art/*.h)
	"$(LCC)" -Wl-m -Wl-j -Wm-yS -Wm-yc -o $@ $<
clean:
	rm -f game.gbc game.sym game.noi game.map game.build.json
