#!/bin/bash
# Host test for bird-crashlog: classify each way the previous boot can end,
# keep unexpected endings, prune, and never free RAM records before the card
# holds them.
set -euo pipefail
here=$(cd "$(dirname "$0")/../../.." && pwd)
[ "$(uname)" = Linux ] || { echo "SKIP: needs Linux headers"; exit 77; }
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
    # sysfs reports 4096 bytes whatever the attribute holds.
    { echo "on 0x01 off 0x08 fault 0x00"; head -c 4068 /dev/zero | tr '\0' '\n'; } \
        >"$root/sys/bus/i2c/devices/0-0034/power_reason"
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
printf 'Panic#1 Part1\n<0>bird-hang: core 1 takes no interrupts, running game (77), card at rest\n<0>Kernel panic - not syncing: bird-hang: core 1 hung in a game\n' \
    >"$root/sys/fs/pstore/dmesg-ramoops-0"
expect hang
echo "ok - a restart after a hang says so"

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
rm "$log/session.txt"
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
[ ! -e "$log/crash/old-1" ] && [ ! -e "$log/crash/old-2" ] && [ -d "$log/crash/old-9" ] || false
[ -d "$log/crash/0123abcd-0000-4000-8000-000000000001-reset-without-notice" ]
echo "ok - keeps the newest eight"

fresh
mkdir -p "$log"
: >"$log/crash"
console 'nothing'
if "$tmp/crashlog" "$root" >/dev/null 2>&1; then echo "expected failure" >&2; exit 1; fi
[ -f "$root/sys/fs/pstore/console-ramoops-0" ]
echo "ok - records stay in RAM when the card cannot take them"

# The hold that starts the unit: written once, then left alone.
fresh
key=$root/sys/bus/i2c/devices/0-0034/axp20x-pek/startup
"$tmp/crashlog" "$root" >/dev/null
[ ! -e "$key" ]
mkdir "${key%/*}"
printf '1000' >"$key"
"$tmp/crashlog" "$root" >/dev/null
grep -q '^128' "$key"
echo 128 >"$key"
chmod 0444 "$key"
touch -d 2020-01-01 "$key"
"$tmp/crashlog" "$root" 2>"$tmp/err" >/dev/null
[ ! -s "$tmp/err" ] && [ "$(date -r "$key" +%Y)" = 2020 ] || false
echo "ok - the power key hold is set once"

# The loader's count of unfinished starts: cleared, and nothing beside it.
fresh
words=$root/sys/devices/platform/soc/7000000.rtc/nvmem1/nvmem
"$tmp/crashlog" "$root" >/dev/null
[ ! -e "$words" ]
mkdir -p "$root/sys/class/rtc/rtc0"
"$tmp/crashlog" "$root" 2>&1 >/dev/null | grep -q "count in the RTC"
mkdir -p "${words%/*}"
printf 'aaaabbbbccccddddeeeeffff\001FSBhhhh' >"$words"
"$tmp/crashlog" "$root" >/dev/null
[ "$(od -An -c "$words" | tr -d ' \n')" = 'aaaabbbbccccddddeeeeffff\0\0\0\0hhhh' ]
printf 'aaaabbbbccccddddeeeeffff\001xyzhhhh' >"$words"
"$tmp/crashlog" "$root" >/dev/null
[ "$(od -An -c "$words" | tr -d ' \n')" = 'aaaabbbbccccddddeeeeffff001xyzhhhh' ]
# A later kernel or tree may call the folder something else.
rm -r "$root/sys/devices/platform/soc/7000000.rtc"
words=$root/sys/devices/platform/rtc@7000000/nvmem2/nvmem
mkdir -p "${words%/*}"
ln -s ../../../devices/platform/rtc@7000000 "$root/sys/class/rtc/rtc0/device"
printf 'aaaabbbbccccddddeeeeffff\002FSBhhhh' >"$words"
"$tmp/crashlog" "$root" >/dev/null
[ "$(od -An -c "$words" | tr -d ' \n')" = 'aaaabbbbccccddddeeeeffff\0\0\0\0hhhh' ]
echo "ok - a start that came this far is not counted as unfinished"

