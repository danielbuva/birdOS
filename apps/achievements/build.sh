#!/bin/sh
# Fills an app folder: sh build.sh OUT, run where the sources of upstream.tsv
# lie (docs/APPS.md). CC is a compiler for the handheld with libcurl's headers.
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
out=$1
cc=${CC:-aarch64-birdos-linux-gnu-gcc}
ra=rcheevos chd=chdr
mkdir -p "$out/bin" "$out/LICENSES" objects
build() { "$cc" -mcpu=cortex-a53 -Os -std=gnu11 -ffunction-sections -fdata-sections -DRC_DISABLE_LUA \
	-I$ra/include -I$ra/src -I$ra/src/rapi -I$chd -I$chd/include -I$chd/deps/miniz-3.1.2 \
	-I$chd/deps/lzma-26.02/include -I$chd/deps/zstd-1.6.0 "$@"; }
for file in $ra/src/rapi/*.c $ra/src/rhash/*.c $ra/src/rcheevos/*.c $ra/src/rc_util.c \
	$ra/src/rc_compat.c $ra/src/rc_version.c $chd/unity.c; do
	build -w -c "$file" -o "objects/$(basename "$file" .c).o"
done
build -s -Wall -Wextra -Werror -Wno-unused-function -Wl,--gc-sections -I"$here" -I"$root/apps/kit" -I"$root/tools/phone" \
	-o "$out/bin/achievements" "$here"/achievements.c "$here"/hash.c "$here"/disc.c "$here"/screen.c \
	"$root"/apps/kit/bird-kit.c "$root"/apps/kit/qrcodegen.c objects/*.o -lcurl -lpthread -lm
install -m755 "$here/achievements-online" "$out/bin/"
cp "$here/app.tsv" "$out/"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp $ra/LICENSE "$out/LICENSES/rcheevos-MIT.txt"
cp $chd/LICENSE.txt "$out/LICENSES/libchdr-BSD.txt"
cp $chd/deps/lzma-26.02/LICENSE "$out/LICENSES/lzma.txt"
sed -n '1,/\*\//p' $chd/deps/miniz-3.1.2/miniz.c >"$out/LICENSES/miniz-MIT.txt"
sed -n '1,/\*\//p' $chd/deps/zstd-1.6.0/zstd.h >"$out/LICENSES/zstd-BSD.txt"
sed -n '1,/\*\//p' "$root/apps/kit/qrcodegen.h" >"$out/LICENSES/qrcodegen-MIT.txt"
