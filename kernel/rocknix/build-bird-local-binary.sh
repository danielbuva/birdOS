#!/bin/sh
# Compile the fixed Bird launchers and tiny native workers with the exact
# production command contract.  The complete builder, early-overlay builder,
# and development workflow intentionally share this one narrow recipe.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
CLANG=${CLANG:-/opt/homebrew/opt/llvm/bin/clang}
LLD=${LLD:-/opt/homebrew/opt/lld/bin/ld.lld}
READELF=${READELF:-/opt/homebrew/opt/llvm/bin/llvm-readelf}
LAUNCHER_DIR=$ROOT/launcher

fail() {
	printf 'error: %s\n' "$*" >&2
	exit 1
}

usage() {
	cat <<'EOF'
usage:
  build-bird-local-binary.sh --contract final|early
  build-bird-local-binary.sh --build COMPONENT --object PATH --output PATH

COMPONENT is one of:
  final-launcher early-launcher goodbye (in no build) bird-pidwait bird-powerstate
  bird-fixed-controls bird-mpv-controls mpv-position bird-input-tester bird-click
  bird-early-fifo bird-early-init bird-early-init-onward bird-wait-tf1 bird-hand-over bird-sha256 bird-release-verify bird-release-verify-source bird-card-keys bird-fat-check
  bird-grow
  bird-rescue (needs BIRD_RESCUE_TRUST_DIR, see provision/rescue.py)
EOF
}

file_bytes() {
	stat -c '%s' "$1" 2>/dev/null || stat -f '%z' "$1"
}

if [ -n "${BIRD_LOCAL_LAUNCHER_DIR:-}" ]; then
	case "$BIRD_LOCAL_LAUNCHER_DIR" in
		/*) ;;
		*) fail 'Bird local launcher directory must be absolute' ;;
	esac
	case "$BIRD_LOCAL_LAUNCHER_DIR" in
		*'/../'*|*/..|*'/./'*|*/.|*'//'* )
			fail 'Bird local launcher directory contains an unsafe path component'
			;;
	esac
	[ -d "$BIRD_LOCAL_LAUNCHER_DIR" ] && [ ! -L "$BIRD_LOCAL_LAUNCHER_DIR" ] || \
		fail 'Bird local launcher directory is missing, unsafe, or symlinked'
	LAUNCHER_DIR=$(CDPATH= cd -- "$BIRD_LOCAL_LAUNCHER_DIR" && pwd -P) || \
		fail 'could not resolve Bird local launcher directory'
fi

LAUNCHER_PROFILE_FLAGS=
case "${BIRD_LAUNCHER_PROFILE:-none}" in
	none|0|'') ;;
	profile|1) LAUNCHER_PROFILE_FLAGS=-DBIRD_PROFILE ;;
	deep) fail 'BIRD_PROFILE_DEEP is host-test-only' ;;
	*) fail "unknown BIRD_LAUNCHER_PROFILE mode: $BIRD_LAUNCHER_PROFILE" ;;
esac
LAUNCHER_PROFILE_MODE=${BIRD_LAUNCHER_PROFILE:-release}

# BIRD_BACKGROUND_COLOR=rrggbb: a solid-color menu background (configurator
# theme.tsv background-kind "color"/"none"). The launcher then fills the
# background itself and never opens or reads the static-base file.
LAUNCHER_THEME_FLAGS=
if [ -n "${BIRD_BACKGROUND_COLOR:-}" ]; then
	printf '%s\n' "$BIRD_BACKGROUND_COLOR" | grep -Eqx '[0-9a-f]{6}' || \
		fail 'BIRD_BACKGROUND_COLOR must be six lowercase hex digits (rrggbb)'
	LAUNCHER_THEME_FLAGS=-DBIRD_SOLID_BACKGROUND=0x$BIRD_BACKGROUND_COLOR
	[ "${BIRD_REUSE_UBOOT_FRAME:-0}" = 0 ] || \
		fail 'BIRD_BACKGROUND_COLOR cannot be combined with BIRD_REUSE_UBOOT_FRAME'
fi

