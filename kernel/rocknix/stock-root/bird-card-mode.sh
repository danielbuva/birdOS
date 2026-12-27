#!/bin/sh
# USB card mode: present the whole OS card to a computer as a USB disk, so the
# host deployment tools work over the cable exactly as with the card removed.
#
# This runs only in the initramfs, after /flash is mounted and before any
# release payload is trusted. It therefore still works when the selected
# release, SYSTEM or the final root is broken. Once it takes ownership of the
# card it never resumes the boot: it always ends in a reboot or power-off.

BUSYBOX=${BIRD_CARD_BUSYBOX:-/usr/bin/busybox}
FLASH=${BIRD_CARD_FLASH:-/flash}
FLAG=$FLASH/bird-card-mode
RUN=${BIRD_CARD_RUN:-/run/bird}
DISK=${BIRD_CARD_DISK:-/dev/mmcblk0}
MOUNTS=${BIRD_CARD_MOUNTS:-/proc/mounts}
CONFIGFS=${BIRD_CARD_CONFIGFS:-/sys/kernel/config}
UDC_ROOT=${BIRD_CARD_UDC_ROOT:-/sys/class/udc}
BLOCK_ROOT=${BIRD_CARD_BLOCK_ROOT:-/sys/block}
FRAMEBUFFER=${BIRD_CARD_FRAMEBUFFER:-/dev/fb0}
KEYS=${BIRD_CARD_KEYS:-/opt/bird/bird-card-keys}
FATCHECK=${BIRD_CARD_FATCHECK:-/opt/bird/bird-fat-check}
UPDATE=${BIRD_CARD_UPDATE:-/bird-card-update.sh}
KMSG=${BIRD_CARD_KMSG:-/dev/kmsg}
CMDLINE=${BIRD_CARD_CMDLINE:-/proc/cmdline}
# provision/rescue.py fills this in for a build that carries bird-rescue.
RESCUE_SHA=
HOST_WAIT=${BIRD_CARD_HOST_WAIT:-120}
# With L2 and R2 the tool draws what to do, and a computer or a cable is not at hand yet.
HELD=
UNPLUG_WAIT=15
GADGET=$CONFIGFS/usb_gadget/birdcard

note() {
	{ printf 'bird card-mode: %s\n' "$1" >"$KMSG"; } 2>/dev/null || :
}

finish() {
	note "leaving: $1 ($2)"
	$BUSYBOX sync
	{ printf '\n' >"$GADGET/UDC"; } 2>/dev/null || :
	$BUSYBOX sleep 1
	$BUSYBOX "$2" -f
	while :; do $BUSYBOX sleep 3600; done
}

# A one-shot request must be gone before the card is exposed. If it cannot be
# removed, boot normally instead of trapping every later boot in card mode.
# A failed return to read-only is caught by release_card, which fails closed.
consume() {
	$BUSYBOX mount -o remount,rw "$FLASH" || return 1
	$BUSYBOX rm -f "$1" || :
	$BUSYBOX sync
	$BUSYBOX mount -o remount,ro "$FLASH" || note '/flash stayed writable'
	[ ! -e "$1" ]
}

# Files copied from BIRD and BIRD-DATA arrive executable. The early BusyBox has
# no chmod (check-boot.py checks every command used here).
#
# A fresh image carries bird-grow at the top of BIRD. It extends BIRD-DATA over
# the rest of the card before anything mounts it, then goes away. After a
# failure the boot goes on with the small volume and the next start tries again.
grow() {
	GROW=1
	if $BUSYBOX mkdir -p "$RUN" &&
		$BUSYBOX cp "$FLASH/bird-grow" "$RUN/bird-grow" && [ -x "$RUN/bird-grow" ]; then
		GROW=0
		"$RUN/bird-grow" "$DISK" "${DISK}p2" || GROW=$?
	fi
	$BUSYBOX rm -f "$RUN/bird-grow"
	note "fill the card: $GROW"
	[ "$GROW" -eq 0 ] && ask_screen || return 0
	consume "$FLASH/bird-grow" || note 'bird-grow could not be removed'
}

