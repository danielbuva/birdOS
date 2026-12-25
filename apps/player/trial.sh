#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# The small player on a unit without installing anything: bird-play lies over
# /usr/bin/retroarch until "off" or a restart, and hands RetroArch what it doesn't play.
#   trial.sh build DIR CC     on the Mac, with the SDK's compiler: bird-play and bird-gain
#   trial.sh on|off           on the unit, at the menu, from the folder with the two files
#   trial.sh late|early       buttons read late, or as usual
#   trial.sh fit PLATFORM CORE GAME      would it play this game?
#   trial.sh report           times of the last game, in seconds from power-on
set -eu
here=$(cd "$(dirname "$0")" && pwd)
at=/run/small-player word=/storage/bird-data/Bird/dev/small-player
playing() { for f in /run/bird/content-runner-*.state; do [ -e "$f" ] && return 0; done; return 1; }
case ${1:-} in
build)
	out=$2 cc=$3
	sh "$here/build.sh" "$out/bird-play" "$cc" -mcpu=cortex-a53 -O2 -s -fpie -pie -Wl,-z,relro,-z,now "-DPLAY_OTHER=\"$at/retroarch\""
	"$cc" -mcpu=cortex-a53 -Os -std=gnu11 -s -fpie -pie -o "$out/bird-gain" "$here/../../tools/system/bird-gain.c" -lpulse
	cp "$0" "$out/trial.sh" ;;
on)
	if playing; then echo "a game is open: end it first" >&2; exit 1; fi
	if [ -e "$at" ]; then echo "already on" >&2; exit 1; fi
	mkdir -p "$at" "${word%/*}"
	cp "$here/bird-play" "$here/bird-gain" "$at/"
	chmod 755 "$at/bird-play" "$at/bird-gain"
	: >"$at/retroarch"
	mount --bind /usr/bin/retroarch "$at/retroarch"
	mount --bind "$at/bird-gain" /usr/bin/bird-gain
	mount --bind "$at/bird-play" /usr/bin/retroarch
	echo log >"$word"
	echo on ;;
off)
	if playing; then echo "a game is open: end it first" >&2; exit 1; fi
	umount /usr/bin/retroarch /usr/bin/bird-gain "$at/retroarch"
	rm -r "$at"
	rm -f "$word"
	echo off ;;
late) echo late log >"$word" ;;
early) echo log >"$word" ;;
fit)
	BIRD_PROVIDER_DIR=${BIRD_PROVIDER_DIR:-/usr/lib/libretro} "$at/bird-play" --fit "$2" "$3" "$4" /tmp /tmp ;;
report)
	grep -hE 'stage=(contract-ready|provider-start|provider-returned)' /storage/bird-data/Bird/log/stock-root-content-latest.log | tail -3
	grep -hE '^bird-play:|sound break|late picture' /var/log/exec.log | tail -40 ;;
*) sed -n '3,11p' "$0"; exit 2 ;;
esac
