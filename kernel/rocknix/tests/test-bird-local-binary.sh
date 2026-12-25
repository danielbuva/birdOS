#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
HELPER=$ROOT/kernel/rocknix/build-bird-local-binary.sh
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-local-binary.XXXXXX")
TMP=$(CDPATH= cd -- "$TMP" && pwd -P)
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

CLANG=${CLANG:-/opt/homebrew/opt/llvm/bin/clang}
LLD=${LLD:-/opt/homebrew/opt/lld/bin/ld.lld}
READELF=${READELF:-/opt/homebrew/opt/llvm/bin/llvm-readelf}

fail() {
	printf 'FAIL: %s\n' "$*" >&2
	exit 1
}

# The recorded command contract is part of release provenance. Keep the exact
# pre-extraction spelling, ordering, modes and deliberate empty-flag spacing.
sh "$HELPER" --contract final >"$TMP/final.actual"
grep -Fq "input tester exceeded its binary budget" "$HELPER"
{
	printf '%s\n' 'final-launcher-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -Wno-unused-function -DROM_ROOT="/storage/roms" -DLIVE_STORAGE_ROOT="/storage" -DFAVORITES_PATH="/storage/bird-data/Bird/state/favorites.txt" -DFAVORITES_TEMP="/storage/bird-data/Bird/state/favorites.tmp" -DRECENT_PATH="/storage/bird-data/Bird/state/recent.txt" -DRECENT_TEMP="/storage/bird-data/Bird/state/recent.tmp" -DBIRD_STATIC_BASE_PATH="/flash/bird/launcher-base.xrgb" -DPERSIST_UI_STATE  -c launcher/bird-launcher.c'
	printf '%s\n' 'final-launcher-link\trelease\t-static -O2 --gc-sections --build-id=none -z noexecstack -s -e _start'
	printf '%s\n' 'bird-pidwait-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -c launcher/bird-pidwait.c'
	printf '%s\n' 'bird-fixed-controls-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -I launcher -c kernel/rocknix/stock-root/bird-fixed-controls.c'
	printf '%s\n' 'bird-mpv-controls-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -I launcher -c kernel/rocknix/stock-root/bird-mpv-controls.c'
	printf '%s\n' 'bird-input-tester-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -I launcher -c launcher/bird-input-tester.c'
	printf '%s\n' 'bird-powerstate-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -c launcher/bird-powerstate.c'
	printf '%s\n' 'small-worker-link\trelease\t-static --gc-sections --build-id=none -z noexecstack -s -e _start'
	printf '%s\n' 'mpv-position-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -fPIC -fstack-protector-strong -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -c kernel/rocknix/stock-root/mpv-stock.c'
	printf '%s\n' 'mpv-position-link\trelease\t-shared -s --build-id=none -z now -z relro -z noexecstack -z max-page-size=4096'
} | sed 's/\\t/'"$(printf '\t')"'/g' >"$TMP/final.expected"
cmp "$TMP/final.expected" "$TMP/final.actual" || \
	fail 'final command contract changed during extraction'

sh "$HELPER" --contract early >"$TMP/early.actual"
{
	printf '%s\n' 'early-launcher-compile\trelease\t--target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -Wno-unused-function -DROM_ROOT="/storage/roms" -DLIVE_STORAGE_ROOT="/storage" -DFAVORITES_PATH="/storage/bird-data/Bird/state/favorites.txt" -DFAVORITES_TEMP="/storage/bird-data/Bird/state/favorites.tmp" -DRECENT_PATH="/storage/bird-data/Bird/state/recent.txt" -DRECENT_TEMP="/storage/bird-data/Bird/state/recent.tmp" -DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action" -DSTORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready" -DSTORAGE_READY_SIGNAL="/run/bird/bird-storage-ready" -DPERSIST_UI_STATE -DDEVICE_WAIT_MS=20000UL   -DBIRD_STATIC_BASE_PATH="/opt/bird/launcher-base.xrgb" -c launcher/bird-launcher.c'
	printf '%s\n' 'early-launcher-link\trelease\t-static -O2 --gc-sections --build-id=none -z noexecstack -s -e _start'
} | sed 's/\\t/'"$(printf '\t')"'/g' >"$TMP/early.expected"
cmp "$TMP/early.expected" "$TMP/early.actual" || \
	fail 'early command contract changed during extraction'

