#!/bin/sh
# Say which hardware a running handheld has, under Anbernic's system or birdOS.
#
#     ssh root@ADDRESS 'sh -s' <tools/device/read-unit.sh >unit.txt
#
# Reads only: it writes no file and no register, and switches no pin, so nothing is left
# behind. Serial numbers, addresses and network names are left out. What one system lacks
# it skips. The memory straps and the screen's ID are strap.py's and bird-rescue's.

part() { printf '\n== %s ==\n' "$1"; }
show() {
    for file do
        [ -f "$file" ] && [ -r "$file" ] || continue
        printf '%s: ' "$file"
        tr '\0' ' ' <"$file" 2>/dev/null | head -c 4096 | tr '\n' '|'
        echo
    done
}
hide() { sed -E 's/((snum|serial[a-z]*|mac[a-z_]*|[a-z_]*mac|chipid|uid|[a-z_]*addr[a-z]*)=)[^ |]*/\1.../Ig; s/([0-9a-f]{2}:){5}[0-9a-f]{2}/.../Ig'; }

{
part "System"
uname -a
show /etc/os-release /proc/cmdline /proc/device-tree/model /proc/device-tree/compatible /proc/device-tree/rocknix-dt-id
show /proc/device-tree/soc*/lcd0*/lcd_driver_name /proc/device-tree/lcd0*/lcd_driver_name
part "Memory"
grep -E 'MemTotal|MemFree|MemAvailable|SwapTotal' /proc/meminfo
# The memory's rail: 1.2 V is LPDDR3, 1.1 V LPDDR4.
for rail in /sys/class/regulator/regulator.*; do
    [ -r "$rail/name" ] && [ -r "$rail/microvolts" ] && echo "$(cat "$rail/name") $(cat "$rail/microvolts")"
done
# PE6 tells the screen and PE7 the lid. PE11 is "adc-en" in Anbernic's trees. The memory
# straps are on port H. Port A and PE0, PE3 are buttons: their pulls, 2 bits each, 1 is up.
part "Pins (settings, level, pulls)"
read_word() {
    if command -v devmem >/dev/null 2>&1; then devmem "$1" 32
    elif command -v busybox >/dev/null 2>&1 && busybox devmem 2>&1 | grep -qi usage; then busybox devmem "$1" 32
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c 'import mmap,os,struct,sys
a=int(sys.argv[1],16); f=os.open("/dev/mem",os.O_RDONLY|os.O_SYNC)
m=mmap.mmap(f,4096,mmap.MAP_SHARED,mmap.PROT_READ,offset=a&~4095)
print("0x%08X"%struct.unpack_from("<I",m,a&4095))' "$1"
    else echo "no way to read it"; fi 2>&1 | tail -1
}
if [ -c /dev/mem ]; then
    for word in "PA settings0 0x0300B000" "PA settings1 0x0300B004" "PA level 0x0300B010" "PA pulls 0x0300B01C" \
        "PE settings0 0x0300B090" "PE settings1 0x0300B094" "PE level 0x0300B0A0" "PE pulls0 0x0300B0AC" "PE pulls1 0x0300B0B0" \
        "PH settings0 0x0300B0FC" "PH settings1 0x0300B100" "PH level 0x0300B10C" "PH pulls 0x0300B118"; do
        echo "${word% *} $(read_word "${word##* }")"
    done
else echo "no /dev/mem"; fi
part "Screen and light"
for connector in /sys/class/drm/card*-*; do show "$connector/status" "$connector/modes"; done
show /sys/class/graphics/fb0/modes /sys/class/graphics/fb0/virtual_size /sys/class/disp/disp/attr/sys
for light in /sys/class/backlight/* /sys/class/leds/*; do show "$light/brightness" "$light/max_brightness" "$light/trigger"; done
part "Buttons, sticks, lid"
cat /proc/bus/input/devices 2>/dev/null
for adc in /sys/bus/iio/devices/iio:device*; do
    show "$adc/name"
    for _ in 1 2 3 4 5 6 7 8; do show "$adc"/in_voltage*_raw; done
done
part "Sound"
cat /proc/asound/cards /proc/asound/pcm 2>/dev/null
part "Battery and charging"
for supply in /sys/class/power_supply/*; do show "$supply/uevent"; done
part "Cards and radio"
for card in /sys/bus/mmc/devices/* /sys/bus/sdio/devices/*; do show "$card/type" "$card/name" "$card/vendor" "$card/device"; done
grep -E 'mmcblk[0-9]+$' /proc/partitions
ls /sys/class/net /sys/class/bluetooth 2>/dev/null
part "Heat and speed"
for zone in /sys/class/thermal/thermal_zone*; do show "$zone/type" "$zone/temp"; done
show /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_frequencies /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
part "Interrupts and drivers"
cat /proc/interrupts
cut -d' ' -f1 /proc/modules | tr '\n' ' '
echo
} 2>/dev/null | hide
