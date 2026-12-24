#!/bin/bash
# build.sh OUT SPLEEN MUPDF: what birdOS needs for guides.
#
#   OUT/share/                goes to /usr/share/bird/guide: bird-page, get.py, titles.txt
#   OUT/bin/bird-guide        the reader by itself
#
# SPLEEN and MUPDF are the sources upstream.tsv names. CC is an AArch64 compiler
# for glibc 2.41 or older. TITLES is a titles.txt made by index.py.
set -euo pipefail
out=$(realpath -m "$1")
spleen=$(realpath "$2")
mupdf=$(realpath "$3")
here=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
AR=${AR:-${CC%gcc}ar}
CXX=${CXX:-${CC%gcc}g++}
flags=(-mcpu=cortex-a53 -Os -std=gnu11 -s -ffunction-sections -fdata-sections -Wl,--gc-sections)
mkdir -p "$out/share" "$out/bin" "$out/LICENSES"

# The header is in Git, so the system build needs no new source. Made again here
# so that a changed pin or font.py shows as a difference.
python3 -B "$here/../terminal/font.py" "$spleen" >"$here/guide-font.h"
"$CC" "${flags[@]}" -Wall -Wextra -Werror -I"$here/../kit" -o "$out/bin/bird-guide" \
	"$here/guide-main.c" "$here/guide.c" "$here"/../kit/{bird-kit,qrcodegen}.c -lm

# MuPDF with its own copies of what it needs, without the large CJK and symbol
# fonts, scripting, or the formats no guide comes in.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
make -C "$mupdf" -s -j"$(nproc)" OUT="$work" CC="$CC" CXX="$CXX" AR="$AR" LD="${CC%gcc}ld" build=release verbose=no \
	HAVE_X11=no HAVE_GLUT=no HAVE_CURL=no tesseract=no barcode=no mujs=no \
	XCFLAGS="-mcpu=cortex-a53 -DTOFU -DTOFU_CJK -DFZ_ENABLE_JS=0 -DFZ_ENABLE_XPS=0 -DFZ_ENABLE_SVG=0 \
	-DFZ_ENABLE_OCR_OUTPUT=0 -DFZ_ENABLE_DOCX_OUTPUT=0 -DFZ_ENABLE_ODT_OUTPUT=0" libs
"$CC" "${flags[@]}" -Wall -Wextra -Werror -I"$mupdf/include" -o "$out/share/bird-page" "$here/page.c" \
	"$work/libmupdf.a" "$work/libmupdf-third.a" -lm

cp "$here/get.py" "$out/share/get.py"
# Without titles.txt the reader offers no download (README, "Where guides come
# from": StrategyWiki has not been asked yet).
if [ -n "${TITLES:-}" ]; then
	cp "$TITLES" "$out/share/titles.txt"
fi
cp "$here/../../LICENSE" "$out/LICENSES/birdOS-GPL-2.0.txt"
cp "$mupdf/COPYING" "$out/LICENSES/MuPDF-AGPL-3.0.txt"
cp "$spleen/LICENSE" "$out/LICENSES/Spleen-BSD-2-Clause.txt"
sed -n '1,/\*\//p' "$here/../kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
