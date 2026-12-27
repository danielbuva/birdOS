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
# bird-uboot-check.py has to lie beside this script and needs Python. A file that it
# finds broken is not written. To write one nevertheless: BIRD_UBOOT_BROKEN=yes.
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
CONV=notrunc
# fsync also empties the card's own cache, which sync does not. Mac: a raw device.
[ "$(uname)" = Darwin ] || CONV=notrunc,fsync
COPY=496                   # sector 512 of the card: the BROM's second place
BEHIND=1008                # sector 1024: U-Boot behind a bird-boot with a copy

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
	# macOS looks at the card anew after every writer that closes it, and refuses the next one
	# meanwhile ("Resource busy"). While this stays open, no dd is the last to close.
	[ "$(uname)" != Darwin ] || [ "$ACTION" = backup ] || exec 9<>"$DEV" || fail "$DEV is busy or write protected; nothing written"
	P1=$(first_partition_sector "$DEV")
	[ "$P1" -ge $((OFFSET_SECTORS + AREA_SECTORS)) ] || \
		fail "first partition starts at sector $P1, inside the U-Boot window"
}

# Prints what is wrong with a loader file and fails, or prints what could not be checked.
whole() { python3 -B "$(dirname "$0")/bird-uboot-check.py" "$1" 2>&1; }

refuse_broken() {
	found=$(whole "$FILE") || {
		[ "${BIRD_UBOOT_BROKEN:-}" = yes ] || fail "$FILE: ${found:-can not be checked}; nothing written"
		say "warning: written nevertheless: $found"
	}
	case $found in only*) say "$FILE: $found" ;; esac
}

has_header() { [ "$(od -An -c -j4 -N8 "$1" | tr -d ' ')" = eGON.BT0 ]; }

# For a card without a loader, as a write that was cut short leaves it: the
# newest whole backup beside the image, or the one that was named.
earlier_backup() { # newest, or "first"
	found=
	for old in "$(dirname "$FILE")"/uboot-backup-*.bin ${BIRD_UBOOT_BACKUP:+"$BIRD_UBOOT_BACKUP"}; do
		[ -f "$old" ] && [ "$(bytes "$old")" -eq $((AREA_SECTORS * SECTOR)) ] && has_header "$old" && whole "$old" >/dev/null || continue
		found=$old
		[ "${1:-}" != first ] || break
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
	tries=1
	# The same bytes to the same place: a try that got half way does no harm.
	until dd if="$1" of="$DEV" bs=$SECTOR skip="$skip" seek=$((OFFSET_SECTORS + $2)) count="$3" conv="$CONV" 2>"$TMP/dd"; do
		say "write at sector $((OFFSET_SECTORS + $2)): $(grep -v records "$TMP/dd" | head -n 1)"
		[ "$(uname)" = Darwin ] && [ $tries -lt 20 ] || \
			fail "write failed; restore with: $0 restore $DEV $BACKUP"
		tries=$((tries + 1))
		sleep 1
	done
	flush
}

holds() {
	dd if="$1" of="$TMP/wanted" bs=$SECTOR skip="$2" count="$3" 2>/dev/null
	dd if="$DEV" of="$TMP/readback" bs=$SECTOR skip=$((OFFSET_SECTORS + $2)) count="$3" 2>/dev/null
	cmp -s "$TMP/wanted" "$TMP/readback"
}

clear() {
	# No first stage in this sector any more. What follows trusts that, so it is read back.
	put /dev/zero "$1" 1
	same /dev/zero "$1" 1
}

same() {
	holds "$1" "$2" "$3" || fail "readback differs; restore with: $0 restore $DEV $BACKUP"
}

place() {
	# As put, but only what the card does not hold yet, and read back.
	holds "$1" "$2" "$3" && return 0
	put "$1" "$2" "$3"
	same "$1" "$2" "$3"
}

place_copy() {
	# As place, for sectors from COPY on: a header there always has a whole copy behind it.
	holds "$1" $COPY "$2" && return 0
	dd if="$DEV" of="$TMP/header" bs=$SECTOR skip=$((OFFSET_SECTORS + COPY)) count=1 2>/dev/null
	! has_header "$TMP/header" || clear $COPY
	place "$1" $((COPY + 1)) $(($2 - 1))
	place "$1" $COPY 1
}

copy_header() { dd if="$1" of="$TMP/header" bs=$SECTOR skip=$COPY count=1 2>/dev/null; has_header "$TMP/header"; }

# Whether an ordinary start needs nothing from sector 512 on: bird-boot does not,
# a loader with U-Boot alone does.
alone() {
	copy_header "$1" || locked "$1" || LC_ALL=C grep -aq 'bird-boot 1' "$TMP/front"
}

# bird-boot's locked part, which has START beside the kernel. Only its first stage
# also finds its images behind sector 512.
locked() {
	dd if="$1" of="$TMP/front" bs=$SECTOR count=$COPY 2>/dev/null
	LC_ALL=C grep -aq 'bird\.start=1' "$TMP/front"
}

