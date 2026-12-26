#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The layouts' timing kit (kit.sh), built from this checkout on a computer that
# has no AArch64 C library, a Mac for one: tools/look/c-kit.sh OUT
# It needs clang with ld.lld, Python with Pillow, tar with zstd, ar and curl.
# The C library and headers are Ubuntu's cross packages, fetched once into
# OUT/sysroot-cache and checked. The covers are made up, at the sizes of real
# ones, so nothing private is in the kit.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:?usage: c-kit.sh OUT}
mkdir -p "$out"
out=$(cd "$out" && pwd)
cache=$out/sysroot-cache
sysroot=$cache/root
if [ ! -f "$sysroot/.done" ]; then
	rm -rf "$sysroot"
	mkdir -p "$cache/deb" "$sysroot/usr/lib/gcc/aarch64-linux-gnu"
	while read -r name pool sum; do
		deb=$cache/deb/$name
		[ -f "$deb" ] || curl -fsSL -o "$deb" "http://archive.ubuntu.com/ubuntu/pool/$pool/$name" ||
			curl -fsSL -o "$deb" "https://launchpad.net/ubuntu/+archive/primary/+files/$name"
		python3 -I -c 'import hashlib,sys; sys.exit(hashlib.sha512(open(sys.argv[1],"rb").read()).hexdigest()!=sys.argv[2])' \
			"$deb" "$sum" || { echo "c-kit: $name is not the expected file" >&2; rm -f "$deb"; exit 1; }
		rm -rf "$cache/un" && mkdir "$cache/un"
		(cd "$cache/un" && ar x "$deb" && tar -xf data.tar.*)
		mkdir -p "$cache/usr" && cp -R "$cache/un/usr/." "$cache/usr"
	done <<'PACKAGES'
libc6-dev-arm64-cross_2.39-0ubuntu8cross1_all.deb main/c/cross-toolchain-base a521ff20351710728e4d419d0376550a60bc3b90ce283213d83998cbebfc61be5040f3e26f5a26e859fd9c89f0dd0196628a3357ca9c5df4cb44925be70a9e3c
linux-libc-dev-arm64-cross_6.8.0-25.25cross1_all.deb main/c/cross-toolchain-base d27ac60599c276e028968eab45f1e0cac63de917e812946a11ac66f36cc09aa88c01bd3d2cedbdb0076e1b073e53c5f0ba6b52a684c1a1b65643ce5bb7866a38
libgcc-14-dev-arm64-cross_14.2.0-4ubuntu2~24.04.2cross1_all.deb universe/g/gcc-14-cross 15fce69d41a588b2a49a2012b2a09a574bb5dbfc88d99b0907be8737688926af333e7e0bd7625df999a8f197fe6787089fa71175d70d92764e37eb6be3bd6d72
PACKAGES
	cp -R "$cache/usr/aarch64-linux-gnu/include" "$cache/usr/aarch64-linux-gnu/lib" "$sysroot/usr/"
	cp -R "$cache/usr/lib/gcc-cross/aarch64-linux-gnu/14" "$sysroot/usr/lib/gcc/aarch64-linux-gnu/"
	rm -rf "$cache/un" "$cache/usr"
	touch "$sysroot/.done"
fi
CC="${CC:-clang} --sysroot=$sysroot --gcc-install-dir=$sysroot/usr/lib/gcc/aarch64-linux-gnu/14" \
	BIRD_COVERS_MADE=1 sh "$root/tools/look/kit.sh" "$out/kit" \
	harrier osprey rook bunting wagtail sparrow >/dev/null
echo "c-kit: built from $(git -C "$root" rev-parse --short HEAD) into $out/kit"
(cd "$out/kit" && cat SHA256SUMS)
