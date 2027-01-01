#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-launcher-runtime.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

CC=${CC:-clang}

python3 "$ROOT/firmware/generate-launcher-bootlogo.py" \
	"$TMP/boot-frame.bmp" --xrgb-output "$TMP/boot-frame.xrgb" \
	--static-base-output "$TMP/static-base.xrgb" >/dev/null

# Card catalogue fixtures: the compiled library itself, and a different small
# library that shares one path with it.
CARD="$TMP/card"
mkdir -p "$CARD/ROMS/SNES" "$CARD/ROMS/GBA" "$CARD/ROMS/A2600" \
	"$CARD/MEDIA/LISTEN/Album"
: >"$CARD/ROMS/A2600/100.a26"
: >"$CARD/ROMS/A2600/3-D Made Up Game.a26"
mkdir -p "$CARD/MEDIA/LISTEN/talks"
: >"$CARD/MEDIA/LISTEN/talks/first.mp3"
: >"$CARD/MEDIA/LISTEN/talks/talk 1.mp3"
: >"$CARD/ROMS/SNES/Alpha.sfc"
: >"$CARD/ROMS/SNES/Beta.smc"
: >"$CARD/ROMS/GBA/Gamma.gba"
: >"$CARD/ROMS/A2600/2005 Made Up Multicart (Test) (Unl).a26"
: >"$CARD/MEDIA/LISTEN/Album/Song.mp3"
python3 "$ROOT/bird-library-index.py" --no-normalize \
	--catalog "$TMP/card.catalog" "$CARD" >/dev/null
# The same card after two games were added, one of them above the others.
: >"$CARD/ROMS/SNES/Aardvark.sfc"
mkdir "$CARD/ROMS/GB"
: >"$CARD/ROMS/GB/Tiny.gb"
python3 "$ROOT/bird-library-index.py" --no-normalize --force \
	--catalog "$TMP/grown.catalog" "$CARD" >/dev/null
# The compiled library of these tests is made up; the committed one is empty.
python3 -B "$ROOT/kernel/rocknix/tests/made-up-library.py" "$TMP/made-up.h" "$TMP/same.catalog"

python3 -B "$ROOT/generate-launcher-emulators.py" --check || {
	printf '%s\n' 'committed emulator header is stale against run-content.sh' >&2
	exit 1
}

build_and_run() {
	NAME=$1
	shift
	"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
		-Wno-unused-function -Wno-unused-variable "$@" \
		-DBIRD_TEST_CARD_CATALOG=\"$TMP/card.catalog\" \
		-DBIRD_TEST_GROWN_CATALOG=\"$TMP/grown.catalog\" \
		-DBIRD_TEST_SAME_CATALOG=\"$TMP/same.catalog\" \
		"$ROOT/kernel/rocknix/tests/launcher-runtime-host.c" \
		-o "$TMP/launcher-runtime-host-$NAME"
	"$TMP/launcher-runtime-host-$NAME"
}

"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
	-Wno-unused-function -Wno-unused-variable \
	"$ROOT/kernel/rocknix/tests/launcher-favorites-host.c" -o "$TMP/launcher-favorites-host"
"$TMP/launcher-favorites-host"

# The whole event loop, as the early and the returning launcher.
for START in early return; do
	set --
	[ "$START" = early ] || set -- -DBIRD_TEST_LIST=\"$TMP/grown.catalog\"
	[ "$START" = return ] || set -- \
		-DSTORAGE_READY_SIGNAL='"/run/bird/bird-storage-ready"' \
		-DHANDOFF_ACTION_PATH='"/run/bird/bird-launch-action"'
	"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
		-Wno-unused-function -Wno-unused-variable "$@" \
		"$ROOT/kernel/rocknix/tests/menu-dim-host.c" \
		-o "$TMP/menu-dim-host-$START"
	"$TMP/menu-dim-host-$START"
	# The same menu as people get it: it sleeps until someone turns that off.
	"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_RELEASE_BUILD=1 -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
		-Wno-unused-function -Wno-unused-variable "$@" \
		"$ROOT/kernel/rocknix/tests/menu-dim-host.c" \
		-o "$TMP/menu-dim-host-$START-people"
	"$TMP/menu-dim-host-$START-people"
done

# Recent games from play to resume, over several menus and power cuts.
python3 -B "$ROOT/generate-launcher-menu.py" --languages "$TMP/languages"
"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
	-Wno-unused-function -Wno-unused-variable \
	-DBIRD_TEST_LANGUAGES=\"$TMP/languages\" \
	"$ROOT/kernel/rocknix/tests/recent-games-host.c" \
	-o "$TMP/recent-games-host"
"$TMP/recent-games-host"
# The same library on a narrower screen, including wider pictures and videos.
"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
	-Wno-unused-function -Wno-unused-variable \
	-DBIRD_TEST_LANGUAGES=\"$TMP/languages\" \
	-DBIRD_CONTRACT_HEADER=\"$ROOT/devices/rg35xxsp/bird-device-contract.h\" \
	-DBIRD_THEME_HEADER=\"$ROOT/devices/rg35xxsp/theme.generated.h\" \
	"$ROOT/kernel/rocknix/tests/recent-games-host.c" \
	-o "$TMP/recent-games-host-narrow"
