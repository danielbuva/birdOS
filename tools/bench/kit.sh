#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Read a running system and press its buttons, the same way on every system
# we benchmark. Plain sh with head, awk, df and cat: nothing to build or install.
#
#   kit.sh info                     kernel, system name, cards, input devices
#   kit.sh boot DIR                 save what the system itself logged of its
#                                   start; run right after a timed start
#   kit.sh mem                      memory in use, /proc/meminfo and every process
#   kit.sh clocks SECONDS           governors, clocks, processor voltage and, unplugged,
#                                   the battery's power over that long; at the idle
#                                   menu or in a game
#   kit.sh storage [dir...]         size and use of each mounted card directory
#   kit.sh watch SECONDS            clocks, temperature and processor use, 1/s
#   kit.sh cpu SECONDS [NAME]       processor time of every process over that long,
#                                   and of each thread of NAME (default: the
#                                   busiest process)
#   kit.sh press DEV CODE [MS]      press a key (evdev code) for MS, default 80
#   kit.sh script DEV FILE          lines of "wait MS", "tap CODE", "down CODE",
#                                   "up CODE"; prints /proc/uptime at each press
set -eu
PROC=${KIT_PROC:-/proc}
SYS=${KIT_SYS:-/sys}

now() { read -r up _ < "$PROC/uptime"; echo "$up"; }
pause() { sleep "$(awk -v ms="$1" 'BEGIN { printf "%.3f", ms / 1000 }')"; }

# Ticks used so far: "pid ticks name" for each process (its ended threads
# included), or for each thread of one process.
ticks() { # files
	cat "$@" 2>/dev/null | awk '{ id = $1; name = $0; sub(/^[0-9]+ \(/, "", name); sub(/\)[^)]*$/, "", name)
		rest = $0; sub(/^.*\) /, "", rest); split(rest, f, " "); print id, f[12] + f[13], name }'
}
busy() { awk '/^cpu / { print $2 + $3 + $4 + $7 + $8 + $9 }' "$PROC/stat"; }
khz() { cat "$SYS/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq" 2>/dev/null || echo 0; }
spent() { # before after hz khz: "ms mcycles id name", most first
	awk -v hz="$3" -v khz="$4" 'NR == FNR { was[$1] = $2; next }
		{ d = $2 - was[$1]; if (d <= 0) next
		  id = $1; sub(/^[0-9]+ [0-9]+ /, ""); ms = d * 1000 / hz
		  printf "%d %d %s %s\n", ms, ms * khz / 1000000, id, $0 }' "$1" "$2" | sort -rn
}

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
boot)
	mkdir -p "$1"
	dmesg > "$1/dmesg" 2>/dev/null || true
	for f in uptime cmdline version stat; do cat "$PROC/$f" > "$1/$f" 2>/dev/null || true; done
	# The loader's stage marks, where it leaves them for Linux.
	if [ -d "$PROC/device-tree/bootstage" ]; then
		# Big-endian numbers, byte by byte: not every od can swap them.
		number() { cat "$1" 2>/dev/null | od -An -tu1 | awk '{ for (i = 1; i <= NF; i++) v = v * 256 + $i } END { if (NR) printf "%.0f", v }'; }
		for d in "$PROC"/device-tree/bootstage/*; do
			[ -d "$d" ] && echo "${d##*/} $(tr -d '\000' < "$d/name") $(number "$d/mark") $(number "$d/accum")"
		done > "$1/bootstage"
	fi
	# When each process began, in clock ticks after Linux started.
	for d in "$PROC"/[0-9]*; do
		sed 's/^\([0-9]*\) (\(.*\)) /\1 |\2| /' "$d/stat" 2>/dev/null | awk -F'|' '{ split($3, f, " "); print f[20], $1 + 0, $2 }'
	done | sort -n > "$1/started"
	if command -v systemd-analyze > /dev/null 2>&1; then
		systemd-analyze time > "$1/systemd-time" 2>&1 || true
		systemd-analyze blame > "$1/systemd-blame" 2>&1 || true
		journalctl -b -o short-monotonic --no-pager > "$1/journal" 2>/dev/null || true
	fi
	wc -c "$1"/*
	;;
mem)
	# Reads only. All of meminfo, so that the parts can be worked out later.
	cat "$PROC/meminfo"
	awk '/^MemTotal:/ { total = $2 } /^MemAvailable:/ { avail = $2 }
	     END { printf "total_kb %d\navailable_kb %d\nin_use_kb %d\n", total, avail, total - avail }' "$PROC/meminfo"
	echo "-- pss_kb anon_kb pid name"
	# Not the kit's own processes: its shell, sort and awk hold a megabyte or two.
	session() { sed 's/.*) //' "$1/stat" 2>/dev/null | awk '{ print $4 }'; }
	own=$(session "$PROC/$$")
	for d in "$PROC"/[0-9]*; do
		[ -n "$own" ] && [ "$(session "$d")" = "$own" ] && continue
		# Kernels before 4.14 have no summary file: add up the long one.
		file=$d/smaps_rollup
		[ -e "$file" ] || file=$d/smaps
		# anon_kb: the share of private memory no file backs; "Anonymous" where
		# the kernel doesn't give the share.
		sizes=$(awk '/^Pss:/ { pss += $2 } /^Pss_Anon:/ { share += $2; has = 1 } /^Anonymous:/ { anon += $2 }
			END { if (pss) print pss, (has ? share : anon) + 0 }' "$file" 2>/dev/null) || continue
		[ -n "$sizes" ] && echo "$sizes ${d##*/} $(cat "$d/comm" 2>/dev/null)"
	done | sort -rn | awk '{ sum += $1; print } END { print "pss_total_kb " sum + 0 }'
	;;