# The same first start asks once which screen this handheld has, when the build
# carries a second display tree (docs/UNIT_SETUP.md). Without an answer bird-grow
# stays, and so the next start asks again.
ask_screen() {
	SCREEN=
	for START in "$FLASH"/bird-releases/*/update/panel2.conf "$FLASH"/bird-releases/*/update/rgsp.conf; do
		[ ! -e "$START" ] || SCREEN=1
	done
	[ -n "$SCREEN" ] || return 0
	load_rescue "$FLASH/bird-releases" ''
	[ -n "$RESCUE_SHA" ] && [ -x "$UPDATE" ] || return 0
	SCREEN=0
	"$UPDATE" screen "$FLASH" || SCREEN=$?
	note "screen: $SCREEN"
	[ "$SCREEN" -ne 0 ] || finish 'start file for this screen' reboot
	[ "$SCREEN" -eq 1 ]
}

stop_process() {
	[ -s "$1" ] || return 0
	IFS= read -r STOP_PID <"$1" || return 0
	case "$STOP_PID" in ''|*[!0-9]*) return 0 ;; esac
	$BUSYBOX kill -KILL "$STOP_PID" 2>/dev/null || :
}

# The rescue tool lives on the card, outside the files every boot checks. This
# archive only knows its digest, so an ordinary boot never reads or loads it.
# $1 is the volume's root path for this release.
load_rescue() {
	[ -n "$RESCUE_SHA" ] || return 0
	RESCUE_ID=
	IFS= read -r RESCUE_ARGS <"$CMDLINE" || :
	for RESCUE_ARG in $RESCUE_ARGS; do
		case "$RESCUE_ARG" in bird_release=*) RESCUE_ID=${RESCUE_ARG#*=} ;; esac
	done
	case "$RESCUE_ID" in ''|*/*) return 0 ;; esac
	$BUSYBOX cp "$1/$RESCUE_ID/${2}bird-rescue" "$RUN/bird-rescue" 2>/dev/null || return 0
	RESCUE_SUM=$($BUSYBOX sha256sum "$RUN/bird-rescue") || return 0
	if [ "${RESCUE_SUM%% *}" = "$RESCUE_SHA" ] && [ -x "$RUN/bird-rescue" ]; then
		UPDATE=$RUN/bird-rescue
	else
		$BUSYBOX rm -f "$RUN/bird-rescue"
		note 'rescue tool is damaged'
	fi
}

# When BIRD's copy is damaged, the bundle that repairs it carries another.
load_bundle_rescue() {
	[ -n "$RESCUE_SHA" ] && [ ! -x "$UPDATE" ] || return 0
	$BUSYBOX mkdir -p "$RUN/rescue-data"
	$BUSYBOX mount -t exfat -o ro "${DISK}p2" "$RUN/rescue-data" || return 0
	load_rescue "$RUN/rescue-data/Bird/incoming" boot/
	$BUSYBOX umount "$RUN/rescue-data" || UPDATE=
}

# The computer is about to own every block on the card. Nothing here may be
# able to write behind its back.
release_card() {
	stop_process "$RUN/initramfs-launcher.pid"
	stop_process "$RUN/boot-watchdog.pid"
	$BUSYBOX usleep 100000
	$BUSYBOX sync
	[ -r "$MOUNTS" ] || return 1
	CARD_TARGETS=
	MOUNT_COUNT=0
	while read -r SOURCE TARGET REST; do
		MOUNT_COUNT=$((MOUNT_COUNT + 1))
		case "$SOURCE" in "$DISK"*) CARD_TARGETS="$TARGET $CARD_TARGETS" ;; esac
	done <"$MOUNTS"
	# procfs files report size 0, so count lines instead of testing -s.
	[ "$MOUNT_COUNT" -gt 0 ] || return 1
	for TARGET in $CARD_TARGETS; do
		$BUSYBOX umount "$TARGET" 2>/dev/null ||
			$BUSYBOX mount -o remount,ro "$TARGET" 2>/dev/null || :
	done
	$BUSYBOX sync
	# A busy read-only mount cannot write and may stay. Anything writable
	# that the card backs, mounted or merely attached as a loop, may not.
	while read -r SOURCE TARGET TYPE OPTIONS REST; do
		case "$SOURCE" in
			"$DISK"*|/dev/loop*) ;;
			*) continue ;;
		esac
		case ",$OPTIONS," in *,ro,*) ;; *) return 1 ;; esac
	done <"$MOUNTS"
	for LOOP in "$BLOCK_ROOT"/loop*; do
		[ -e "$LOOP/loop/backing_file" ] || continue
		LOOP_RO=
		IFS= read -r LOOP_RO <"$LOOP/ro" || :
		[ "$LOOP_RO" = 1 ] || return 1
	done
	return 0
}

# The panel has no text path this early. A solid blue screen means card mode,
# and red means the computer left duplicate file names on BIRD.
show_color() {
	printf "$1" >"$RUN/card-a" || return 0
	DOUBLE=0
	while [ "$DOUBLE" -lt 20 ]; do
		$BUSYBOX cat "$RUN/card-a" "$RUN/card-a" >"$RUN/card-b" || break
		$BUSYBOX mv "$RUN/card-b" "$RUN/card-a" || break
		DOUBLE=$((DOUBLE + 1))
	done
	$BUSYBOX cat "$RUN/card-a" >"$FRAMEBUFFER" 2>/dev/null || :
	$BUSYBOX rm -f "$RUN/card-a" "$RUN/card-b"
}

find_udc() {
	UDC=
	FIND_COUNT=0
	while [ "$FIND_COUNT" -lt 50 ]; do
		for FOUND in "$UDC_ROOT"/*; do
			[ -e "$FOUND" ] || continue
			UDC=${FOUND##*/}
			return 0
		done
		$BUSYBOX usleep 100000
		FIND_COUNT=$((FIND_COUNT + 1))
	done
	return 1
}

