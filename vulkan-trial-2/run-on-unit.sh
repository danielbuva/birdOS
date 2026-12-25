#!/bin/sh
# Prepares all of RT64's shaders from memory on a handheld that rests at the menu.
# Writes nothing to the card. Copy this folder to /run/vulkan-trial-2, then:
#   sh /run/vulkan-trial-2/run-on-unit.sh
# The graphics chip draws nothing here: this only measures the processor.
# Remove the folder afterwards.
D=$(cd "$(dirname "$0")" && pwd)
export LD_LIBRARY_PATH=$D MESA_SHADER_CACHE_DIR=$D/cache MESA_SHADER_CACHE_MAX_SIZE=32M VK_DRIVER_FILES=$D/driver.json
printf '{"file_format_version":"1.0.1","ICD":{"api_version":"1.3.0","library_path":"%s/libvulkan_panfrost.so"}}\n' "$D" >"$D/driver.json"

battery=$(cat /sys/class/power_supply/*/capacity 2>/dev/null | head -n 1)
[ "${battery:-0}" -ge 20 ] || { echo "battery ${battery:-unknown}, needs 20"; exit 1; }
for t in /sys/class/thermal/thermal_zone*/temp; do
	[ "$(cat "$t")" -lt 75000 ] || { echo "too warm: $t"; exit 1; }
done
echo "kernel $(uname -r), battery $battery, free $(awk '/MemAvailable/ {print $2}' /proc/meminfo) kB"
echo 1000 >/proc/self/oom_score_adj	# this goes first when memory runs out

complaints() { dmesg | grep -ciE 'panfrost|gpu sched|mmu fault|Oops|Internal error'; }
chmod +x "$D/rt64-shaders"
rm -rf "$D/cache"; mkdir "$D/cache"
for run in "nothing kept" "shaders kept from the first run"; do
	echo "== $run, $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor), up to $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq) kHz"
	before=$(complaints)
	timeout -s KILL 170 "$D/rt64-shaders"
	echo "== exit $?, free $(awk '/MemAvailable/ {print $2}' /proc/meminfo) kB, kept $(du -sk "$D/cache" | cut -f 1) kB"
	[ "$(complaints)" = "$before" ] || { dmesg | tail -n 20; exit 1; }
done
rm -rf "$D/cache"
