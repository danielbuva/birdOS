#!/bin/bash
# page.sh OUT MUPDF: bird-page, from a MuPDF source tree. CC is an AArch64
# compiler; its g++, ar and ld are the ones beside it. MuPDF builds with its own
# copies of what it needs, without the large CJK and symbol fonts, scripting, or
# the formats no guide comes in. Used by build.sh and by the system image.
set -euo pipefail
out=$(realpath -m "$1")
mupdf=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
AR=${AR:-${CC%gcc}ar}
CXX=${CXX:-${CC%gcc}g++}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Buildroot's own make must not reach into MuPDF's.
env -u MAKEFLAGS -u MFLAGS -u MAKELEVEL -u MAKEOVERRIDES \
	make -C "$mupdf" -s -j"$(nproc)" OUT="$work" CC="$CC" CXX="$CXX" AR="$AR" LD="${CC%gcc}ld" \
	build=release verbose=no HAVE_X11=no HAVE_GLUT=no HAVE_CURL=no tesseract=no barcode=no mujs=no \
	XCFLAGS="-mcpu=cortex-a53 -DTOFU -DTOFU_CJK -DFZ_ENABLE_JS=0 -DFZ_ENABLE_XPS=0 -DFZ_ENABLE_SVG=0 \
	-DFZ_ENABLE_OCR_OUTPUT=0 -DFZ_ENABLE_DOCX_OUTPUT=0 -DFZ_ENABLE_ODT_OUTPUT=0" libs >/dev/null
mkdir -p "$out"
"$CC" -mcpu=cortex-a53 -Os -std=gnu11 -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
	-ffunction-sections -fdata-sections -Wl,--gc-sections -I"$mupdf/include" -o "$out/bird-page" \
	"$here/page.c" "$work/libmupdf.a" "$work/libmupdf-third.a" -lm
