#!/bin/sh
# drive.sh BOOT PAYLOAD OUT NAME.gb [ROUNDS]    on the Mac, from the repo, with the unit chosen as for trial.py.
# The game needs a save and a position on A already. Ten starts from memory, in turn, then five real restarts into it.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P) boot=$1 payload=$2 out=$3 game=$4 rounds=${5:-5}
usb() { ./bird-usb.sh ssh "$@"; }
kit() { usb "sh /run/resume-kit.sh $1"; }
send() { usb 'cat >/run/resume-kit.sh' <"$here/resume-kit.sh"; }
logs='cat /run/bird/log/initramfs-launcher.log /run/bird/initramfs-launcher.log 2>/dev/null; echo =====; tail -n 200 /storage/bird-data/Bird/log/stock-root-content-latest.log; echo =====; dmesg | grep -E "early-press|bird"; echo =====; ls /run/bird/content-runner-*.state 2>/dev/null || echo "at the menu"'
menu() { i=0; until usb 'test -e /run/bird/application-contract-ready' 2>/dev/null; do i=$((i+1)); [ $i -lt 60 ] || { echo "A does not answer" >&2; exit 1; }; sleep 2; done; }
mkdir -p "$out"
for arm in resume press; do sh "$here/archive.sh" "$boot" $arm "$out/$arm.cpio.gz"; done
send; kit "keep GB/$game"
trap 'menu; send; kit back' EXIT
n=0
while [ $n -lt "$rounds" ]; do
    n=$((n+1))
    for arm in resume press; do
        menu; send; kit $arm
        python3 kernel/uboot-fast/jump/trial.py "$boot" "$payload" "$out/$arm-$n" --initrd "$out/$arm.cpio.gz" --append rdinit=/check/begin \
            --minutes .7 --sample --check "$logs" >"$out/$arm-$n.txt" 2>&1 || { echo "$arm $n FAILED"; tail -5 "$out/$arm-$n.txt"; exit 1; }
        grep -E 'result=queued|boot_ms=|early-press code=305|session-start|provider-start|at the menu' "$out/$arm-$n.txt" | sed "s/^/$arm $n: /"
    done
done
# The true start: the loader's work is in it, and the menu program takes the note by itself.
n=0
while [ $n -lt "$rounds" ]; do
    n=$((n+1))
    menu; send; kit resume
    old=$(usb 'cat /proc/sys/kernel/random/boot_id'); usb 'systemctl --no-block start reboot.target' || :
    i=0; until new=$(usb 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null) && [ -n "$new" ] && [ "$new" != "$old" ]; do i=$((i+1)); [ $i -lt 60 ] || { echo "A does not answer" >&2; exit 1; }; sleep 2; done
    menu; sleep 12
    usb 'cat >/run/early-press; chmod 755 /run/early-press; read -r up _ </proc/uptime; /run/early-press /dev/input/event4 $((${up%.*} * 1000)) 314+315; sleep 4; rm /run/early-press' <"$here/early-press"
    usb "$logs" >"$out/real-$n.txt"
    grep -E 'result=queued|boot_ms=|session-start|provider-start|at the menu' "$out/real-$n.txt" | sed "s/^/real $n: /"
done