# BIRD_CART_THEME=1 or a shelf id[-variant] builds the separate slot theme
# launcher (launcher/slot-launcher.c) instead of the default one. Each theme
# is its own launcher, so no theme costs another anything. The slot launcher
# maps Bird/themes/cart.birdtheme from BIRD-DATA once storage is ready; with
# no pack there, it keeps the list layout.
CART_THEME_FLAG=
CART_BOOT_FLAG=
LAUNCHER_SOURCE=bird-launcher.c
# The menu is built for size: what the early archive holds is read and unpacked before the first
# picture. The loops that move pixels are written out in the source instead (UNROLLED), so none
# of them does more than with -O2 (docs/MENU.md, The menu's own size).
LAUNCHER_OPTIMIZE='-Os -mno-outline -fomit-frame-pointer -fno-vectorize'
case "${BIRD_CART_THEME:-0}" in
	0|'') ;;
	*)
		LAUNCHER_SOURCE=slot-launcher.c
		LAUNCHER_OPTIMIZE=-O2
		[ "$BIRD_CART_THEME" = 1 ] || python3 -B "$ROOT/firmware/cart_deploy.py" check
		CART_THEME_FLAG='-DBIRD_CART_THEME_PATH="/storage/bird-data/Bird/themes/cart.birdtheme"'
		LAUNCHER_THEME_FLAGS="${LAUNCHER_THEME_FLAGS:+$LAUNCHER_THEME_FLAGS }-DBIRD_CART_THEME_PATH=\"/storage/bird-data/Bird/themes/cart.birdtheme\""
		# The early image may carry the pack (BIRD_CART_BOOT_PACK in the
		# early-initramfs build); the early launcher tries it first.
		CART_BOOT_FLAG='-DBIRD_CART_BOOT_PATH="/opt/bird/cart.birdtheme"'
		;;
esac

BOOT_FRAME_REUSE_FLAGS=
EARLY_STATIC_BASE_FLAGS=
case "${BIRD_REUSE_UBOOT_FRAME:-0}" in
	0|'')
		EARLY_STATIC_BASE_FLAGS='-DBIRD_STATIC_BASE_PATH="/opt/bird/launcher-base.xrgb"'
		;;
	1)
		BOOT_FRAME_REUSE_FLAGS='-DBIRD_REUSE_UBOOT_FRAME -DBIRD_BOOT_FRAME_MANIFEST_VERIFIED -DBIRD_BOOT_FRAME_VISIBLE_HASH_A=0x842c5af723111629UL -DBIRD_BOOT_FRAME_VISIBLE_HASH_B=0x678b43e39f3ccf5cUL -DBIRD_BOOT_FRAME_ASSET_ID=0x0b8a6f8757124244UL'
		;;
	*) fail 'invalid BIRD_REUSE_UBOOT_FRAME mode' ;;
esac

FINAL_LAUNCHER_COMPILE="--target=aarch64-linux-gnu -mcpu=cortex-a53 $LAUNCHER_OPTIMIZE -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -Wno-unused-function -DBIRD_STRAIGHT -DROM_ROOT=\"/storage/roms\" -DLIVE_STORAGE_ROOT=\"/storage\" -DFAVORITES_PATH=\"/storage/bird-data/Bird/state/favorites.txt\" -DFAVORITES_TEMP=\"/storage/bird-data/Bird/state/favorites.tmp\" -DRECENT_PATH=\"/storage/bird-data/Bird/state/recent.txt\" -DRECENT_TEMP=\"/storage/bird-data/Bird/state/recent.tmp\" -DBIRD_STATIC_BASE_PATH=\"/flash/bird/launcher-base.xrgb\" -DPERSIST_UI_STATE ${LAUNCHER_PROFILE_FLAGS:-}${LAUNCHER_THEME_FLAGS:+ $LAUNCHER_THEME_FLAGS} -c launcher/$LAUNCHER_SOURCE"
EARLY_LAUNCHER_COMPILE="--target=aarch64-linux-gnu -mcpu=cortex-a53 $LAUNCHER_OPTIMIZE -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror -Wno-unused-function -DBIRD_STRAIGHT -DROM_ROOT=\"/storage/roms\" -DLIVE_STORAGE_ROOT=\"/storage\" -DFAVORITES_PATH=\"/storage/bird-data/Bird/state/favorites.txt\" -DFAVORITES_TEMP=\"/storage/bird-data/Bird/state/favorites.tmp\" -DRECENT_PATH=\"/storage/bird-data/Bird/state/recent.txt\" -DRECENT_TEMP=\"/storage/bird-data/Bird/state/recent.tmp\" -DHANDOFF_ACTION_PATH=\"/run/bird/bird-launch-action\" -DSTORAGE_ANCHOR_MARKER=\"/run/bird/bird-storage-anchor-ready\" -DSTORAGE_READY_SIGNAL=\"/run/bird/bird-storage-ready\" -DPERSIST_UI_STATE -DDEVICE_WAIT_MS=20000UL ${LAUNCHER_PROFILE_FLAGS:-}${LAUNCHER_THEME_FLAGS:+ $LAUNCHER_THEME_FLAGS} ${BOOT_FRAME_REUSE_FLAGS:-} ${EARLY_STATIC_BASE_FLAGS:-}${CART_BOOT_FLAG:+ $CART_BOOT_FLAG} -c launcher/$LAUNCHER_SOURCE"
LAUNCHER_LINK='-static -O2 --gc-sections --build-id=none -z noexecstack -s -e _start'
SMALL_COMPILE='--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror'
SMALL_LINK='-static --gc-sections --build-id=none -z noexecstack -s -e _start'
MPV_COMPILE='--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -fPIC -fstack-protector-strong -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror'
MPV_LINK='-shared -s --build-id=none -z now -z relro -z noexecstack -z max-page-size=4096'

