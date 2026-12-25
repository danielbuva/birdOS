#!/bin/sh
# Write, back up or restore the raw U-Boot area of a birdOS SD card.
#
# Runs on the device itself (over SSH, as root) or on a Mac with the card in a
# reader (with sudo). Only bytes between 8 KiB and the first partition are ever
# written; the FAT and storage partitions are never touched.
#
#   bird-uboot-flash.sh write   DEV IMAGE   back up, write IMAGE, verify
#   bird-uboot-flash.sh restore DEV BACKUP  write a backup made by "write"
#   bird-uboot-flash.sh backup  DEV FILE    save the current U-Boot area
#
# DEV is the whole card: "auto" on the device (the disk that holds /flash),
# /dev/mmcblk0 on Linux, or /dev/rdiskN on macOS (diskutil list).
#
# "write" refuses to run without a fresh backup and prints the exact restore
# command. The backup is 1 MiB starting at byte 8192, which covers SPL, BL31,
# U-Boot and the control DTB of any birdOS U-Boot. A card whose new U-Boot
# does not boot is recovered from a Mac with:
#   sudo firmware/bird-uboot-flash.sh restore /dev/rdiskN BACKUP

set -eu

OFFSET_SECTORS=16          # 8192 bytes, where the Allwinner BROM looks for SPL
AREA_SECTORS=2048          # 1 MiB backup/restore window
SECTOR=512

fail() { printf 'bird-uboot-flash: %s\n' "$*" >&2; exit 1; }
say() { printf 'bird-uboot-flash: %s\n' "$*"; }
bytes() { wc -c < "$1" | tr -d ' '; }

resolve_dev() {
	if [ "$1" = auto ]; then
		src=$(awk '$2 == "/flash" {print $1; exit}' /proc/mounts 2>/dev/null)
		[ -n "$src" ] || fail "auto: /flash is not mounted; pass the card device"
		case $src in
			/dev/mmcblk*p[0-9]*) echo "${src%p[0-9]*}" ;;
			*) fail "auto: unexpected /flash source $src" ;;
		esac
	else
		echo "$1"
	fi
}

first_partition_sector() {
	# MBR partition entry 1 starts at byte 446; its LBA start is at +8.
	dd if="$1" bs=$SECTOR count=1 2>/dev/null > "$TMP/mbr"
	sig=$(od -An -tx1 -j510 -N2 "$TMP/mbr" | tr -d ' \n')
	[ "$sig" = 55aa ] || fail "$1 has no MBR signature"
	type=$(od -An -tx1 -j450 -N1 "$TMP/mbr" | tr -d ' \n')
	[ "$type" != ee ] || fail "$1 is GPT; birdOS cards are MBR"
	od -An -tu4 -j454 -N4 "$TMP/mbr" | tr -d ' \n'
}

prepare_dev() {
	[ -b "$DEV" ] || [ -c "$DEV" ] || fail "$DEV is not a disk device"
	if [ "$(uname)" = Darwin ]; then
		case $DEV in /dev/rdisk*) ;; *) fail "use the raw device /dev/rdiskN on macOS" ;; esac
		diskutil unmountDisk "${DEV#/dev/r}" >/dev/null 2>&1 || diskutil unmountDisk "/dev/${DEV#/dev/r}" >/dev/null
	fi
	P1=$(first_partition_sector "$DEV")
	[ "$P1" -ge $((OFFSET_SECTORS + AREA_SECTORS)) ] || \
		fail "first partition starts at sector $P1, inside the U-Boot window"
}

has_header() { [ "$(od -An -c -j4 -N8 "$1" | tr -d ' ')" = eGON.BT0 ]; }

# For a card without a loader, as a write that was cut short leaves it: the
# newest whole backup beside the image, or the one that was named.
earlier_backup() {
	found=
	for old in "$(dirname "$FILE")"/uboot-backup-*.bin ${BIRD_UBOOT_BACKUP:+"$BIRD_UBOOT_BACKUP"}; do
		[ -f "$old" ] && [ "$(bytes "$old")" -eq $((AREA_SECTORS * SECTOR)) ] && has_header "$old" && found=$old
	done
	echo "$found"
}

read_area() { dd if="$DEV" of="$1" bs=$SECTOR skip=$OFFSET_SECTORS count=$AREA_SECTORS 2>/dev/null; }

flush() {
	sync
	[ -w /proc/sys/vm/drop_caches ] && echo 3 > /proc/sys/vm/drop_caches || true
}

