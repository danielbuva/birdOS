#!/bin/bash
# Fills the package folder $1. Runs beside the source upstream.tsv names.
# CC is an AArch64 compiler for glibc 2.41 or older.
set -euo pipefail
out=$1
here=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
mkdir -p "$out/bin" "$out/LICENSES"
"$CC" -mcpu=cortex-a53 -Os -std=gnu11 -Wall -Wextra -Werror -s -ffunction-sections -fdata-sections -Wl,--gc-sections \
    -I"$here/../kit" -o "$out/bin/patches" "$here/patches-main.c" "$here/patches.c" "$here"/../kit/{bird-kit,qrcodegen}.c -lm
# Packed discs: libchdr (BSD-3-Clause, with LzmaDec, miniz and zstd inside).
"$CC" -mcpu=cortex-a53 -O2 -w -s -ffunction-sections -fdata-sections -I"$PWD/libchdr/include" -I"$PWD/libchdr" \
    -c -o "$PWD/libchdr.o" "$PWD/libchdr/unity.c"
"$CC" -mcpu=cortex-a53 -O2 -std=gnu11 -Wall -Wextra -Werror -s -Wl,--gc-sections -I"$PWD/libchdr/include" \
    -o "$out/bin/chd-unpack" "$here/chd-unpack.c" "$PWD/libchdr.o"
rm "$PWD/libchdr.o"
install -m755 "$here/patches-job" "$here/patches-after" "$out/bin/"
cp "$PWD/libchdr/LICENSE.txt" "$out/LICENSES/libchdr-BSD-3-Clause.txt"
python3 -I "$here/index.py" "$PWD/libretro-database" "$out/patch-index.tsv"
cp "$here/../../LICENSE" "$out/LICENSES/birdOS-GPL-2.0.txt"
sed -n '1,/\*\//p' "$here/../kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
cat >"$out/LICENSES/DATA" <<'TXT'
patch-index.tsv: made from libretro-database, https://github.com/libretro/libretro-database,
CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/. Changed: patched games matched to
their originals, shortened and joined. patch-index.tsv is under CC BY-SA 4.0 as well.
TXT
