#!/bin/sh
# drive.sh BOOT PAYLOAD OUT ROUNDS ARMS [LIST]    arms: save own wait
set -eu
here=$(cd "$(dirname "$0")" && pwd -P) t=$(cd "$(dirname "$0")/../../trial" && pwd -P) boot=$1 payload=$2 out=$3 rounds=$4 arms=$5 list=${6:-}
export BIRD_USB_SLOT=1 BIRDJUMP_KO=${BIRDJUMP_KO:-$(pwd)/kernel/work/loader/next-b/birdjump.ko}
usb() { ./bird-usb.sh ssh "$@"; }
kit() { usb "sh /run/resume-kit.sh $1"; }
send() { usb 'cat >/run/resume-kit.sh' <"$t/resume-kit.sh"; }
menu() { i=0; until usb 'test -e /run/bird/application-contract-ready' 2>/dev/null; do i=$((i+1)); [ $i -lt 60 ] || { echo "A does not answer" >&2; exit 1; }; sleep 2; done; }
logs='cat /run/bird/initramfs-launcher.log 2>/dev/null; echo =====; dmesg | grep -E "b47"; echo =====; cat /run/bird/game-start.txt; echo =====; cat /run/bird/replay.kb 2>/dev/null; echo =====; cat /run/bird/replay.list 2>/dev/null; echo =====; sha256sum /usr/bin/retroarch /usr/bin/bird-scope; XDG_RUNTIME_DIR=/run/0-runtime-dir wpctl get-volume @DEFAULT_AUDIO_SINK@; echo =====; ls /run/bird/content-runner-*.state 2>/dev/null || echo "at the menu"'
mkdir -p "$out"
for arm in $arms; do
    if [ $arm = wait ]; then sh "$here/archive.sh" "$boot" $arm "$out/$arm.cpio.gz" "$list"; else sh "$here/archive.sh" "$boot" $arm "$out/$arm.cpio.gz"; fi
done
n=0
while [ $n -lt "$rounds" ]; do
    n=$((n+1))
    for arm in $arms; do
        menu; send; kit resume >/dev/null; usb "rm -f /storage/bird-data/Bird/dev/sound-late /storage/bird-data/Bird/dev/first-game; sync"
        python3 kernel/uboot-fast/jump/trial.py "$boot" "$payload" "$out/$arm-$n" --initrd "$out/$arm.cpio.gz" --append rdinit=/check/begin \
            --minutes .7 --sample --check "$logs" >"$out/$arm-$n.txt" 2>&1 || { echo "$arm $n FAILED"; tail -5 "$out/$arm-$n.txt"; exit 1; }
        grep -q "^6b21fb5b27bd52aa" "$out/$arm-$n.txt" && grep -q "^9678b944e3b6f61c" "$out/$arm-$n.txt" || { echo "$arm $n: not the installed programs"; exit 1; }
        echo "$arm $n: $(grep -m1 -E '^retroarch' "$out/$arm-$n.txt"); $(grep -E '^(read |saved )' "$out/$arm-$n.txt"); $(grep -m1 RUNNING "$out/$arm-$n.txt" | grep '^sound')"
    done
done
