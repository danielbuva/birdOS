#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds bird-play, the small game player (README.md). Host tests build it with
# their own flags, console.sh for the handheld.
#
#   build.sh OUTPUT [COMPILER [FLAGS...]]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
system=${BIRD_RECIPE:-$here/../../tools/system}
out=$1
shift
[ $# -gt 0 ] || set -- cc -O2
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Pieces of the save and settings code that RetroArch gets as patches. A change there
# that moves one of these lines stops the build here.
part() { # FILE FIRST-LINE LAST-LINE-START
	awk -v first="$2" -v last="$3" '
		!on && index($0, first) == 1 { on = 1 }
		on { print }
		on && (last == "+}" ? $0 == last : index($0, last) == 1) { done = 1; exit }
		END { exit !done }' "$1" || { echo "build.sh: $1 no longer has \"$2\"" >&2; exit 1; }
}
part "$system/bird-pair.patch" '+enum bird_pair_result' '+void bird_slot_end' >"$tmp/pair"
part "$system/bird-resume.patch" '+enum bird_resume_phase' '+}' >"$tmp/resume"
sed 's/^+//' "$tmp/pair" >"$tmp/pair-api.h"
sed 's/^+//' "$tmp/resume" >"$tmp/resume-api.h"
part "$system/bird-session.h" 'static const char *const bird_keys[]' '/* Insert in the in-memory layer' |
	sed '$d' >"$tmp/play-settings.h"
# What the shared headers include and this program has no use for.
mkdir "$tmp/dynamic"
touch "$tmp/configuration.h" "$tmp/core_option_manager.h" "$tmp/lrc_hash.h" "$tmp/dynamic/dylib.h"
cp "$here/../game-menu/game-menu.h" "$tmp/bird-game-menu.h"

compiler=$1
shift
set -- "$@" -I"$tmp" -I"$here" -I"$system" -I"$here/../../launcher" "$here/bird-play.c"
if [ -n "${BIRD_LIBDEFLATE:-}" ]; then
	set -- "$@" -DBIRD_LIBDEFLATE -I"$BIRD_LIBDEFLATE" "$BIRD_LIBDEFLATE/libdeflate.a"
fi
"$compiler" -std=gnu11 -D_GNU_SOURCE -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter \
	-Wno-missing-field-initializers -Wno-unused-variable "$@" -o "$out" -lz -lm -ldl -lpthread