print_contract() {
	case "$1" in
		final)
			printf 'final-launcher-compile\t%s\t%s\n' \
				"$LAUNCHER_PROFILE_MODE" "$FINAL_LAUNCHER_COMPILE"
			printf 'final-launcher-link\t%s\t%s\n' \
				"$LAUNCHER_PROFILE_MODE" "$LAUNCHER_LINK"
			printf 'bird-pidwait-compile\trelease\t%s -c launcher/bird-pidwait.c\n' \
				"$SMALL_COMPILE"
			printf 'bird-fixed-controls-compile\trelease\t%s -I launcher -c kernel/rocknix/stock-root/bird-fixed-controls.c\n' \
				"$SMALL_COMPILE"
			printf 'bird-mpv-controls-compile\trelease\t%s -I launcher -c kernel/rocknix/stock-root/bird-mpv-controls.c\n' \
				"$SMALL_COMPILE"
			printf 'bird-input-tester-compile\trelease\t%s -I launcher -c launcher/bird-input-tester.c\n' \
				"$SMALL_COMPILE"
			printf 'bird-powerstate-compile\trelease\t%s -c launcher/bird-powerstate.c\n' \
				"$SMALL_COMPILE"
			printf 'small-worker-link\trelease\t%s\n' "$SMALL_LINK"
			printf 'mpv-position-compile\trelease\t%s -c kernel/rocknix/stock-root/mpv-stock.c\n' "$MPV_COMPILE"
			printf 'mpv-position-link\trelease\t%s\n' "$MPV_LINK"
			;;
		early)
			printf 'early-launcher-compile\t%s\t%s\n' \
				"$LAUNCHER_PROFILE_MODE" "$EARLY_LAUNCHER_COMPILE"
			printf 'early-launcher-link\t%s\t%s\n' \
				"$LAUNCHER_PROFILE_MODE" "$LAUNCHER_LINK"
			;;
		*) fail "unknown Bird local binary contract: $1" ;;
	esac
}

# The launcher limits below count for the compiler of our builds, LLVM 22. Others
# write larger code from the same source (2026-12-25: clang 21 2.0 KB, clang 18
# 4.3 KB), which never reaches a card, so a test with one gets that much room.
other_compiler_bytes() {
	case "$("$CLANG" --version 2>/dev/null)" in
		*'clang version 22.'*) echo 0 ;;
		*) echo 4600 ;;
	esac
}

validate_binary() {
	OUTPUT_PATH=$1
	STATIC_ERROR=$2
	INTERP_ERROR=$3
	file "$OUTPUT_PATH" | grep -q 'ARM aarch64.*statically linked' || \
		fail "$STATIC_ERROR"
	if "$READELF" -l "$OUTPUT_PATH" | grep -q ' INTERP '; then
		fail "$INTERP_ERROR"
	fi
}

