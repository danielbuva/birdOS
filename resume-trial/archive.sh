#!/bin/sh
# archive.sh BOOT ARM OUT    BOOT's early archive with the presses of one arm (resume or press) behind it.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P) out=$3
new=$(mktemp -d); trap 'rm -rf "$new"' EXIT
mkdir "$new/check"; cp "$here/early-press" "$new/check/"
up='330 544 360 544 390 544 420 305 460 305 '
[ "$2" = press ] || { [ "$2" = resume ] && up=; }
cat >"$new/check/begin" <<EOF
#!/usr/bin/busybox sh
/usr/bin/busybox mknod /dev/null c 1 3
/check/early-press /dev/input/event4 ${up}14000 314+315 &
exec /init "\$@"
EOF
chmod 755 "$new/check/begin" "$new/check/early-press"
(cd "$new" && find check | LC_ALL=C sort | cpio --quiet -o -H newc -R 0:0) | gzip -9n >"$new/more"
cat "$1/bird-initramfs.cpio.gz" "$new/more" >"$out"
