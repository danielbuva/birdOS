#!/bin/sh
# Build a small external initramfs overlay. Linux unpacks it over the exact
# embedded ROCKNIX archive or the isolated source build's early archive.

set -eu

configure_reproducible_build_environment() {
	# Directory modes and timestamp parsing must not depend on the caller.
	umask 022
	LC_ALL=C
	TZ=UTC
	export LC_ALL TZ
}
configure_reproducible_build_environment

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
RELEASE_ID=${BIRD_RELEASE_ID:-v0.0.0-unbuilt}
OUTPUT=${OUTPUT:-$ROOT/kernel/work/bird-rocknix-stock-root-$RELEASE_ID}
OFFICIAL_INIT=${OFFICIAL_INIT:-$ROOT/kernel/work/rocknix-official-initramfs-20260701/ramdisk/init}
JOYPAD=${JOYPAD:-$ROOT/kernel/work/rocknix-system-exact-20260701/usr/lib/kernel-overlays/base/lib/modules/7.0.11/rocknix-joypad/rocknix-singleadc-joypad.ko}
CLANG=${CLANG:-/opt/homebrew/opt/llvm/bin/clang}
LLD=${LLD:-/opt/homebrew/opt/lld/bin/ld.lld}
READELF=${READELF:-/opt/homebrew/opt/llvm/bin/llvm-readelf}
INIT_BUSYBOX=${INIT_BUSYBOX:-$ROOT/kernel/work/rocknix-official-initramfs-20260701/ramdisk/usr/bin/busybox}

