#!/bin/sh
# archive.sh BOOT MODE OUT [LIST]
set -eu
here=$(cd "$(dirname "$0")" && pwd -P) t=$(cd "$(dirname "$0")/../../trial" && pwd -P) out=$3
new=$(mktemp -d); trap 'rm -rf "$new"' EXIT
mkdir -p "$new/check" "$new/opt/bird"
cp "$t/early-press" "$here/start.sh" "$here/game-start" "$here/page-replay" "$new/check/"
echo "$2" >"$new/check/mode"
[ $# -lt 4 ] || cp "$4" "$new/check/list"
cp "$t/../bird-hand-over" "$new/check/hand-over"
cp "$here/wrapper.sh" "$new/opt/bird/bird-hand-over"
cat >"$new/check/begin" <<'B'
#!/usr/bin/busybox sh
/usr/bin/busybox mknod /dev/null c 1 3
/check/early-press /dev/input/event4 14000 314+315 &
exec /init "$@"
B
chmod 755 "$new/check/begin" "$new/check/early-press" "$new/check/game-start" "$new/check/page-replay" "$new/check/hand-over" "$new/opt/bird/bird-hand-over"
(cd "$new" && find check opt | LC_ALL=C sort | cpio --quiet -o -H newc -R 0:0) | gzip -9n >"$new/more"
cat "$1/bird-initramfs.cpio.gz" "$new/more" >"$out"
