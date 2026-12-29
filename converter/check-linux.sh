#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The whole way on Linux, on card images attached as drives. Never names a drive
# it did not attach itself. Needs root.
#   check-linux.sh PROGRAM FOLDER     FOLDER holds birdos.img.gz and *.card.gz
set -eu
APP=$1 FROM=$2
export BIRD_TEST_IMAGES=1
WORK=$(mktemp -d "${TMPDIR:-/tmp}/bird-converter.XXXXXX")
DISK=
say() { printf '%s\n' "$*"; }
fail() { say "FAIL: $*"; exit 1; }
release() {
	mountpoint -q "$WORK/at" 2>/dev/null && umount "$WORK/at" || :
	[ -z "$DISK" ] || losetup -d "/dev/$DISK" || :
	DISK=
}
trap 'release; rm -rf "$WORK"' EXIT
trap 'exit 1' INT TERM
mkdir "$WORK/at" "$WORK/bin"
# Stands in for the password window: the second copy still opens the drive.
printf '#!/bin/sh\nexec "$@"\n' > "$WORK/bin/pkexec"
chmod +x "$WORK/bin/pkexec"
asked() { PATH="$WORK/bin:$PATH" BIRD_TEST_ASK=1 "$APP" "$@"; }
code() { asked look "$DISK" > "$WORK/look"; sed -n 's/^To change this card, call it //p' "$WORK/look"; }

for packed in "$FROM"/*.card.gz; do
	name=$(basename "$packed" .card.gz)
	say "== $name"
	gzip -dc "$packed" > "$WORK/card.img"
	DISK=$(basename "$(losetup -fP --show "$WORK/card.img")")
	BIRD_TEST_IMAGES=0 "$APP" look "$DISK" 2>/dev/null && fail "an attached image is taken for a card"
	"$APP" convert "$DISK" "$FROM/birdos.img.gz" "$WORK/b" 2>/dev/null && fail "written without a look"
	# A mounted card in use is left alone, one that is only mounted is let go.
	first=/dev/${DISK}p1
	[ -e "$first" ] || first=/dev/$DISK
	# Linux itself does not take the table of a stock card, with the loader over its list.
	if [ "$name" != stock ]; then
		mount -o ro "$first" "$WORK/at"
		(cd "$WORK/at" && "$APP" look "$DISK" 2>/dev/null) && fail "a card in use was taken"
	fi
	CODE=$(code)
	mountpoint -q "$WORK/at" && fail "still mounted"
	asked convert "$CODE" "$FROM/birdos.img.gz" "$WORK/b" >/dev/null
	"$APP" back -drop "$CODE" "$WORK/b" 2>/dev/null && fail "an old name still works"
	CODE=$(code)
	grep -q '^birdos' "$WORK/look" || fail "this is no birdOS card"
	asked back -keep "$WORK/k" -report "$WORK/report" "$CODE" "$WORK/b"
	sed -n 2,3p "$WORK/report"
	"$APP" compare "$DISK" "$WORK/b"
	release
	rm -f "$WORK/b" "$WORK/k" "$WORK/b.txt" "$WORK/b.compare.txt" "$WORK/report" "$WORK/card.img"
	say "ok - $name"
done
say "ok - all"
