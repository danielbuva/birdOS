#!/bin/bash
# Host test for Tools > Problem report (bird-crashlog report, bird-report.h):
# one file with the build, the console, birdOS's settings and the logs, none of
# the private things planted in its sources, and never one report over another.
set -euo pipefail
here=$(cd "$(dirname "$0")/../../.." && pwd)
[ "$(uname)" = Linux ] || { echo "SKIP: needs Linux headers"; exit 77; }
CC=${CC:-cc}
command -v "$CC" >/dev/null || { echo "SKIP: no $CC"; exit 77; }
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-report.XXXXXX")
trap 'chmod -R u+w "$tmp" 2>/dev/null; rm -rf "$tmp"' EXIT

"$CC" -std=gnu11 -Os -Wall -Wextra -Werror -o "$tmp/redact" "$here/kernel/rocknix/tests/bird-report-host.c"
"$tmp/redact"
"$CC" -std=gnu11 -Os -Wall -Wextra -Werror -o "$tmp/crashlog" "$here/tools/system/bird-crashlog.c"

root=$tmp/root
data=$root/storage/bird-data
release=v0.1.0-alpha.1-iabd7fa4
mkdir -p "$root/proc/device-tree" "$root/sys/block/mmcblk0/device" \
    "$root/sys/class/power_supply/axp717-battery" "$root/sys/class/power_supply/usb" \
    "$root/sys/class/thermal/thermal_zone0" "$root/storage/.config/system/configs" \
    "$data/Bird/state" "$data/Bird/runtime/$release/packs" \
    "$data/Bird/log/crash/0123abcd-0000-4000-8000-000000000001-ended-without-shutdown" \
    "$data/Bird/log/crash/0123abcd-0000-4000-8000-000000000002-kernel-panic"

echo "boot=LABEL=BIRD root=PARTUUID=5eed1234-02 bird_release=$release androidboot.serialno=SN998877 quiet" \
    >"$root/proc/cmdline"
printf 'Anbernic RG34XX SP\0' >"$root/proc/device-tree/model"
printf 'MemTotal:        2031616 kB\nMemFree: 1 kB\n' >"$root/proc/meminfo"
echo "4321.98 1234.00" >"$root/proc/uptime"
echo 249737216 >"$root/sys/block/mmcblk0/size"
echo 0x000003 >"$root/sys/block/mmcblk0/device/manfid"
echo 0x5344 >"$root/sys/block/mmcblk0/device/oemid"
echo SN128 >"$root/sys/block/mmcblk0/device/name"
echo 0xcafe4242 >"$root/sys/block/mmcblk0/device/serial"
echo 035344534e313238cafe4242aa0123 >"$root/sys/block/mmcblk0/device/cid"
echo Battery >"$root/sys/class/power_supply/axp717-battery/type"
echo 76 >"$root/sys/class/power_supply/axp717-battery/capacity"
echo Discharging >"$root/sys/class/power_supply/axp717-battery/status"
echo USB >"$root/sys/class/power_supply/usb/type"
echo 45200 >"$root/sys/class/thermal/thermal_zone0/temp"

printf 'B1\x55\x01' >"$data/Bird/state/battery-policy"
printf 'D10' >"$data/Bird/state/menu-dim"
echo saver >"$data/Bird/state/power-mode"
echo bird-saves-v1 >"$data/Bird/state/save-profile"
printf '/storage/roms/gba/Favorite Secret Game.gba\n' >"$data/Bird/state/favorites.txt"
cat >"$root/storage/.config/system/configs/system.cfg" <<'EOF'
wifi.enabled=1
wifi.ssid=PlantedHomeNetwork
wifi.key=PlantedWifiPassword
global.retroachievements.username=PlantedCheevosUser
controllers.bluetooth.enabled=1
EOF
: >"$data/Bird/runtime/$release/packs/psp.birdpack"
: >"$data/Bird/runtime/$release/packs/books.birdpack"

cat >"$data/Bird/log/last-restart.txt" <<EOF
birdOS $release
kind kernel-panic
boot 0123abcd-0000-4000-8000-000000000002
starts 214 unfinished 3 row 1
menu-ms 470 610 101280 211
EOF
mkdir -p "$root/dev" "$root/proc/device-tree/chosen" "$root/sys/bus/spi/devices/spi0.0/of_node"
printf 'bird-boot 1\0' >"$root/proc/device-tree/chosen/bird,boot-loader"
printf 'anbernic,rg34xx-sp-panel\0panel-mipi\0' >"$root/sys/bus/spi/devices/spi0.0/of_node/compatible"
head -c 1000000 /dev/zero >"$root/dev/mmcblk0"
older=$data/Bird/log/crash/0123abcd-0000-4000-8000-000000000001-ended-without-shutdown
newer=$data/Bird/log/crash/0123abcd-0000-4000-8000-000000000002-kernel-panic
echo "kind ended-without-shutdown" >"$older/summary"
echo "kind kernel-panic" >"$newer/summary"
cat >"$newer/dmesg-ramoops-0" <<'EOF'
Panic#1 Part1
<6>[   20.1] wlan0: authenticate with 3c:84:6a:12:34:56
<6>[   21.0] usb 1-1: SerialNumber: PLANTEDUSBSERIAL
<0>[   22.0] Kernel panic - not syncing: Planted crash
EOF
touch -d '2026-12-20 10:00' "$older"
touch -d '2026-12-21 10:00' "$newer"

