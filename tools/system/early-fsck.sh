#!/bin/sh
# Fallback and forced repair only. The normal verified path calls fsck.vfat
# directly. Keep the two /init command lines and fsck.fat's status intact.
run=/dev/mmcblk0p1
[ "$1" = -T ] && [ "$2" = -M ] && [ -b "$run" ] || exit 8
case "$#:$3:$4" in
    5:-p:-a) target=$5; set -- -p -a ;;
    4:-y:*|4:-n:*) target=$4; set -- "$3" ;;
    *) exit 8 ;;
esac
case $target in
    LABEL=BIRD|/dev/mmcblk0p1) ;;
    *) exit 8 ;;
esac

# Compare the block device number even if the mount used another name.
# This BusyBox has stat -t (major/minor in hex), without the -c formatter.
device_number() {
    fields=$(stat -Lt "$run") || return 1
    set -- $fields
    [ "$#" -ge 11 ] || return 1
    number=$((0x${10})):$((0x${11}))
}
device_number || exit 8
seen=
while read -r id parent dev rest; do
    [ "$dev" != "$number" ] || exit 0
    seen=yes
done </proc/self/mountinfo || exit 8
[ "$seen" ] || exit 8

# A failed or mismatched probe in /init leaves LABEL=BIRD unresolved.
# A partition at the right address is insufficient authority to repair it.
if [ "$target" = LABEL=BIRD ]; then
    label=$(/usr/sbin/blkid -p -n vfat -s LABEL -o value "$run") &&
        [ "$label" = BIRD ] || exit 8
fi
exec /usr/sbin/fsck.fat "$@" "$run"