for VARIANT in final early; do
	BIRD_CART_THEME=0 sh "$HELPER" --contract "$VARIANT" >"$TMP/off"
	cmp "$TMP/$VARIANT.actual" "$TMP/off"
	BIRD_CART_THEME=1 sh "$HELPER" --contract "$VARIANT" >"$TMP/flag"
	grep -Fq -- '-DBIRD_CART_THEME_PATH="/storage/bird-data/Bird/themes/cart.birdtheme"' "$TMP/flag"
	for THEME in cart-bird cart-bird-gb cart-original-gba; do
		BIRD_CART_THEME=$THEME sh "$HELPER" --contract "$VARIANT" >"$TMP/named"
		cmp "$TMP/flag" "$TMP/named"
	done
done

# A private launcher tree lets the dev workflow compile generated headers and
# launcher bytes without modifying the checkout. It must never change the
# canonical provenance spelling, and unsafe override paths fail before compile.
OVERRIDE=$TMP/launcher-override
mkdir -p "$OVERRIDE"
OVERRIDE=$(CDPATH= cd -- "$OVERRIDE" && pwd -P)
cp "$ROOT/launcher/bird-launcher.c" "$ROOT/launcher/catalog.generated.h" \
	"$ROOT/launcher/bird-device-contract.h" "$ROOT/launcher/theme.generated.h" \
	"$ROOT/launcher/bird-menu-dim.h" "$ROOT/launcher/bird-battery-policy.h" \
	"$ROOT/launcher/menu.generated.h" "$ROOT/launcher/bird-menu-tree.h" \
	"$ROOT/launcher/bird-pictures.h" "$ROOT/launcher/bird-search.h" "$ROOT/launcher/bird-choices.h" \
	"$ROOT/launcher/emulators.generated.h" \
	"$ROOT/launcher/bird-person.h" "$ROOT/launcher/bird-menu-extras.h" "$ROOT/launcher/bird-ahead.h" \
	"$ROOT/launcher/bird-collections.h" "$ROOT/launcher/bird-quick.h" \
	"$ROOT/launcher/bird-quick-style.h" "$ROOT/apps/scraper/bird-art.h" "$OVERRIDE/"
BIRD_LOCAL_LAUNCHER_DIR=$OVERRIDE sh "$HELPER" --contract final \
	>"$TMP/final.override-contract"
BIRD_LOCAL_LAUNCHER_DIR=$OVERRIDE sh "$HELPER" --contract early \
	>"$TMP/early.override-contract"
cmp "$TMP/final.actual" "$TMP/final.override-contract" || \
	fail 'launcher source override changed the final recorded command contract'
cmp "$TMP/early.actual" "$TMP/early.override-contract" || \
	fail 'launcher source override changed the early recorded command contract'
if BIRD_LOCAL_LAUNCHER_DIR=relative/path sh "$HELPER" --contract final \
	>"$TMP/relative.out" 2>"$TMP/relative.err"; then
	fail 'relative launcher source override was accepted'
fi
grep -Fq 'launcher directory must be absolute' "$TMP/relative.err" || \
	fail 'relative launcher source rejection was not diagnostic'
ln -s "$OVERRIDE" "$TMP/launcher-override-link"
if BIRD_LOCAL_LAUNCHER_DIR=$TMP/launcher-override-link \
	sh "$HELPER" --contract final >"$TMP/symlink.out" 2>"$TMP/symlink.err"; then
	fail 'symlinked launcher source override was accepted'
fi
grep -Fq 'missing, unsafe, or symlinked' "$TMP/symlink.err" || \
	fail 'symlinked launcher source rejection was not diagnostic'