"$TMP/recent-games-host-narrow"
# The same with the empty battery's switch on (docs/LOW_BATTERY.md).
"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
	-Wno-unused-function -Wno-unused-variable -DBIRD_BATTERY_EMPTY=1 \
	-DBIRD_TEST_LANGUAGES=\"$TMP/languages\" \
	"$ROOT/kernel/rocknix/tests/recent-games-host.c" \
	-o "$TMP/recent-games-host-empty"
"$TMP/recent-games-host-empty"
# A start straight into a game, which no build has yet (launcher/bird-straight.h).
"$CC" -std=c11 -O0 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
	-Wno-unused-function -Wno-unused-variable -DBIRD_STRAIGHT \
	-DSTORAGE_READY_SIGNAL=\"/run/bird/bird-storage-ready\" \
	-DBIRD_TEST_LANGUAGES=\"$TMP/languages\" \
	"$ROOT/kernel/rocknix/tests/recent-games-host.c" \
	-o "$TMP/recent-games-host-straight"
"$TMP/recent-games-host-straight"
# The start's own menu: its first Home is the one that stays.
"$CC" -std=c11 -O1 -Wall -Wextra -Werror -DBIRD_CATALOG_HEADER=\"$TMP/made-up.h\" \
	-Wno-unused-function -Wno-unused-variable -DBIRD_FIRST_HOME \
	-DSTORAGE_READY_SIGNAL=\"/run/bird/bird-storage-ready\" \
	-DHANDOFF_ACTION_PATH=\"/run/bird/bird-launch-action\" \
	-DBIRD_TEST_LANGUAGES=\"$TMP/languages\" \
	"$ROOT/kernel/rocknix/tests/recent-games-host.c" \
	-o "$TMP/recent-games-host-first"
"$TMP/recent-games-host-first"

build_and_run release
build_and_run people -DBIRD_RELEASE_BUILD=1
build_and_run profile -DBIRD_PROFILE
build_and_run deep -DBIRD_PROFILE_DEEP
build_and_run boot-frame -DBIRD_PROFILE \
	-DBIRD_REUSE_UBOOT_FRAME -DBIRD_BOOT_FRAME_MANIFEST_VERIFIED \
	-DBIRD_STATIC_BASE_PATH=\"/flash/bird/launcher-base.xrgb\" \
	-DBIRD_BOOT_FRAME_VISIBLE_HASH_A=0x842c5af723111629UL \
	-DBIRD_BOOT_FRAME_VISIBLE_HASH_B=0x678b43e39f3ccf5cUL \
	-DBIRD_BOOT_FRAME_ASSET_ID=0x0b8a6f8757124244UL \
	-DBIRD_TEST_BOOT_FRAME_XRGB=\"$TMP/boot-frame.xrgb\" \
	-DBIRD_TEST_STATIC_BASE_XRGB=\"$TMP/static-base.xrgb\"

if "$CC" -E -DBIRD_PROFILE_DEEP "$ROOT/launcher/bird-launcher.c" \
		-o "$TMP/production-deep.i" 2>"$TMP/production-deep.err"; then
	printf '%s\n' 'production launcher accepted BIRD_PROFILE_DEEP' >&2
	exit 1
fi
grep -Fq 'BIRD_PROFILE_DEEP is host-test-only' "$TMP/production-deep.err" || {
	printf '%s\n' 'production deep-profile rejection was not explicit' >&2
	exit 1
}

if "$CC" -E -DBIRD_REUSE_UBOOT_FRAME \
	"$ROOT/launcher/bird-launcher.c" >"$TMP/unverified-boot-frame.out" \
	2>"$TMP/unverified-boot-frame.err"; then
	printf '%s\n' 'launcher accepted unverified U-Boot frame reuse' >&2
	exit 1
fi
grep -Fq 'U-Boot frame reuse requires an active manifest-verified boot asset' \
	"$TMP/unverified-boot-frame.err" || {
	printf '%s\n' 'launcher U-Boot frame gate failed for the wrong reason' >&2
	exit 1
}

for BUILDER in build-stock-root-early-initramfs.sh; do
	if BIRD_LAUNCHER_PROFILE=deep \
		"$ROOT/kernel/rocknix/$BUILDER" >"$TMP/$BUILDER.out" \
		2>"$TMP/$BUILDER.err"; then
		printf 'production builder accepted deep profiling: %s\n' "$BUILDER" >&2
		exit 1
	fi
	grep -Fq 'BIRD_PROFILE_DEEP is host-test-only' "$TMP/$BUILDER.err" || {
		printf 'production builder deep-profile rejection was not explicit: %s\n' \
			"$BUILDER" >&2
		exit 1
	}
done
