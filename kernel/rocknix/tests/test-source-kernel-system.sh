#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd -P)
VERIFY=$ROOT/kernel/rocknix/verify-source-kernel-system-delta.py
BUILDER=$ROOT/kernel/rocknix/build-source-kernel-system.sh
SOURCE_BUILDER=$ROOT/kernel/rocknix/build-source-reference.sh
IRQ_TRANSFORM=$ROOT/kernel/rocknix/transform-joypad-irq.py
IRQ_TRANSFORM_TEST=$ROOT/kernel/rocknix/tests/test-joypad-irq-transform.py
WIFI_TRANSFORM=$ROOT/kernel/rocknix/transform-sunxi-mmc-deferred-wifi.py
WIFI_TRANSFORM_TEST=$ROOT/kernel/rocknix/tests/test-sunxi-mmc-deferred-wifi-transform.py
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-source-system-test.XXXXXX")
trap 'rm -rf -- "$TMP"' EXIT HUP INT TERM

fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
HEADER='path\ttype\tmode\tuid\tgid\tmtime_ns\tsize\tcontent\thardlink\txattrs'
KEEP='etc/keep\tfile\t0644\t0\t0\t1\t4\tkeep\t-\t-'
OLD_DIR='usr/lib/kernel-overlays/base/lib/modules/7.0.11\tdir\t0755\t0\t0\t1\t4096\t-\t-\t-'
OLD='usr/lib/kernel-overlays/base/lib/modules/7.0.11/old.ko\tfile\t0644\t0\t0\t1\t3\told\t-\t-'
NEW='usr/lib/kernel-overlays/base/lib/modules/7.0.11/new.ko\tfile\t0644\t0\t0\t2\t3\tnew\t-\t-'
MODULE_DIR='lib/modules/7.0.11\tdir\t0755\t0\t0\t1\t4096\t-\t-\t-'
MODULE='lib/modules/7.0.11/new.ko\tfile\t0644\t0\t0\t2\t3\tnew\t-\t-'

printf '%b\n%b\n%b\n%b\n' "$HEADER" "$KEEP" "$OLD_DIR" "$OLD" >"$TMP/before.tsv"
printf '%b\n%b\n%b\n%b\n' "$HEADER" "$KEEP" "$OLD_DIR" "$NEW" >"$TMP/after.tsv"
printf '%b\n%b\n%b\n' "$HEADER" "$MODULE_DIR" "$MODULE" >"$TMP/modules.tsv"
python3 "$VERIFY" "$TMP/before.tsv" "$TMP/after.tsv" "$TMP/modules.tsv" \
	>"$TMP/good.out" || fail 'exact module-only delta was rejected'
grep -Fqx 'verified-source-module-nodes	2' "$TMP/good.out" || \
	fail 'verified source-module count missing'

sed 's/etc\/keep.*$/etc\/keep\tfile\t0644\t0\t0\t1\t5\twrong\t-\t-/' \
	"$TMP/after.tsv" >"$TMP/outside.tsv"
if python3 "$VERIFY" "$TMP/before.tsv" "$TMP/outside.tsv" "$TMP/modules.tsv" \
	>"$TMP/outside.out" 2>&1; then
	fail 'unrelated SYSTEM change was accepted'
fi
grep -Fq 'changed outside module tree: etc/keep' "$TMP/outside.out" || \
	fail 'unrelated change diagnostic missing'

sed '/new.ko/d' "$TMP/modules.tsv" >"$TMP/missing.tsv"
if python3 "$VERIFY" "$TMP/before.tsv" "$TMP/after.tsv" "$TMP/missing.tsv" \
	>"$TMP/missing.out" 2>&1; then
	fail 'incomplete source module authority was accepted'
fi
grep -Fq 'installed source module inventory mismatch' "$TMP/missing.out" || \
	fail 'module inventory diagnostic missing'

HWDB='usr/lib/udev/hwdb.bin\tfile\t0444\t0\t0\t1\t9000000\tdb\t-\t-'
{ cat "$TMP/after.tsv"; printf '%b\n' "$HWDB"; } >"$TMP/hwdb.tsv"
python3 "$VERIFY" "$TMP/before.tsv" "$TMP/hwdb.tsv" "$TMP/modules.tsv" 1 >/dev/null ||
	fail 'declared prebuilt hwdb was rejected'
