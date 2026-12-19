#!/bin/sh
# fsck for the early archive: only the card's one FAT volume, never mounted.
# Keeps the exit status and the -T and -M meaning /init expects of util-linux.
run= args=
for a; do
    case $a in
        -T|-M) ;;
        LABEL=BIRD|/dev/mmcblk0p1) run=/dev/mmcblk0p1 ;;
        -*) args="$args $a" ;;
        *) exit 8 ;;
    esac
done
[ -n "$run" ] && [ -b "$run" ] || exit 8
while read -r dev rest; do [ "$dev" != "$run" ] || exit 0; done </proc/mounts
exec /usr/sbin/fsck.fat $args "$run"