compile_launcher() {
	VARIANT=$1
	OBJECT_PATH=$2
	OUTPUT_PATH=$3
	set -- --target=aarch64-linux-gnu -mcpu=cortex-a53 $LAUNCHER_OPTIMIZE \
		-ffreestanding -ffunction-sections -fdata-sections \
		-fno-builtin -fno-stack-protector -fno-unwind-tables \
		-fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden \
		-nostdlib -Wall -Wextra -Werror -Wno-unused-function -DBIRD_STRAIGHT \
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
		goodbye) set -- "$@" -DBIRD_GOODBYE ;;
		early-launcher)
			set -- "$@" '-DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"' \
				'-DSTORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready"' \
				'-DSTORAGE_READY_SIGNAL="/run/bird/bird-storage-ready"' \
				-DPERSIST_UI_STATE -DDEVICE_WAIT_MS=20000UL
			;;
	esac
	[ -z "$LAUNCHER_PROFILE_FLAGS" ] || set -- "$@" "$LAUNCHER_PROFILE_FLAGS"
	# Another handheld's screen (devices/README.md).
	[ -z "${BIRD_DEVICE:-}" ] || set -- "$@" \
		"-DBIRD_CONTRACT_HEADER=\"$ROOT/devices/$BIRD_DEVICE/bird-device-contract.h\"" \
		"-DBIRD_THEME_HEADER=\"$ROOT/devices/$BIRD_DEVICE/theme.generated.h\""
	case "${BIRD_BACKGROUND_COLOR:-}" in
		'') ;;
		*) set -- "$@" "-DBIRD_SOLID_BACKGROUND=0x$BIRD_BACKGROUND_COLOR" ;;
	esac
	[ -z "$CART_THEME_FLAG" ] || set -- "$@" "$CART_THEME_FLAG"
	if [ "$VARIANT" = early-launcher ] && [ -n "$CART_BOOT_FLAG" ]; then
		set -- "$@" "$CART_BOOT_FLAG"
	fi
	if [ "$VARIANT" = early-launcher ]; then
		case "${BIRD_REUSE_UBOOT_FRAME:-0}" in
			0|'') set -- "$@" '-DBIRD_STATIC_BASE_PATH="/opt/bird/launcher-base.xrgb"' ;;
			1)
				set -- "$@" -DBIRD_REUSE_UBOOT_FRAME \
					-DBIRD_BOOT_FRAME_MANIFEST_VERIFIED \
					-DBIRD_BOOT_FRAME_VISIBLE_HASH_A=0x842c5af723111629UL \
					-DBIRD_BOOT_FRAME_VISIBLE_HASH_B=0x678b43e39f3ccf5cUL \
					-DBIRD_BOOT_FRAME_ASSET_ID=0x0b8a6f8757124244UL
				;;
		esac
	fi
	[ -f "$LAUNCHER_DIR/$LAUNCHER_SOURCE" ] && \
		[ ! -L "$LAUNCHER_DIR/$LAUNCHER_SOURCE" ] || \
		fail 'Bird local launcher source is missing, unsafe, or symlinked'
	# Only a private local launcher may carry a card's library.
	[ "$LAUNCHER_DIR" != "$ROOT/launcher" ] || sh "$ROOT/tools/check-catalog.sh" || exit 1
	"$CLANG" "$@" -c "$LAUNCHER_DIR/$LAUNCHER_SOURCE" -o "$OBJECT_PATH"
	# -O2 here only merges strings that end alike.
	"$LLD" -static -O2 --gc-sections --build-id=none -z noexecstack -s \
		-e _start -o "$OUTPUT_PATH" "$OBJECT_PATH"
	chmod 0755 "$OUTPUT_PATH"
	case "$VARIANT" in
		goodbye)
			validate_binary "$OUTPUT_PATH" 'goodbye is not static AArch64' \
				'goodbye unexpectedly has an interpreter'
			;;
		final-launcher)
			validate_binary "$OUTPUT_PATH" 'launcher is not static AArch64' \
				'launcher unexpectedly has an interpreter'
			# +10 KB: card catalogue loader and the runtime catalogue view.
			# +8 KB: rows of installed apps.
			# +13 KB: game pictures.
			# +2 KB: the second card's row.
			# +12 KB: search, emulator choices, profiles, sounds, screensaver,
			# clips and collections, rarely run code compiled small.
			# +1.3 KB: room for 64 rows of apps and themes, zeros.
			# +4 KB: the quick panel.
			MAX_BYTES=$((648800 + $(other_compiler_bytes)))
			[ -z "$LAUNCHER_PROFILE_FLAGS" ] || MAX_BYTES=678000
			# +16 KB: the cartridge shelf (pack validation, carousel, labels).
			[ -z "$CART_THEME_FLAG" ] || MAX_BYTES=$((MAX_BYTES + 16000))
			[ "$(file_bytes "$OUTPUT_PATH")" -le "$MAX_BYTES" ] || \
				fail 'final-root launcher exceeded its binary budget'
			;;
		early-launcher)
			validate_binary "$OUTPUT_PATH" 'early launcher is not static AArch64' \
				'early launcher unexpectedly has an interpreter'
			# +10 KB: card catalogue loader and the runtime catalogue view.
			# +8 KB: rows of installed apps.
			# +13 KB: game pictures.
			# +7 KB: the same features. This one is read before the first
			# picture and is the menu until the first game: 11 KB more
			# compressed than build 19's, about 0.5 ms of card reading.
			# +1.3 KB: 64 rows of apps and themes, zeros that pack to nothing.
			# +0.2 KB: the Emulators row.
			# +4 KB: the quick panel. All that came after build 20 is 6.4 KB,
			# 3.4 KB compressed, an estimated 0.15 ms of card reading.
			# +0.7 KB: RESUME GAME: LAST.
			# +2.7 KB: the start without the menu (launcher/bird-straight.h).
			MAX_BYTES=$((648200 + $(other_compiler_bytes)))
			[ -z "$LAUNCHER_PROFILE_FLAGS" ] || MAX_BYTES=688000
			[ -z "$CART_THEME_FLAG" ] || MAX_BYTES=$((MAX_BYTES + 16000))
			[ "$(file_bytes "$OUTPUT_PATH")" -le "$MAX_BYTES" ] || \
				fail 'early launcher exceeded its binary budget'
			;;
	esac
}

