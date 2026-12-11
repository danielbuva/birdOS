#!/bin/sh
# Shared, read-only identity contract for the one supported RG34XX-SP card.
# Callers set BIRD, DATA and optionally BIRD_DEVICE_INFO, and provide fail().
#
# With BIRD_CARD_MIRROR=1, BIRD is a local mirror that the device itself writes
# to the card after eject (bird-card-sync.py stage). Identity questions about
# BIRD are then answered for the card's p1, found through BIRD-DATA, and p1
# must not be mounted on this Mac at all.

BIRD_BYTES=134217728
BIRD_OFFSET=16777216
DISK_BYTES=512074186752
ROOT_BYTES=8589934592
ROOT_OFFSET=163577856
DATA_BYTES=503320672768
DATA_OFFSET=8753512448

field() {
	if [ "${BIRD_CARD_MIRROR:-0}" = 1 ] && [ "$1" = "$BIRD" ]; then
		set -- "/dev/$(field "$DATA" 'Part of Whole')s1" "$2"
	fi
	if [ -n "${BIRD_DEVICE_INFO:-}" ]; then
		awk -F '\t' -v device="$1" -v key="$2" \
			'$1 == device && $2 == key {print $3; exit}' "$BIRD_DEVICE_INFO"
		return
	fi
	diskutil info "$1" | awk -F: -v key="$2" \
		'$1 ~ "^[[:space:]]*" key "[[:space:]]*$" {sub(/^[[:space:]]*/, "", $2); print $2; exit}'
}

disk_bytes() {
	field "$1" 'Disk Size' | sed -n 's/.*(\([0-9][0-9]*\) Bytes).*/\1/p'
}

validate_stock_root_card_identity() {
	[ -d "$BIRD" ] && [ ! -L "$BIRD" ] || \
		fail "BIRD volume missing or unsafe: $BIRD"
	[ -d "$DATA" ] && [ ! -L "$DATA" ] || \
		fail "data volume missing or unsafe: $DATA"

	WHOLE=$(field "$BIRD" 'Part of Whole')
	[ -n "$WHOLE" ] || fail 'cannot identify card parent'
	[ "$WHOLE" = "$(field "$DATA" 'Part of Whole')" ] || \
		fail 'volumes are on different disks'
	[ "$(field "/dev/$WHOLE" 'Device Location')" = External ] || \
		[ "$(field "/dev/$WHOLE" 'Protocol')" = 'Secure Digital' ] || \
		fail 'refusing disk that is neither external nor a physical SD card'
	[ "$(field "/dev/$WHOLE" 'Removable Media')" = Removable ] || \
		fail 'refusing non-removable disk'
	[ "$(disk_bytes "/dev/$WHOLE")" = "$DISK_BYTES" ] || \
		fail 'whole-card size changed'
	[ "$(field "$BIRD" 'Device Identifier')" = "${WHOLE}s1" ] || \
		fail 'BIRD is not p1'
	[ "$(field "$DATA" 'Device Identifier')" = "${WHOLE}s6" ] || \
		fail 'data is not p6'
	[ "$(field "$BIRD" 'Partition Offset' | awk '{print $1}')" = \
		"$BIRD_OFFSET" ] || fail 'p1 offset changed'
	[ "$(disk_bytes "$BIRD")" = "$BIRD_BYTES" ] || fail 'p1 size changed'
	[ "$(field "/dev/${WHOLE}s5" 'Partition Offset' | awk '{print $1}')" = \
		"$ROOT_OFFSET" ] || fail 'p5 offset changed'
	[ "$(disk_bytes "/dev/${WHOLE}s5")" = "$ROOT_BYTES" ] || \
		fail 'p5 size changed'
	[ "$(field "$DATA" 'Partition Offset' | awk '{print $1}')" = \
		"$DATA_OFFSET" ] || fail 'p6 offset changed'
	[ "$(disk_bytes "$DATA")" = "$DATA_BYTES" ] || fail 'p6 size changed'
	if [ "${BIRD_CARD_MIRROR:-0}" = 1 ]; then
		[ "$(field "$BIRD" 'Mounted')" = No ] || \
			fail 'BIRD is mounted on this Mac; unmount it (diskutil unmount) so only the device writes it'
	else
		[ "$(field "$BIRD" 'Volume Read-Only')" = No ] || fail 'BIRD is read-only'
	fi
	[ "$(field "$DATA" 'Volume Read-Only')" = No ] || fail 'data is read-only'
}

# Separate from identity checks: read-only planning may inspect an FSKit mount.
# Mutating callers invoke this after identity revalidation and before card writes.
validate_bird_fat_writer_listing() {
	case "$WHOLE" in disk[0-9]*) ;; *) fail 'cannot verify BIRD FAT writer: invalid card identity' ;; esac
	printf '%s\n' "$WHOLE" | LC_ALL=C grep -Eq '^disk[0-9]+$' || \
		fail 'cannot verify BIRD FAT writer: invalid card identity'
	awk -v prefix="/dev/${WHOLE}s1 on $BIRD (" \
		-v fskit_ok="${BIRD_FSKIT_WRITER_OK:-0}" '
		index($0, prefix) == 1 {
			rows++
			if (substr($0, length($0), 1) != ")") {bad=1; next}
			options=substr($0, length(prefix)+1, length($0)-length(prefix)-1)
			n=split(options, fields, ",")
			for (i=1; i<=n; i++) {
				gsub(/^[[:space:]]+|[[:space:]]+$/, "", fields[i])
				if (i == 1 && fields[i] != "msdos") bad=1
				if (fields[i] == "fskit" && fskit_ok != 1) bad=1
				if (fields[i] == "read-only") bad=1
			}
		}
		END {exit (rows != 1 || bad)}
	' || fail 'BIRD requires the writable kernel MS-DOS writer; FSKit reproduced duplicate short filenames. Unmount BIRD and use /sbin/mount_msdos before retrying. No card changes were made.'
}

# macOS 27 no longer ships a loadable kernel MS-DOS driver. Its FSKit writer can
# still duplicate short names, so every write needs firmware/check-fat-names.py
# before the card boots. Older systems must still use the kernel driver.
require_safe_bird_fat_writer() {
	# The device's Linux kernel writes BIRD from the mirror; macOS never does.
	[ "${BIRD_CARD_MIRROR:-0}" != 1 ] || return 0
	BIRD_FSKIT_WRITER_OK=0
	BIRD_MACOS_MAJOR=$(/usr/bin/sw_vers -productVersion) || \
		fail 'cannot inspect the macOS version'
	BIRD_MACOS_MAJOR=${BIRD_MACOS_MAJOR%%.*}
	case "$BIRD_MACOS_MAJOR" in
		''|*[!0-9]*) fail 'cannot inspect the macOS version' ;;
	esac
	[ "$BIRD_MACOS_MAJOR" -lt 27 ] || BIRD_FSKIT_WRITER_OK=1
	BIRD_FAT_MOUNTS=$(/sbin/mount) || fail 'cannot inspect BIRD FAT writer'
	printf '%s\n' "$BIRD_FAT_MOUNTS" | validate_bird_fat_writer_listing
}
