#!/bin/sh
# The Bunting look: its package and both programs build, and it draws every Home style.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
sh "$ROOT/tools/basics/test.sh" bunting
python3 -c 'import PIL' 2>/dev/null || { echo "skip - no Pillow, the title was not checked"; exit 0; }
python3 -B "$ROOT/tools/bunting/clip-test.py"
