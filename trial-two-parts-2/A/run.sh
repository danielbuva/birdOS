# sh run.sh NAME [trial.py options]. One case of trial-two-parts-2 on A, then the stop checks. Exit 1 = stop.
R=/Users/dani/birdOS; U=$R/bird-usb.sh; K=/Users/dani/.codex/worktrees/savefix/birdOS/trial-two-parts-2
export BIRD_USB_SLOT=1 BIRDJUMP_KO=$R/kernel/work/loader/next-b/birdjump.ko
B=$R/kernel/work/release-main/b20g/b20/boot
cd $R/kernel/work/device-lab/results/A-20-two2
name=$1; shift; t0=$(date +%s)
python3 -u -B $R/kernel/uboot-fast/jump/trial.py $B $K/jump-lab-two.bin $name "$@" > $name.out 2>&1; rc=$?
[ -d $name ] && mv $name.out $name/trial-run.txt || { cat $name.out; exit 1; }
cat $name/trial-run.txt
echo "trial.py rc=$rc, $(($(date +%s) - t0)) s in all"
[ $rc = 0 ] || exit 1
$U ssh 'echo "log $(wc -c </storage/bird-data/Bird/log/bird-init-shutdown.log) $(stat -c %y /storage/bird-data/Bird/log/bird-init-shutdown.log)"; echo "words $(devmem 0x07000118 32) $(devmem 0x0700011c 32) $(devmem 0x07000100 32)"; ls /storage/bird-data/Bird/lab 2>/dev/null; ls /storage/bird-data/Bird/log/crash | wc -l; grep "^kind" /storage/bird-data/Bird/log/last-restart.txt; od -An -tx1 /proc/device-tree/chosen/bird,boot-safe; dmesg' > $name/after.txt || { echo "STOP: no answer after $name"; exit 1; }
grep -v '^\[' $name/after.txt | tr '\n' ';'; echo
bad=$(cat $name/after.txt $name/trial.txt $name/start-*.txt 2>/dev/null | grep -i -E 'exfat|fat-fs|recovering journal|EXT4-fs (error|warning)|fsck|I/O error' | grep -v -E 'Volume was not properly unmounted|fsck.fat skipped: BIRD unchanged since its last clean check')
[ -z "$bad" ] || { echo "STOP: file system lines:"; echo "$bad"; exit 1; }
grep -q '^log 17293 2026-12-24 11:32:33' $name/after.txt || { echo "STOP: a new entry in bird-init-shutdown.log"; exit 1; }
grep -q '^words 0x00000000 0x00000000 0x00000000' $name/after.txt || { echo "STOP: a word is not zero"; exit 1; }
