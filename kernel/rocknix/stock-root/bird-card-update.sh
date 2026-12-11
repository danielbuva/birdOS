#!/bin/sh
# Card mode, after the computer ejects: write a pending BIRD update with this
# device's kernel. See bird-card-apply.sh for why the Mac never writes BIRD.
#
# The computer leaves the update on BIRD-DATA in Bird/card-update/. Exit 0 when
# there was nothing to do or it was applied (the bundle then moves to
# Bird/card-update.done), 1 when it was refused with BIRD unchanged, and 2 when
# writing failed part-way. On 1 or 2 card mode hands the card back to the
# computer instead of booting.

BUSYBOX=${BIRD_CARD_BUSYBOX:-/usr/bin/busybox}
RUN=${BIRD_CARD_RUN:-/run/bird}
BIRD_DEVICE=${BIRD_CARD_BIRD_DEVICE:-/dev/mmcblk0p1}
DATA_DEVICE=${BIRD_CARD_DATA_DEVICE:-/dev/mmcblk0p6}
APPLY=${BIRD_CARD_APPLY:-/bird-card-apply.sh}
KMSG=${BIRD_CARD_KMSG:-/dev/kmsg}
DATA_MOUNT=$RUN/card-data
BIRD_MOUNT=$RUN/card-bird

note() {
	{ printf 'bird card-update: %s\n' "$1" >"$KMSG"; } 2>/dev/null || :
}

mount_data() {
	$BUSYBOX mkdir -p "$DATA_MOUNT" || return 1
	$BUSYBOX mount -t exfat -o "$1,noatime" "$DATA_DEVICE" "$DATA_MOUNT"
}

leave() {
	$BUSYBOX sync
	$BUSYBOX umount "$BIRD_MOUNT" 2>/dev/null || :
	$BUSYBOX umount "$DATA_MOUNT" 2>/dev/null || :
	note "$2"
	exit "$1"
}

# The computer wrote through the whole disk. A partition still mounted from
# before card mode would hold a stale view of it, so only a free card counts.
while read -r SOURCE REST; do
	case "$SOURCE" in
		"$BIRD_DEVICE"|"$DATA_DEVICE") leave 1 "$SOURCE is still mounted" ;;
	esac
done <"${BIRD_CARD_MOUNTS:-/proc/mounts}"
$BUSYBOX sync
{ printf '3\n' >"${BIRD_CARD_DROP_CACHES:-/proc/sys/vm/drop_caches}"; } 2>/dev/null || :
mount_data ro || leave 0 'BIRD-DATA did not mount; no update applied'
if [ ! -f "$DATA_MOUNT/Bird/card-update/plan.tsv" ]; then
	leave 0 'no update pending'
fi
note 'applying the computer'"'"'s update to BIRD'
$BUSYBOX mkdir -p "$BIRD_MOUNT" || leave 1 'no BIRD mount point'
$BUSYBOX mount -t vfat -o rw,noatime "$BIRD_DEVICE" "$BIRD_MOUNT" ||
	leave 1 'BIRD did not mount read-write'
RESULT=0
OUTPUT=$("$APPLY" "$DATA_MOUNT/Bird/card-update" "$BIRD_MOUNT" 2>&1) || RESULT=$?
$BUSYBOX sync
$BUSYBOX umount "$BIRD_MOUNT" || RESULT=2
note "$OUTPUT"

# Record the outcome where the computer and bird-usb.sh can read it, and move
# an applied bundle aside so the next eject does not apply it again.
$BUSYBOX umount "$DATA_MOUNT" && mount_data rw || leave 2 'BIRD-DATA did not remount; update state unknown'
$BUSYBOX mkdir -p "$DATA_MOUNT/Bird/log" 2>/dev/null || :
printf '%s\nexit %s\n' "$OUTPUT" "$RESULT" >"$DATA_MOUNT/Bird/log/card-update.log" 2>/dev/null || :
if [ "$RESULT" -eq 0 ]; then
	$BUSYBOX rm -rf "$DATA_MOUNT/Bird/card-update.done"
	$BUSYBOX mv "$DATA_MOUNT/Bird/card-update" "$DATA_MOUNT/Bird/card-update.done" ||
		leave 2 'update applied but could not be marked done'
fi
leave "$RESULT" "finished with $RESULT"