# All starts of a card added up. Three did not finish before the second one: bird-ready
# may have cleared the count, and left what it said in /run.
fresh
mkdir -p "$root/run/bird" "$root/sys/devices/platform/soc/7000000.rtc/nvmem0"
words=$root/sys/devices/platform/soc/7000000.rtc/nvmem0/nvmem
start() { # COUNT FRAME INPUT, WANT-STARTS, WANT-MENU
    printf 'aaaabbbbccccddddeeeeffff\'"$1"'FSBhhhh' >"$words"
    printf 'direct launcher start boot_ms=300\ninput /dev/input/event3 name=pad map=x ready_boot_ms=%s\nfirst_frame_visible boot_ms=%s input_ready=1 render=full\n' \
        "$3" "$2" >"$root/run/bird/initramfs-launcher.log"
    rm -f "$log/session.txt"
    "$tmp/crashlog" "$root" >/dev/null
    grep -qx "$4" "$log/last-restart.txt" && grep -qx "$5" "$log/last-restart.txt" || {
        cat "$log/last-restart.txt"; echo "want $4, $5" >&2; exit 1; }
}
start 001 470 460 'starts 1 unfinished 0 row 0' 'menu-ms 470 470 470 1'
[ ! -e "$root/run/bird/unfinished" ]
# The upper half of the count marks how far a read came.
start 044 480 610 'starts 5 unfinished 3 row 3' 'menu-ms 470 610 1080 2'
[ "$(cat "$root/run/bird/unfinished")" = 3 ]
rm "$root/run/bird/unfinished"
echo 1 >"$root/run/bird/unfinished"
start 000 450 440 'starts 7 unfinished 4 row 3' 'menu-ms 450 610 1530 3'
rm "$root/run/bird/unfinished"
# Straight into a game: a start, but no menu to time.
start 001 '' 440 'starts 8 unfinished 4 row 3' 'menu-ms 450 610 1530 3'
# Run twice in one start, it counts once.
"$tmp/crashlog" "$root" | grep -qx 'already recorded'
grep -qx 'starts 8 unfinished 4 row 3' "$log/last-restart.txt"
echo "ok - starts, those that did not finish and the menu's times add up"

# The note on the card, for units whose RAM does not survive a restart.
old=99999999-0000-4000-8000-00000000000a
new=0123abcd-0000-4000-8000-000000000001
note() { mkdir -p "$log"; printf '%-127s\n' "$1 $old v0.1.0-alpha.1-i1111111" >"$log/session.txt"; }
fresh
expect no-record
grep -qx 'before unknown' "$log/last-restart.txt"
[ "$(wc -c <"$log/session.txt" | tr -d ' ')" = 128 ]
grep -q "^running $new v0.1.0-alpha.1-iabd7fa4 *$" "$log/session.txt"
cp "$log/last-restart.txt" "$tmp/first"
"$tmp/crashlog" "$root" | grep -qx 'already recorded'
cmp "$tmp/first" "$log/last-restart.txt"
echo "ok - the first start leaves a note and a second run changes nothing"

fresh
note 'clean  '
expect clean-restart
[ ! -e "$log/crash" ]
grep -q "^running $new " "$log/session.txt"
fresh
note running
expect ended-without-shutdown
grep -qx "before running $old v0.1.0-alpha.1-i1111111" "$log/last-restart.txt"
cmp "$log/crash/$new-ended-without-shutdown/summary" "$log/last-restart.txt"
echo "ok - the note tells an orderly ending from any other without RAM"

fresh
note running
console 'reboot: Restarting system'
expect clean-restart
fresh
note 'clean  '
printf '<0>Kernel panic - not syncing: late\n' >"$root/sys/fs/pstore/dmesg-ramoops-0"
expect kernel-panic
fresh
note 'clean  '
echo 'Internal error: Oops: 96000004' >"$log/kernel-oops.txt"
expect kernel-oops
grep -q 'Internal error' "$log/crash/$new-kernel-oops/kernel-messages"
[ ! -e "$log/kernel-oops.txt" ]
echo "ok - RAM records win and saved oops messages are kept once"

# Every RAM record against every note. An unreadable record is no evidence.
dead() { # record name, way it is unreadable
    record=$root/sys/fs/pstore/$1
    case $2 in
        random) head -c 32768 /dev/urandom >"$record" ;;
        zeros) head -c 32768 /dev/zero >"$record" ;;
        empty) : >"$record" ;;
        ecc) printf '[    1.0] bird-standby: enter\n\nECC: 41 Corrected bytes, 7 unrecoverable blocks\n' >"$record" ;;
        packed) record=$record.enc.z; echo 'looks like text' >"$record" ;;
    esac
}
for state in 'clean  ' running none; do
    for ram in none ended sysrq silent panic oops \
        console:random console:zeros console:empty console:ecc \
        dmesg:random dmesg:zeros dmesg:ecc dmesg:packed panic+console; do
        fresh
        [ "$state" = none ] || note "$state"
        case $state in clean*) want=clean-restart ;; running) want=ended-without-shutdown ;; *) want=unknown ;; esac
        case $ram in
            none) [ "$state" != none ] || want=no-record ;;
            ended) console 'reboot: Power down'; want=clean-restart ;;
            sysrq) console 'sysrq: Resetting'; want=sysrq-reset ;;
            silent) console 'bird-standby: enter'
                case $state in clean*) ;; *) want=reset-without-notice ;; esac ;;
            panic) echo 'Kernel panic - not syncing: x' >"$root/sys/fs/pstore/dmesg-ramoops-0"; want=kernel-panic ;;
            oops) echo 'Unable to handle kernel paging request' >"$root/sys/fs/pstore/dmesg-ramoops-0"; want=kernel-oops ;;
            panic+console) dead console-ramoops-0 random
                printf 'Kernel panic - not syncing: x\n\nECC: 9 Corrected bytes, 1 unrecoverable blocks\n' \
                    >"$root/sys/fs/pstore/dmesg-ramoops-0"; want=kernel-panic ;;
            *) dead "${ram%%:*}-ramoops-0" "${ram#*:}" ;;
        esac
        expect "$want" || { echo "note '$state', RAM $ram" >&2; exit 1; }
        case $ram in
            *:*) grep -q "^records ${ram%%:*}-ramoops-0.* (unreadable)$" "$log/last-restart.txt" ;;
            panic+console) grep -q 'console-ramoops-0 (unreadable)' "$log/last-restart.txt"
                [ -f "$log/crash/$new-kernel-panic/dmesg-ramoops-0" ] ;;
            *) ! grep -q unreadable "$log/last-restart.txt" ;;
        esac
        case $ram in *:*|panic+console)
            [ -z "$(find "$log" -path '*crash/*' -name "$([ "$ram" = panic+console ] && echo console || echo "${ram%%:*}")-*")" ] ;;
        esac
    done
