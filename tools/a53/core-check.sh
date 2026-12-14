#!/bin/sh
# On-device, from outside a disposable root. Never pass the live filesystem.
set -eu
root=${1:?temporary root}
game=${2:?absolute game path inside root}
case "$root" in /run/bird/*) ;; *) exit 2 ;; esac
ulimit -c 0
frequency=/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq
probe() {
    before=$(cat "$frequency")
    output=$(chroot "$root" /core-probe "/$1.so" "$game" "$2" "/$3.state")
    after=$(cat "$frequency")
    # Some cores print the title or ROM metadata on stdout.
    row=$(printf '%s\n' "$output" | grep '^{"frames":')
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$before" "$after" "$row"
}
for core in reference source; do
    probe "$core" reset none
    probe "$core" write "$core"
    probe "$core" read "$core"
done
probe source read reference
probe reference read source
for round in 1 2 3; do
    for core in reference source source reference; do
        probe "$core" time reference
    done
done