BIRD_LAUNCHER_PROFILE=profile sh "$HELPER" --contract final \
	>"$TMP/profile.contract"
grep -Fq 'final-launcher-compile' "$TMP/profile.contract" &&
	grep -Fq -- '-DPERSIST_UI_STATE -DBIRD_PROFILE -c launcher/bird-launcher.c' \
		"$TMP/profile.contract" || fail 'profile launcher contract changed'
BIRD_REUSE_UBOOT_FRAME=1 sh "$HELPER" --contract early \
	>"$TMP/reuse.contract"
grep -Fq -- '-DBIRD_BOOT_FRAME_ASSET_ID=0x2e3c6b4839e45bf0UL' \
	"$TMP/reuse.contract" || fail 'verified frame-reuse contract changed'
if grep -Fq 'BIRD_STATIC_BASE_PATH' "$TMP/reuse.contract"; then
	fail 'verified frame-reuse contract retained the early static base'
fi
if BIRD_LAUNCHER_PROFILE=deep sh "$HELPER" --contract final \
	>"$TMP/deep.out" 2>"$TMP/deep.err"; then
	fail 'host-only deep profiling was accepted by the production helper'
fi
grep -Fq 'BIRD_PROFILE_DEEP is host-test-only' "$TMP/deep.err" ||
	fail 'deep-profile rejection was not diagnostic'

# When the pinned LLVM tools are present, compare every resulting ELF with the
# previous in-builder command recipe. No source or asset fixture is substituted.
for TOOL in "$CLANG" "$LLD" "$READELF"; do
	if [ ! -x "$TOOL" ]; then
		printf 'bird local binary tests: PASS (byte identity skipped; missing %s)\n' \
			"$TOOL"
		exit 0
	fi
done
mkdir -p "$TMP/legacy" "$TMP/shared"

legacy_link() {
	"$LLD" -static ${LINK_EXTRA:-} --gc-sections --build-id=none -z noexecstack -s \
		-e _start -o "$2" "$1"
}

legacy_launcher() {
	VARIANT=$1
	OBJECT=$2
	OUTPUT=$3
	set -- --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 \
		-ffreestanding -ffunction-sections -fdata-sections \
		-fno-builtin -fno-stack-protector -fno-unwind-tables \
		-fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden \
		-nostdlib -Wall -Wextra -Werror -Wno-unused-function \
		'-DROM_ROOT="/storage/roms"' \
		'-DLIVE_STORAGE_ROOT="/storage"' \
		'-DFAVORITES_PATH="/storage/bird-data/Bird/state/favorites.txt"' \
		'-DFAVORITES_TEMP="/storage/bird-data/Bird/state/favorites.tmp"' \
		'-DRECENT_PATH="/storage/bird-data/Bird/state/recent.txt"' \
		'-DRECENT_TEMP="/storage/bird-data/Bird/state/recent.tmp"'
	case "$VARIANT" in
		final-launcher)
			set -- "$@" '-DBIRD_STATIC_BASE_PATH="/flash/bird/launcher-base.xrgb"' \
				-DPERSIST_UI_STATE
			;;
		early-launcher)
			set -- "$@" '-DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"' \
				'-DSTORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready"' \
				'-DSTORAGE_READY_SIGNAL="/run/bird/bird-storage-ready"' \
				-DPERSIST_UI_STATE -DDEVICE_WAIT_MS=20000UL \
				'-DBIRD_STATIC_BASE_PATH="/opt/bird/launcher-base.xrgb"'
			;;
	esac
	"$CLANG" "$@" -c "$ROOT/launcher/bird-launcher.c" -o "$OBJECT"
	LINK_EXTRA=-O2 legacy_link "$OBJECT" "$OUTPUT"
}

