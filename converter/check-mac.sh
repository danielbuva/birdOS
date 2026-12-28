#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The whole way on a Mac, on card images attached as drives. Never touches a
# real card: the only drives it names are the ones it attached itself.
#   check-mac.sh PROGRAM FOLDER [IMAGE]     FOLDER holds birdos.img.gz and *.card.gz,
#   IMAGE is PaperPlane's own published file, for the way there and back without a backup
set -eu
APP=$1 FROM=$2 PAPERPLANE=${3:-}
export BIRD_TEST_IMAGES=1
WORK=$(mktemp -d "${TMPDIR:-/tmp}/bird-converter.XXXXXX")
DISK=
say() { printf '%s\n' "$*"; }
fail() { say "FAIL: $*"; exit 1; }
release() { [ -z "$DISK" ] || hdiutil detach "/dev/$DISK" -force >/dev/null 2>&1 || :; DISK=; }
trap 'release; rm -rf "$WORK"' EXIT
trap 'exit 1' INT TERM
attach() { # FILE [OPTION]
	DISK=$(hdiutil attach -imagekey diskimage-class=CRawDiskImage -nobrowse ${2:-} "$1" 2>/dev/null | awk 'NR == 1 { sub("/dev/", "", $1); print $1 }')
	case $DISK in disk[0-9]*) ;; *) DISK=; fail "can't attach $1" ;; esac
}
code() { "$APP" look "$DISK" | tee "$WORK/look" >&2; sed -n 's/^To change this card, call it //p' "$WORK/look"; }
# told runs the program. It says whether the card is ejected, and that has to be true.
told() { "$APP" "$@" 2>"$WORK/said" || { cat "$WORK/said" >&2; return 1; }; cat "$WORK/said" >&2; }
gone() { # the card has to leave by itself, before macOS mounts it
	grep -q "The card is ejected" "$WORK/said" || fail "the program could not eject $DISK"
	sleep 4
	mount | grep -q "^/dev/${DISK}s" && fail "macOS mounted $DISK after it was written"
	diskutil info "$DISK" >/dev/null 2>&1 && fail "$DISK is said to be ejected and is still there"
	release
}

for packed in "$FROM"/*.card.gz; do
	name=$(basename "$packed" .card.gz)
	say "== $name"
	gzip -dc "$packed" > "$WORK/card.img"
	# macOS finds no partitions on a stock card, with the loader over its list, so there is nothing to mount.
	case $name in stock) attach "$WORK/card.img" -nomount ;; *) attach "$WORK/card.img" ;; esac
	BIRD_TEST_IMAGES=0 "$APP" look "$DISK" 2>/dev/null && fail "an attached image is taken for a card"
	"$APP" convert "$DISK" "$FROM/birdos.img.gz" "$WORK/b" 2>/dev/null && fail "written without a look"
	CODE=$(code)
	told convert "$CODE" "$FROM/birdos.img.gz" "$WORK/b" >/dev/null
	gone
	attach "$WORK/card.img" -nomount
	"$APP" back -drop "$CODE" "$WORK/b" 2>/dev/null && fail "an old name still works"
	CODE=$(code)
	grep -q '^birdos' "$WORK/look" || fail "this is no birdOS card"
	told back -drop -report "$WORK/report" "$CODE" "$WORK/b"
	sed -n 2,3p "$WORK/report"
	gone
	attach "$WORK/card.img" -nomount
	"$APP" compare "$DISK" "$WORK/b"
	release
	rm -f "$WORK/b" "$WORK/b.txt" "$WORK/b.compare.txt" "$WORK/report" "$WORK/card.img"
	say "ok - $name"
done
if [ -n "$PAPERPLANE" ]; then
	say "== birdOS, PaperPlane, birdOS, nothing saved"
	dd if=/dev/zero of="$WORK/card.img" bs=1048576 count=0 seek=4000 2>/dev/null
	for step in birdos paperplane birdos; do
		attach "$WORK/card.img" -nomount
		CODE=$(code)
		case $step in
		birdos) told convert -erase "$CODE" "$FROM/birdos.img.gz" >/dev/null ;;
		*) told convert -erase -to $step "$CODE" "$PAPERPLANE" >/dev/null ;;
		esac
		gone
		attach "$WORK/card.img" -nomount
		"$APP" look "$DISK" > "$WORK/look"
		case $step in birdos) grep -q '^birdos' "$WORK/look" ;; *) grep -q SYSTEM-A "$WORK/look" ;; esac || fail "this is not $step"
		release
		say "ok - $step"
	done
fi
say "ok - all"
