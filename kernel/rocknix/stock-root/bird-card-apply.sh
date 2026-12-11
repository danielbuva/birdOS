#!/bin/sh
# Apply a BIRD card update that a computer prepared but never wrote itself.
#
# macOS's FAT writers can give two BIRD files one 8.3 short name, and the next
# boot's fsck then renames an intact file. So the Mac builds against a mirror of
# BIRD and leaves only the difference (bird-card-sync.py stage) on BIRD-DATA,
# whose exFAT has no short names. This script, run by the device's kernel in
# card mode after the Mac ejects, writes that difference to BIRD.
#
# Usage: bird-card-apply.sh BUNDLE TARGET
#   BUNDLE  directory with plan.tsv and files/ (read-only is fine)
#   TARGET  BIRD mounted read-write
# Exit: 0 applied, 1 refused before any write (card unchanged),
#       2 failed while writing (the old or interim selector still boots).

BUSYBOX=${BIRD_CARD_APPLY_BUSYBOX:-/usr/bin/busybox}
DROP_CACHES=${BIRD_CARD_APPLY_DROP_CACHES:-/proc/sys/vm/drop_caches}
BUNDLE=$1
TARGET=$2
PLAN=$BUNDLE/plan.tsv
STAGE=$TARGET/.bird-card-incoming
SELECTOR=extlinux/extlinux.conf
TAB=$(printf '\t')

say() { printf 'bird-card-apply: %s\n' "$*"; }
refuse() { say "refused: $*"; exit 1; }
broken() { say "failed: $*"; $BUSYBOX sync; exit 2; }

digest() { $BUSYBOX sha256sum "$1" | $BUSYBOX cut -d ' ' -f 1; }
# The initramfs BusyBox has a stat without -c and no rmdir.
size_of() { echo $(($($BUSYBOX wc -c <"$1"))); }
remove_empty() {
	for ENTRY in "$1"/* "$1"/.[!.]* "$1"/..?*; do
		[ ! -e "$ENTRY" ] && [ ! -L "$ENTRY" ] || return 1
	done
	$BUSYBOX rm -rf "$1"
}

safe_path() {
	case "/$1/" in
		*/../*|*/./*|//*|*'//'*|*'\'*) return 1 ;;
	esac
	case "$1" in ''|.bird-card-incoming|.bird-card-incoming/*) return 1 ;; esac
	return 0
}

# The plan is complete only if its last line is "end" with the number of lines
# before it: the Mac writes plan.tsv last, but a cut cable can still truncate.
[ -f "$PLAN" ] || refuse 'no plan'
[ -d "$TARGET" ] || refuse 'no target'
LINES=$($BUSYBOX wc -l <"$PLAN") || refuse 'unreadable plan'
LAST=$($BUSYBOX tail -n 1 "$PLAN")
[ "$LAST" = "end${TAB}$((LINES - 1))" ] || refuse 'incomplete plan'
IFS= read -r HEADER <"$PLAN"
[ "$HEADER" = "bird-card-update${TAB}1" ] || refuse 'unknown plan version'

# 1. Validate every line, every payload file, and the card's current state,
#    before writing anything.
while IFS="$TAB" read -r KIND A B C D; do
	case "$KIND" in
		bird-card-update|end) ;;
		check)
			safe_path "$A" || refuse "unsafe path $A"
			case "$B" in
				-) [ ! -e "$TARGET/$A" ] || refuse "card changed since the build: $A exists" ;;
				d) [ -d "$TARGET/$A" ] || refuse "card changed since the build: $A" ;;
				f)
					[ -f "$TARGET/$A" ] || refuse "card changed since the build: $A is missing"
					[ "$(size_of "$TARGET/$A")" = "$C" ] && [ "$(digest "$TARGET/$A")" = "$D" ] ||
						refuse "card changed since the build: $A"
					;;
				*) refuse "bad check $A" ;;
			esac
			;;
		interim)
			[ -f "$BUNDLE/files/$A" ] || refuse 'interim selector missing'
			;;
		mkdir) safe_path "$A" || refuse "unsafe path $A" ;;
		write)
			safe_path "$A" || refuse "unsafe path $A"
			case "$D" in ''|*[!0-9]*) refuse "bad payload name for $A" ;; esac
			[ -f "$BUNDLE/files/$D" ] || refuse "payload missing for $A"
			[ "$(size_of "$BUNDLE/files/$D")" = "$B" ] && [ "$(digest "$BUNDLE/files/$D")" = "$C" ] ||
				refuse "payload damaged for $A"
			;;
		delete)
			safe_path "$A" || refuse "unsafe path $A"
			case "$B" in f|d) ;; *) refuse "bad delete $A" ;; esac
			;;
		*) refuse "unknown plan line: $KIND" ;;
	esac
done <"$PLAN"

# 2. Receive every file under a private name on BIRD itself, so the later
#    renames stay on one filesystem.
$BUSYBOX rm -rf "$STAGE" || broken 'could not clear old staging'
$BUSYBOX mkdir "$STAGE" || broken 'could not create staging'
while IFS="$TAB" read -r KIND A B C D; do
	case "$KIND" in
		write) $BUSYBOX cp "$BUNDLE/files/$D" "$STAGE/$D" || broken "could not stage $A" ;;
		interim) $BUSYBOX cp "$BUNDLE/files/$A" "$STAGE/interim" || broken 'could not stage interim selector' ;;
	esac
done <"$PLAN"
$BUSYBOX sync

# 3. While the release the card boots is being replaced, boot the saved base.
if [ -f "$STAGE/interim" ]; then
	$BUSYBOX mv -f "$STAGE/interim" "$TARGET/$SELECTOR" || broken 'could not select the base meanwhile'
	$BUSYBOX sync
fi

# 4. Folders, then files in the plan's commit order (the selector is last).
while IFS="$TAB" read -r KIND A B C D; do
	case "$KIND" in
		mkdir) [ -d "$TARGET/$A" ] || $BUSYBOX mkdir "$TARGET/$A" || broken "could not create $A" ;;
		write)
			[ "$A" != "$SELECTOR" ] || $BUSYBOX sync
			$BUSYBOX mv -f "$STAGE/$D" "$TARGET/$A" || broken "could not place $A"
			;;
	esac
done <"$PLAN"
$BUSYBOX sync

# 5. Old bytes go only once the new selector is on the card.
while IFS="$TAB" read -r KIND A B C D; do
	[ "$KIND" = delete ] || continue
	if [ "$B" = d ]; then
		remove_empty "$TARGET/$A" || broken "could not remove folder $A"
	else
		$BUSYBOX rm -f "$TARGET/$A" || broken "could not remove $A"
	fi
done <"$PLAN"
remove_empty "$STAGE" || broken 'staging was not empty'
$BUSYBOX sync

# 6. Re-read from the card, not from the page cache.
{ printf '3\n' >"$DROP_CACHES"; } 2>/dev/null || :
while IFS="$TAB" read -r KIND A B C D; do
	case "$KIND" in
		write)
			[ -f "$TARGET/$A" ] && [ "$(size_of "$TARGET/$A")" = "$B" ] && [ "$(digest "$TARGET/$A")" = "$C" ] ||
				broken "readback differs: $A"
			;;
		delete) [ ! -e "$TARGET/$A" ] || broken "readback still has $A" ;;
	esac
done <"$PLAN"
say 'applied'
exit 0
