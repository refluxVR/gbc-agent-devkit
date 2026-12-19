GBDK_HOME ?= /opt/gbdk
LCC = $(GBDK_HOME)/bin/lcc
all: game.gbc
game.gbc: src/main.c $(wildcard src/*.h art/*.h)
	"$(LCC)" -Wm-yc -o $@ $<
clean:
	rm -f game.gbc