legacy_worker() {
	COMPONENT=$1
	OBJECT=$2
	OUTPUT=$3
	case "$COMPONENT" in
		bird-sha256) SOURCE=$ROOT/kernel/rocknix/stock-root/bird-sha256.c; INCLUDE=0 ;;
		bird-card-keys) SOURCE=$ROOT/launcher/bird-card-keys.c; INCLUDE=1 ;;
		bird-early-fifo) SOURCE=$ROOT/kernel/rocknix/stock-root/bird-early-fifo.c; INCLUDE=0 ;;
		bird-wait-tf1) SOURCE=$ROOT/kernel/rocknix/stock-root/bird-wait-tf1.c; INCLUDE=0 ;;
		bird-hand-over) SOURCE=$ROOT/kernel/rocknix/stock-root/bird-hand-over.c; INCLUDE=0 ;;
		bird-pidwait) SOURCE=$ROOT/launcher/bird-pidwait.c; INCLUDE=0 ;;
		bird-powerstate) SOURCE=$ROOT/launcher/bird-powerstate.c; INCLUDE=0 ;;
		bird-fixed-controls)
			SOURCE=$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c
			INCLUDE=1
			;;
		bird-mpv-controls)
			SOURCE=$ROOT/kernel/rocknix/stock-root/bird-mpv-controls.c
			INCLUDE=1
			;;
		bird-input-tester)
			SOURCE=$ROOT/launcher/bird-input-tester.c
			INCLUDE=1
			;;
	esac
	set -- --target=aarch64-linux-gnu -mcpu=cortex-a53 -Os \
		-ffreestanding -ffunction-sections -fdata-sections \
		-fno-builtin -fno-stack-protector -fno-unwind-tables \
		-fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden \
		-nostdlib -Wall -Wextra -Werror
	[ "$INCLUDE" -eq 0 ] || set -- "$@" -I "$ROOT/launcher"
	"$CLANG" "$@" -c "$SOURCE" -o "$OBJECT"
	legacy_link "$OBJECT" "$OUTPUT"
}

for COPY in first second; do
	CLANG="$CLANG" LLD="$LLD" READELF="$READELF" sh "$HELPER" \
		--build mpv-position --object "$TMP/shared/$COPY.o" --output "$TMP/shared/$COPY.so"
	"$READELF" -h "$TMP/shared/$COPY.so" | grep -q 'Type:.*DYN'
done
cmp "$TMP/shared/first.so" "$TMP/shared/second.so"

for COMPONENT in final-launcher early-launcher; do
	legacy_launcher "$COMPONENT" "$TMP/legacy/$COMPONENT.o" \
		"$TMP/legacy/$COMPONENT"
	CLANG="$CLANG" LLD="$LLD" READELF="$READELF" sh "$HELPER" \
		--build "$COMPONENT" --object "$TMP/shared/$COMPONENT.o" \
		--output "$TMP/shared/$COMPONENT"
	cmp "$TMP/legacy/$COMPONENT" "$TMP/shared/$COMPONENT" ||
		fail "$COMPONENT output is not byte-identical to the previous recipe"
	for THEME in 0 1 cart-bird-gb; do
		BIRD_CART_THEME=$THEME CLANG="$CLANG" LLD="$LLD" READELF="$READELF" \
			sh "$HELPER" --build "$COMPONENT" --object "$TMP/shared/$COMPONENT.o" \
			--output "$TMP/shared/$COMPONENT-$THEME"
	done
	cmp "$TMP/shared/$COMPONENT" "$TMP/shared/$COMPONENT-0"
	cmp "$TMP/shared/$COMPONENT-1" "$TMP/shared/$COMPONENT-cart-bird-gb"
	BIRD_LAUNCHER_PROFILE=profile CLANG="$CLANG" LLD="$LLD" \
		READELF="$READELF" sh "$HELPER" --build "$COMPONENT" \
		--object "$TMP/shared/$COMPONENT-profile.o" \
		--output "$TMP/shared/$COMPONENT-profile"
done