{
    printf '<6>[    0.000000] Kernel command line: root=PARTUUID=5eed1234-02 bird_release=%s androidboot.serialno=SN998877\n' "$release"
    printf '<6>[   30.000000] wlan0: Connected to SSID "PlantedHomeNetwork" rssi -40\n'
    printf '<6>[   31.000000] wlan0: got 192.168.1.77\n'
    printf '<6>[   32.000000] input: 8BitDo on E4:17:D8:AA:BB:CC\n'
    printf '<3>[   40.000000] mali: planted kernel error\n'
} >"$root/proc/kmsg-all"
cat >"$data/Bird/log/stock-root-supervisor.log" <<'EOF'
bird launch path=/storage/bird-data/ROMS/gba/Planted Game Name (USA).gba core=mgba
bird content result=139 class=crash uptime=55.1
EOF

begins="Version $release
Loader unknown, started by bird-boot
Card SanDisk SN128, 128 GB
Memory 1984 MB, first screen
Starts 214, not finished 3, in a row 1
Menu after 0.48 s, fastest 0.47, slowest 0.61
Last ending kernel-panic"
out=$("$tmp/crashlog" report "$root")
[ "$out" = "Bird/reports/report-01.txt
$begins" ] || { echo "printed $out" >&2; exit 1; }
report=$data/Bird/reports/report-01.txt
[ -f "$report" ] && [ ! -e "$data/Bird/reports/report.tmp" ] || false

want() { grep -qxF -- "$1" "$report" || { cat "$report"; echo "missing: $1" >&2; exit 1; }; }
# What the screen shows is what the file begins with, and it fits the screen.
[ "$(sed -n '4,10p' "$report")" = "$begins" ]
[ -z "$(printf '%s\n' "$begins" | awk 'length > 52')" ]
want "build $release"
want "model Anbernic RG34XX SP"
want "memory 1984 MiB"
want "card mmcblk0 127.9 GB maker 0x000003 oem 0x5344 name SN128"
want "battery 76% Discharging"
want "cpu 45.2 C"
want "uptime 4321 s"
want "charge limit 85%, USB passthrough on"
want "menu dimming off"
want "power mode saver"
want "save folders Saves and States (bird-saves-v1)"
want "bluetooth on"
want "kind kernel-panic"
want "-- 0123abcd-0000-4000-8000-000000000002-kernel-panic --"
want "<0>[   22.0] Kernel panic - not syncing: Planted crash"
want "<3>[   40.000000] mali: planted kernel error"
want "bird launch path=/storage/bird-data/ROMS/gba/<private>.gba core=mgba"
want "bird content result=139 class=crash uptime=55.1"
grep -Eqx 'packs (books psp|psp books)' "$report"
# The menu's log is the one supervisor.sh writes.
grep -qF 'LOG=$LOG_DIR/stock-root-supervisor.log' "$here/kernel/rocknix/stock-root/supervisor.sh"
grep -qF 'exec >>"$LOG" 2>&1' "$here/kernel/rocknix/stock-root/supervisor.sh"
# The newest crash comes first.
[ "$(grep -n -- '-- 0123abcd' "$report" | head -1 | grep -c 000000000002)" = 1 ]
echo "ok - report holds build, console, settings and logs"

for secret in PlantedHomeNetwork PlantedWifiPassword PlantedCheevosUser \
    'Planted Game Name' 'Favorite Secret Game' PLANTEDUSBSERIAL SN998877 5eed1234 \
    cafe4242 3c:84:6a E4:17:D8 192.168.1.77; do
    if grep -qiF -- "$secret" "$report"; then
        grep -niF -- "$secret" "$report" >&2
        echo "leaked: $secret" >&2
        exit 1
    fi
done
echo "ok - nothing private in the report"

# A second report gets the next number; the first stays byte for byte.
cp "$report" "$tmp/first"
[ "$("$tmp/crashlog" report "$root" | head -1)" = Bird/reports/report-02.txt ]
cmp "$tmp/first" "$report"
# A file with a later number is never replaced either.
echo keep >"$data/Bird/reports/report-07.txt"
[ "$("$tmp/crashlog" report "$root" | head -1)" = Bird/reports/report-08.txt ]
[ "$(cat "$data/Bird/reports/report-07.txt")" = keep ]
echo "ok - reports are numbered and never replaced"

# Missing sources: still a report, with defaults.
rm -rf "$data/Bird/state" "$data/Bird/log" "$root/proc/kmsg-all" \
    "$root/storage/.config" "$data/Bird/runtime" "$data/Bird/reports"
[ "$("$tmp/crashlog" report "$root" | head -1)" = Bird/reports/report-01.txt ]
report=$data/Bird/reports/report-01.txt
want "charge limit 80% (default), USB passthrough off"
want "menu dimming on (default)"
want "power mode balanced (default)"
want "save folders next to the games (legacy)"
want "bluetooth off"
want "packs none"
echo "ok - a fresh card still gets a report"

# A card that can't take the file: no output, a failure, nothing half-written.
mv "$data/Bird/reports" "$tmp/reports"
: >"$data/Bird/reports"
if "$tmp/crashlog" report "$root" >"$tmp/out" 2>/dev/null; then
    echo "report without a folder succeeded" >&2
    exit 1
fi
[ ! -s "$tmp/out" ] && [ ! -s "$data/Bird/reports" ] || false
rm "$data/Bird/reports"
mv "$tmp/reports" "$data/Bird/reports"
echo "ok - a folder that can't be made fails cleanly"
if [ "$(id -u)" != 0 ]; then
    chmod a-w "$data/Bird/reports"
    if "$tmp/crashlog" report "$root" >"$tmp/out" 2>/dev/null; then
        echo "report on a read-only folder succeeded" >&2
        exit 1
    fi
    [ ! -s "$tmp/out" ]
    chmod u+w "$data/Bird/reports"
    [ "$(ls "$data/Bird/reports")" = report-01.txt ]
    echo "ok - a read-only card fails cleanly"
else
    echo "skip - read-only folder check needs a non-root user"
fi

# A full card: the write fails, and nothing half-written stays behind.
for ((i = 0; i < 200; i++)); do echo "<6>[   $i.0] filler line for a report over one block"; done \
    >"$root/proc/kmsg-all"
if (ulimit -f 1; trap '' XFSZ; "$tmp/crashlog" report "$root" >"$tmp/out" 2>/dev/null); then
    echo "report without room succeeded" >&2
    exit 1
fi
[ ! -s "$tmp/out" ] && [ "$(ls "$data/Bird/reports")" = report-01.txt ] || false
echo "ok - a full card fails cleanly"

# The loader on the card, by its checksum over the bytes 8 KiB into it. Ours are the updater's.
python3 -B - "$here" <<'EOF'
import pathlib, re, sys
here = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(here / "kernel/rocknix/provision"))
from offline import LOADERS
ours = re.findall(r'\{ (\d+), "([0-9a-f]{64})" \}', (here / "tools/system/bird-loaders.h").read_text())
assert {sum: int(size) for size, sum in ours} == LOADERS, "bird-loaders.h is not offline.py's LOADERS"
sizes = [int(size) for size, sum in ours]
assert sizes == sorted(sizes), "each length once in a row, or the card is read again"
EOF
mkdir "$tmp/loader"
sum=$(head -c 5000 /dev/zero | tr '\0' x | sha256sum | cut -d ' ' -f 1)
printf 'static const struct { unsigned bytes; const char *sum; } loaders[] = { { 4000, "%064d" }, { 5000, "%s" } };\n' \
    0 "$sum" >"$tmp/loader/bird-loaders.h"