start_gadget() {
	[ -d "$CONFIGFS/usb_gadget" ] ||
		$BUSYBOX mount -t configfs configfs "$CONFIGFS" || return 1
	find_udc || return 1
	$BUSYBOX mkdir -p "$GADGET/strings/0x409" \
		"$GADGET/configs/c.1/strings/0x409" \
		"$GADGET/functions/mass_storage.0" || return 1
	printf '%s\n' 0x1d6b >"$GADGET/idVendor" &&
	printf '%s\n' 0x0104 >"$GADGET/idProduct" &&
	printf '%s\n' 0x0200 >"$GADGET/bcdUSB" &&
	printf '%s\n' birdOS >"$GADGET/strings/0x409/manufacturer" &&
	printf '%s\n' 'birdOS card' >"$GADGET/strings/0x409/product" &&
	printf '%s\n' birdos-card-0001 >"$GADGET/strings/0x409/serialnumber" &&
	printf '%s\n' card >"$GADGET/configs/c.1/strings/0x409/configuration" &&
	printf '%s\n' 1 >"$GADGET/functions/mass_storage.0/lun.0/removable" &&
	printf '%s\n' 0 >"$GADGET/functions/mass_storage.0/lun.0/nofua" &&
	printf '%s\n' 'birdOS  Card' \
		>"$GADGET/functions/mass_storage.0/lun.0/inquiry_string" &&
	printf '%s\n' "$DISK" \
		>"$GADGET/functions/mass_storage.0/lun.0/file" &&
	$BUSYBOX ln -s "$GADGET/functions/mass_storage.0" \
		"$GADGET/configs/c.1/mass_storage.0" &&
	printf '%s\n' "$UDC" >"$GADGET/UDC"
}

