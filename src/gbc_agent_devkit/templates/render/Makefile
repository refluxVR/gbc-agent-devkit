GBDK_HOME ?= /opt/gbdk
game.gbc: src/main.c src/render.h
	"$(GBDK_HOME)/bin/lcc" -Wm-yC -o $@ src/main.c
clean:
	rm -f game.gbc
