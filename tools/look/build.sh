#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Builds a look's two menu programs, the one for the early start and the one for
# after a game, with the flags kernel/rocknix/build-bird-local-binary.sh uses
# (docs/FRONTENDS.md, Adding a look).
# usage: tools/look/build.sh LOOK OUT [extra flags...]. CC can be set, and
# BIRD_LOOK_FLAGS adds flags when this is called from apps/LOOK/build.sh.
# LOOK welcome-first is no look: our menu held back while the welcome's quail flies
# in, the program a new card starts with (launcher/bird-welcome-first.h).
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
look=${1:?usage: build.sh LOOK OUT [flags...]}
out=${2:?usage: build.sh LOOK OUT [flags...]}
shift 2
if [ "$look" = welcome-first ]; then
	# Square roots by the instruction: there is no C library to set errno for.
	set -- -DBIRD_WELCOME_FIRST -fno-math-errno "$@"
	# A new card shows this program before the selected menu. It needs
	# the same screen and background headers as the ordinary launcher.
	if [ -n "${BIRD_DEVICE:-}" ]; then
		set -- "$@" "-DBIRD_CONTRACT_HEADER=\"$root/devices/$BIRD_DEVICE/bird-device-contract.h\"" \
			"-DBIRD_THEME_HEADER=\"$root/devices/$BIRD_DEVICE/theme.generated.h\""
	fi
else
	[ -f "$root/launcher/$look/look.h" ] || { echo "no launcher/$look/look.h" >&2; exit 2; }
	set -- "-DBIRD_LOOK=\"$look/look.h\"" "$@"
fi
sh "$root/tools/check-catalog.sh"
mkdir -p "$out"
CC=${CC:-clang}
# shellcheck disable=SC2086
set -- "$@" ${BIRD_LOOK_FLAGS:-}
speed=-O2
check='-O0 -mllvm -global-isel=0 -mllvm -fast-isel=0'
[ -z "${BIRD_LOOK_CHECK:-}" ] || speed=$check
# shellcheck disable=SC2086
compile() {
	output=$1
	shift
	"$CC" --target=aarch64-linux-gnu -mcpu=cortex-a53 $speed -ffreestanding -ffunction-sections \
		-fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables \
		-fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra \
		-Werror -Wno-unused-function -static -fuse-ld=lld -s -Wl,--gc-sections -Wl,--build-id=none \
		-DPERSIST_UI_STATE '-DROM_ROOT="/storage/roms"' \
		'-DLIVE_STORAGE_ROOT="/storage"' \
		'-DFAVORITES_PATH="/storage/bird-data/Bird/state/favorites.txt"' \
		'-DFAVORITES_TEMP="/storage/bird-data/Bird/state/favorites.tmp"' \
		'-DRECENT_PATH="/storage/bird-data/Bird/state/recent.txt"' \
		'-DRECENT_TEMP="/storage/bird-data/Bird/state/recent.tmp"' \
		"$@" -o "$output" "$root/launcher/bird-launcher.c"
}
# After a game it keeps RESUME GAME: LAST off a game that ran into its starter's time
# limit (launcher/bird-straight.h). The early one draws no black start yet.
compile "$out/bird-launcher" -DBIRD_STRAIGHT "$@"
[ -z "${BIRD_TEST_FIXTURES:-}" ] || speed=$check
compile "$out/bird-launcher-early" '-DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"' \
	'-DSTORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready"' \
	'-DSTORAGE_READY_SIGNAL="/run/bird/bird-storage-ready"' -DDEVICE_WAIT_MS=20000UL "$@"
# The look's picture at Shutdown (launcher/bird-goodbye.h), in no package yet.
[ -n "${BIRD_LOOK_CHECK:-}" ] || speed=-O2
[ -z "${BIRD_GOODBYE_PROGRAM:-}" ] || compile "$out/bird-goodbye" -DBIRD_GOODBYE "$@"
