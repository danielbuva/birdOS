#!/bin/sh
# The Familiar theme: its generated pictures and letters are current, both
# programs build, the slide builds too, and the real menu runs its tour on a
# computer (apps/familiar/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-familiar.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/familiar/build.sh" "$TMP/theme"
grep -q familiar "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" familiar "$TMP/slide" -DFAMILIAR_SLIDE_MS=100U
if python3 -c "import PIL" 2>/dev/null; then python3 -B "$ROOT/tools/familiar/generate-assets.py" --check; fi
python3 -c "import PIL" 2>/dev/null && command -v ffmpeg >/dev/null ||
	{ echo "skip - no ffmpeg or Pillow, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/familiar/demo.py" "$TMP/out" >"$TMP/log"
grep -q 'frame .* 13-typed' "$TMP/log"
[ -s "$TMP/out/04-systems.png" ]
[ -s "$TMP/out/08-add-to.png" ]
echo "familiar: ok"
