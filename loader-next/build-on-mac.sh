#!/bin/sh
# First stage, BL31 and U-Boot for the next loader, on the Mac. Writes to no unit.
#     cd ~/birdOS (main), then: sh build-on-mac.sh
# next-b's items plus spl:card-session and small-kernel. Built twice, both must be the same.
# Second build: main 54a412806 or later (the card session under the watchdog).
set -eu
git merge-base --is-ancestor 54a412806 HEAD
out=$PWD/kernel/work/loader/next-d; mkdir "$out"
export BROTLI_TGZ=$out/brotli.tgz
curl -fsSL -o "$BROTLI_TGZ" https://codeload.github.com/google/brotli/tar.gz/refs/tags/v1.1.0
echo "e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff  $BROTLI_TGZ" | shasum -a 256 -c -
items=harness-watchdog,ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick,jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,env:silent=1,cfg:CONFIG_ZSTD=y,cfg:CONFIG_ZSTD_LIB_MINIFY=n,cpu-clock,card-quick,safe,package,fit-direct,0110,0103,spl:twsi-reset-2ms,spl:twsi-reset-5us,spl:card-icache,spl:stage-marks,stage-marks,spl:card-idma,quiet-bl31,restart-bl31,spl:card-waits,spl:card-landed,spl:quiet-spl,spl:card-session,small-kernel
OUT=$out/build sh kernel/uboot-fast/jump/build.sh one=$items two=$items >"$out/build.log" 2>&1 || { tail -30 "$out/build.log"; exit 1; }
for f in loader.bin spl.elf u-boot.elf bl31-reference.elf; do cmp "$out/build/one/$f" "$out/build/two/$f"; done
git rev-parse HEAD >"$out/build/one/commit"
shasum -a 256 "$out/build/one/loader.bin" "$out/build/one/spl.elf"; ls -l "$out/build/one"