sed 's/\t0444\t/\t0644\t/' "$TMP/hwdb.tsv" >"$TMP/hwdb-mode.tsv"
sed 's/\t9000000\t/\t12\t/' "$TMP/hwdb.tsv" >"$TMP/hwdb-short.tsv"
for attempt in 'hwdb 0' 'after 1' 'hwdb-mode 1' 'hwdb-short 1' 'hwdb 2'; do
	if python3 "$VERIFY" "$TMP/before.tsv" "$TMP/${attempt% *}.tsv" \
		"$TMP/modules.tsv" "${attempt#* }" >/dev/null 2>&1; then
		fail "unexpected prebuilt hwdb state was accepted: $attempt"
	fi
done
if SYSTEM_PREBUILT_HWDB=yes sh "$BUILDER" --build "$TMP/image" >"$TMP/block" 2>&1 ||
	! grep -Fq 'SYSTEM_PREBUILT_HWDB must be 0 or 1' "$TMP/block"; then
	fail 'source SYSTEM accepted an unknown hwdb choice'
fi

sh -n "$BUILDER" || fail 'source SYSTEM builder shell syntax failed'
for size in 0 65536 131073 '131072 -no-fragments'; do
	if SYSTEM_BLOCK_BYTES="$size" sh "$BUILDER" --build "$TMP/image" >"$TMP/block" 2>&1 ||
		! grep -Fq 'unsupported SYSTEM block size' "$TMP/block"; then
		fail "source SYSTEM accepted an unsupported block size: $size"
	fi
done
for size in 1048576 131072; do
	SYSTEM_BLOCK_BYTES="$size" SYSTEM_SOURCE= sh "$BUILDER" --build "$TMP/image" >"$TMP/block" 2>&1 || :
	grep -Fq 'SYSTEM_SOURCE is required' "$TMP/block" || fail "rejected SYSTEM block size: $size"
done
sh -n "$SOURCE_BUILDER" || fail 'source kernel builder shell syntax failed'
python3 -m py_compile "$IRQ_TRANSFORM" "$IRQ_TRANSFORM_TEST" \
	"$WIFI_TRANSFORM" "$WIFI_TRANSFORM_TEST" || \
	fail 'IRQ button transform Python syntax failed'
python3 "$IRQ_TRANSFORM_TEST" || fail 'IRQ button transform contract failed'
python3 "$WIFI_TRANSFORM_TEST" || fail 'deferred Wi-Fi transform contract failed'
python3 -I "$ROOT/kernel/rocknix/trim/test-lean-initramfs.py" || \
	fail 'lean Tier 1 initramfs contract failed'
CONTROL=$ROOT/kernel/work/rocknix-source-trim1-lean-a/build/Image
for variant in prescan slab zstd panel plug; do
	CANDIDATE=$ROOT/kernel/work/rocknix-source-trim1-$variant-a/build/Image
	[ ! -f "$CANDIDATE" ] || break
done
if [ -f "$CONTROL" ] && [ -f "$CANDIDATE" ] && command -v qemu-system-aarch64 >/dev/null; then
	python3 -I "$ROOT/kernel/rocknix/trim/test-exfat-readahead.py" "$CONTROL" "$CANDIDATE" ||
		fail 'exFAT directory read-ahead check failed'
else
	echo 'skip - QEMU or paired Tier 1 kernels unavailable for exFAT directory reads'
fi
grep -Fq 'rocknix-official-initramfs-20260701/rocknix-initramfs.cpio' \
	"$SOURCE_BUILDER" || fail 'source kernel no longer requires the official embedded initramfs'
grep -Fq '5d2b7b247bfa78db7b1fad490e0c5cdc70ec31af18cac743aee4dc1027d66045' \
	"$SOURCE_BUILDER" || fail 'official embedded initramfs digest gate missing'
grep -Fq 'obj-y += rocknix-singleadc-joypad.o' "$SOURCE_BUILDER" || \
	fail 'fixed-device built-in H700 input linkage missing'
grep -Fq 'built-in H700 input initcall missing' "$SOURCE_BUILDER" || \
	fail 'built-in H700 input symbol gate missing'
grep -Fq 'joypad-linkage' "$SOURCE_BUILDER" || \
	fail 'built-in/module input authority record missing'
if grep -Fq 'FIXED_NO_ANALOG_POLL' "$SOURCE_BUILDER"; then
	fail 'rejected no-analog polling mode remains selectable'
fi
if grep -Fq 'RG34XX-SP has buttons only' "$SOURCE_BUILDER"; then
	fail 'rejected button-only hardware assumption remains'
