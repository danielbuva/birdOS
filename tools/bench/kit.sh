#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Read a running system and press its buttons, the same way on every system
# we benchmark. Plain sh with head, awk, df and cat: nothing to build or install.
#
#   kit.sh info                     kernel, system name, cards, input devices
#   kit.sh mem                      memory in use, and the biggest processes
#   kit.sh storage [dir...]         size and use of each mounted card directory
#   kit.sh watch SECONDS            clocks, temperature and processor use, 1/s
#   kit.sh press DEV CODE [MS]      press a key (evdev code) for MS, default 80
#   kit.sh script DEV FILE          lines of "wait MS", "tap CODE", "down CODE",
#                                   "up CODE"; prints /proc/uptime at each press
set -eu
PROC=${KIT_PROC:-/proc}
SYS=${KIT_SYS:-/sys}

now() { read -r up _ < "$PROC/uptime"; echo "$up"; }
pause() { sleep "$(awk -v ms="$1" 'BEGIN { printf "%.3f", ms / 1000 }')"; }

# struct input_event starts with two longs of the writing program's own width.
time_bytes() {
	if [ -n "${KIT_BITS:-}" ]; then bits=$KIT_BITS
	else bits=$(head -c 5 "$PROC/self/exe" | od -An -tu1 | awk '{ print ($5 == 1) ? 32 : 64 }')
	fi
	[ "$bits" = 32 ] && echo 8 || echo 16
}

byte() { printf "\\$(printf %03o "$1")"; }
le16() { byte $(($1 & 255)); byte $(($1 >> 8 & 255)); }
event() { # type code value(0 or 1)
	head -c "$TIME_BYTES" /dev/zero
	le16 "$1"; le16 "$2"; le16 "$3"; le16 0
}
key() { # dev code value: the key and its report in one write
	t=${TMPDIR:-/tmp}/kit.$$
	{ event 1 "$2" "$3"; event 0 0 0; } > "$t"
	cat "$t" >> "$1"
	rm -f "$t"
}

cmd=${1:-info}
[ $# -gt 0 ] && shift
case $cmd in
info)
	cat "$PROC/version"
	grep -E '^(PRETTY_NAME|NAME|VERSION)=' /etc/os-release 2>/dev/null || true
	echo "-- cards"
	grep -E 'mmcblk' "$PROC/partitions" || true
	echo "-- input"
	grep -E '^(N|H):' "$PROC/bus/input/devices" || true
	;;
mem)
	awk '/^MemTotal:/ { total = $2 } /^MemAvailable:/ { avail = $2 }
	     /^(MemFree|Buffers|Cached|Shmem|Slab|CmaTotal|SwapTotal|SwapFree):/ { print }
	     END { printf "total_kb %d\navailable_kb %d\nin_use_kb %d\n", total, avail, total - avail }' "$PROC/meminfo"
	echo "-- pss_kb pid name"
	for d in "$PROC"/[0-9]*; do
		pss=$(awk '/^Pss:/ { print $2 }' "$d/smaps_rollup" 2>/dev/null) || continue
		[ -n "$pss" ] && echo "$pss ${d##*/} $(cat "$d/comm" 2>/dev/null)"
	done | sort -rn | awk '{ sum += $1 } NR <= 15 { print } END { print "pss_total_kb " sum }'
	;;
storage)
	[ $# -gt 0 ] || set -- /
	df -k "$@"
	;;
watch)
	echo "uptime cpu_khz gpu_hz temp_mC busy_percent"
	n=0 last_busy=0 last_all=0
	while [ "$n" -le "$1" ]; do
		set -- "$1" $(awk '/^cpu / { busy = $2 + $3 + $4 + $7 + $8 + $9; print busy, busy + $5 + $6 }' "$PROC/stat")
		cpu=$(cat "$SYS/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq" 2>/dev/null || echo -)
		gpu=$(cat "$SYS"/class/devfreq/*gpu*/cur_freq 2>/dev/null | head -n 1)
		temp=$(cat "$SYS/class/thermal/thermal_zone0/temp" 2>/dev/null || echo -)
		if [ "$n" -gt 0 ]; then
			echo "$(now) $cpu ${gpu:--} $temp $(( ($2 - last_busy) * 100 / ($3 - last_all > 0 ? $3 - last_all : 1) ))"
		fi
		last_busy=$2 last_all=$3 n=$((n + 1))
		[ "$n" -le "$1" ] && sleep 1
	done
	;;
press)
	TIME_BYTES=$(time_bytes)
	key "$1" "$2" 1
	pause "${3:-80}"
	key "$1" "$2" 0
	;;
script)
	TIME_BYTES=$(time_bytes)
	while read -r what arg rest; do
		case $what in
		''|'#'*) ;;
		wait) pause "$arg" ;;
		down) echo "$(now) down $arg"; key "$1" "$arg" 1 ;;
		up) echo "$(now) up $arg"; key "$1" "$arg" 0 ;;
		tap) echo "$(now) tap $arg"; key "$1" "$arg" 1; pause 80; key "$1" "$arg" 0 ;;
		*) echo "kit: unknown line: $what" >&2; exit 2 ;;
		esac
	done < "$2"
	;;
*)
	echo "kit: unknown command: $cmd" >&2
	exit 2
	;;
esac