done
fresh
printf 'reboot: Restarting system\n\nECC: 3 Corrected bytes, 1 unrecoverable blocks\n' >"$root/sys/fs/pstore/console-ramoops-0"
expect clean-restart
fresh
note running
printf '[    1.0] last line\n\nECC: 3 Corrected bytes, 0 unrecoverable blocks\n' >"$root/sys/fs/pstore/console-ramoops-0"
expect reset-without-notice
echo "ok - each note with each RAM record, and unreadable records are no evidence"

fresh
mkdir -p "$log"
echo garbage >"$log/session.txt"
expect no-record
grep -q "^running $new " "$log/session.txt"
fresh
note running
: >"$log/crash"
cp "$log/session.txt" "$tmp/note"
if "$tmp/crashlog" "$root" >/dev/null 2>&1; then echo "expected failure" >&2; exit 1; fi
cmp "$tmp/note" "$log/session.txt"
echo "ok - a damaged note is replaced and an unreported one stays"

# A card that takes nothing without a word is said once a start, in the menu and before the next
# game (bird-refuses.h). The note of a healthy card reads back. An error says nothing here: the
# card may be full or its file system damaged, and a write it refused is counted by the kernel.
cat >"$tmp/card.h" <<'EOF'
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/statvfs.h>
#include <unistd.h>
static int is(const char *how) { return !strcmp(getenv("CARD") ? getenv("CARD") : "", how); }
static int bad_fsync(int fd)
{
    errno = is("full") ? ENOSPC : is("read-only") ? EROFS : EIO;
    return is("full") || is("read-only") || is("error") ? -1 : fsync(fd);
}
static ssize_t old_data(int fd, void *to, size_t size, off_t at)
{
    ssize_t n = pread(fd, to, size, at);
    if (is("silent") && n > 20) ((char *)to)[20] ^= 1;
    return n;
}
static int bad_volume(const char *path, struct statvfs *fs)
{
    if (is("no map")) { errno = EIO; return -1; }
    int result = statvfs(path, fs);
    fs->f_flag = is("closed") || is("worn") ? ST_RDONLY : 0;
    return result;
}
#define fsync bad_fsync
#define pread old_data
#define statvfs(path, fs) bad_volume(path, fs)
#undef O_DIRECT
#define O_DIRECT 0
EOF
"$CC" -std=gnu11 -Os -Wall -Wextra -Werror -include "$tmp/card.h" -DBIRD_NOTICE_FILE="\"$tmp/notice\"" \
    -DCARD_REFUSES="\"$tmp/refuses\"" -o "$tmp/badcard" "$here/tools/system/bird-crashlog.c"
NOTICE=$tmp/notice REFUSES=$tmp/refuses
export CARD
errors=$root/sys/block/mmcblk0/write_errors
for CARD in good full read-only error silent closed 'no map' worn; do
    for before in "" "running 11111111-2222-3333-4444-555555555555 v0"; do
        fresh
        mkdir -p "$log"
        [ -z "$before" ] || note running
        rm -f "$NOTICE" "$REFUSES" "$errors"
        mkdir -p "${errors%/*}"
        case $CARD in worn) echo 12 >"$errors" ;; closed) echo 0 >"$errors" ;; esac
        "$tmp/badcard" "$root" >/dev/null 2>"$tmp/err" || [ "$CARD" != good ]
        case $CARD in
            good|full|read-only|error) [ ! -e "$NOTICE" ] && [ ! -e "$REFUSES" ] || { echo "$CARD: a notice" >&2; exit 1; } ;;
            *) [ "$(cat "$NOTICE")" = "warning 10000 saves-may-be-lost" ] && [ -e "$REFUSES" ] || { echo "$CARD: no notice" >&2; exit 1; }
                case $CARD in closed|'no map') why=files ;; *) why= ;; esac
                [ "$(cat "$REFUSES")" = "$why" ] || { echo "$CARD: the wrong advice" >&2; exit 1; }
                rm "$NOTICE"
                "$tmp/badcard" refused
                [ ! -e "$NOTICE" ] && [ ! -s "$REFUSES" ] || false ;;    # now it is the card
        esac
    done
done
rm "$REFUSES"
"$tmp/badcard" refused
[ "$(cat "$NOTICE")" = "warning 10000 saves-may-be-lost" ]
echo "ok - a card that drops what is written and a closed BIRD-DATA are said once, a good card with damaged files is told apart, and an error is no such card"