compile_worker() {
	COMPONENT=$1
	OBJECT_PATH=$2
	OUTPUT_PATH=$3
	INCLUDE_LAUNCHER=0
	case "$COMPONENT" in
		bird-early-fifo|bird-early-init|bird-early-init-onward|bird-wait-tf1|bird-hand-over|bird-click)
			SOURCE_PATH=$ROOT/kernel/rocknix/stock-root/${COMPONENT%-onward}.c
			STATIC_ERROR='early boot helper is not static AArch64'
			INTERP_ERROR='early boot helper unexpectedly has an interpreter'
			;;
		bird-sha256)
			SOURCE_PATH=$ROOT/kernel/rocknix/stock-root/bird-sha256.c
			STATIC_ERROR='batch SHA-256 helper is not static AArch64'
			INTERP_ERROR='batch SHA-256 helper unexpectedly has an interpreter'
			;;
		bird-release-verify|bird-release-verify-source)
			SOURCE_PATH=$ROOT/kernel/rocknix/stock-root/bird-release-verify.c
			STATIC_ERROR='release check is not static AArch64'
			INTERP_ERROR='release check unexpectedly has an interpreter'
			;;
		bird-pidwait)
			SOURCE_PATH=$ROOT/launcher/bird-pidwait.c
			STATIC_ERROR='pid waiter is not static AArch64'
			INTERP_ERROR='pid waiter unexpectedly has an interpreter'
			;;
		bird-powerstate)
			# A release's Start on charger default (payload.py).
			[ "${BIRD_RELEASE_BUILD:-0}" = 0 ] || SMALL_COMPILE="$SMALL_COMPILE -DBIRD_RELEASE_BUILD=1"
			SOURCE_PATH=$ROOT/launcher/bird-powerstate.c
			STATIC_ERROR='fixed powerstate is not static AArch64'
			INTERP_ERROR='fixed powerstate unexpectedly has an interpreter'
			;;
		bird-fixed-controls)
			SOURCE_PATH=$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c
			INCLUDE_LAUNCHER=1
			STATIC_ERROR='fixed controls are not static AArch64'
			INTERP_ERROR='fixed controls unexpectedly have an interpreter'
			;;
		bird-mpv-controls)
			SOURCE_PATH=$ROOT/kernel/rocknix/stock-root/bird-mpv-controls.c
			INCLUDE_LAUNCHER=1
			STATIC_ERROR='MPV controls are not static AArch64'
			INTERP_ERROR='MPV controls unexpectedly have an interpreter'
			;;
		bird-card-keys)
			SOURCE_PATH=$ROOT/launcher/bird-card-keys.c
			INCLUDE_LAUNCHER=1
			STATIC_ERROR='card-mode key helper is not static AArch64'
			INTERP_ERROR='card-mode key helper unexpectedly has an interpreter'
			;;
		bird-fat-check)
			SOURCE_PATH=$ROOT/launcher/bird-fat-check.c
			STATIC_ERROR='card file-name check is not static AArch64'
			INTERP_ERROR='card file-name check unexpectedly has an interpreter'
			;;
		bird-grow)
			SOURCE_PATH=$ROOT/launcher/bird-grow.c
			STATIC_ERROR='first-start grow tool is not static AArch64'
			INTERP_ERROR='first-start grow tool unexpectedly has an interpreter'
			;;
		bird-rescue)
			SOURCE_PATH=$ROOT/launcher/bird-rescue.c
			INCLUDE_LAUNCHER=1
			[ -f "${BIRD_RESCUE_TRUST_DIR:-}/bird-rescue-trust.h" ] ||
				fail 'BIRD_RESCUE_TRUST_DIR has no bird-rescue-trust.h'
			STATIC_ERROR='rescue tool is not static AArch64'
			INTERP_ERROR='rescue tool unexpectedly has an interpreter'
			;;
		bird-input-tester)
			SOURCE_PATH=$ROOT/launcher/bird-input-tester.c
			INCLUDE_LAUNCHER=1
			STATIC_ERROR='input tester is not static AArch64'
			INTERP_ERROR='input tester unexpectedly has an interpreter'
			;;
	esac
	set -- --target=aarch64-linux-gnu -mcpu=cortex-a53 -Os \
		-ffreestanding -ffunction-sections -fdata-sections \
		-fno-builtin -fno-stack-protector -fno-unwind-tables \
		-fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden \
		-nostdlib -Wall -Wextra -Werror
	if [ "$INCLUDE_LAUNCHER" -ne 0 ]; then
		[ -f "$LAUNCHER_DIR/bird-device-contract.h" ] && \
			[ ! -L "$LAUNCHER_DIR/bird-device-contract.h" ] || \
			fail 'Bird local device-contract header is missing, unsafe, or symlinked'
		set -- "$@" -I "$LAUNCHER_DIR"
	fi
	case "$COMPONENT:${BIRD_DEVICE:-}" in
		bird-input-tester:|bird-rescue:|bird-card-keys:) ;;
		bird-input-tester:*|bird-rescue:*|bird-card-keys:*|bird-fixed-controls:rg35xxsp|bird-mpv-controls:rg35xxsp)
			set -- "$@" "-DBIRD_CONTRACT_HEADER=\"$ROOT/devices/$BIRD_DEVICE/bird-device-contract.h\"" ;;
	esac
	[ "$COMPONENT" != bird-rescue ] || set -- "$@" -I "$BIRD_RESCUE_TRUST_DIR"
	[ "$COMPONENT" != bird-early-init-onward ] || set -- "$@" -DBIRD_ONWARD
	case "$COMPONENT:${BIRD_DEVICE:-}" in
		bird-early-init:rg35xxsp|bird-early-init-onward:rg35xxsp)
			set -- "$@" -DBIRD_PANEL_CONTROLS_BACKLIGHT ;;
	esac
	if [ "$COMPONENT" = bird-release-verify-source ]; then
		python3 -B "$ROOT/tools/system/card.py" --input-header >"$OBJECT_PATH.inputs.h" || \
			fail 'source release inventory generation failed'
		set -- "$@" -DBIRD_RELEASE_SOURCE_INPUTS -include "$OBJECT_PATH.inputs.h"
	fi
	"$CLANG" "$@" -c "$SOURCE_PATH" -o "$OBJECT_PATH"
	"$LLD" -static --gc-sections --build-id=none -z noexecstack -s \
		-e _start -o "$OUTPUT_PATH" "$OBJECT_PATH"
	chmod 0755 "$OUTPUT_PATH"
	validate_binary "$OUTPUT_PATH" "$STATIC_ERROR" "$INTERP_ERROR"
	if [ "$COMPONENT" = bird-input-tester ]; then
		# +5 KB: the screens' other languages. +6 KB: naming a collection.
		# +3 KB: button layouts, their marks and colours.
		# +2 KB: plain wording, in every language.
		# +4 KB: the Wi-Fi page in a phone's order, a join that shows on its line.
		# +8 KB: Wi-Fi as a page of the menu itself.
		# +1 KB: that page waits for its turn at the radio.
		# +1 KB: button type, marks and color chosen one by one.
		# +1 KB: the last networks found, shown while it searches again.
		[ "$(file_bytes "$OUTPUT_PATH")" -le 72704 ] || \
			fail 'input tester exceeded its binary budget'
	fi
}

