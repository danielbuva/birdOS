#!/bin/bash

# Run MPV with exactly one RG34XX-SP input owner.
# The stock start_mplayer.sh also starts mpv_sense while enabling MPV's SDL
# gamepad path; bird-mpv-controls replaces both overlapping translations.

set -u

CONTENT=${1:-}
PROFILE=${BIRD_PROFILE_PATH:-/etc/profile}
IPC_SOCKET=/tmp/mpvsocket
CONTROLS=${BIRD_MPV_CONTROLS:-/flash/bird/bird-mpv-controls}
MPV=${BIRD_MPV_PROGRAM:-/usr/bin/mpv}
FBWIDTH_PROGRAM=${BIRD_FBWIDTH_PROGRAM:-fbwidth}
FBHEIGHT_PROGRAM=${BIRD_FBHEIGHT_PROGRAM:-fbheight}
CONTROLS_PID=
KILL_PUBLISHED=0
# A song started from a collection (docs/COLLECTIONS.md): the menu wrote the
# songs from this one on, and MPV goes through them.
PLAYLIST=${BIRD_PLAYLIST:-/run/bird/bird-playlist}
PLAYLIST_TAKEN=

[ -n "$CONTENT" ] && [ -f "$CONTENT" ] && [ -x "$CONTROLS" ] || exit 1
[ ! -r "$PROFILE" ] || . "$PROFILE"

cleanup_controls() {
	if [ -n "$CONTROLS_PID" ]; then
		kill "$CONTROLS_PID" 2>/dev/null || :
		wait "$CONTROLS_PID" 2>/dev/null || :
		CONTROLS_PID=
	fi
	if [ "$KILL_PUBLISHED" -eq 1 ]; then
		set_kill stop || :
		KILL_PUBLISHED=0
	fi
	rm -f "$IPC_SOCKET"
	[ -z "$PLAYLIST_TAKEN" ] || rm -f "$PLAYLIST_TAKEN"
}

trap 'cleanup_controls' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

rm -f "$IPC_SOCKET" || exit 1
# Only the profile defines this hook. The native owner stops its own scope.
if declare -F set_kill >/dev/null; then
	set_kill set "mpv" || exit 1
	KILL_PUBLISHED=1
fi
"$CONTROLS" &
CONTROLS_PID=$!

# The kiosk configures every toplevel fullscreen at the output's actual
# size. Only the legacy compositor needs a framebuffer geometry hint.
RES=
if [ "${2:-}" != kiosk ]; then
	FBWIDTH=$("$FBWIDTH_PROGRAM") || exit 1
	FBHEIGHT=$("$FBHEIGHT_PROGRAM") || exit 1
	if [ "$FBWIDTH" -ge "$FBHEIGHT" ]; then
		RES=${FBWIDTH}x${FBHEIGHT}
	else
		RES=${FBHEIGHT}x${FBWIDTH}
	fi
fi

# A list that does not start with this file was left by another start.
if [ -f "$PLAYLIST" ]; then
	FIRST=
	IFS= read -r FIRST <"$PLAYLIST" || :
	if [ "$FIRST" = "$CONTENT" ] && mv -f "$PLAYLIST" "$PLAYLIST.playing"; then
		PLAYLIST_TAKEN=$PLAYLIST.playing
	else
		rm -f "$PLAYLIST"
	fi
fi

run_mpv() {
	# Select exactly one position reader. Keep legacy state out of
	# MPV's configuration parser even if a compatibility hook fails.
	"$MPV" --fullscreen ${RES:+"--geometry=$RES"} --hwdec=auto-safe \
		--input-gamepad=no --input-default-bindings=no "$@" \
		--input-conf=/flash/bird/mpv-input.conf \
		--watch-later-dir=/dev/null --script=/flash/bird/mpv-pos.so \
		--input-ipc-server="$IPC_SOCKET" \
		${PLAYLIST_TAKEN:+--playlist-start=0} \
		"${PLAYLIST_TAKEN:+--playlist=}${PLAYLIST_TAKEN:-$CONTENT}"
}

case ${BIRD_MPV_TRACE:-0} in
	1) run_mpv ;;
	*) run_mpv --term-osd=no --msg-level=all=warn ;;
esac
exit $?
