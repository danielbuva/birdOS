#!/bin/bash
# Is a file whole on the card as soon as it has been renamed into place?
#
#   check-exfat-rename.sh LINUX
#
# LINUX is a User-mode Linux program (`make ARCH=um linux`, with
# CONFIG_EXFAT_FS, CONFIG_NLS_UTF8, CONFIG_BLK_DEV_UBD and CONFIG_HOSTFS) from the kernel
# source under test. Each case publishes a file on a new image, kills the
# kernel after the directory sync, and has fsck.exfat read the image. Needs
# mkfs.exfat, fsck.exfat and a C compiler. Touches only its own temporary folder.
set -euo pipefail
linux=$(realpath "${1:?LINUX}")
here=$(dirname "$(realpath "$0")")
work=$(mktemp -d)
pid=
stop() {
    [ -z "$pid" ] || { pkill -9 -P "$pid" || :; kill -9 "$pid" || :; wait "$pid" || :; } 2>/dev/null
    pid=
}
trap 'stop; rm -rf "$work"' EXIT
mkdir -p "$work"/root/{dev,proc,tmp}
"${CC:-cc}" -static -O2 -Wall -Wextra -o "$work/root/init" "$here/check-exfat-rename.c"

bad=0
try() {
    local card=$work/card log=$work/log said=clean
    rm -f "$card"
    truncate -s 64M "$card"
    mkfs.exfat "$card" >/dev/null
    "$linux" ubdb="$card" rootfstype=hostfs rootflags="$work/root" ro init=/init \
        devtmpfs.mount=1 mem=128M con=null con0=null,fd:1 "FROM=$1" "TO=$2" ${3:+OLD=1} \
        </dev/null >"$log" 2>&1 &
    pid=$!
    for _ in $(seq 120); do
        grep -Eq 'READY|FAIL|panic' "$log" && break
        sleep .25
    done
    stop
    grep -q READY "$log" || { tail -5 "$log"; echo "no result: $1 -> $2"; exit 2; }
    fsck.exfat -n "$card" >"$log" 2>&1 || { said=$(grep -m1 ERROR "$log" || tail -1 "$log"); bad=1; }
    echo "$1 -> $2${3:+ (replaces)}: $said"
}
long=a23456789012345678901234567890123.srm
for old in "" yes; do
    try PokemonEmer.srm.tmp PokemonEmer.srm $old   # two name entries become one
    try "$long" b.srm $old                         # three become one
    try Emer.srm.tmp Emer.srm $old                 # one stays one
    try b.srm "$long" $old                         # one becomes three
done
exit $bad