[ "$#" -gt 0 ] || { usage >&2; exit 2; }
case "$1" in
	--contract)
		[ "$#" -eq 2 ] || fail '--contract requires exactly final or early'
		print_contract "$2"
		exit 0
		;;
	--build)
		[ "$#" -eq 6 ] && [ "$3" = --object ] && [ "$5" = --output ] || \
			fail '--build requires COMPONENT --object PATH --output PATH'
		COMPONENT=$2
		OBJECT=$4
		OUTPUT=$6
		;;
	--help|-h)
		[ "$#" -eq 1 ] || fail '--help takes no arguments'
		usage
		exit 0
		;;
	*) fail "unknown Bird local binary action: $1" ;;
esac

case "$COMPONENT" in
	mpv-position) ;;
	final-launcher|early-launcher|goodbye|bird-pidwait|bird-powerstate|bird-fixed-controls|bird-mpv-controls|bird-input-tester|bird-click|bird-early-fifo|bird-early-init|bird-early-init-onward|bird-wait-tf1|bird-hand-over|bird-sha256|bird-release-verify|bird-release-verify-source|bird-card-keys|bird-fat-check|bird-grow|bird-rescue) ;;
	*) fail "unknown Bird local binary component: $COMPONENT" ;;
esac
[ -n "$OBJECT" ] && [ -n "$OUTPUT" ] || fail 'empty object or output path'
[ -d "$(dirname "$OBJECT")" ] || fail "object directory missing: $(dirname "$OBJECT")"
[ -d "$(dirname "$OUTPUT")" ] || fail "output directory missing: $(dirname "$OUTPUT")"
[ -x "$CLANG" ] || fail 'LLVM clang missing'
[ -x "$LLD" ] || fail 'LLVM lld missing'
[ -x "$READELF" ] || fail 'LLVM readelf missing'

