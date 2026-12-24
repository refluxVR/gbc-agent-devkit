GBDK_HOME ?= /opt/gbdk
game.gbc: src/main.c src/render.h
	"$(GBDK_HOME)/bin/lcc" -Wl-m -Wl-j -Wm-yS -Wm-yC -o $@ src/main.c
clean:
	rm -f game.gbc game.sym game.noi game.map game.build.json
