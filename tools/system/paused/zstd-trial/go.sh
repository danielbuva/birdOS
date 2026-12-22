# go.sh z|l|n N : save logs, start once from memory (or normally), record
cd /Users/dani/birdOS; S=/private/tmp/claude-501/s/450336337023/scratchpad; . kernel/work/loader/lib.sh; use A
K=$1; T=$S/z/run-$2-$K; mkdir -p $T; L=kernel/work/device-lab/card-A/zstd-trial/$2-$K; mkdir -p $L
a 'cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/axp20x-usb/online; cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1' | tr '\n' ' '
a 'dmesg' >$L/dmesg-before.txt; a 'tar cf - -C /run/bird-data Bird/log -C /run/bird log 2>/dev/null' >$L/logs-before.tar
o=$(a 'cat /proc/sys/kernel/random/boot_id'); [ -n "$o" ] || exit 1
if [ $K = n ]; then a 'systemctl --no-block start reboot.target'; else
 a 'mkdir -p /run/birdjump'; for f in $S/exf/jump/birdjump.ko $S/z/pay-$K.bin $S/z/dev.sh; do a "cat >/run/birdjump/${f##*/}" <$f; done
 a "sh /run/birdjump/dev.sh pay-$K.bin" ; fi
t=$(date +%s); while :; do sleep 2; n=$(a 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null); [ -n "$n" ] && [ "$n" != "$o" ] && break; [ $(($(date +%s)-t)) -lt 120 ] || { echo NOT BACK; exit 1; }; done
echo "back after $(($(date +%s)-t)) s"; sleep 12
a 'uname -rv; cat /sys/devices/system/cpu/online; lsmod | wc -l; ls /run/bird/application-contract-ready; pgrep -l bird-launcher; for p in stream safe jump file-bytes cpu; do echo "$p $(od -v -An -tx4 --endian=big /proc/device-tree/chosen/bird,boot-$p | tr -d "\n")"; done; dmesg | grep -iE "error|fail|warn" | head' | tee $T/state.txt
./bird-bench.py boot-sample --clock --out $T >/dev/null 2>$T/err || tail -3 $T/err; ls $T
