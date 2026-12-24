#!/bin/sh
# Preserve the RG34XX-SP's adjustable CPU boost setting through its one fixed
# H700 sysfs endpoint instead of loading the generic settings profile.

set -u

SETTINGS=${BIRD_SETTINGS:-/storage/.config/system/configs/system.cfg}
TURBO=${BIRD_TURBO_PATH:-/sys/devices/system/cpu/cpufreq/boost}
STEPS=${BIRD_BOOST_STEPS:-/sys/devices/system/cpu/cpufreq/policy0/scaling_boost_frequencies}
BIRD_TURBO=0

if [ -f "$SETTINGS" ]; then
	while IFS='=' read -r BIRD_KEY BIRD_VALUE; do
		if [ "$BIRD_KEY" = enable.turbo-mode ]; then
			BIRD_TURBO=$BIRD_VALUE
			break
		fi
	done <"$SETTINGS"
fi

[ "$BIRD_TURBO" = 1 ] || BIRD_TURBO=0
[ -f "$TURBO" ] || exit 1
if ! { printf '%s\n' "$BIRD_TURBO" >"$TURBO"; } 2>/dev/null; then
	# A speed grade without the 1512 MHz step refuses both values and lists
	# no boost step. Any other refusal is a fault. See bird-ready.c.
	IFS= read -r STEP 2>/dev/null <"$STEPS" && [ -z "$STEP" ] || exit 1
	BIRD_TURBO=none
fi
printf 'fixed_turbo=%s\n' "$BIRD_TURBO"
