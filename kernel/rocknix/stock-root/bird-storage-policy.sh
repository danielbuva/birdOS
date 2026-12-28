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
		"$BUSYBOX" mv -f "$1.bird-new" "$1" && return 0
	"$BUSYBOX" rm -f "$1.bird-new"
	return 1
}

"$BUSYBOX" mkdir -p "$RETROARCH" || exit 1
for FILE in retroarch-core-options.cfg retroarch.cfg; do
	[ ! -s "$RETROARCH/$FILE" ] || continue
	[ -s "$RETROARCH_SOURCE/$FILE" ] || exit 1
	replace "$RETROARCH/$FILE" <"$RETROARCH_SOURCE/$FILE" || exit 1
done

# The setup restores a missing system.cfg. The second run then checks it.
[ -s "$CONFIG" ] || exit 0
[ -r "$POLICY" ] && . "$POLICY" || exit 1

only() {
	[ "$("$BUSYBOX" grep "^$1=" "$CONFIG")" = "$1=$2" ]
}
only system.suspendmode "$BIRD_SUSPEND_PROVIDER_MODE" &&
	only system.suspend.enable "$BIRD_SUSPEND_FAKE_ENABLED" &&
	only system.suspend.enable_timed_shutdown "$BIRD_SUSPEND_TIMED_SHUTDOWN_ENABLED" &&
	only system.suspend.park_cores "$BIRD_SUSPEND_CORE_PARKING_REQUIRED" && exit 0

# Sorted, or bird-fixed-setup.sh would write the file once more.
{
	"$BUSYBOX" grep -v -E '^system\.(suspendmode|suspend\.(enable|enable_timed_shutdown|park_cores))=' "$CONFIG"
	printf '%s\n' "system.suspendmode=$BIRD_SUSPEND_PROVIDER_MODE" \
		"system.suspend.enable=$BIRD_SUSPEND_FAKE_ENABLED" \
		"system.suspend.enable_timed_shutdown=$BIRD_SUSPEND_TIMED_SHUTDOWN_ENABLED" \
		"system.suspend.park_cores=$BIRD_SUSPEND_CORE_PARKING_REQUIRED"
} | LC_ALL=C "$BUSYBOX" sort | replace "$CONFIG"
