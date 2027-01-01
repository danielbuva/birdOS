#!/bin/sh
# The early click player (bird-click.c) with a stand-in card and clock, and how
# it and the sound service share the speaker at the start.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
. "$ROOT/kernel/rocknix/tests/host_wait.sh"
if [ "$(uname -s)" != Linux ] || [ ! -f /usr/include/sound/asound.h ]; then
	echo 'SKIP: needs the Linux sound headers'
	exit 77
fi
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-click.XXXXXX")
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
for devices in 0 1; do
	"${CC:-clang}" -DBIRD_HOST -DBIRD_CLICK_DEVICE=$devices -D_GNU_SOURCE -std=gnu11 -Wall -Wextra -Werror -O1 \
		-o "$TMP/test" "$ROOT/kernel/rocknix/tests/bird-click-host.c"
	"$TMP/test"
done

# The speaker at the start: post-flash.sh's own lines start a player whose copy
# takes 200 ms, and the sound service's own shell (bird-init.h) starts at once.
mkdir "$TMP/run" "$TMP/bin" "$TMP/flash" "$TMP/flash/bird" "$TMP/data" "$TMP/data/Bird" "$TMP/data/Bird/state"
: >"$TMP/data/Bird/state/click-level"
sed -n '/^\[ ! -f "\$BIRD_DATA_MOUNT\/Bird\/state\/click-level" \]/,/^)$/p' \
	"$ROOT/kernel/rocknix/stock-root/post-flash.sh" | sed "s|/run/|$TMP/run/|g" >"$TMP/start.sh"
[ -s "$TMP/start.sh" ]
sed -n '/"h=; \[/,/exec \/usr\/bin\/pipewire/p' "$ROOT/tools/system/bird-init.h" |
	sed 's/^ *"//; s/"[),]*$//; s/\\"/"/g' | tr -d '\n' |
	sed "s|/run/|$TMP/run/|g; s|exec /usr/bin/pipewire -c bird.conf|echo \$BIRD_CODEC_JOB >$TMP/job; wait|" >"$TMP/sound.sh"
grep -q aplay "$TMP/sound.sh"
printf '#!/bin/sh\nsleep 0.2\n[ ! -f %s/no-copy ] && exec /bin/cp "$@"\nexit 1\n' "$TMP" >"$TMP/bin/cp"
printf '#!/bin/sh\n: >%s/aplay\n' "$TMP" >"$TMP/bin/aplay"
printf '#!/bin/sh\necho $$ >%s/player\nexec sleep 1\n' "$TMP" >"$TMP/flash/bird/bird-click"
chmod +x "$TMP/bin/cp" "$TMP/bin/aplay" "$TMP/flash/bird/bird-click"
start() {
	rm -f "$TMP/aplay" "$TMP/job" "$TMP/player" "$TMP/run/bird-click"
	PATH="$TMP/bin:$PATH" BIRD_DATA_MOUNT="$TMP/data" BIRD_FLASH_ROOT="$TMP/flash" sh "$TMP/start.sh"
}
sound() { PATH="$TMP/bin:$PATH" sh "$TMP/sound.sh"; }

# Still being copied: the speaker is spoken for, by the number the player keeps.
start
sound
[ ! -e "$TMP/aplay" ]
sleep 0.5
[ "$(cat "$TMP/job")" = "$(cat "$TMP/player")" ]

# It died before it took over: what it left behind stops nothing. A number this
# shell has reaped, as PID 1 does on the handheld.
true &
wait $!
echo $! >"$TMP/run/bird-click.pid"
sound
[ -e "$TMP/aplay" ]

# It never starts: the file goes, and the speaker is woken as usual.
: >"$TMP/no-copy"
start
sleep 0.5
[ ! -e "$TMP/run/bird-click.pid" ]
sound
[ -e "$TMP/aplay" ]

# The small player had the speaker when the service died: the new one waits for it.
rm "$TMP/no-copy" "$TMP/aplay"
flock "$TMP/run/bird-player.sound" sleep 0.6 &
LOCK_PID=$!
sleep 0.2
sound &
SOUND_PID=$!
sleep 0.2
[ ! -e "$TMP/aplay" ]
# The original bare wait did not assert either child's status. Retain that
# oracle, but a deadline failure must never be ignored.
status=0
host_wait_pid "$LOCK_PID" 20 "speaker lock holder exit" || status=$?
[ "$status" -ne 124 ] || exit 1
status=0
host_wait_pid "$SOUND_PID" 20 "sound service after speaker lock release" || status=$?
[ "$status" -ne 124 ] || exit 1
[ -e "$TMP/aplay" ]
# Left behind by a player that is gone: no wait.
rm "$TMP/aplay"
sound
[ -e "$TMP/aplay" ]
echo 'ok the speaker at the start'
