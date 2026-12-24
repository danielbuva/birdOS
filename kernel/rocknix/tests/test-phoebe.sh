#!/bin/sh
# The Phoebe theme: both programs build and the real menu runs its tour on a
# computer (apps/phoebe/README.md). The film needs the paintings, which are not
# in the repository: PHOEBE_ART names a folder that holds them.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-phoebe.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/tools/look/build.sh" phoebe "$TMP/bin"
grep -q phoebe "$TMP/bin/bird-launcher-early"
[ -n "${PHOEBE_ART:-}" ] && command -v ffmpeg >/dev/null && python3 -c "import PIL, numpy" 2>/dev/null ||
	{ echo "skip - no PHOEBE_ART, ffmpeg or Pillow: the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" phoebe "$TMP/out" >"$TMP/log"
[ -s "$TMP/out/09-no-art.png" ]
echo "phoebe: ok"