cp "$here/tools/system/"{bird-crashlog.c,bird-refuses.h,bird-report.h,bird-room.h,bird-unfinished.h} "$tmp/loader/"
"$CC" -std=gnu11 -Os -Wall -Wextra -Werror -I"$here/launcher" -o "$tmp/crashlog-loader" "$tmp/loader/bird-crashlog.c"
{ head -c 8192 /dev/zero; head -c 5000 /dev/zero | tr '\0' x; head -c 9000 /dev/urandom; } >"$root/dev/mmcblk0"
"$tmp/crashlog-loader" report "$root" | grep -qx "Loader ${sum:0:8}, started by bird-boot"
echo "ok - the loader on the card has a name"

# The panel name in the report belongs to the board the program was built for.
check_panel() {
    local device=$1 pair out
    shift
    "$CC" -std=gnu11 -Os -Wall -Wextra -Werror \
        -DBIRD_CONTRACT_HEADER="\"$here/devices/$device/bird-device-contract.h\"" \
        -o "$tmp/crashlog-$device" "$here/tools/system/bird-crashlog.c"
    for pair in "$@"; do
        printf 'anbernic,%s\0panel-mipi-dpi-spi\0' "${pair%:*}" >"$root/sys/bus/spi/devices/spi0.0/of_node/compatible"
        out=$("$tmp/crashlog-$device" report "$root")
        grep -qx "Memory 1984 MB, ${pair#*:} screen" <<<"$out"
        # A centred notice has 624 pixels, 52 letters at 12 pixels each.
        awk 'length > 52 { exit 1 }' <<<"$out"
    done
}
check_panel rg35xxsp rg35xx-plus-panel:first rg35xx-sp-v2-panel:second rg34xx-sp-panel:unknown
check_panel rg35xxh rg35xx-plus-panel:first rg35xx-plus-rev6-panel:second rg35xx-sp-v2-panel:unknown
echo "ok - the panel revision matches the selected handheld and the notice fits"
