#!/usr/bin/env bash
# Run from the game checkout. Keep the compiler and Python environment outside Git.
set -euo pipefail
cd "$(dirname "$0")/.."
revision=__REVISION__
cache="${XDG_CACHE_HOME:-$HOME/.cache}/gbc-agent/$revision"
export GBDK_HOME="$cache/gbdk"
export PATH="$cache/venv/bin:$GBDK_HOME/bin:$PATH"
unset PYTHONPATH PYTHONHOME
export PYTHONNOUSERSITE=1
setup() {
    local archive digest lock=versions.txt
    case "$(uname -s)-$(uname -m)" in
        Linux-x86_64) archive=linux64; lock=linux.lock
            digest=c033dac026b99c080f07c2a659eb25976f65ca114cb15d1570bbb23c99c27e35 ;;
        Linux-aarch64) archive=linux-arm64
            digest=003bdb93b4a46702ec04cb9758be5032431deab024dff5637171183a7cea6f5b ;;
        Darwin-arm64) archive=macos-arm64
            digest=36bf2b005d5a87c7c343e0ddafb42f53578bf22e52a78f17c4aa74b80e71bc8a ;;
        Darwin-x86_64) archive=macos
            digest=490748e5f100ae2421aef38196ac93c76c2af86efc81edf817bc4d0af725ad44 ;;
        *) echo 'Unsupported platform. Use a Linux x86-64 workspace.' >&2; exit 2 ;;
    esac
    local py=python3.12
    command -v "$py" >/dev/null || py=python3
    "$py" -I -c 'import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else "Install CPython 3.12 with venv first")'
    for tool in make git tar curl; do command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 2; }; done
    mkdir -p "$cache"
    if [[ ! -x "$GBDK_HOME/bin/lcc" || ! -f "$cache/compiler.ok" ]]; then
        if [[ -n "${GBC_ARCHIVE:-}" ]]; then
            cp "$GBC_ARCHIVE" "$cache/gbdk.tgz"
        else
            curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 "https://github.com/gbdk-2020/gbdk-2020/releases/download/4.6.0/gbdk-$archive.tar.gz" -o "$cache/gbdk.tgz"
        fi
        "$py" -I -c 'import hashlib,sys,pathlib; sys.exit(0 if hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest()==sys.argv[2] else "GBDK checksum mismatch")' "$cache/gbdk.tgz" "$digest"
        tar xzf "$cache/gbdk.tgz" -C "$cache"
        test -x "$GBDK_HOME/bin/lcc"
        touch "$cache/compiler.ok"
    fi
    if [[ ! -x "$cache/venv/bin/gbc-agent" || ! -f "$cache/kit.ok" ]]; then
        local source="${GBC_SOURCE:-https://github.com/refluxVR/gbc-agent-devkit.git}"
        git init -q "$cache/source"
        git -C "$cache/source" fetch -q --depth=1 "$source" "$revision"
        git -C "$cache/source" checkout -q --detach "$revision"
        test "$(git -C "$cache/source" rev-parse HEAD)" = "$revision"
        "$py" -I -m venv "$cache/venv"
        local python="$cache/venv/bin/python"
        "$python" -I -m pip install --only-binary=:all: -r "$cache/source/src/gbc_agent_devkit/cloud/$lock"
        "$python" -I -m pip install --no-build-isolation --no-deps "$cache/source"
        "$python" -I -m pip check
        touch "$cache/kit.ok"
    fi
    "$cache/venv/bin/gbc-agent" verify
}
if [[ "${1:-}" == setup ]]; then setup; exit 0; fi
[[ -f "$cache/kit.ok" ]] || { echo 'Run bash scripts/gbc.sh setup first' >&2; exit 1; }
case "${1:-}" in
    make) shift; exec make "$@" ;;
    mcp) exec "$cache/venv/bin/gbc-agent-mcp" --root "$PWD" ;;
    inspect|test) exec "$cache/venv/bin/python" -I -m gbc_agent_devkit.devkit "$@" ;;
    *) exec "$cache/venv/bin/gbc-agent" "$@" ;;
esac
