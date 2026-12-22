#!/bin/bash
# Host test for bird-crashlog: classify each way the previous boot can end,
# keep unexpected endings, prune, and never free RAM records before the card
# holds them.
set -euo pipefail
here=$(cd "$(dirname "$0")/../../.." && pwd)
CC=${CC:-cc}
command -v "$CC" >/dev/null || { echo "SKIP: no $CC"; exit 77; }
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-crashlog.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
"$CC" -std=gnu11 -Os -Wall -Wextra -Werror -o "$tmp/crashlog" "$here/tools/system/bird-crashlog.c"

fresh() {
    rm -rf "$tmp/root"
    root=$tmp/root
    mkdir -p "$root/sys/fs/pstore" "$root/sys/module/ramoops" \
        "$root/sys/bus/i2c/devices/0-0034" "$root/proc/sys/kernel/random" \
        "$root/storage/bird-data/Bird"
    echo "on 0x01 off 0x08 fault 0x00" >"$root/sys/bus/i2c/devices/0-0034/power_reason"
    echo 0123abcd-0000-4000-8000-000000000001 >"$root/proc/sys/kernel/random/boot_id"
    echo "boot=LABEL=BIRD bird_release=v0.1.0-alpha.1-iabd7fa4 quiet" >"$root/proc/cmdline"
    log=$root/storage/bird-data/Bird/log
}
expect() {
    "$tmp/crashlog" "$root" >"$tmp/out"
    grep -qx "kind $1" "$log/last-restart.txt" || { cat "$log/last-restart.txt"; echo "want $1" >&2; exit 1; }
    grep -qx "pmic on 0x01 off 0x08 fault 0x00" "$log/last-restart.txt"
    grep -qx "birdOS v0.1.0-alpha.1-iabd7fa4" "$log/last-restart.txt"
    cmp -s "$tmp/out" "$log/last-restart.txt"
    [ -z "$(ls -A "$root/sys/fs/pstore")" ] || { echo "records left in RAM" >&2; exit 1; }
}
console() { printf 'Booting Linux\n%s\n' "$1" >"$root/sys/fs/pstore/console-ramoops-0"; }

fresh
printf 'Panic#1 Part1\n<0>Kernel panic - not syncing: sysrq triggered crash\n' \
    >"$root/sys/fs/pstore/dmesg-ramoops-0"
console 'sysrq: Trigger a crash'
expect kernel-panic
dir=$log/crash/0123abcd-0000-4000-8000-000000000001-kernel-panic
cmp "$dir/summary" "$log/last-restart.txt"
grep -q 'sysrq triggered crash' "$dir/dmesg-ramoops-0"
grep -q 'Trigger a crash' "$dir/console-ramoops-0"
grep -qx 'records console-ramoops-0 dmesg-ramoops-0\|records dmesg-ramoops-0 console-ramoops-0' "$dir/summary"
echo "ok - panic kept with both records"

fresh
printf 'Oops#1 Part1\n<4>Unable to handle kernel NULL pointer dereference\n' \
    >"$root/sys/fs/pstore/dmesg-ramoops-0"
expect kernel-oops
echo "ok - oops"

fresh
console 'reboot: Restarting system'
expect clean-restart
[ ! -e "$log/crash" ]
fresh
console 'reboot: Power down'
expect clean-restart
echo "ok - orderly restart and power-off keep only the summary"

fresh
console 'sysrq: Resetting'
expect sysrq-reset
[ -d "$log/crash/0123abcd-0000-4000-8000-000000000001-sysrq-reset" ]
echo "ok - sysrq reset"

fresh
console 'bird-standby: enter'
expect reset-without-notice
[ -f "$log/crash/0123abcd-0000-4000-8000-000000000001-reset-without-notice/console-ramoops-0" ]
echo "ok - reset without a kernel notice keeps the console tail"

fresh
expect no-record
grep -qx 'backend ramoops' "$log/last-restart.txt"
[ ! -e "$log/crash" ]
rmdir "$root/sys/module/ramoops"
rm "$root/sys/bus/i2c/devices/0-0034/power_reason"
"$tmp/crashlog" "$root" >/dev/null
grep -qx 'backend none' "$log/last-restart.txt"
grep -qx 'pmic unavailable' "$log/last-restart.txt"
echo "ok - power loss and a missing backend are named"

fresh
mkdir -p "$log/crash"
for i in 1 2 3 4 5 6 7 8 9; do
    mkdir "$log/crash/old-$i"
    touch -t "2026010${i}0000" "$log/crash/old-$i"
done
console 'nothing'
expect reset-without-notice
[ "$(ls "$log/crash" | wc -l | tr -d ' ')" = 8 ]
[ ! -e "$log/crash/old-1" ] && [ ! -e "$log/crash/old-2" ] && [ -d "$log/crash/old-9" ]
[ -d "$log/crash/0123abcd-0000-4000-8000-000000000001-reset-without-notice" ]
echo "ok - keeps the newest eight"

fresh
mkdir -p "$log"
: >"$log/crash"
console 'nothing'
if "$tmp/crashlog" "$root" >/dev/null 2>&1; then echo "expected failure" >&2; exit 1; fi
[ -f "$root/sys/fs/pstore/console-ramoops-0" ]
echo "ok - records stay in RAM when the card cannot take them"
