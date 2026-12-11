#!/bin/sh
# Reproduce the bird-kiosk build sysroot tarball from the pinned Ubuntu arm64
# packages in sysroot-debs.tsv. Needs a Linux host with curl, dpkg-deb,
# wayland-scanner and GNU tar. The result is committed next to this script as
# bird-kiosk-sysroot-v1.tar.gz; build-bird-kiosk.sh verifies its digest.
#
# The tarball holds only headers, C runtime objects and the generated
# xdg-shell server header. No ROCKNIX or Ubuntu shared library is in it: the
# kiosk links against the exact libraries of the pinned ROCKNIX SYSTEM.

set -eu

HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
OUTPUT=${1:?usage: make-sysroot.sh OUTPUT.tar.gz}
WORK=$(mktemp -d "${TMPDIR:-/tmp}/bird-kiosk-sysroot.XXXXXX")
trap 'rm -rf "$WORK"' EXIT INT TERM HUP

mkdir -p "$WORK/debs" "$WORK/full" "$WORK/sysroot"
grep -v '^#' "$HERE/sysroot-debs.tsv" | while IFS="$(printf '\t')" read -r URL SHA; do
	[ -n "$URL" ] || continue
	DEB=$WORK/debs/${URL##*/}
	curl -fsSL -o "$DEB" "$URL"
	printf '%s  %s\n' "$SHA" "$DEB" | sha256sum -c - >/dev/null
	dpkg-deb -x "$DEB" "$WORK/full"
done

FULL=$WORK/full
ROOT=$WORK/sysroot
mkdir -p "$ROOT/usr/lib/aarch64-linux-gnu" "$ROOT/usr/lib/gcc" "$ROOT/gen"
cp -a "$FULL/usr/include" "$ROOT/usr/include"
for OBJECT in crt1.o crti.o crtn.o libc_nonshared.a; do
	cp -a "$FULL/usr/lib/aarch64-linux-gnu/$OBJECT" \
		"$ROOT/usr/lib/aarch64-linux-gnu/$OBJECT"
done
GCC_DIR=$(ls -d "$FULL"/usr/lib/gcc/aarch64-linux-gnu/*)
mkdir -p "$ROOT/usr/lib/gcc/aarch64-linux-gnu/${GCC_DIR##*/}"
for OBJECT in crtbegin.o crtend.o; do
	cp -a "$GCC_DIR/$OBJECT" \
		"$ROOT/usr/lib/gcc/aarch64-linux-gnu/${GCC_DIR##*/}/$OBJECT"
done
wayland-scanner server-header \
	"$FULL/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml" \
	"$ROOT/gen/xdg-shell-protocol.h"
# Client side, used only by the host smoke-test client.
wayland-scanner client-header \
	"$FULL/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml" \
	"$ROOT/gen/xdg-shell-client-protocol.h"
wayland-scanner private-code \
	"$FULL/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml" \
	"$ROOT/gen/xdg-shell-protocol.c"

# Deterministic archive: sorted names, fixed owner and time, no gzip header time.
tar --sort=name --owner=0 --group=0 --numeric-owner \
	--mtime='2026-12-11 00:00:00Z' -C "$ROOT" -cf - . | gzip -n -9 >"$OUTPUT"
sha256sum "$OUTPUT"