clocks)
	# Reads only. A sample a second wakes the processor a little, on every system the same.
	policy=$SYS/devices/system/cpu/cpu0/cpufreq
	first() { cat "$@" 2>/dev/null | head -n 1; }
	echo "governor $(first "$policy/scaling_governor")"
	echo "cpu_min_khz $(first "$policy/scaling_min_freq")"
	echo "cpu_max_khz $(first "$policy/scaling_max_freq")"
	gpu=""
	for d in "$SYS"/class/devfreq/*gpu*; do [ -r "$d/cur_freq" ] && gpu=$d; done
	echo "gpu_governor $([ -n "$gpu" ] && first "$gpu/governor")"
	battery=""
	for d in "$SYS"/class/power_supply/*; do [ "$(first "$d/type")" = Battery ] && battery=$d; done
	volts=""
	for d in "$SYS"/class/regulator/regulator.*; do
		[ -r "$d/microvolts" ] || continue
		echo "regulator $(first "$d/name") $(first "$d/microvolts")"
		case $(first "$d/name") in *cpu*) volts=$d/microvolts ;; esac
	done
	# How long each clock was held, where the kernel counts it: better than samples.
	stats=$policy/stats/time_in_state
	t=${TMPDIR:-/tmp}/kit.$$
	cat "$stats" > "$t" 2>/dev/null || true
	echo "-- samples: uptime cpu_khz gpu_hz cpu_uv battery_status battery_uv battery_ua"
	n=0
	while [ "$n" -lt "$1" ]; do
		sleep 1
		n=$((n + 1))
		status=- uv=- ua=- v=- hz=-
		if [ -n "$battery" ]; then
			status=$(first "$battery/status") uv=$(first "$battery/voltage_now") ua=$(first "$battery/current_now")
		fi
		[ -n "$volts" ] && v=$(first "$volts")
		[ -n "$gpu" ] && hz=$(first "$gpu/cur_freq")
		echo "$(now) $(khz) ${hz:--} ${v:--} ${status:--} ${uv:--} ${ua:--}" | tee -a "$t.s"
	done
	# Battery power only if every sample ran on the battery and gave both numbers.
	awk '{ n++; khz += $2; if ($3 != "-") { hz += $3; g++ } if ($4 != "-") { cv += $4; c++ }
	       if ($5 == "Discharging" && $6 != "-" && $7 != "-") { a = $7 < 0 ? -$7 : $7; mw += $6 * a / 1000000000; b++ } }
	     END { if (n) printf "cpu_khz_sampled %d\n", khz / n
	           if (g) printf "gpu_hz_mean %d\n", hz / g
	           if (c) printf "cpu_uv_mean %d\n", cv / c
	           if (b == n && b) printf "battery_mw %d\n", mw / b }' "$t.s"
	cat "$stats" 2>/dev/null | awk 'NR == FNR { was[$1] = $2; next }
		{ d = $2 - was[$1]; sum += d * $1; ticks += d }
		END { if (ticks > 0) printf "cpu_khz_resident %d\n", sum / ticks }' "$t" -
	rm -f "$t" "$t.s"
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
cpu)
	hz=$(getconf CLK_TCK 2>/dev/null || echo 100)
	t=${TMPDIR:-/tmp}/kit.$$
	mkdir -p "$t"
	ticks "$PROC"/[0-9]*/stat > "$t/p0"
	ticks "$PROC"/[0-9]*/task/*/stat > "$t/t0"
	b0=$(busy) start=$(now) sum=0 n=0
	while [ "$n" -lt "$1" ]; do
		sleep 1
		sum=$((sum + $(khz))) n=$((n + 1))
	done
	ticks "$PROC"/[0-9]*/stat > "$t/p1"
	ticks "$PROC"/[0-9]*/task/*/stat > "$t/t1"
	b1=$(busy) end=$(now) mean=$((n ? sum / n : 0))
	awk -v a="$start" -v b="$end" 'BEGIN { printf "seconds %.2f\n", b - a }'
	echo "cpu_khz_mean $mean"
	# All four cores, kernel threads and interrupts included.
	echo "all_busy_ms $(( (b1 - b0) * 1000 / hz ))"
	echo "-- process: ms mcycles_at_mean_clock pid name"
	spent "$t/p0" "$t/p1" "$hz" "$mean" > "$t/p"
	head -n 20 "$t/p"
	pid=$(awk -v want="${2:-}" '{ id = $3; name = $0; sub(/^[0-9]+ [0-9]+ [0-9]+ /, "", name)
		if (want == "" || name == want) { print id; exit } }' "$t/p")
	if [ -n "$pid" ] && [ -d "$PROC/$pid" ]; then
		echo "-- threads of $pid: ms mcycles_at_mean_clock tid name"
		ls "$PROC/$pid/task" > "$t/ids"
		awk 'NR == FNR { mine[$1] = 1; next } $1 in mine' "$t/ids" "$t/t0" > "$t/a"
		awk 'NR == FNR { mine[$1] = 1; next } $1 in mine' "$t/ids" "$t/t1" > "$t/b"
		spent "$t/a" "$t/b" "$hz" "$mean"
	fi
	rm -rf "$t"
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
