#!/bin/bash
# app.py runs this in a folder that holds the sources of upstream.tsv. $1 is the package folder.
# CC and CXX are compilers for AArch64 and glibc 2.41 or older. All libraries are built in,
# so nothing here depends on what the system carries.
set -euo pipefail
out=$(realpath -m "$1")
here=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
CXX=${CXX:-aarch64-linux-gnu-g++}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
lib=$work/lib
mkdir -p "$out/bin" "$out/LICENSES" "$lib"
small="-mcpu=cortex-a53 -ffunction-sections -fdata-sections"

# name, folder, options
add() {
	local name=$1 from=$2
	shift 2
	cmake -S "$from" -B "$work/$name" -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 \
		-DCMAKE_C_COMPILER="$CC" -DCMAKE_CXX_COMPILER="$CXX" -DCMAKE_BUILD_TYPE=Release \
		-DCMAKE_C_FLAGS="$small" -DCMAKE_CXX_FLAGS="$small" -DCMAKE_INSTALL_PREFIX="$lib" \
		-DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_PREFIX_PATH="$lib" -DCMAKE_FIND_ROOT_PATH="$lib" \
		-DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY \
		-DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
		-DBUILD_SHARED_LIBS=OFF "$@" >"$work/$name.log" 2>&1 &&
		cmake --build "$work/$name" -j"$(getconf _NPROCESSORS_ONLN)" >>"$work/$name.log" 2>&1 &&
		cmake --install "$work/$name" >>"$work/$name.log" 2>&1 || {
		tail -40 "$work/$name.log" >&2
		return 1
	}
}
add jpeg libjpeg-turbo -DENABLE_SHARED=OFF -DWITH_TURBOJPEG=OFF -DWITH_TOOLS=OFF -DWITH_TESTS=OFF -DREQUIRE_SIMD=ON
add zlib zlib -DZLIB_BUILD_SHARED=OFF -DZLIB_BUILD_TESTING=OFF -DZLIB_BUILD_EXAMPLES=OFF
add png libpng -DPNG_SHARED=OFF -DPNG_TESTS=OFF -DPNG_TOOLS=OFF -DPNG_FRAMEWORK=OFF
add webp libwebp -DWEBP_BUILD_ANIM_UTILS=OFF -DWEBP_BUILD_CWEBP=OFF -DWEBP_BUILD_DWEBP=OFF -DWEBP_BUILD_GIF2WEBP=OFF \
	-DWEBP_BUILD_IMG2WEBP=OFF -DWEBP_BUILD_VWEBP=OFF -DWEBP_BUILD_WEBPINFO=OFF -DWEBP_BUILD_WEBPMUX=OFF \
	-DWEBP_BUILD_EXTRAS=OFF -DWEBP_BUILD_LIBWEBPMUX=OFF
add de265 libde265 -DENABLE_SDL=OFF
export PKG_CONFIG_LIBDIR=$lib/lib/pkgconfig
add heif libheif -DENABLE_PLUGIN_LOADING=OFF -DWITH_LIBDE265=ON -DWITH_X265=OFF -DWITH_X264=OFF \
	-DWITH_OpenH264_DECODER=OFF -DWITH_AOM_DECODER=OFF -DWITH_AOM_ENCODER=OFF -DWITH_LIBSHARPYUV=OFF \
	-DWITH_EXAMPLES=OFF -DWITH_GDK_PIXBUF=OFF -DBUILD_TESTING=OFF -DBUILD_DOCUMENTATION=OFF \
	-DWITH_HEADER_COMPRESSION=OFF

read -ra flags <<<"$small -O2 -std=gnu11 -Wall -Wextra -Werror -I$lib/include -I$PWD/stb"
# Preserve assertions, but do not embed the enclosing checkout or source workspace in them.
flags+=("-ffile-prefix-map=$(cd "$here/../.." && pwd)=." "-ffile-prefix-map=$PWD=.")
objects=()
for file in photos decode scale heic ../kit/bird-kit ../kit/qrcodegen; do
	object=$work/$(basename "$file").o
	"$CC" "${flags[@]}" -c -o "$object" "$here/$file.c"
	[ "$file" = heic ] || objects+=("$object")
done
"$CC" -s -Wl,--gc-sections -o "$out/bin/photos" "${objects[@]}" \
	"$lib"/lib/{libjpeg,libpng16,libz,libwebp,libsharpyuv}.a -lm -lpthread
"$CXX" -s -Wl,--gc-sections -o "$out/bin/photos-heic" "$work/heic.o" "$work/scale.o" \
	"$lib"/lib/{libheif,libde265}.a -lm -lpthread

cp libjpeg-turbo/LICENSE.md "$out/LICENSES/libjpeg-turbo.md"
cp libpng/LICENSE "$out/LICENSES/libpng.txt"
cp zlib/LICENSE "$out/LICENSES/zlib.txt"
cp libwebp/COPYING "$out/LICENSES/libwebp-BSD-3-Clause.txt"
cp stb/LICENSE "$out/LICENSES/stb-MIT.txt"
cp libheif/COPYING "$out/LICENSES/libheif-LGPL-3.0.txt"
cp libde265/COPYING "$out/LICENSES/libde265-LGPL-3.0.txt"
cp "$here/../../LICENSE" "$out/LICENSES/birdOS-GPL-2.0-or-later.txt"
cp "$here/../../LICENSES/GPL-3.0.txt" "$out/LICENSES/"
sed -n '1,/\*\//p' "$here/../kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