for COMPONENT in bird-early-fifo bird-card-keys bird-wait-tf1 bird-hand-over bird-sha256 bird-pidwait bird-powerstate bird-fixed-controls \
	bird-mpv-controls bird-input-tester; do
	legacy_worker "$COMPONENT" "$TMP/legacy/$COMPONENT.o" \
		"$TMP/legacy/$COMPONENT"
	CLANG="$CLANG" LLD="$LLD" READELF="$READELF" sh "$HELPER" \
		--build "$COMPONENT" --object "$TMP/shared/$COMPONENT.o" \
		--output "$TMP/shared/$COMPONENT"
	cmp "$TMP/legacy/$COMPONENT" "$TMP/shared/$COMPONENT" ||
		fail "$COMPONENT output is not byte-identical to the previous recipe"
done

# Exercise the real recovery sample with fixture syscalls. A missing node, a
# short read or a failed ioctl must not publish either key state.
cat >"$TMP/volume.c" <<'EOF'
#include <assert.h>
#include <string.h>
static long syscall4(long, long, long, long, long);
EOF
sed '/^static long syscall4(/,/^}/d; /^static void start_c(/,$d' \
	"$ROOT/launcher/bird-card-keys.c" >>"$TMP/volume.c"
cat >>"$TMP/volume.c" <<'EOF'
static const char *node = "/dev/input/event2";
static int bytes = 96, bit, bit2, output, closed, calls, missing;
static long syscall4(long nr, long a, long b, long c, long d) {
    calls++;
    if (nr == 56) {
        assert(!strcmp((const char *)b, node));
        return missing ? -2 : 3;
    }
    if (nr == 57 && a == 3) return 0;
    if (nr == 29 && a == 3 && b == EVIOCGKEY_768) {
        memset((void *)c, 0, 96);
        ((u8 *)c)[bit/8] = 1 << (bit%8);
        ((u8 *)c)[bit2/8] |= 1 << (bit2%8);
        return bytes;
    }
    if (nr == 64 && a == 1 && c == 1 && !output && !closed) {
        output = *(const char *)b;
        return 1;
    }
    assert(nr == 57 && a == 1 && output && !closed);
    closed = 1;
    return 0;
}
int main(void) {
    bit = bit2 = 115;
    assert(!volume_down() && output == '0' && closed);
    output = closed = 0;
    bit = bit2 = 114;
    assert(!volume_down() && output == '1' && closed);
    output = closed = 0;
    bytes = 14;
    assert(volume_down() && !output);
    bytes = -1;
    assert(volume_down() && !output);
    bytes = 96;
    missing = 1;
    assert(volume_down() && !output);

    /* L2 and R2: only the built-in gamepad's node, one open and one sample. */
    node = "/dev/input/event4";
    calls = 0;
    assert(probe() == -1 && calls == 1);
    missing = 0;
    bit = 312;
    bit2 = 313;
    calls = 0;
    assert(probe() == 1 && calls == 3);
    bit2 = 312;
    assert(!probe());
    bit = bit2 = 313;
    assert(!probe());
    bytes = 39;
    assert(probe() == -1);
    bytes = -1;
    assert(probe() == -1);
}
EOF
"$CLANG" -I "$ROOT/launcher" "$TMP/volume.c" -o "$TMP/volume"
"$TMP/volume"

# Exercise the actual freestanding worker and the independent AF_ALG implementation.
# Seven descriptors allow stdio, two sockets and only the current and next files.
if [ "$#" -eq 1 ]; then
	IMAGE=$1/linux/Image
	python3 -I - "$ROOT" "$TMP" "$IMAGE" <<'PY'
from pathlib import Path
import hashlib
import runpy
import subprocess
import sys

