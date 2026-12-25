#!/bin/sh
# Runs the Vulkan checks from memory on a handheld that rests at the menu.
# Writes nothing to the card. Copy this folder to /run/vulkan-trial, then:
#   sh /run/vulkan-trial/run-on-unit.sh
# Stops at the first check that hangs or that the graphics driver complains
# about. Remove the folder afterwards.
D=$(cd "$(dirname "$0")" && pwd)
export LD_LIBRARY_PATH=$D MESA_SHADER_CACHE_DISABLE=1 VK_DRIVER_FILES=$D/driver.json
printf '{"file_format_version":"1.0.1","ICD":{"api_version":"1.3.0","library_path":"%s/libvulkan_panfrost.so"}}\n' "$D" >"$D/driver.json"

battery=$(cat /sys/class/power_supply/*/capacity 2>/dev/null | head -n 1)
[ "${battery:-0}" -ge 20 ] || { echo "battery ${battery:-unknown}, needs 20"; exit 1; }
for t in /sys/class/thermal/thermal_zone*/temp; do
	[ "$(cat "$t")" -lt 75000 ] || { echo "too warm: $t"; exit 1; }
done
echo "kernel $(uname -r), battery $battery, free $(awk '/MemAvailable/ {print $2}' /proc/meminfo) kB"
echo 1000 >/proc/self/oom_score_adj	# this goes first when memory runs out

complaints() { dmesg | grep -ciE 'panfrost|gpu sched|mmu fault|Oops|Internal error'; }
one() {	# NAME DEBUG LAST
	echo "== $1"
	before=$(complaints)
	PANVK_DEBUG=$2 timeout -s KILL 40 "$D/try" "$3"
	r=$?
	after=$(complaints)
	echo "== $1: exit $r, free $(awk '/MemAvailable/ {print $2}' /proc/meminfo) kB"
	if [ "$after" != "$before" ]; then
		dmesg | grep -iE 'panfrost|gpu sched|mmu fault|Oops|Internal error' | tail -n 20
		exit 1
	fi
	[ $r -lt 2 ] || exit 1
}
for last in 1 2 3 4 5; do one "checks 1 to $last" "" $last; done
one "everything" "" 6
one "everything, copies by the graphics chip" copy_desc_jobs 6
