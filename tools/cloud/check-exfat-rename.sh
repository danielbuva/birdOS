#!/bin/bash
# Is a file whole on the card as soon as it has been renamed into place?
#
#   check-exfat-rename.sh LINUX
#
# LINUX is a User-mode Linux program (`make ARCH=um linux`, with
# CONFIG_EXFAT_FS, CONFIG_NLS_UTF8, CONFIG_BLK_DEV_UBD and CONFIG_HOSTFS) from the kernel
# source under test. Existing rename cases publish a file on a new image,
# stop the kernel after the directory sync, and have fsck.exfat read the
# image. The ordinary lifecycle case unmounts normally. Needs mkfs.exfat,
# fsck.exfat and a C compiler. Touches only its own temporary folder.
set -euo pipefail

terminal_seen() {
    awk '{ sub(/\r$/, ""); if ($0 == "BIRD_EXFAT_READY" ||
        $0 ~ /^BIRD_EXFAT_FAIL( |$)/ || $0 ~ /[Kk]ernel panic|(^|[[:space:]])[Pp]anic:/) found=1 }
        END { exit !found }' "$1"
}
terminal_ready() {
    awk '{ sub(/\r$/, ""); if ($0 == "BIRD_EXFAT_READY") ready++;
        if ($0 ~ /^BIRD_EXFAT_FAIL( |$)/ || $0 ~ /[Kk]ernel panic|(^|[[:space:]])[Pp]anic:/) failed=1 }
        END { exit !(ready == 1 && !failed) }' "$1"
}
# The marker rules can be host-tested without launching a guest.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return 0; fi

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
"${CC:-cc}" -static -O2 -Wall -Wextra -Werror -o "$work/root/init" "$here/check-exfat-rename.c"

bad=0
passed=0
cases=0
try() {
    local card=$work/card log=$work/log label=$1 said=clean
    shift
    rm -f "$card"
    truncate -s 64M "$card"
    mkfs.exfat "$card" >/dev/null
    if ! fsck.exfat -n "$card" >"$work/baseline" 2>&1; then
        echo "fresh baseline filesystem check failed"
        exit 2
    fi
    "$linux" ubdb="$card" rootfstype=hostfs rootflags="$work/root" ro init=/init \
        devtmpfs.mount=1 mem=128M con=null con0=null,fd:1 "$@" \
        </dev/null >"$log" 2>&1 &
    pid=$!
    for _ in $(seq 120); do
        terminal_seen "$log" && break
        sleep .25
    done
    stop
    if ! terminal_ready "$log"; then
        echo "$label: no unique clean guest success"
        exit 2
    fi
    cases=$((cases + 1))
    if fsck.exfat -n "$card" >"$work/fsck" 2>&1; then
        passed=$((passed + 1))
    else
        said="filesystem check failed"
        bad=1
    fi
    echo "$label: $said"
}

rename_case() {
    local from=$1 to=$2 old=$3
    if [ -n "$old" ]; then
        try "rename (replaces)" "FROM=$from" "TO=$to" OLD=1
    else
        try "rename" "FROM=$from" "TO=$to"
    fi
}
long=a23456789012345678901234567890123.srm
for old in "" yes; do
    rename_case PokemonEmer.srm.tmp PokemonEmer.srm "$old"
    rename_case "$long" b.srm "$old"
    rename_case Emer.srm.tmp Emer.srm "$old"
    rename_case b.srm "$long" "$old"
done
try "ordinary lifecycle" NORMAL=1
echo "Strict read-only filesystem checks: $passed/$cases"
exit "$bad"
