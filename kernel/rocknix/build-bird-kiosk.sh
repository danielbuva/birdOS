#!/bin/sh
# Build /flash/bird/bird-kiosk: the minimal wlroots compositor that replaces
# Sway for providers that need a display server. It cross-compiles with the
# same clang/lld as the other Bird binaries, against a pinned headers-only
# sysroot (kernel/rocknix/kiosk/), and links against the exact libraries of the
# pinned ROCKNIX SYSTEM tree so its symbol and ABI resolution is the device's.
#
# usage: build-bird-kiosk.sh OUTPUT

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
CLANG=${CLANG:-/opt/homebrew/opt/llvm/bin/clang}
LLD=${LLD:-/opt/homebrew/opt/lld/bin/ld.lld}
READELF=${READELF:-/opt/homebrew/opt/llvm/bin/llvm-readelf}
SYSTEM_TREE=${SYSTEM_TREE:-$ROOT/kernel/work/rocknix-system-exact-20260701}
ARCHIVE_REPOSITORY=${BIRD_RELEASE_ARCHIVE_REPOSITORY:-danielbuva/birdOS-release-archive}
SYSROOT_TAG=toolchain-bird-kiosk-sysroot-v1
SYSROOT_NAME=bird-kiosk-sysroot-v1.tar.gz
SYSROOT_SHA=b30cddf4e137114a795f75c3850cc45908c1d0e792f81e9ea18827e1556be84b
SYSROOT_TARBALL=${BIRD_KIOSK_SYSROOT_TARBALL:-$ROOT/kernel/work/$SYSROOT_NAME}
SOURCE=$ROOT/kernel/rocknix/stock-root/bird-kiosk.c
OUTPUT=${1:?usage: build-bird-kiosk.sh OUTPUT}

fail() {
	printf 'error: %s\n' "$*" >&2
	exit 1
}

sha256() {
	if command -v shasum >/dev/null 2>&1; then
		shasum -a 256 "$1" | cut -d ' ' -f 1
	else
		sha256sum "$1" | cut -d ' ' -f 1
	fi
}

if [ ! -f "$SYSROOT_TARBALL" ]; then
	command -v gh >/dev/null 2>&1 || \
		fail "kiosk sysroot missing and gh unavailable: $SYSROOT_TARBALL"
	mkdir -p "${SYSROOT_TARBALL%/*}"
	gh release download "$SYSROOT_TAG" --repo "$ARCHIVE_REPOSITORY" \
		--pattern "$SYSROOT_NAME" --output "$SYSROOT_TARBALL.part" || \
		fail "could not download $SYSROOT_TAG/$SYSROOT_NAME"
	mv -f "$SYSROOT_TARBALL.part" "$SYSROOT_TARBALL"
fi
[ "$(sha256 "$SYSROOT_TARBALL")" = "$SYSROOT_SHA" ] || \
	fail "kiosk sysroot digest changed: $SYSROOT_TARBALL"

LIB=$SYSTEM_TREE/usr/lib
for LIBRARY in libwlroots-0.19.so libwayland-server.so.0 libxkbcommon.so.0 \
	libc.so.6 ld-linux-aarch64.so.1; do
	[ -e "$LIB/$LIBRARY" ] || fail "ROCKNIX library missing: $LIB/$LIBRARY"
done

WORK=$(mktemp -d "${TMPDIR:-/tmp}/bird-kiosk-build.XXXXXX")
trap 'rm -rf "$WORK"' EXIT INT TERM HUP
mkdir -p "$WORK/sysroot"
tar -xzf "$SYSROOT_TARBALL" -C "$WORK/sysroot"
SR=$WORK/sysroot
CRT=$SR/usr/lib/aarch64-linux-gnu
GCC_CRT=$(ls -d "$SR"/usr/lib/gcc/aarch64-linux-gnu/*)

"$CLANG" --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -std=c11 \
	-fno-ident -ffunction-sections -fdata-sections \
	-Wall -Wextra -Werror --sysroot="$SR" -isystem "$SR/usr/include" \
	-I "$SR/gen" -I "$SR/usr/include/wlroots-0.19" \
	-I "$SR/usr/include/pixman-1" -I "$SR/usr/include/libdrm" \
	-c "$SOURCE" -o "$WORK/bird-kiosk.o"

"$LLD" -o "$WORK/bird-kiosk" --hash-style=gnu --build-id=none \
	-z noexecstack -z relro -z now --as-needed --gc-sections -s \
	-dynamic-linker /lib/ld-linux-aarch64.so.1 \
	"$CRT/crt1.o" "$CRT/crti.o" "$GCC_CRT/crtbegin.o" "$WORK/bird-kiosk.o" \
	"$LIB/libwlroots-0.19.so" "$LIB/libwayland-server.so.0" \
	"$LIB/libxkbcommon.so.0" "$LIB/libc.so.6" "$CRT/libc_nonshared.a" \
	"$LIB/ld-linux-aarch64.so.1" \
	"$GCC_CRT/crtend.o" "$CRT/crtn.o" --allow-shlib-undefined

NEEDED=$("$READELF" -d "$WORK/bird-kiosk" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | \
	LC_ALL=C sort | tr '\n' ' ')
[ "$NEEDED" = 'libc.so.6 libwayland-server.so.0 libwlroots-0.19.so libxkbcommon.so.0 ' ] || \
	fail "unexpected kiosk dependencies: $NEEDED"
"$READELF" -l "$WORK/bird-kiosk" | grep -Fq '/lib/ld-linux-aarch64.so.1' || \
	fail 'kiosk interpreter is not the ROCKNIX loader'
install -m 0755 "$WORK/bird-kiosk" "$OUTPUT"
