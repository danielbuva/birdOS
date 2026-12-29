#!/bin/sh
# Put back the few settings on STORAGE that birdOS fixes, when bird-ready has
# found a difference. bird-autostart runs this around the application setup,
# whose own recovery copies the whole stock config tree if one of the two
# RetroArch files is missing: seed those first, and leave everything else.
# Nothing here runs on a card in its normal state.

POLICY=${BIRD_SUSPEND_POLICY:-/flash/bird/bird-suspend-policy.generated.sh}
CONFIG=${BIRD_SUSPEND_CONFIG:-/storage/.config/system/configs/system.cfg}
RETROARCH=${BIRD_RETROARCH_CONFIG_DIR:-/storage/.config/retroarch}
RETROARCH_SOURCE=${BIRD_RETROARCH_SOURCE_DIR:-/usr/config/retroarch}
BUSYBOX=${BIRD_SUSPEND_BUSYBOX:-/usr/bin/busybox}

# Replace a file completely or not at all. New content comes on stdin.
replace() {
	"$BUSYBOX" rm -f "$1.bird-new" || return 1
	"$BUSYBOX" cat >"$1.bird-new" &&
		"$BUSYBOX" chmod 0644 "$1.bird-new" &&
		"$BUSYBOX" sync "$1.bird-new" &&
		"$BUSYBOX" mv -f "$1.bird-new" "$1" && return 0
	"$BUSYBOX" rm -f "$1.bird-new"
	return 1
}

[ -d "$RETROARCH" ] || "$BUSYBOX" mkdir -p "$RETROARCH" || exit 1
for FILE in retroarch-core-options.cfg retroarch.cfg; do
	[ ! -s "$RETROARCH/$FILE" ] || continue
	[ -s "$RETROARCH_SOURCE/$FILE" ] || exit 1
	replace "$RETROARCH/$FILE" <"$RETROARCH_SOURCE/$FILE" || exit 1
done

# The setup restores a missing system.cfg. The second run then checks it.
[ -s "$CONFIG" ] || exit 0
[ -r "$POLICY" ] && . "$POLICY" || exit 1

export LC_ALL=C
keys='^system\.(suspendmode|suspend\.(enable|enable_timed_shutdown|park_cores))='
fixed="system.suspend.enable=$BIRD_SUSPEND_FAKE_ENABLED
system.suspend.enable_timed_shutdown=$BIRD_SUSPEND_TIMED_SHUTDOWN_ENABLED
system.suspend.park_cores=$BIRD_SUSPEND_CORE_PARKING_REQUIRED
system.suspendmode=$BIRD_SUSPEND_PROVIDER_MODE"
[ "$("$BUSYBOX" grep -E "$keys" "$CONFIG" | "$BUSYBOX" sort)" != "$fixed" ] || exit 0

# BusyBox grep can take a card read error for the end of the file. Read
# once into RAM. Leave an unreadable file to setup, like a missing one.
work=$("$BUSYBOX" mktemp -d "${TMPDIR:-/tmp}/bird-policy.XXXXXX") || exit 1
trap '"$BUSYBOX" rm -r "$work"' EXIT
"$BUSYBOX" cat "$CONFIG" >"$work/original" || exit 0

# End a line at a zero byte. Keep the original before changing such a file.
"$BUSYBOX" tr '\000' '\n' <"$work/original" >"$work/text" || exit 1
"$BUSYBOX" cmp -s "$work/original" "$work/text" || {
	[ "$?" = 1 ] || exit 1
	if [ -e "$CONFIG.damaged" ] || [ -L "$CONFIG.damaged" ]; then
		[ -f "$CONFIG.damaged" ] && [ -s "$CONFIG.damaged" ] && [ ! -L "$CONFIG.damaged" ] || exit 1
	else
		replace "$CONFIG.damaged" <"$work/original" || exit 1
	fi
}

# A file may contain only the fixed settings (grep status 1). Check each
# step before replacing the file so no partial output can reach the card.
{
	"$BUSYBOX" grep -v -E "$keys" "$work/text" || [ "$?" = 1 ] || exit 1
	printf '%s\n' "$fixed"
} >"$work/rows" || exit 1
"$BUSYBOX" sort "$work/rows" >"$work/sorted" || exit 1
replace "$CONFIG" <"$work/sorted"