case "$OUTPUT" in
	/*) ;;
	*) OUTPUT=$PWD/$OUTPUT ;;
esac

OFFICIAL_INIT_SHA=3473415af0cf5df44e70259c3392817b1df421a12a617ec083ec018ff51dbc48
INIT_BUSYBOX_SHA=5ee3d20d8ea5fd9b3ba5109da80599eaf46a5a337d9e40d4c67d28eef44d5dc8

fail() {
	printf 'error: %s\n' "$*" >&2
	exit 1
}

# The launcher wallpaper digest. A configurator theme (BIRD_BACKDROP) must also
# pin the static base the browser generated, so the build proves it reproduced
# exactly those bytes.
if [ -n "${BIRD_BACKDROP:-}" ]; then
	BIRD_STATIC_BASE_SHA256=${BIRD_BACKDROP_STATIC_SHA256:-}
	printf '%s\n' "$BIRD_STATIC_BASE_SHA256" | grep -Eqx '[0-9a-f]{64}' || \
		fail 'BIRD_BACKDROP needs BIRD_BACKDROP_STATIC_SHA256 (theme.tsv static-base-sha256)'
else
	BIRD_STATIC_BASE_SHA256=017dfa6aade7a27340bb5f92965067d3cb4c1ef948bddcb7febf6f8194b6091d
fi

# This explicit test entry writes only a new directory in the private
# source tree. No environment flag can change the production input pins.
SOURCE_OVERLAY=0
if [ "$#" -ne 0 ]; then
	[ "$#" -eq 2 ] && [ "$1" = --source-overlay ] && [ -d "$2" ] || fail 'invalid overlay arguments'
	[ -z "${BIRD_KERNEL_AUTHORITY:-}" ] || fail 'source overlay cannot select a release kernel'
	SOURCE_OVERLAY=1
	OFFICIAL_INIT=$2/init.template
	INIT_BUSYBOX=$2/early/busybox
	JOYPAD=$2/linux/rocknix-singleadc-joypad.c
	EMBED_JOYPAD=0
	grep -Fxq kernel/drivers/input/joystick/rocknix-singleadc-joypad.ko "$2/linux/modules.builtin" || fail 'missing built-in joypad'
	OUTPUT=$(cd "$2" && pwd)/overlay
	mkdir "$OUTPUT" && mkdir "$OUTPUT/build" "$OUTPUT/card" || fail 'source overlay exists'
else
	case "${BIRD_KERNEL_AUTHORITY:-stock}" in
		stock) JOYPAD_SHA=a8ac6cacfa89672fa08dec7fa02179bb108a4a2303fd5c1eb5834f916089b79b; EMBED_JOYPAD=1 ;;
		source-parity) JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05; EMBED_JOYPAD=1 ;;
		source-builtin-input) JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05; EMBED_JOYPAD=0 ;;
		source-single-gpio-read) JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05; EMBED_JOYPAD=0 ;;
		source-single-input-sync) JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05; EMBED_JOYPAD=0 ;;
		source-changed-input-sync) JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05; EMBED_JOYPAD=0 ;;
		source-fixed-gpio-fastpath) JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05; EMBED_JOYPAD=0 ;;
		source-irq-buttons|source-irq-buttons-lz4|source-no-raid6-benchmark|source-deferred-wifi|source-fixed-xor) JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05; EMBED_JOYPAD=0 ;;
		source-trim1) JOYPAD_SHA=acae74c4b940616a05d76243eef128223a1a46da780fcb1ed1b11281555ab6ce; EMBED_JOYPAD=0 ;;
		*) fail "unknown kernel authority: ${BIRD_KERNEL_AUTHORITY}" ;;
	esac
fi

# A build whose kernel brings the base later (docs/KERNEL_SPLIT.md#the-archive-in-two) needs the small /init.
if [ "$SOURCE_OVERLAY" = 1 ] && [ -f "$OUTPUT/../linux/names/second-archive" ]; then BIRD_NATIVE_EARLY_INIT=1; fi
case "${BIRD_NATIVE_EARLY_INIT:-0}" in
    0|'') NATIVE_EARLY_INIT=0 ;;
    1) [ "$SOURCE_OVERLAY" = 1 ] || fail 'native early init requires --source-overlay'; NATIVE_EARLY_INIT=1 ;;
    *) fail 'bad native early init mode' ;;
esac

validate_early_launcher_static_assets() {
	EARLY_BASE=$PAYLOAD/opt/bird/launcher-base.xrgb
	if [ "$EARLY_STATIC_ASSET_BYTES" -gt 0 ]; then
		[ -f "$EARLY_BASE" ] && [ ! -L "$EARLY_BASE" ] || \
			fail 'early launcher fallback base is missing or unsafe'
		[ "$(stat -c %s "$EARLY_BASE" 2>/dev/null || stat -f %z "$EARLY_BASE")" \
			-eq "$EARLY_STATIC_ASSET_BYTES" ] || fail 'early launcher fallback base size changed'
		[ "$(sha256 "$EARLY_BASE")" = \
			${BIRD_STATIC_BASE_SHA256:-017dfa6aade7a27340bb5f92965067d3cb4c1ef948bddcb7febf6f8194b6091d} ] || \
			fail 'early launcher fallback base digest changed'
	elif [ -e "$EARLY_BASE" ] || [ -L "$EARLY_BASE" ]; then
		fail 'verified U-Boot reuse retained a duplicate early wallpaper'
	fi
	if find "$PAYLOAD" -type f ! -path "$EARLY_BASE" \
		\( -iname '*.bmp' -o -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' \
			-o -iname '*.rgb' -o -iname '*.rgba' -o -iname '*.xrgb' -o -iname '*.raw' \) \
		-print -quit | grep -q .; then
		fail 'early launcher payload contains an unbudgeted static image'
	fi
}

case "$RELEASE_ID" in
	''|[![:alnum:]]*|*[![:alnum:]._-]*) fail "unsafe Bird release ID: $RELEASE_ID" ;;
esac
[ "${#RELEASE_ID}" -le 64 ] || fail 'Bird release ID is longer than 64 bytes'

# Ignore ambient off-tree source overrides in canonical builds. Only the
# mutable dev-current workflow may explicitly pass its generated source tree.
case "${BIRD_DEV_LOCAL_BUILD:-0}" in
	0|'') unset BIRD_LOCAL_LAUNCHER_DIR ;;
	1)
		[ "$RELEASE_ID" = dev-current ] || \
			fail 'local launcher override is restricted to dev-current'
		[ -n "${BIRD_LOCAL_LAUNCHER_DIR:-}" ] || \
			fail 'dev local build requires its private launcher directory'
		;;
	*) fail 'invalid Bird dev local-build mode' ;;
esac

BIRD_INITRAMFS_GZIP_LEVEL=${BIRD_INITRAMFS_GZIP_LEVEL:-9}
case "$BIRD_INITRAMFS_GZIP_LEVEL" in
	1|9) ;;
	*) fail 'Bird initramfs gzip level must be 1 or 9' ;;
esac

EARLY_STATIC_ASSET_BYTES=852848
EARLY_INITRAMFS_GZIP_MAX_BYTES=786432
case "${BIRD_REUSE_UBOOT_FRAME:-0}" in
	0|'') ;;
	1)
		EARLY_STATIC_ASSET_BYTES=0
		EARLY_INITRAMFS_GZIP_MAX_BYTES=262144
		;;
	*) fail 'invalid BIRD_REUSE_UBOOT_FRAME mode' ;;
esac
case "${BIRD_LAUNCHER_PROFILE:-none}" in
	none|0|'') ;;
	profile|1) ;;
	deep) fail 'BIRD_PROFILE_DEEP is host-test-only' ;;
	*) fail "unknown BIRD_LAUNCHER_PROFILE mode: $BIRD_LAUNCHER_PROFILE" ;;
esac

sha256() {
	BIRD_SHA256_LINE=$(shasum -a 256 "$1") || return 1
	printf '%s\n' "$BIRD_SHA256_LINE" | awk '{print $1}'
}

# The BMP remains a build-only verification artifact. The contract always
# enters the early overlay. Until verified U-Boot reuse is enabled, the overlay
# also carries the exact fixed-region native XRGB fallback; final-root recovery
# owns its own copy in either mode.
BOOT_FRAME_WORK=$OUTPUT/build/boot-frame
BOOT_FRAME_BMP=$BOOT_FRAME_WORK/bird-frame-zero.bmp
BOOT_FRAME_STATIC_BASE=$BOOT_FRAME_WORK/launcher-base.xrgb
BOOT_FRAME_CONTRACT=$OUTPUT/card/bird/boot-frame.contract
mkdir -p "$BOOT_FRAME_WORK" "$OUTPUT/card/bird"
# BIRD_BACKDROP selects a configurator theme's 720x480 RGB PNG instead of the
# pinned default; the contract then records that PNG's own digest.
if [ -n "${BIRD_BACKDROP:-}" ]; then
	[ -f "$BIRD_BACKDROP" ] && [ ! -L "$BIRD_BACKDROP" ] || \
		fail "BIRD_BACKDROP is not a regular file: $BIRD_BACKDROP"
	set -- --backdrop "$BIRD_BACKDROP" --backdrop-sha256 "$(sha256 "$BIRD_BACKDROP")"
else
	set --
fi
# Another handheld (devices/README.md): its own picture behind the menu, made by
# tools/device/screen.py, and no frame for U-Boot.
if [ -n "${BIRD_DEVICE:-}" ]; then
	[ -z "${BIRD_BACKDROP:-}${BIRD_BACKGROUND_COLOR:-}" ] && [ "${BIRD_REUSE_UBOOT_FRAME:-0}" = 0 ] || \
		fail 'BIRD_DEVICE builds the default menu only'
	python3 -B "$ROOT/tools/device/screen.py" --check --base "$BOOT_FRAME_STATIC_BASE" "$BIRD_DEVICE"
	EARLY_STATIC_ASSET_BYTES=$(wc -c <"$BOOT_FRAME_STATIC_BASE" | tr -d ' ')
	BIRD_STATIC_BASE_SHA256=$(sha256 "$BOOT_FRAME_STATIC_BASE")
	printf '%s\t%s\n' schema bird-boot-frame-v4 static-base-layout fixed-visible-regions-v1 \
		early-static-asset-bytes "$EARLY_STATIC_ASSET_BYTES" \
		final-root-static-asset-bytes "$EARLY_STATIC_ASSET_BYTES" \
		final-root-static-asset-sha256 "$BIRD_STATIC_BASE_SHA256" >"$BOOT_FRAME_CONTRACT"
else
python3 "$ROOT/firmware/generate-launcher-bootlogo.py" "$BOOT_FRAME_BMP" \
	--contract "$BOOT_FRAME_CONTRACT" \
	--static-base-output "$BOOT_FRAME_STATIC_BASE" \
	--early-static-asset-bytes "$EARLY_STATIC_ASSET_BYTES" "$@"
set --
[ -n "${BIRD_BACKDROP:-}" ] || [ "$(sha256 "$BOOT_FRAME_BMP")" = \
	0b8a6f8757124244e78e467fdc62d93d1e557046330a35f538c3c28aa782aa15 ] || \
	fail 'generated boot-frame asset digest changed'
chmod 0644 "$BOOT_FRAME_CONTRACT"
[ -f "$BOOT_FRAME_CONTRACT" ] && [ ! -L "$BOOT_FRAME_CONTRACT" ] || \
	fail 'generated boot-frame contract missing or unsafe'
fi
chmod 0644 "$BOOT_FRAME_CONTRACT"
if [ -z "${BIRD_DEVICE:-}" ]; then
BOOT_FRAME_ASSET_SHA=$(awk -F '\t' '$1 == "asset-sha256" {print $2}' \
	"$BOOT_FRAME_CONTRACT")
BOOT_FRAME_VISIBLE_HASH_A=$(awk -F '\t' '$1 == "visible-hash-a" {print $2}' \
	"$BOOT_FRAME_CONTRACT")
BOOT_FRAME_VISIBLE_HASH_B=$(awk -F '\t' '$1 == "visible-hash-b" {print $2}' \
	"$BOOT_FRAME_CONTRACT")
case "$BOOT_FRAME_ASSET_SHA:$BOOT_FRAME_VISIBLE_HASH_A:$BOOT_FRAME_VISIBLE_HASH_B" in
	0b8a6f8757124244e78e467fdc62d93d1e557046330a35f538c3c28aa782aa15:842c5af723111629:678b43e39f3ccf5c) ;;
	*) [ -n "${BIRD_BACKDROP:-}" ] || fail 'generated boot-frame contract identity changed' ;;
esac
fi
# U-Boot frame reuse is verified against the default frame's identity only.
[ -z "${BIRD_BACKDROP:-}" ] || [ "${BIRD_REUSE_UBOOT_FRAME:-0}" = 0 ] || \
	fail 'BIRD_BACKDROP cannot be combined with BIRD_REUSE_UBOOT_FRAME'
case "${BIRD_REUSE_UBOOT_FRAME:-0}" in
	0|'') ;;
	1)
		VERIFIED_CONTRACT=${BIRD_BOOT_FRAME_VERIFIED_CONTRACT:-}
		[ -n "$VERIFIED_CONTRACT" ] && [ -f "$VERIFIED_CONTRACT" ] && \
			[ ! -L "$VERIFIED_CONTRACT" ] || \
			fail 'U-Boot frame reuse requires a hardware-verified contract'
		cmp "$BOOT_FRAME_CONTRACT" "$VERIFIED_CONTRACT" >/dev/null || \
			fail 'hardware-verified boot frame does not match this build contract'
		;;
	*) fail 'invalid BIRD_REUSE_UBOOT_FRAME mode' ;;
esac

[ -f "$OFFICIAL_INIT" ] || fail 'exact ROCKNIX init missing'
[ "$(sha256 "$OFFICIAL_INIT")" = "$OFFICIAL_INIT_SHA" ] || \
	fail 'exact ROCKNIX init changed'
[ -f "$JOYPAD" ] || fail 'exact H700 input module missing'
if [ "$SOURCE_OVERLAY" = 1 ]; then
	JOYPAD_SHA=$(sha256 "$ROOT/tools/system/h700-gamepad.c")
fi
[ "$(sha256 "$JOYPAD")" = "$JOYPAD_SHA" ] || \
	fail 'exact H700 input module changed'
if [ "$SOURCE_OVERLAY" = 0 ]; then
	strings "$JOYPAD" | grep -Fqx \
		'vermagic=7.0.11 SMP preempt mod_unload modversions aarch64' || \
		fail 'exact H700 input module ABI changed'
fi
[ -f "$INIT_BUSYBOX" ] || fail 'exact initramfs BusyBox missing'
busybox_sha=$(sha256 "$INIT_BUSYBOX")
if [ "$SOURCE_OVERLAY" = 1 ]; then
	# The 55-applet musl build, then the older musl and glibc source volumes.
	case "$busybox_sha" in
		8678efdc8d6f8390da6d207182562013ba28bc8dad2263e1ebc504bafa50a2b6) ;;
		8b4d00666726a12c6b72e644adb7b27010f5984f2df139b45757d3d89ea8fb41) ;;
		5f5dec23d22243f02efc85aafd57836687b3d89af97d7b5c109fd111d35ed9c3) ;;
		*) fail 'exact source initramfs BusyBox changed' ;;
	esac
elif [ "$busybox_sha" != "$INIT_BUSYBOX_SHA" ]; then
	fail 'exact initramfs BusyBox changed'
fi
strings "$INIT_BUSYBOX" | grep -qx sha256sum || \
	fail 'initramfs BusyBox lacks release-verification sha256sum'
strings "$INIT_BUSYBOX" | grep -qx stat || \
	fail 'initramfs BusyBox lacks release-verification stat'
strings "$INIT_BUSYBOX" | grep -Fqx mknod || \
	fail 'initramfs BusyBox lacks the required mknod applet'
if strings "$INIT_BUSYBOX" | grep -Fqx mkfifo; then
	fail 'unexpected mkfifo applet appeared; reassess the fixed FIFO creation path'
fi
[ -x "$CLANG" ] || fail 'LLVM clang missing'
[ -x "$LLD" ] || fail 'LLVM lld missing'
[ -x "$READELF" ] || fail 'LLVM readelf missing'
[ -d "$OUTPUT/build" ] || fail "candidate build directory missing: $OUTPUT/build"
[ -d "$OUTPUT/card" ] || fail "candidate card directory missing: $OUTPUT/card"
chmod 0755 "$OUTPUT" "$OUTPUT/build" "$OUTPUT/card"

WORK=$OUTPUT/build/early-initramfs
PAYLOAD=$WORK/payload
VERIFY=$WORK/verify
CPIO=$WORK/bird-initramfs.cpio
GZIP=$OUTPUT/card/bird-initramfs.cpio.gz
OBJECT=$WORK/bird-launcher.o
LAUNCHER=$PAYLOAD/opt/bird/bird-launcher

[ ! -e "$WORK" ] || fail "early initramfs work already exists: $WORK"
mkdir -p "$PAYLOAD/opt/bird" "$VERIFY"
# Linux can create the empty mountpoints while unpacking the overlay.
# /dev/console from the embedded archive remains in place until devtmpfs.
INIT_DIRS="dev proc sys tmp flash sysroot storage run update"
for DIR in $INIT_DIRS; do
	mkdir "$PAYLOAD/$DIR"
done
if [ "$EARLY_STATIC_ASSET_BYTES" -gt 0 ]; then
	cp -fp "$BOOT_FRAME_STATIC_BASE" "$PAYLOAD/opt/bird/launcher-base.xrgb"
chmod 0644 "$PAYLOAD/opt/bird/launcher-base.xrgb"
fi
# Slot theme builds only: BIRD_CART_BOOT_PACK puts the cartridge pack in the
# early image so the shelf is the first frame. Default builds never set it.
if [ -n "${BIRD_CART_BOOT_PACK:-}" ]; then
	[ -f "$BIRD_CART_BOOT_PACK" ] && [ ! -L "$BIRD_CART_BOOT_PACK" ] || \
		fail "BIRD_CART_BOOT_PACK is not a regular file: $BIRD_CART_BOOT_PACK"
	cp -f "$BIRD_CART_BOOT_PACK" "$PAYLOAD/opt/bird/cart.birdtheme"
	chmod 0644 "$PAYLOAD/opt/bird/cart.birdtheme"
	# A theme may spend boot time on its own first frame (dani, 2026-12-14);
	# the budget grows by exactly the pack's compressed size, measured per theme.
	EARLY_INITRAMFS_GZIP_MAX_BYTES=$((EARLY_INITRAMFS_GZIP_MAX_BYTES + \
		$(gzip -n -9 -c "$BIRD_CART_BOOT_PACK" | wc -c)))
fi

sh "$ROOT/kernel/rocknix/build-bird-local-binary.sh" --contract early \
	>>"$OUTPUT/build/build-flags.tsv"
printf 'early-initramfs-compress\trelease\t%s\n' \
	"gzip -n -$BIRD_INITRAMFS_GZIP_LEVEL -c" \
	>>"$OUTPUT/build/build-flags.tsv"

CLANG="$CLANG" LLD="$LLD" READELF="$READELF" \
	sh "$ROOT/kernel/rocknix/build-bird-local-binary.sh" \
	--build early-launcher --object "$OBJECT" --output "$LAUNCHER"

for WORKER in bird-early-fifo bird-card-keys bird-fat-check bird-sha256 bird-release-verify bird-wait-tf1 bird-hand-over; do
	[ "$WORKER" != bird-hand-over ] || [ "$SOURCE_OVERLAY" = 1 ] || continue
	WORKER_COMPONENT=$WORKER
	if [ "$SOURCE_OVERLAY" = 1 ] && [ "$WORKER" = bird-release-verify ]; then
		WORKER_COMPONENT=bird-release-verify-source
	fi
	CLANG="$CLANG" LLD="$LLD" READELF="$READELF" \
		sh "$ROOT/kernel/rocknix/build-bird-local-binary.sh" \
		--build "$WORKER_COMPONENT" --object "$WORK/$WORKER.o" \
		--output "$PAYLOAD/opt/bird/$WORKER"
done

# Inject three fixed calls into the pinned upstream init. Bird starts after the
# special filesystems exist. Once mount_storage has the complete storage tree,
# init gives Bird a bounded opportunity to retain it, beside its next steps and
# before prepare_sysroot moves the mount below /sysroot. The
# same Bird process remains alive while the exact special filesystems move.
awk -v source_overlay="${SOURCE_OVERLAY:-0}" '
	$0 == "# create directories" || $0 == "# temp mountpoint for updates" { next }
	/^# Get a serial number if present/ { next }
	/^\/usr\/bin\/busybox mkdir -p \/(dev|proc|sys|tmp|flash|sysroot|storage|run|update)$/ { next }
	# Closing an input device, a mount or a namespace waits for an RCU
	# grace period, 9 to 33 ms on this board. Ask for expedited ones.
	# They interrupt only CPUs that are awake. Linux does the same until
	# it starts this script.
	$0 == "/usr/bin/busybox mount -t sysfs sysfs /sys" {
		print
		print "echo 1 >/sys/kernel/rcu_expedited || :"
		next
	}
	# /proc/cmdline is normally one newline-terminated line. Keep the
	# exact stock word splitting, and fall back to cat for unusual input
	# (including multiple lines or a failed read).
	$0 == "for arg in $(cat /proc/cmdline); do" {
		print "BIRD_CMDLINE="
		print "BIRD_EXTRA_CMDLINE="
		print "if ! { IFS= read -r BIRD_CMDLINE && ! IFS= read -r BIRD_EXTRA_CMDLINE && [ -z \"$BIRD_EXTRA_CMDLINE\" ]; } </proc/cmdline; then"
		print "  BIRD_CMDLINE=$(cat /proc/cmdline)"
		print "fi"
		print "for arg in $BIRD_CMDLINE; do"
		cmdline = 1
		next
	}
	cmdline && $0 == "done" {
		print
		print "unset BIRD_CMDLINE BIRD_EXTRA_CMDLINE"
		cmdline = 0
		next
	}
	# UTS release from the live kernel is identical to uname -r for an
	# ordinary Linux personality. Keep the same module compatibility
	# check and use the original uname for unusual or failed proc reads.
	$0 == "  if [ ! -d \"/sysroot/usr/lib/kernel-overlays/base/lib/modules/$(uname -r)/\" -a -f \"/sysroot/usr/lib/systemd/systemd\" ]; then" {
		print "  local BIRD_PERSONALITY= BIRD_KERNEL_RELEASE= BIRD_RELEASE_EXTRA="
		print "  if { IFS= read -r BIRD_PERSONALITY && ! IFS= read -r BIRD_RELEASE_EXTRA && [ -z \"$BIRD_RELEASE_EXTRA\" ]; } 2>/dev/null </proc/self/personality &&"
		print "      [ \"$BIRD_PERSONALITY\" = 00000000 ] &&"
		print "      { IFS= read -r BIRD_KERNEL_RELEASE && ! IFS= read -r BIRD_RELEASE_EXTRA && [ -z \"$BIRD_RELEASE_EXTRA\" ]; } 2>/dev/null </proc/sys/kernel/osrelease; then"
		print "    case \"$BIRD_KERNEL_RELEASE\" in"
		print "      \"\"|*[!a-zA-Z0-9._+-]*) BIRD_KERNEL_RELEASE=$(uname -r) || : ;;"
		print "    esac"
		print "  else"
		print "    BIRD_KERNEL_RELEASE=$(uname -r) || :"
		print "  fi"
		print "  if [ ! -d \"/sysroot/usr/lib/kernel-overlays/base/lib/modules/$BIRD_KERNEL_RELEASE/\" -a -f \"/sysroot/usr/lib/systemd/systemd\" ]; then"
		next
	}
	# Usually /proc/net/pnp contains just #MANUAL. Preserve the two grep
	# filters and truncate stale resolver data even when pnp is absent.
	/^grep .* \/proc\/net\/pnp .* > \/etc\/resolv.conf$/ {
		print "if [ -r /proc/net/pnp ]; then"
		print "  while IFS= read -r BIRD_DNS; do"
		print "    case \"$BIRD_DNS\" in"
		print "      \"nameserver 0.0.0.0\") ;;"
		print "      \"nameserver \"*|\"domain \"*) printf \"%s\\n\" \"$BIRD_DNS\" ;;"
		print "    esac"
		print "  done </proc/net/pnp"
		print "  unset BIRD_DNS"
		print "fi >/etc/resolv.conf"
		next
	}
	# Our archive has no console font, and BIRD never holds a Raspberry Pi
	# update or a boot menu file, so these three steps only cost their start.
	source_overlay == 1 && /^    (set_consolefont|cleanup_flash|update_bootmenu) \\$/ { next }
	# Only the fixed single-page panel skips the stock fbset query.
	/^    hres=.*fbset .*geometry/ {
		width = ENVIRON["BIRD_DEVICE"] ~ /^rg35xx(sp|h)$/ ? 640 : 720
		height = ENVIRON["BIRD_DEVICE"] == "rgcubexx" ? 720 : 480
		print "    if IFS= read -r hres </sys/class/graphics/fb0/virtual_size && [ \"$hres\" = " width "," height " ]; then"
		print "      hres=" width
		print "    else"
		print "  " $0
		print "    fi"
		next
	}
	# Keep upstream identity discovery only for diagnostic or templated
	# paths. On the normal fixed selector nothing consumes the machine ID.
	/^MACHINE_UID=/ { uid_serial = $0; next }
	index($0, "[ -z \"${MACHINE_UID}\" ] && MACHINE_UID=") == 1 { uid_mac = $0; next }
	/^debug_msg "Unique identifier for this client:/ {
		print "case \"${DEBUG}:${boot}:${disk}:${IMAGE_SYSTEM}\" in"
		print "  yes:*|*@UID@*)"
		print "    " uid_serial
		print "    " uid_mac
		print "    " $0
		print "    ;;"
		print "esac"
		next
	}
	# Only the second console clear, immediately before hidecursor, is needed.
	$0 == "clear >/dev/console" && !cleared++ { next }
	# The generic label resolver probes every card partition. Validate
	# the fixed TF1 slot first and keep the same fsck flags and retries.
	$0 == "check_disks() {" {
		print
		# Without its mark it may be holding a device for itself this
		# moment, and a check or a mount would be refused. The shell is
		# often here a few ms before the card, and both wait for it.
		print "  [ -e /run/bird/ahead ] || [ -z \"$BIRD_AHEAD_PID\" ] || /opt/bird/bird-wait-tf1 /run/bird/ahead || bird_ahead_end"
		print "  BIRD_KEYS_PID="
		print "  BIRD_BOOT_TYPE="
		print "  if [ \"$boot\" = LABEL=BIRD ] && [ \"$disk\" = FILE=BIRD-STORAGE ] &&"
		print "     [ \"$RUN_FSCK_DISKS\" = \" LABEL=BIRD\" ] &&"
		print "     { [ -b /dev/mmcblk0p1 ] || { /opt/bird/bird-wait-tf1 || :; [ -b /dev/mmcblk0p1 ]; }; } &&"
		print "     BIRD_LABEL=$(/usr/sbin/blkid -p -n vfat -s LABEL -o value /dev/mmcblk0p1 2>/dev/null) &&"
		print "     [ \"$BIRD_LABEL\" = BIRD ]; then"
		print "    boot=/dev/mmcblk0p1"
		print "    RUN_FSCK_DISKS=\" $boot\""
		print "    BIRD_BOOT_TYPE=vfat"
		# L2+R2 is held from power-on. Overlap evdev close with the FAT
		# check. Never let a speculative result authorize USB export.
		print "    /opt/bird/bird-card-keys &"
		print "    BIRD_KEYS_PID=$!"
		print "  fi"
		next
	}
	# The dispatcher re-probes the validated volume. Use its exact FAT
	# command only before any real volume has been mounted. Recheck on
	# each retry and retain fsck -M for every other mount layout.
	$0 == "      /usr/sbin/fsck -T -M -p -a ${RUN_FSCK_DISKS} >/dev/fsck.latest 2>&1" {
		print "      if [ \"$BIRD_BOOT_TYPE\" = vfat ] && [ \"$RUN_FSCK_DISKS\" = \" /dev/mmcblk0p1\" ] &&"
		print "         [ -x /usr/sbin/fsck.vfat ] &&"
		print "         BIRD_MOUNTS=$(awk \047{printf \"%s:%s:%s \", $1, $2, $3}\047 /proc/mounts) &&"
		print "         [ \"$BIRD_MOUNTS\" = \"rootfs:/:rootfs devtmpfs:/dev:devtmpfs proc:/proc:proc sysfs:/sys:sysfs tmpfs:/run:tmpfs \" ]; then"
		print "        /usr/sbin/fsck.vfat -p -a /dev/mmcblk0p1 >/dev/fsck.latest 2>&1"
		print "      else"
		print "  " $0
		print "      fi"
		next
	}
	# Linux writes out what a repair left in memory when the last program
	# closes the device. The reader ahead must not be that one.
	$0 == "      FSCK_RET=$?" {
		print
		print "      [ \"$FSCK_RET\" = 0 ] || bird_ahead_end"
		next
	}
	$0 == "  mount_part \"$boot\" \"/flash\" \"ro,noatime\"" {
		print $0 " \"$BIRD_BOOT_TYPE\""
		next
	}
	# Only SYSTEM bound by the release hook is known to be SquashFS.
	$0 == "    mount_part \"/flash/${IMAGE_SYSTEM}\" \"/sysroot\" \"ro,loop\"" {
		print "    if [ \"${BIRD_SYSTEM_BIND_MOUNTED:-0}\" = 1 ] && [ \"$IMAGE_SYSTEM\" = SYSTEM ]; then"
		print "  " $0 " squashfs"
		print "    else"
		print "  " $0
		print "    fi"
		next
	}
	# Upstream shares every card as a USB drive, raw, while Volume Down is
	# held at the start, and waits for Volume Up. L2+R2 is our way.
	/^(is_key_pressed|recovery_mode)\(\) \{$/ { dropping = 1 }
	dropping { if ($0 == "}") dropping = 0; next }
	/^KEY_VOLUME(DOWN|UP)=[0-9]+$/ || $0 == "    recovery_mode \\" { next }
	# Upstream asks its own PID 1 to power off, which does nothing, and then
	# starts the system without the mount. An error waits in a console shell
	# that needs a keyboard. Hand both to the watchdog and never go on.
	/^[a-z_]+\(\) \{$/ { in_function = $0 }
	in_function == "mount_common() {" && /StartProgress countdown/ { next }
	in_function == "mount_common() {" && $0 == "  poweroff" {
		print "  /bird-early.sh storage-failed"
		print "  while :; do sleep 3600; done"
		next
	}
	in_function == "error() {" && $0 == "  debug_shell >&2" {
		print "  /bird-early.sh storage-failed"
		next
	}
	$0 == "hidecursor" {
		print
		print ""
		# The hook returns to this ash function. Keep its arguments and
		# variables off the storage path without forking a dispatch shell.
		print "bird_start() {"
		print "  . /bird-early.sh"
		print "}"
		print "bird_start init-start"
		print "load_splash() { :; }"
		next
	}
	$0 == "  ${BOOT_STEP}" {
		print "  printf \"bird-init step=%s\\n\" \"$BOOT_STEP\" >/dev/kmsg || :"
		in_steps = 1
		print "  if [ \"${BOOT_STEP}\" = \"mount_storage\" ]; then"
		print "    if ! mount_storage; then"
		print "      printf \"bird mount_storage failed closed\\n\" >/dev/kmsg"
		print "      for BIRD_STORAGE_LOG_ROOT in /run/bird-data /birddata; do"
		print "        if [ -d \"${BIRD_STORAGE_LOG_ROOT}/Bird/log\" ]; then"
		print "          printf \"status=failed step=mount_storage\\n\" >\"${BIRD_STORAGE_LOG_ROOT}/Bird/log/mount-storage-latest.log\""
		print "          break"
		print "        fi"
		print "      done"
		print "      /bird-early.sh storage-failed"
		print "      while :; do sleep 3600; done"
		print "    fi"
		print "    /bird-early.sh root-ready &"
		print "    BIRD_ANCHOR_PID=$!"
		print "  elif [ \"${BOOT_STEP}\" = \"prepare_sysroot\" ]; then"
		print "    BIRD_ANCHORED=no"
		print "    ! wait \"$BIRD_ANCHOR_PID\" || BIRD_ANCHORED=yes"
		# The menu answered before the move, so look that it happened.
		print "    if prepare_sysroot && [ \"$BIRD_ANCHORED\" = yes ] &&"
		print "       [ -d /sysroot/storage/bird-data/Bird ]; then"
		print "      echo storage-anchor-ready >/run/bird/boot-watchdog-disarmed"
		print "    fi"
		print "  else"
		print "    ${BOOT_STEP}"
		print "  fi"
		next
	}
	$0 == "  if [ -f /flash/post-flash.sh ]; then" {
		print "  printf \"bird-init step=card_mode\\n\" >/dev/kmsg || :"
		print "  BIRD_KEYS_STATUS=0"
		print "  if [ -n \"${BIRD_KEYS_PID:-}\" ]; then"
		print "    wait \"$BIRD_KEYS_PID\" || BIRD_KEYS_STATUS=$?"
		print "    BIRD_KEYS_PID="
		print "  fi"
		print "  if [ \"$BIRD_KEYS_STATUS\" != 10 ] || [ -e /flash/bird-card-mode ]; then"
		print "    bird_ahead_end"
		print "    /bird-card-mode.sh check"
		print "  fi"
		print "  [ ! -e /flash/bird-grow ] || { bird_ahead_end; /bird-card-mode.sh grow; }"
		print "  if [ -f /bird-release-loader.sh ]; then"
		next
	}
	$0 == "    . /flash/post-flash.sh" {
		print "    printf \"bird-init step=release_loader\\n\" >/dev/kmsg || :"
		print "    if ! . /bird-release-loader.sh; then"
		print "      error bird-release-loader \"versioned boot hook failed closed\""
		print "      while :; do sleep 3600; done"
		print "    fi"
		print "    bird_ahead_end"
		print "    printf \"bird-init step=release_loader_done\\n\" >/dev/kmsg || :"
		next
	}
	in_steps && $0 == "done" {
		print
		print "printf \"bird-init step=done\\n\" >/dev/kmsg || :"
		in_steps = 0
		next
	}
	# Two pipelines over the mount table, for a kernel log line that warns
	# about suspend on removable media. The card is always the same slot.
	$0 == "# log if booting from usb / removable storage" { next }
	/^(STORAGE|FLASH)=\$\(cat \/proc\/mounts / { mount_queries++; next }
	$0 == "for i in ${STORAGE} ${FLASH} ; do" {
		if (mount_queries != 2) exit 1
		removable = 1
	}
	removable { if ($0 == "done") removable = 0; next }
	# Three ls | head pipelines look for an update that birdOS never leaves
	# there. An empty or missing folder is answered by the shell itself.
	$0 == "check_update() {" {
		print
		print "  set -- \"${UPDATE_DIR}\"/*"
		print "  [ -e \"$1\" ] || return 0"
		next
	}
	# Keep the BusyBox selection order when restore files may exist.
	/^BACKUP_FILE=\$\(ls -1 / {
		print "BACKUP_FILE="
		print "if [ -d /sysroot/storage/.restore ]; then"
		print "  " $0
		print "fi"
		next
	}
	# Both are missing at every ordinary start, so no program runs for them.
	$0 == "  rm -f /sysroot/dev/init.log" {
		print "  for BIRD_LOG in /sysroot/dev/init.log /sysroot/storage/init.log; do"
		print "    if [ -e \"$BIRD_LOG\" ] || [ -L \"$BIRD_LOG\" ]; then rm -f \"$BIRD_LOG\"; fi"
		print "  done"
		next
	}
	$0 == "  rm -f /sysroot/storage/init.log" { next }
	# One program does the whole hand-over (bird-hand-over.c). What it
	# answers says how much of the old lines is left to do.
	$0 == "# move some special filesystems" {
		print "printf \"bird-handoff mark=before-handoff\\n\" >/dev/kmsg || :"
		if (source_overlay == 1) {
			print "/opt/bird/bird-hand-over /sysroot"
			print "BIRD_HAND_OVER=$?"
			print "if [ \"$BIRD_HAND_OVER\" -gt 1 ]; then"
		}
		print "/bird-early.sh handoff"
		print "printf \"bird-handoff mark=before-moves\\n\" >/dev/kmsg || :"
		print ""
	}
	source_overlay == 1 && $0 == "# setup kernel overlays" { print "fi" }
	# SYSTEM links /bin/sh to Bash. The pinned overlay script and its
	# BusyBox utilities can share one executable on the cold squashfs path.
	$0 == "/usr/bin/busybox chroot /sysroot /usr/sbin/kernel-overlays-setup" {
		if (source_overlay == 1) print "if [ \"$BIRD_HAND_OVER\" -ne 0 ]; then"
		print "[ ! -c /sysroot/dev/kmsg ] || printf \"bird-handoff mark=overlays-enter\\n\" >/sysroot/dev/kmsg || :"
		print "/usr/bin/busybox chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup"
		print "[ ! -c /sysroot/dev/kmsg ] || printf \"bird-handoff mark=overlays-exit\\n\" >/sysroot/dev/kmsg || :"
		if (source_overlay == 1) print "fi"
		next
	}
	$0 == "exec /usr/bin/busybox switch_root /sysroot /usr/lib/systemd/systemd ${INIT_ARGS} ${INIT_UNIT}" {
		print "[ ! -c /sysroot/dev/kmsg ] || printf \"bird-handoff mark=switch-root\\n\" >/sysroot/dev/kmsg || :"
		if (source_overlay == 1) print "[ ! -x /opt/bird/bird-hand-over ] || exec /opt/bird/bird-hand-over /sysroot /usr/lib/systemd/systemd ${INIT_ARGS} ${INIT_UNIT}"
	}
	{ print }
' "$OFFICIAL_INIT" >"$PAYLOAD/init"
# The pinned /functions creates and cleans /dev/.progress when sourced.
# Emit the same BusyBox clear and hidecursor bytes on the existing console
# descriptor and load the stock helpers only on a recovery or update path.
# Parse the storage functions after dispatch, before the splash override.
# The FIFO worker mounts the four fixed filesystems on its way to /run.
# Retain the stock mount list in fstab for the BusyBox fallback.
# This BusyBox passes "defaults" through to the kernel, so use rw instead.
mkdir "$PAYLOAD/etc"
# The early BusyBox can have type but no command (CONFIG_ASH_CMDCMD).
# This build switch selects the loader for that shell. Neither needs a
# separate program or opens /init-rest on an ordinary start.
# Keep zero as a comparison on a full shell, never as the reduced shell default.
: "${BIRD_REST_SHELL:=1}"
case $BIRD_REST_SHELL in 0|1) ;; *) fail 'bad BIRD_REST_SHELL' ;; esac
awk -v rest_shell="$BIRD_REST_SHELL" -v table="$PAYLOAD/etc/fstab" '
	/^\/usr\/bin\/busybox mount -t / {
		if (!mounts++) {
			print "if /opt/bird/bird-early-fifo; then"
			print "  BIRD_FRESH_FIFO=yes"
			print "else"
			print "  BIRD_FRESH_FIFO=no"
			print "  /usr/bin/busybox mount -a"
			print "fi"
		}
		if (NF == 6) print $5, $6, $4, "rw 0 0" >table
		else if (NF == 8 && $5 == "-o") print $7, $8, $4, $6, "0 0" >table
		else exit 1
		next
	}
	END { if (mounts != 4) exit 1 }
	/^# \/run options have to match/ { next }
	$0 == ". /functions 2>/dev/null" { helpers = $0; next }
	$0 == "clear >/dev/console" { clear++; next }
	$0 == "hidecursor" {
		if (!helpers || clear != 1) exit 1
		print "printf \"\\033[H\\033[J\\033[?25l\""
		print "if [ -f /sys/devices/virtual/graphics/fbcon/cursor_blink ]; then"
		print "  echo 0 >/sys/devices/virtual/graphics/fbcon/cursor_blink"
		print "fi"
		cursor++
		next
	}
	$0 == "# script functions" { defer = 1 }
	$0 == "# Do init tasks to bring up system" { defer = 0 }
	defer && /^[ \t]+(StartProgress|StopProgress|showcursor)( |$)/ {
		sub(/StartProgress|StopProgress|showcursor/, "bird_console &")
	}
	defer { body = body $0 ORS; next }
	{ print }
	$0 == "bird_start init-start" {
		if (!length(body) || cursor != 1 || emitted++) exit 1
		print "unset BIRD_FRESH_FIFO"
		# What the first check and the first two mounts read, asked for
		# while the card is idle. It keeps both partitions open, so it has
		# to be gone before anything needs them closed (early-ahead.c).
		print "BIRD_AHEAD_PID="
		print "if [ -x /usr/sbin/bird-ahead ]; then"
		print "  /usr/sbin/bird-ahead /run/bird/ahead \"/flash/bird-releases/$bird_release\" /dev/mmcblk0p1 /dev/mmcblk0p6 /dev/mmcblk0p2 &"
		print "  BIRD_AHEAD_PID=$!"
		print "fi"
		print "bird_ahead_end() {"
		print "  [ -z \"$BIRD_AHEAD_PID\" ] || { kill -9 \"$BIRD_AHEAD_PID\"; wait \"$BIRD_AHEAD_PID\"; } 2>/dev/null || :"
		print "  BIRD_AHEAD_PID="
		print "}"
		print "bird_console() {"
		if (rest_shell) print "  type \"$1\" >/dev/null 2>&1 || " helpers
		else print "  command -v \"$1\" >/dev/null || " helpers
		print "  \"$@\""
		print "}"
		printf "%s", body
	}
	END { if (emitted != 1 || defer) exit 1 }
' "$PAYLOAD/init" >"$PAYLOAD/init.ordered" || fail 'could not batch mounts or defer init functions'
# The shell reads all of /init before it looks at the card, and more than half of
# it is for other machines, starts over a network, updates that don't lie there
# and repairs. Those functions wait, unchanged, in /init-rest. One that is needed
# after all brings the whole file, which puts them back as they were. Without that
# file, or with half of it, the start goes on as if the function had done nothing:
# a plain "." would end this shell, and with it the start. error stays:
# it is also the last line behind switch_root, when these files are gone. An
# ordinary start calls only check_update, so its two lines that find nothing stay.
# Comments go too, but for the one by which our checks find the main loop. The
# first ones, with the license, head /init-rest.
INIT_REST='get_iscsistart_options mount_iscsi mount_nbd mount_nfs mount_ubifs mount_folder
	get_project_arch get_project_device get_project_version is_compatible check_is_compatible
	display_versions update_file update_partition update_bootloader set_consolefont hdmi_con
	do_reboot force_fsck cleanup_flash update_bootmenu check_out_of_space do_cleanup check_update'
INIT_REST=$(echo $INIT_REST) # The Mac's awk takes no line ends in -v.
: >"$PAYLOAD/init-rest"
awk -v rest_shell="$BIRD_REST_SHELL" -v rest="$PAYLOAD/init-rest" -v names="$INIT_REST" '
	BEGIN { n = split(names, list, /[ \t\n]+/); for (i = 1; i <= n; i++) move[list[i]] = 1 }
	FNR == 1 { pass++; head = 1 }
	pass == 2 && !loader && /^[a-z_]+\(\) *\{$/ {
		loader = 1
		print "rare() {\n  BIRD_RARE=$1\n  shift\n  unset -f \"$BIRD_RARE\""
		if (rest_shell) {
			# Dot is a special builtin. A missing file or a syntax error can
			# kill PID 1. Parse the fixed, unpacked script in a child before
			# loading its functions in this shell. Nothing can change it here.
			print "  sh -n /init-rest 2>/dev/null && . /init-rest &&"
			print "    type \"$BIRD_RARE\" >/dev/null 2>&1 || {"
		} else {
			print "  command . /init-rest"
			print "  command -v \"$BIRD_RARE\" >/dev/null || {"
		}
		print "    printf \"bird-init missing=%s\\n\" \"$BIRD_RARE\" >/dev/kmsg || :"
		print "    return 127\n  }"
		print "  \"$BIRD_RARE\" \"$@\"\n}"
	}
	inside == "" && /^[a-z_]+\(\) *\{$/ {
		name = $0
		sub(/\(.*/, "", name)
		if (name in move) { inside = name; looking = name == "check_update"; replaced = 0 }
	}
	inside != "" {
		# The first pass keeps the text of what stays, to see who is called from there.
		if (pass == 2) print >rest
		if (looking) {
			if (pass == 1) kept = kept $0 "\n"; else print
			if ($0 == "  [ -e \"$1\" ] || return 0") {
				if (pass == 2) print "  rare " inside "\n}"
				looking = 0
				replaced = 1
			}
		} else if (pass == 2 && $0 == "}" && !replaced && kept ~ ("[^a-z_]" inside "[^a-z_]")) {
			print inside "() { rare " inside " \"$@\"; }"
		}
		if ($0 == "}") { if (looking) exit 1; inside = "" }
		next
	}
	!/^(#|$)/ { head = 0 }
	FNR > 1 && /^[ \t]*(#|$)/ && $0 != "# main boot sequence" { if (pass == 2 && head) print >rest; next }
	pass == 1 { kept = kept $0 "\n"; next }
	{ print }
	END { if (inside != "") exit 1 }
' "$PAYLOAD/init.ordered" "$PAYLOAD/init.ordered" >"$PAYLOAD/init.short" &&
	sh -n "$PAYLOAD/init.short" && sh -n "$PAYLOAD/init-rest" || fail 'could not set the rare functions of init aside'
mv "$PAYLOAD/init.short" "$PAYLOAD/init.ordered"
chmod 0644 "$PAYLOAD/etc/fstab"
# The native mount table is fixed to these ROCKNIX inputs.
cmp -s "$PAYLOAD/etc/fstab" - <<'EOF' || fail 'stock early mounts changed, review bird-early-fifo.c'
devtmpfs /dev devtmpfs rw 0 0
proc /proc proc rw 0 0
sysfs /sys sysfs rw 0 0
tmpfs /run tmpfs mode=755,size=20%,nr_inodes=800k,nosuid,nodev,strictatime 0 0
EOF
mv "$PAYLOAD/init.ordered" "$PAYLOAD/init"
[ "$(grep -Fxc '  if [ ! -d "/sysroot/usr/lib/kernel-overlays/base/lib/modules/$BIRD_KERNEL_RELEASE/" -a -f "/sysroot/usr/lib/systemd/systemd" ]; then' "$PAYLOAD/init")" = 1 ] || \
	fail 'live kernel release comparison changed'
for NAME in $INIT_REST; do
	[ "$(grep -c "^$NAME() *{\$" "$PAYLOAD/init-rest")" = 1 ] || fail "init lost $NAME"
done
[ "$(grep -Fxc 'fi >/etc/resolv.conf' "$PAYLOAD/init")" = 1 ] &&
[ "$(grep -Fc 'read -r hres </sys/class/graphics/fb0/virtual_size' "$PAYLOAD/init-rest")" = 1 ] || \
	fail 'early resolver or console font rewrite missing'
[ "$(grep -Fc 'BIRD_LABEL=$(/usr/sbin/blkid -p -n vfat -s LABEL -o value /dev/mmcblk0p1' "$PAYLOAD/init")" = 1 ] &&
[ "$(grep -Fc '/usr/sbin/fsck.vfat -p -a /dev/mmcblk0p1 >/dev/fsck.latest 2>&1' "$PAYLOAD/init")" = 1 ] &&
[ "$(grep -Fxc '  mount_part "$boot" "/flash" "ro,noatime" "$BIRD_BOOT_TYPE"' "$PAYLOAD/init")" = 1 ] || \
	fail 'fixed BIRD device resolution changed'
[ "$(grep -Fxc '      mount_part "/flash/${IMAGE_SYSTEM}" "/sysroot" "ro,loop" squashfs' "$PAYLOAD/init")" = 1 ] || \
	fail 'bound SYSTEM mount changed'
! grep -Eq 'recovery_mode|is_key_pressed|evtest|usb_gadget' "$PAYLOAD/init" || \
	fail 'the old volume-key recovery is still there'
[ "$(grep -Fc 'printf "bird-init step=%s\n" "$BOOT_STEP" >/dev/kmsg || :' "$PAYLOAD/init")" = 1 ] || \
	fail 'boot step marker injection count changed'
for MARKER in card_mode release_loader release_loader_done done; do
	[ "$(grep -Fc "printf \"bird-init step=$MARKER\\n\" >/dev/kmsg || :" "$PAYLOAD/init")" = 1 ] || \
		fail "init marker count changed: $MARKER"
done
for MARKER in storage_image storage_namespace storage_done; do
	[ "$(grep -Fxc "printf 'bird-init step=$MARKER\\n' >/dev/kmsg || :" \
		"$ROOT/kernel/rocknix/stock-root/mount-storage.sh")" = 1 ] || \
		fail "storage marker count changed: $MARKER"
done
[ "$(grep -Fxc 'echo 1 >/sys/kernel/rcu_expedited || :' "$PAYLOAD/init")" = 1 ] || \
	fail 'early initramfs lacks expedited grace periods'
[ "$(grep -Fxc 'bird_start init-start' "$PAYLOAD/init")" = 1 ] || \
	fail 'early start injection count changed'
[ "$(grep -Fxc '    /opt/bird/bird-card-keys &' "$PAYLOAD/init")" = 1 ] &&
[ "$(grep -Fxc '    /bird-card-mode.sh check' "$PAYLOAD/init")" = 1 ] || \
	fail 'card-mode injection count changed'
[ "$(grep -Fxc '  [ ! -e /flash/bird-grow ] || { bird_ahead_end; /bird-card-mode.sh grow; }' "$PAYLOAD/init")" = 1 ] || \
	fail 'first-start grow injection count changed'
[ "$(grep -Fc bird_ahead_end "$PAYLOAD/init")" = 6 ] || \
	fail 'the reader ahead is not stopped at every place'
[ "$(grep -c '^    /bird-early.sh root-ready &$' "$PAYLOAD/init")" = 1 ] &&
[ "$(grep -c '^    ! wait "$BIRD_ANCHOR_PID" || BIRD_ANCHORED=yes$' "$PAYLOAD/init")" = 1 ] || \
	fail 'storage anchor injection count changed'
[ "$(grep -c '^  if \[ "${BOOT_STEP}" = "mount_storage" \]; then$' "$PAYLOAD/init")" = 1 ] || \
	fail 'storage integration failure boundary missing'
[ "$(grep -c '^      while :; do sleep 3600; done$' "$PAYLOAD/init")" = 2 ] || \
	fail 'fatal initramfs boundary count changed'
[ "$(grep -c '^  /bird-early.sh storage-failed$' "$PAYLOAD/init")" = 2 ] &&
[ "$(grep -c '^  while :; do sleep 3600; done$' "$PAYLOAD/init")" = 1 ] || \
	fail 'a failed mount or error could continue the start'
[ "$(grep -c 'mount-storage-latest.log' "$PAYLOAD/init")" = 1 ] || \
	fail 'storage integration failure log missing'
[ "$(grep -c '^/bird-early.sh handoff$' "$PAYLOAD/init")" = 1 ] || \
	fail 'handoff injection count changed'
[ "$(grep -Fxc '/usr/bin/busybox chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup' "$PAYLOAD/init")" = 1 ] || \
	fail 'kernel overlay setup call changed'
[ "$(grep -c '^/bird-early.sh resume$' "$PAYLOAD/init")" = 0 ] || \
	fail 'obsolete root bridge injection remained'
[ "$(grep -c '^load_splash() { :; }$' "$PAYLOAD/init")" = 1 ] || \
	fail 'splash suppression injection count changed'
[ "$(grep -c '^    if ! \. /bird-release-loader.sh; then$' "$PAYLOAD/init")" = 1 ] || \
	fail 'versioned release-loader injection count changed'
[ "$(grep -c '^    if ! mount_storage; then$' "$PAYLOAD/init")" = 1 ] || \
	fail 'storage integration status is not checked'
[ "$(grep -c '/flash/post-flash.sh' "$PAYLOAD/init")" = 0 ] || \
	fail 'mutable top-level boot hook remained in versioned init'

cp -fp "$ROOT/kernel/rocknix/stock-root/bird-early.sh" \
	"$PAYLOAD/bird-early.sh"
# bird-early.sh loads no module: the pad driver must be in the kernel.
[ "$EMBED_JOYPAD" -eq 0 ] || fail 'this kernel has no built-in joypad driver'
cp -fp "$ROOT/kernel/rocknix/stock-root/bird-card-mode.sh" \
	"$PAYLOAD/bird-card-mode.sh"
cp -fp "$ROOT/kernel/rocknix/stock-root/bird-card-update.sh" \
	"$PAYLOAD/bird-card-update.sh"
cp -fp "$ROOT/kernel/rocknix/stock-root/bird-card-apply.sh" \
	"$PAYLOAD/bird-card-apply.sh"
cp -fp "$ROOT/kernel/rocknix/stock-root/bird-release-loader.sh" \
	"$PAYLOAD/bird-release-loader.sh"
sed "s#BIRD_LOADER_RELEASE=v0\.0\.0-unbuilt\$#BIRD_LOADER_RELEASE=$RELEASE_ID#" \
	"$ROOT/kernel/rocknix/stock-root/bird-release-loader.sh" \
	>"$PAYLOAD/bird-release-loader.sh"
chmod 0755 "$PAYLOAD/init" "$PAYLOAD/bird-early.sh" \
	"$PAYLOAD/bird-card-mode.sh" \
	"$PAYLOAD/bird-card-update.sh" \
	"$PAYLOAD/bird-card-apply.sh" \
	"$PAYLOAD/bird-release-loader.sh"
[ "$(grep -c '^[[:space:]]*/bird-early.sh watchdog >/dev/null 2>&1 &$' \
	"$PAYLOAD/bird-early.sh")" = 1 ] || \
	fail 'pre-launch storage watchdog count changed'
[ "$(grep -c 'storage-anchor-ready >/run/bird/boot-watchdog-disarmed$' \
	"$PAYLOAD/init")" = 1 ] || \
	fail 'storage watchdog disarm authority changed'
bash -n "$PAYLOAD/init" && bash -n "$PAYLOAD/init-rest" || fail 'overlaid ROCKNIX init syntax failed'
bash -n "$PAYLOAD/bird-early.sh" || fail 'Bird early hook syntax failed'
bash -n "$PAYLOAD/bird-card-mode.sh" || fail 'card-mode syntax failed'
bash -n "$PAYLOAD/bird-card-update.sh" || fail 'card-update syntax failed'
bash -n "$PAYLOAD/bird-card-apply.sh" || fail 'card-apply syntax failed'
bash -n "$PAYLOAD/bird-release-loader.sh" || fail 'release loader syntax failed'
grep -Fq "BIRD_LOADER_RELEASE=$RELEASE_ID" \
	"$PAYLOAD/bird-release-loader.sh" || fail 'release loader identity generation failed'

if [ "$NATIVE_EARLY_INIT" -eq 1 ]; then
    python3 "$ROOT/kernel/rocknix/native-early-shell.py" "$PAYLOAD/init" "$PAYLOAD/bird-init-shell"
    bash -n "$PAYLOAD/bird-init-shell" || fail 'native continuation syntax'
    CLANG="$CLANG" LLD="$LLD" READELF="$READELF" \
        sh "$ROOT/kernel/rocknix/build-bird-local-binary.sh" \
        --build bird-early-init --object "$WORK/bird-early-init.o" --output "$PAYLOAD/init"
fi
find "$PAYLOAD" -type d -exec chmod 0755 {} +
find "$PAYLOAD" -exec touch -t 202601010000.00 {} +
(
	cd "$PAYLOAD"
	find . -print | LC_ALL=C sort | \
		cpio -o --format newc --owner 0:0 >"$CPIO" 2>"$WORK/cpio.log"
)
"$ROOT/firmware/normalize-newc.py" "$CPIO"
gzip -n "-$BIRD_INITRAMFS_GZIP_LEVEL" -c "$CPIO" >"$GZIP"
[ "$(stat -c %s "$GZIP" 2>/dev/null || stat -f %z "$GZIP")" -le \
	"$EARLY_INITRAMFS_GZIP_MAX_BYTES" ] || \
	fail 'early overlay exceeded its compressed-initramfs budget'
# Before the physical U-Boot asset is verified, the early overlay carries one
# native fallback base so the requested UI is complete without runtime decode.
# A verified Phase 5B build must drop it and return to the smaller budget.
validate_early_launcher_static_assets

gzip -dc "$GZIP" | (cd "$VERIFY" && cpio -idm 2>"$WORK/verify.log")
for DIR in $INIT_DIRS; do
	[ -d "$VERIFY/$DIR" ] || fail "missing early directory: $DIR"
done
cmp "$PAYLOAD/init" "$VERIFY/init" || fail 'verified init changed'
cmp "$PAYLOAD/init-rest" "$VERIFY/init-rest" || fail 'verified rare functions of init changed'
if [ "$NATIVE_EARLY_INIT" -eq 1 ]; then
    cmp "$PAYLOAD/bird-init-shell" "$VERIFY/bird-init-shell" || fail 'verified native continuation changed'
fi
cmp "$PAYLOAD/etc/fstab" "$VERIFY/etc/fstab" || fail 'verified early mounts changed'
cmp "$PAYLOAD/bird-early.sh" "$VERIFY/bird-early.sh" || \
	fail 'verified early hook changed'
cmp "$PAYLOAD/bird-release-loader.sh" "$VERIFY/bird-release-loader.sh" || \
	fail 'verified release loader changed'
if [ "$SOURCE_OVERLAY" = 1 ]; then
	cmp "$PAYLOAD/opt/bird/bird-hand-over" "$VERIFY/opt/bird/bird-hand-over" || fail 'verified hand-over changed'
fi
cmp "$PAYLOAD/bird-card-mode.sh" "$VERIFY/bird-card-mode.sh" || \
	fail 'verified card mode changed'
cmp "$PAYLOAD/bird-card-update.sh" "$VERIFY/bird-card-update.sh" || \
	fail 'verified card update changed'
cmp "$PAYLOAD/bird-card-apply.sh" "$VERIFY/bird-card-apply.sh" || \
	fail 'verified card apply changed'
cmp "$PAYLOAD/opt/bird/bird-early-fifo" "$VERIFY/opt/bird/bird-early-fifo" || \
	fail 'verified early FIFO helper changed'
cmp "$PAYLOAD/opt/bird/bird-card-keys" "$VERIFY/opt/bird/bird-card-keys" || \
	fail 'verified card-mode key helper changed'
cmp "$PAYLOAD/opt/bird/bird-fat-check" "$VERIFY/opt/bird/bird-fat-check" || \
	fail 'verified card file-name check changed'
cmp "$PAYLOAD/opt/bird/bird-sha256" "$VERIFY/opt/bird/bird-sha256" || \
	fail 'verified batch SHA-256 helper changed'
cmp "$PAYLOAD/opt/bird/bird-release-verify" "$VERIFY/opt/bird/bird-release-verify" || \
	fail 'verified release check changed'
cmp "$PAYLOAD/opt/bird/bird-wait-tf1" "$VERIFY/opt/bird/bird-wait-tf1" || \
	fail 'verified TF1 wait helper changed'
cmp "$LAUNCHER" "$VERIFY/opt/bird/bird-launcher" || \
	fail 'verified early launcher changed'
if [ "$EARLY_STATIC_ASSET_BYTES" -gt 0 ]; then
	cmp "$PAYLOAD/opt/bird/launcher-base.xrgb" \
		"$VERIFY/opt/bird/launcher-base.xrgb" || \
		fail 'verified early launcher fallback base changed'
elif [ -e "$VERIFY/opt/bird/launcher-base.xrgb" ]; then
	fail 'verified U-Boot reuse unpacked a duplicate early wallpaper'
fi
if [ -n "${BIRD_CART_BOOT_PACK:-}" ]; then
	cmp "$BIRD_CART_BOOT_PACK" "$VERIFY/opt/bird/cart.birdtheme" || \
		fail 'verified early cartridge pack changed'
elif [ -e "$VERIFY/opt/bird/cart.birdtheme" ]; then
	fail 'early image carries a cartridge pack it was not given'
fi
if [ -e "$VERIFY/opt/bird/rocknix-singleadc-joypad.ko" ]; then
	fail 'built-in H700 input build retained a duplicate early module'
fi

{
	printf '%s  bird-initramfs.cpio\n' "$(sha256 "$CPIO")"
	printf '%s  bird-initramfs.cpio.gz\n' "$(sha256 "$GZIP")"
	printf '%s  early-bird-launcher\n' "$(sha256 "$LAUNCHER")"
} >"$WORK/manifest.sha256"

printf 'Built external Bird early-initramfs overlay: %s\n' "$GZIP"
wc -c "$CPIO" "$GZIP" "$LAUNCHER" "$PAYLOAD/init"
