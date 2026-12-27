#!/bin/sh
# The Cormorant theme (tools/flock/test.sh) and its clipped row window.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
    { echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-cormorant-clip.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
clang -std=gnu11 -O2 -w -o "$TMP/clip" "$ROOT/launcher/cormorant/clip-test.c"
"$TMP/clip"
clang -std=gnu11 -O2 -w -DINK_SW=640 -DINK_SX=40 -o "$TMP/clip-narrow" "$ROOT/launcher/cormorant/clip-test.c"
"$TMP/clip-narrow"
sh "$ROOT/tools/flock/test.sh" cormorant
