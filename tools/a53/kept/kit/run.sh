#!/bin/sh
# Kept code on the test disc, on a handheld (docs/KEPT_CODE.md). No game is needed and nothing
# is written to the card: all of it is in /tmp/a53kept. The clock's governor goes back to what
# it was at the end.
#   order  the optimizer's translator (a73eda7d), built as the two below
#   plain  the same with the kept-code patch, no kept code
#   kept   the same with the kept code of k/kind-N.kept, made and proven on a computer
# Every line of out.txt: ROUND KIND WHICH, the test's own line (cycles and instructions of the
# whole run on core 3, rounds, hash), and for kept how often a piece went in and out.
# For one kind the three must show the same rounds, hash, audio and state.
# ROUNDS=3 and KINDS="1 2 3 4 5 6 7 8" by default: 72 runs, about a quarter of an hour.
cd /tmp/a53kept || exit 1
G=/sys/devices/system/cpu/cpu3/cpufreq; [ -d $G ] || G=/sys/devices/system/cpu/cpu0/cpufreq
old=$(cat $G/scaling_governor)
state() { echo "$1 gov $(cat $G/scaling_governor) khz $(cat $G/scaling_cur_freq) temp $(cat /sys/class/thermal/thermal_zone0/temp) bat $(cat /sys/class/power_supply/*/capacity 2>/dev/null | head -1)"; }
state before
trap 'echo $old >$G/scaling_governor; rm -rf run; state after; echo finished' EXIT
echo performance >$G/scaling_governor; state set
r=1; while [ $r -le ${ROUNDS:-3} ]; do for k in ${KINDS:-1 2 3 4 5 6 7 8}; do for v in order plain kept; do
 # a new folder for every run: the test keeps its memory cards and a saved position beside it
 rm -rf run; mkdir run
 so=kept.so; use=; [ $v != order ] || so=order.so; [ $v != kept ] || use="env BIRD_KEPT_USE=/tmp/a53kept/k/kind-$k.kept"
 (cd run && $use taskset -c 3 ../lib/ld-linux-aarch64.so.1 --library-path ../lib ../host ../$so ../disc/birdtest.gdi 5 $k >out 2>&1
  echo "$r $k $v $(grep '^cycles' out | tail -1) | in $(grep -c '^kept: piece [0-9]* in' out) out $(grep -c '^kept: piece [0-9]* out' out) $(grep -m1 'kept: .*\(damaged\|used\|fault\)' out)")
done; done; r=$((r + 1)); done >out.txt
wc -l out.txt