case "$COMPONENT" in
	final-launcher|early-launcher|goodbye) compile_launcher "$COMPONENT" "$OBJECT" "$OUTPUT" ;;
	mpv-position)
		# Existing MPV and libavutil exports supply the client and MD5
		# symbols. No host sysroot, SONAME dependency or interpreter.
		"$CLANG" $MPV_COMPILE -c "$ROOT/kernel/rocknix/stock-root/mpv-stock.c" -o "$OBJECT"
		"$LLD" $MPV_LINK -o "$OUTPUT" "$OBJECT"
		chmod 0755 "$OUTPUT"
		"$READELF" -h "$OUTPUT" | grep -q 'Machine:.*AArch64' || fail 'MPV plugin machine'
		"$READELF" -W --dyn-syms "$OUTPUT" | grep -q 'GLOBAL.*DEFAULT.*[0-9] mpv_open_cplugin$' ||
			fail 'MPV plugin entry point'
		if "$READELF" -l -d "$OUTPUT" | grep -Eq ' INTERP |NEEDED|TEXTREL'; then
			fail 'unexpected MPV plugin dependency'
		fi
		;;
	*) compile_worker "$COMPONENT" "$OBJECT" "$OUTPUT" ;;
esac

# Advisory only. Never feed lab state or analyzer output back into the linker.
ANALYZER=$ROOT/tools/a53/layout.py
case "$COMPONENT" in
	final-launcher|early-launcher|bird-sha256)
		if [ "${BIRD_A53_ANALYZE:-1}" != 0 ] && [ -f "$ANALYZER" ]; then
			python3 -BS "$ANALYZER" "$COMPONENT" "$OUTPUT" >&2 ||
				printf 'warning: A53 analysis unavailable\n' >&2
		fi
		;;
esac