put() {
	# FILE FIRST COUNT, in sectors from the start of the area
	skip=$2
	[ "$1" != /dev/zero ] || skip=0
	dd if="$1" of="$DEV" bs=$SECTOR skip="$skip" seek=$((OFFSET_SECTORS + $2)) count="$3" conv=notrunc 2>/dev/null || \
		fail "write failed; restore with: $0 restore $DEV $BACKUP"
	flush
}

same() {
	dd if="$1" of="$TMP/wanted" bs=$SECTOR skip="$2" count="$3" 2>/dev/null
	dd if="$DEV" of="$TMP/readback" bs=$SECTOR skip=$((OFFSET_SECTORS + $2)) count="$3" 2>/dev/null
	cmp -s "$TMP/wanted" "$TMP/readback" || fail "readback differs; restore with: $0 restore $DEV $BACKUP"
}

write_area() {
	# $1: file whose size is a multiple of 512 and at most 1 MiB.
	# The header's sector is zeroed first and written last, once the rest has
	# been read back. Nothing checks what the first stage loads, so a power cut
	# must leave no first stage to start (tools/loader-model/writes.blood).
	# Ctrl-C or a lost SSH connection must not leave it like that either.
	trap '' HUP INT TERM PIPE
	count=$(( $(bytes "$1") / SECTOR ))
	sync # the backup, before the card has no loader
	put /dev/zero 0 1
	put "$1" 1 $((count - 1))
	same "$1" 1 $((count - 1))
	put "$1" 0 1
	same "$1" 0 $count
}

[ $# -eq 3 ] || { sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
ACTION=$1
DEV=$(resolve_dev "$2")
FILE=$3
[ "$(id -u)" = 0 ] || fail "run as root (sudo on the Mac)"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-uboot-flash.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
trap 'exit 1' HUP INT TERM

case $ACTION in
backup)
	[ ! -e "$FILE" ] || fail "$FILE exists"
	prepare_dev
	read_area "$FILE"
	say "saved 1 MiB from $DEV byte 8192 to $FILE"
	;;
write)
	[ -f "$FILE" ] || fail "missing image $FILE"
	size=$(bytes "$FILE")
	[ "$size" -gt 40960 ] && [ "$size" -le $((AREA_SECTORS * SECTOR)) ] || fail "implausible image size $size"
	has_header "$FILE" || fail "$FILE has no Allwinner SPL header"
	prepare_dev
	BACKUP=${BIRD_UBOOT_BACKUP:-$(dirname "$FILE")/uboot-backup-$(date -u +%Y%m%dT%H%M%SZ).bin}
	read_area "$TMP/area"
	[ "$(bytes "$TMP/area")" -eq $((AREA_SECTORS * SECTOR)) ] || fail "short backup read"
	if has_header "$TMP/area"; then
		[ ! -e "$BACKUP" ] || fail "$BACKUP exists"
		cp "$TMP/area" "$BACKUP"
		say "backup of the current U-Boot: $BACKUP"
	else
		BACKUP=$(earlier_backup)
		say "the card holds no loader (was an earlier write cut short?), so no new backup"
		say "newest earlier backup here: ${BACKUP:-none}"
	fi
	if head -c "$size" "$TMP/area" | cmp -s - "$FILE"; then
		say "card already holds this image; nothing written"
		exit 0
	fi
	# Pad to a whole sector with the card's own bytes so nothing past the
	# image changes.
	padded=$(( (size + SECTOR - 1) / SECTOR * SECTOR ))
	cp "$FILE" "$TMP/write"
	if [ "$padded" -gt "$size" ]; then # macOS's head refuses -c 0
		tail -c +$((size + 1)) "$TMP/area" | head -c $((padded - size)) >> "$TMP/write"
	fi
	write_area "$TMP/write"
	say "wrote and verified $size bytes at $DEV byte 8192"
	[ -n "$BACKUP" ] || exit 0
	say "if the next boot fails, put the card in the Mac and run:"
	say "  sudo $0 restore /dev/rdiskN $BACKUP"
	;;
restore)
	[ -f "$FILE" ] || fail "missing backup $FILE"
	[ "$(bytes "$FILE")" -eq $((AREA_SECTORS * SECTOR)) ] || fail "$FILE is not a 1 MiB backup"
	has_header "$FILE" || fail "$FILE has no Allwinner SPL header"
	prepare_dev
	BACKUP=$FILE
	write_area "$FILE"
	say "restored and verified $FILE on $DEV"
	;;
*)
	fail "unknown action $ACTION"
	;;
esac