root, tmp, image = map(Path, sys.argv[1:])
record = runpy.run_path(str(root / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]
files = {"empty": b"", "abc": b"abc", "block": bytes(32768), "large": bytes(1 << 20) + b"tail"}
names = ["empty", "empty", "abc", "block"] * 17 + ["large", "abc"]
expected = "\n".join(hashlib.sha256(files[name]).hexdigest() for name in names)
script = f"""#!/usr/bin/sh
set -eu
cd /
# Background ash jobs need /dev/null. No gamepad in this guest.
/usr/bin/busybox mount -t devtmpfs devtmpfs /dev
[ -z "$(/keys --volume-down &)" ]
if /keys --volume-down; then exit 1; fi
/keys &
pid=$!
actual=$(ulimit -n 7 && exec /worker {' '.join(names)})
status=0
wait "$pid" || status=$?
[ "$status" = 1 ]
[ "$actual" = '{expected}' ]
[ "$(/worker large)" = '{hashlib.sha256(files["large"]).hexdigest()}' ]
reject() {{
    /worker "$@" && exit 1
    [ "$?" = 1 ]
}}
reject
reject missing abc
reject abc missing
reject abc block missing
reject abc /
exec /usr/bin/busybox poweroff -f
"""
archive = record("worker", (tmp / "shared/bird-sha256").read_bytes(), 0o100755)
archive += record("keys", (tmp / "shared/bird-card-keys").read_bytes(), 0o100755)
archive += b"".join(record(name, data) for name, data in files.items())
archive += record("check", script.encode(), 0o100755) + record("TRAILER!!!")
overlay = tmp / "worker.cpio"
base = (image.parents[1] / "early/base.cpio.gz").read_bytes()
overlay.write_bytes(base + bytes(-len(base) % 512) + archive + bytes(-len(archive) % 512))
# A failed PID 1 assertion leaves the VM stopped until the timeout.
subprocess.run(["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
                "-m", "256", "-nodefaults", "-nographic", "-nic", "none", "-kernel", str(image),
                "-initrd", str(overlay), "-append", "rdinit=/check panic=0"],
               check=True, timeout=15, stdin=subprocess.DEVNULL)
print("ok - missing gamepad fallback, bounded read-ahead, ordered SHA-256 through EOF and file errors")
PY
fi

# Prove the override controls launcher source/header lookup and worker includes,
# while pidwait and powerstate remain sourced from the canonical launcher tree.
printf '%s\n' '#error "override header selected"' \
	>"$OVERRIDE/bird-device-contract.h"
if BIRD_LOCAL_LAUNCHER_DIR=$OVERRIDE CLANG="$CLANG" LLD="$LLD" \
	READELF="$READELF" sh "$HELPER" --build final-launcher \
	--object "$TMP/shared/override-fail-launcher.o" \
	--output "$TMP/shared/override-fail-launcher" \
	>"$TMP/override-launcher.out" 2>"$TMP/override-launcher.err"; then
	fail 'launcher build ignored its private generated header'
fi
grep -Fq 'override header selected' "$TMP/override-launcher.err" || \
	fail 'launcher override failure did not come from the private header'
if BIRD_LOCAL_LAUNCHER_DIR=$OVERRIDE CLANG="$CLANG" LLD="$LLD" \
	READELF="$READELF" sh "$HELPER" --build bird-fixed-controls \
	--object "$TMP/shared/override-fail-controls.o" \
	--output "$TMP/shared/override-fail-controls" \
	>"$TMP/override-controls.out" 2>"$TMP/override-controls.err"; then
	fail 'fixed controls ignored the private generated-header include root'
fi
grep -Fq 'override header selected' "$TMP/override-controls.err" || \
	fail 'controls override failure did not come from the private header'
cp "$ROOT/launcher/bird-device-contract.h" \
	"$OVERRIDE/bird-device-contract.h"
for COMPONENT in final-launcher early-launcher bird-fixed-controls \
	bird-mpv-controls bird-input-tester bird-pidwait bird-powerstate; do
	BIRD_LOCAL_LAUNCHER_DIR=$OVERRIDE CLANG="$CLANG" LLD="$LLD" \
		READELF="$READELF" sh "$HELPER" --build "$COMPONENT" \
		--object "$TMP/shared/override-$COMPONENT.o" \
		--output "$TMP/shared/override-$COMPONENT"
done

printf 'bird local binary tests: PASS\n'
