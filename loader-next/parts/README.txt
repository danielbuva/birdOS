The next loader's parts, on A from memory, before any loader write.
bird-boot of main 226bec82b with the two-core decoder and U-Boot with small-kernel, built in the
cloud (GCC 13.3, GCC of U-Boot too). uboot-small.bin is for trials only, never for a card's loader.
KERNEL-held: today's kernel (small parts, pin fix) with held_core=1, zstd. KERNEL-pair: the same Image as two Brotli halves.
Both start in the emulator with build 18, four cores online. No emulator has caches: that is what A tests.
BOOT is build 18's boot folder. Fresh OUT each time. After each line A must be back in 18 by itself.

1. trial.py BOOT jump-lab.bin OUT --kernel KERNEL-held --sample
     the new bird-boot with an ordinary kernel. Then `cat /sys/devices/system/cpu/online` in the check: 0-3.
2. trial.py BOOT jump-stress-200.bin OUT --kernel KERNEL-pair --check '<see kernel/bird-boot/README.md, "Many rounds">'
     about a minute dark. Must say rounds 200, wrong 0, wrong 0, core 0 alone 0. Send me the whole line.
     If A's own build comes back instead: stop here, send the console and tell me.
3. trial.py BOOT jump-lab.bin OUT --kernel KERNEL-pair --sample, one watched start, cores 0-3.
4. held against pair, in turn, ten each, same payload jump-lab.bin. Menu, storage, apps, shell; and
     bird,spl-ticks / jump-to-menu by the chip's counter, because the gain is before Linux's clock starts.
5. trial.py BOOT jump-lab.bin OUT --way-back uboot-small.bin      once.
Not yet: card-cut.cpio.gz (trial for a card that was still sending). It comes alone, near the end, after I say so.