# U-Boot behind bird-boot is replaced first. bird-boot needs it after a start
# that did not end, so the running start has to have said that it is fine.
finished() {
	command -v devmem >/dev/null 2>&1 || return 0    # a Mac
	case $(devmem 0x07000118) in
	0x42534600) ;;
	0x425346??) return 1 ;;
	esac
}

write_area() {
	# $1: file whose size is a multiple of 512 and at most 1 MiB. $TMP/area: what the card holds.
	# Nothing checks what the first stage loads, so a power cut must leave no
	# first stage without its images (tools/loader-model/writes.blood). The
	# header's sector is zeroed first and written last, once the rest has been
	# read back. With a second copy of the loader on the card one of the two is
	# whole at every moment, and the boot ROM finds it.
	count=$(( $(bytes "$1") / SECTOR ))
	ahead=no old=no
	copy_header "$1" && ahead=yes
	copy_header "$TMP/area" && old=yes
	if alone "$TMP/area" && ! finished; then
		[ $ahead = no ] || fail "this start still counts as unfinished; nothing written"
		# The way back is never refused.
		say "warning: this start still counts as unfinished. If power is lost during this write, the next start may find no U-Boot"
	fi
	if [ $ahead = no ] && has_header "$TMP/area" && locked "$TMP/area" && [ "$count" -gt $COPY ] && ! holds "$1" 0 $COPY; then
		# The way back. A cut may have left no copy or an odd one: the card's own front once more, to start until the old one is there.
		dd if="$TMP/area" of="$TMP/again" bs=$SECTOR seek=$COPY count=$COPY 2>/dev/null
		trap '' HUP INT TERM PIPE
		sync # the backup
		place_copy "$TMP/again" $COPY
		old=yes
	fi
	# Ctrl-C or a lost SSH connection must not leave it half way either.
	trap '' HUP INT TERM PIPE
	sync # the backup, before the card has no loader
	if [ $ahead = yes ] && [ "$count" -gt $BEHIND ]; then
		if has_header "$TMP/area" && alone "$TMP/area"; then
			# The old front starts until the copy is there.
			place "$1" $BEHIND $((count - BEHIND))
			place_copy "$1" $((BEHIND - COPY))
			clear 0
		elif has_header "$TMP/area" || [ $old = no ]; then
			# The old loader reaches over sector 512: a moment without any.
			clear 0
			place "$1" $BEHIND $((count - BEHIND))
			place_copy "$1" $((BEHIND - COPY))
		fi # else only the copy starts: the front goes before it
		place "$1" 1 $((COPY - 1))
		place "$1" 0 1
		place "$1" $BEHIND $((count - BEHIND))
		place_copy "$1" $((BEHIND - COPY))
	elif [ "$count" -gt $COPY ] && alone "$1" && { [ $old = yes ] || holds "$1" 0 $COPY; }; then
		# The copy starts until the front is there. After a cut it may be there already.
		holds "$1" 0 $COPY || clear 0
		place "$1" 1 $((COPY - 1))
		place "$1" 0 1
		place_copy "$1" $((count - COPY))
	elif [ "$count" -gt $COPY ] && [ $old = yes ]; then
		# The new loader reaches over the copy, which starts until its turn comes.
		clear 0
		place "$1" 1 $((COPY - 1))
		place_copy "$1" $((count - COPY))
		place "$1" 0 1
	else
		clear 0
		put "$1" 1 $((count - 1))
		same "$1" 1 $((count - 1))
		put "$1" 0 1
	fi
	same "$1" 0 $count
}

[ $# -eq 3 ] || { sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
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
	refuse_broken
	prepare_dev
	BACKUP=${BIRD_UBOOT_BACKUP:-$(dirname "$FILE")/uboot-backup-$(date -u +%Y%m%dT%H%M%SZ).bin}
	read_area "$TMP/area"
	[ "$(bytes "$TMP/area")" -eq $((AREA_SECTORS * SECTOR)) ] || fail "short backup read"
	if has_header "$TMP/area"; then
		[ ! -e "$BACKUP" ] || fail "$BACKUP exists"
		first=$(earlier_backup first)
		cp "$TMP/area" "$BACKUP"
		say "backup of the current U-Boot: $BACKUP"
		found=$(whole "$BACKUP") || {
			say "warning: the card's own loader is not whole, so neither is this backup: $found"
			[ -z "$first" ] || say "newest whole backup here: $(earlier_backup)"
		}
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
	# After a write that was cut short the card's U-Boot may be half a one, and this backup with it.
	[ -z "${first:-}" ] || say "or, if an earlier write here was cut short, with the first backup: $first"
	;;
restore)
	[ -f "$FILE" ] || fail "missing backup $FILE"
	[ "$(bytes "$FILE")" -eq $((AREA_SECTORS * SECTOR)) ] || fail "$FILE is not a 1 MiB backup"
	has_header "$FILE" || fail "$FILE has no Allwinner SPL header"
	refuse_broken
	prepare_dev
	BACKUP=$FILE
	read_area "$TMP/area"
	write_area "$FILE"
	say "restored and verified $FILE on $DEV"
	;;
*)
	fail "unknown action $ACTION"
	;;
esac
