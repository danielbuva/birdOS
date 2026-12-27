#!/bin/bash
# On B, after play.txz, detached: (setsid bash /run/bird-lab/games23/steps.sh MT 700 >/run/bird-lab/games23/steps.log 2>&1 </dev/null &). Needs the recording that KEEP=1 play.sh leaves. About 10 minutes.
H=/run/bird-lab/games23; cd $H || exit 1; T=/storage/bird-data/a53s/$1.trace; [ -s $T ] || { echo "no recording $T"; exit 1; }; [ ! -e /run/bird/content-session.pid ] || { echo "a game is open"; exit 1; }
K=/storage/a53s/out/play/steps-$1; mkdir -p $K; c=/sys/devices/system/cpu/cpufreq/policy0/scaling_governor; w=$(cat $c); trap 'echo "$w" >$c; sync -f $K; echo "end $(date -u +%T)"' EXIT; trap 'exit 1' TERM INT HUP
echo performance >$c; python3 -B steps.py $T $K ${2:-700}