# macOS can write two files under one short name. The next boot's fsck would
# then rename a good file, so hand the card straight back instead of booting.
# Only a proven duplicate counts: a failed check must not block the boot.
return_duplicates() {
	CHECK=0
	"$FATCHECK" "$DISK" || CHECK=$?
	note "file name check: $CHECK"
	[ "$CHECK" -eq 1 ] || return 1
	printf '%s\n' "$DISK" >"$GADGET/functions/mass_storage.0/lun.0/file" || return 1
	show_color '\000\000\300\000'
}

# A release build leaves its BIRD changes on BIRD-DATA, and this kernel writes
# them (bird-card-update.sh), so macOS never writes BIRD. A refused or failed
# update hands the card straight back with the red screen.
apply_update() {
	[ -x "$UPDATE" ] || return 0
	UPDATE_RESULT=0
	"$UPDATE" $HELD || UPDATE_RESULT=$?
	note "card update: $UPDATE_RESULT"
	[ "$UPDATE_RESULT" -ne 0 ] || return 0
	printf '%s\n' "$DISK" >"$GADGET/functions/mass_storage.0/lun.0/file" ||
		finish 'card update failed and the card could not be returned' reboot
	[ -n "$HELD" ] || show_color '\000\000\300\000'
	return 1
}

# $1 is how to leave when no computer takes the card: reboot or poweroff.
serve_card() {
	CONNECTED=0
	WAITED=0
	MISSING=0
	while :; do
		STATE=
		IFS= read -r STATE <"$UDC_ROOT/$UDC/state" || :
		case "$STATE" in
			configured)
				CONNECTED=1
				MISSING=0
				;;
			# Only a real detach counts. A bus reset or a sleeping computer
			# may still hold unwritten data for the card.
			'not attached') MISSING=$((MISSING + 1)) ;;
			*) MISSING=0 ;;
		esac
		if [ "$CONNECTED" -eq 1 ]; then
			# Ejecting on the computer clears the removable backing file. An
			# unreadable attribute is not an eject.
			BACKING=$($BUSYBOX cat \
				"$GADGET/functions/mass_storage.0/lun.0/file") || BACKING=unknown
			if [ -z "$BACKING" ]; then
				load_bundle_rescue
				if apply_update; then
					return_duplicates || finish ejected reboot
				fi
				CONNECTED=0
				WAITED=0
			fi
			[ "$MISSING" -lt "$UNPLUG_WAIT" ] || finish unplugged poweroff
		elif [ "$WAITED" -ge "$HOST_WAIT" ]; then
			finish 'no computer connected' "$1"
		fi
		$BUSYBOX sleep 1
		WAITED=$((WAITED + 1))
	done
}

# $1 is the leave action used for every abnormal ending.
enter() {
	note 'entering'
	load_rescue "$FLASH/bird-releases" ''
	release_card || finish 'card is still writable here' "$1"
	# Held keys only. First the way out of a dark screen: a card from a handheld
	# with the other one. Then the tool offers what this card can do: go back to
	# the build that an unaccepted update left, or repair from an update file. 0
	# means the next start is worth a try. Otherwise its screen says what to copy.
	if [ "$1" = poweroff ] && [ -n "$RESCUE_SHA" ] && [ -x "$UPDATE" ]; then
		! "$UPDATE" screen || finish 'start file for this screen' reboot
		! "$UPDATE" offer || finish 'gone back or repaired' reboot
		HELD=ejected
		HOST_WAIT=${BIRD_CARD_HOST_WAIT:-900}
	fi
	[ -n "$HELD" ] || show_color '\240\100\000\000'
	start_gadget || finish 'USB setup failed' "$1"
	serve_card "$1"
}

case "${1:-}" in
	check)
		# Rescue: hold L2 and R2 while powering on.
		if [ -e "$FLAG" ]; then
			consume "$FLAG" && enter reboot
			note 'request could not be consumed; booting normally'
		elif "$KEYS"; then
			enter poweroff
		fi
		;;
	grow) grow ;;
	*)
		printf 'usage: %s check|grow\n' "$0" >&2
		exit 2
		;;
esac
exit 0