fi
grep -Fq 'SINGLE_GPIO_READ requires BUILTIN_JOYPAD=1' "$SOURCE_BUILDER" || \
	fail 'single GPIO read dependency gate missing'
grep -Fq 'joypad GPIO poll authority changed' "$SOURCE_BUILDER" || \
	fail 'single GPIO read source authority gate missing'
grep -Fq 'joypad_adc_check(poll_dev);' "$SOURCE_BUILDER" || \
	fail 'analog stick polling preservation gate missing'
grep -Fq 'SINGLE_INPUT_SYNC requires SINGLE_GPIO_READ=1' "$SOURCE_BUILDER" || \
	fail 'single input sync sequencing gate missing'
grep -Fq 'old_poll = ' "$SOURCE_BUILDER" || \
	fail 'single input sync source authority gate missing'
grep -Fq 'joypad-event-policy' "$SOURCE_BUILDER" || \
	fail 'single input sync authority record missing'
grep -Fq 'CHANGED_INPUT_SYNC requires SINGLE_INPUT_SYNC=1' "$SOURCE_BUILDER" || \
	fail 'changed input sync sequencing gate missing'
grep -Fq 'input_abs_get_val(poll_dev->input' "$SOURCE_BUILDER" || \
	fail 'accepted input-value change tracking missing'
grep -Fq 'joypad-idle-policy' "$SOURCE_BUILDER" || \
	fail 'changed input sync authority record missing'
grep -Fq 'FIXED_GPIO_FASTPATH requires CHANGED_INPUT_SYNC=1' "$SOURCE_BUILDER" || \
	fail 'fixed GPIO fast-path sequencing gate missing'
grep -Fq 'joypad fixed GPIO access authority changed' "$SOURCE_BUILDER" || \
	fail 'fixed GPIO source authority gate missing'
grep -Fq 'joypad-open-policy' "$SOURCE_BUILDER" || \
	fail 'single open-frame authority record missing'
grep -Fq 'IRQ_GPIO_BUTTONS requires FIXED_GPIO_FASTPATH=1' "$SOURCE_BUILDER" || \
	fail 'IRQ button sequencing gate missing'
grep -Fq '/bird-transform-joypad-irq.py' "$SOURCE_BUILDER" || \
	fail 'IRQ button transform invocation missing'
grep -Fq 'joypad-digital-policy' "$SOURCE_BUILDER" || \
	fail 'IRQ button authority record missing'
grep -Fq 'joypad-poll-policy' "$SOURCE_BUILDER" || \
	fail 'analog-only poll authority record missing'
grep -Fq 'joypad-fixed-buttons' "$SOURCE_BUILDER" || \
	fail 'fixed button-count authority record missing'
grep -Fq 'SKIP_RAID6_BENCHMARK requires IRQ_GPIO_BUTTONS=1' \
	"$SOURCE_BUILDER" || fail 'RAID6 benchmark candidate sequencing gate missing'
grep -Fq 'scripts/config --file .config --disable CONFIG_RAID6_PQ_BENCHMARK' \
	"$SOURCE_BUILDER" || fail 'RAID6 benchmark config subtraction missing'
grep -Fq 'RAID6 parity support changed' "$SOURCE_BUILDER" || \
	fail 'retained RAID6 support gate missing'
grep -Fq 'Btrfs support changed' "$SOURCE_BUILDER" || \
	fail 'retained Btrfs support gate missing'
grep -Fq 'raid6: skipped pq benchmark and selected %s' "$SOURCE_BUILDER" || \
	fail 'deterministic RAID6 selection-path gate missing'
grep -Fq 'raid6-pq-selected' "$SOURCE_BUILDER" || \
	fail 'fixed RAID6 selection authority record missing'
grep -Fq 'DEFER_WIFI_PRESCAN_POWERUP requires SKIP_RAID6_BENCHMARK=1' \
	"$SOURCE_BUILDER" || fail 'deferred Wi-Fi candidate sequencing gate missing'
grep -Fq '/bird-transform-sunxi-mmc-deferred-wifi.py' "$SOURCE_BUILDER" || \
	fail 'deferred Wi-Fi transform invocation missing'
grep -Fq 'wifi-sdio-power-policy' "$SOURCE_BUILDER" || \
	fail 'deferred Wi-Fi authority record missing'
grep -Fq 'source module archive digest changed' "$BUILDER" || \
	fail 'module archive digest gate missing'
grep -Fq 'isolated source SYSTEM $FILE differs' "$BUILDER" || \
	fail 'two-build identity gate missing'
printf 'source-kernel SYSTEM tests: PASS\n'
