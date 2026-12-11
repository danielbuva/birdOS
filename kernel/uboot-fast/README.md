# Fast-handoff U-Boot (Stage 12, L1a)

This directory builds a faster birdOS U-Boot from upstream v2026.01, the ROCKNIX
H616 DRAM patch and two small birdOS patches. It replaces the hash-chained
transform scripts for new work: the accepted resolved config is
[`base.config`](base.config), and every birdOS change is a readable patch or a
line in [`bird.config`](bird.config).

## What it changes

| Change | Why | Expected effect (estimate until measured) |
|---|---|---|
| booti runs the kernel where LZ4 decompressed it (0x44000000) | Stock booti decompressed to 0x44000000, copied the 31 MB Image back to 0x40080000, then relocated it again to 0x40200000 with U-Boot's generic overlapping `memmove`, which copies **one byte at a time** | Two 31 MB copies gone, roughly −50 to −150 ms |
| Optimized arm64 `memcpy`/`memmove`/`memset` in U-Boot proper | Generic C versions were in use (arm64 defaults them off) | Faster relocation and buffer copies |
| Silent U-Boot console | 115200 baud costs about 87 µs per character and U-Boot printed about 1 KB per boot | Roughly −90 ms |
| `kernel_comp_size` fixed at 0x3f80000 | LZ4 stops at the frame end mark, so the bound only has to be large enough. The kernel sits at 0x40080000 and the output at 0x44000000, so any frame up to 63.5 MB fits | **Kernels no longer need a paired U-Boot.** The kernel-trim work can ship any size without touching the bootloader |
| `/chosen/bird,boot-ticks` | ARM counter values at each pre-kernel step, handed to Linux | Every boot reports its own pre-kernel breakdown in `bird-bench boot` (`uboot_*` metrics, ms from counter zero) |

SPL and BL31 are byte-identical to the accepted fixed-xor pair (SPL
`0bef5378…`, BL31 `43100931…`). DRAM init, the BROM-facing code and TF-A do
not change, so the realistic failure mode is U-Boot proper not reaching Linux.

The ticks, in order: `uboot_init_f` (reset to U-Boot proper: BROM, SPL, DRAM
init, FIT load, BL31), `uboot_init_f_done`, `uboot_init_r` (after relocation),
`uboot_main_loop`, `uboot_file0..` (each sysboot file finished loading:
extlinux.conf, then the kernel, initramfs and DTB in the order extlinux lists
them; sizes are in `/chosen/bird,boot-file-bytes`), `uboot_booti`,
`uboot_decompressed`, `uboot_kernel_placed`, `uboot_fdt_fixup` (just before
the jump). Linux's `start_kernel` follows within a few ms.

## Prebuilt images

Built in the cloud with Ubuntu's aarch64 GCC 13.3, from the accepted image
`ae2518e9…` (fixed-xor pair). Copies are in the project files under
`uboot-fast/`:

| File | SHA-256 |
|---|---|
| `bird-uboot-fast.bin` (silent) | `0509e57d3637c0334c0b3d1ced575d0518b5f9d6a24e1ea297255f7acea9ad0a` |
| `bird-uboot-verbose.bin` (same, serial console on, for debugging) | `02ff9c073bdb63caed4a2d89b1675b0ba28a58fef5a96d2580b888a4f0105154` |

Rebuild with `kernel/uboot-fast/build.sh` (see its header; Docker on macOS).
Two builds from the same inputs are byte-identical.

## Install on the device (no Mac card writes)

U-Boot lives in raw sectors from byte 8192 up to the first partition (16 MiB),
outside every filesystem. The device can rewrite it itself:

```sh
scp bird-uboot-fast.bin firmware/bird-uboot-flash.sh root@DEVICE:/run/
ssh root@DEVICE 'sh /run/bird-uboot-flash.sh write auto /run/bird-uboot-fast.bin'
scp 'root@DEVICE:/run/uboot-backup-*.bin' kernel/work/   # BEFORE rebooting
ssh root@DEVICE reboot
```

`write` refuses to run without first saving the current 1 MiB U-Boot area,
writes the new image padded with the card's own bytes, reads it back and
compares. `/run` is tmpfs, so copy the backup to the Mac before the reboot.
The same script works on the Mac with the card in a reader
(`sudo firmware/bird-uboot-flash.sh write /dev/rdiskN IMAGE`).

## Verify

1. The device boots to the menu. If it does, U-Boot did its job.
2. `cat /proc/device-tree/chosen/bird,boot-ticks | od -An -tx8 --endian=big`
   shows nonzero values (first is 24000000).
3. `./bird-bench.py boot -n 20` and compare with the earlier warm screening
   (usable frame median 529 ms after kernel start). The new `uboot_*` rows give
   the pre-kernel breakdown; `uboot_fdt_fixup` is close to the whole of L1a.
4. `./bird-reset-origin.py -n 5` (below).

## Recovery

If the device does not reach the menu after the write (black screen, no USB):

1. Take the card out and put it in the Mac.
2. `diskutil list` to find the card (`/dev/diskN`).
3. `sudo firmware/bird-uboot-flash.sh restore /dev/rdiskN kernel/work/uboot-backup-….bin`

If the backup was lost, the accepted pair itself restores the old U-Boot:
`sudo firmware/bird-uboot-flash.sh write /dev/rdiskN kernel/work/bird-fixed-xor-pair/fixed-xor-pair.bin`
(its size bound is 0x10c014d, so pair it only with the matching kernel or a
smaller one), or the existing `mac-install-*` restore actions.
Nothing outside the U-Boot area is ever written, so the BIRD and STORAGE
partitions are untouched in every case.

## Is the boot clock right? (12.1 step 3)

The pre-kernel numbers so far all come from the ARM counter: the August
bootstage trace (2.63 s reset to `boot_jump_linux`) and the 2026-12-10
`boot-clock` offsets (2.78 s and 2.81 s from counter zero to Linux's boot
clock). Those two agree with each other. What does not fit is the 2.78 s
stopwatch for the whole power-to-usable path, which would leave only about
1.6 s before Linux. Either the counter does not start at SoC reset, or the
stopwatch started late (for example at the first light rather than the key
press).

`bird-reset-origin.py` settles it for warm resets without a stopwatch or video.
The device streams 1 ms heartbeats over USB SSH, syncs, remounts read-only and
resets itself with sysrq; the Mac stamps the last heartbeat on arrival. After
the reboot the Mac stamps a few boot-clock readings, which gives the true
reset-to-Linux time on the Mac's clock, and `bird-bench boot-clock` gives the
counter's claim. `counter_origin_error_ms` near zero means the counter starts
at reset and every `uboot_*` tick is an absolute time since reset. The PMIC
power-key path of a cold boot still needs the one 240 fps video from 12.1.

## Stage 2: fixed DRAM geometry (optional, higher risk)

The H616 SPL auto-detects rank, bus width, columns and rows by running the
full DRAM controller and PHY training sequence four to six times before the
final one. The RG34XX-SP has one DRAM part, so the detection result is fixed.

1. On the device: `python3 read-dram-geometry.py` (read-only, needs
   `/dev/mem`). It prints `DRAM_GEOMETRY=c,r,k,w` and refuses if the registers
   are ambiguous.
2. Build: `DRAM_GEOMETRY=c,r,k,w kernel/uboot-fast/build.sh`. This rebuilds
   SPL with [`optional/0101-bird-fixed-dram-geometry.patch`](optional/0101-bird-fixed-dram-geometry.patch)
   instead of reusing the accepted SPL bytes.
3. Install, verify and recover exactly as above. Compare `uboot_init_f` with
   stage 1: that tick contains all of SPL, so its drop is the saving. Check
   `MemTotal` is unchanged.

A wrong geometry means no boot, recovered from the Mac with the backup.

## Findings that shape what comes next

- **Card bus is at its ceiling.** The vendor device tree caps the SD slot at
  50 MHz high speed with signal-voltage switching disabled, and U-Boot's sunxi
  driver has no UHS support. 21.8 MB/s measured against 25 MB/s theoretical
  leaves about 10%. Bytes loaded are the lever: the kernel trim.
- **Stay on LZ4.** On the current kernel, `lz4 -12 -BD` saves only 0.4% over
  the shipped `-9`. zstd -19 is 23% smaller (13.48 MB vs 17.56 MB), saving
  about 190 ms of load, but zstd decompresses several times slower than LZ4 on
  a 1 GHz A53, which likely costs as much. The `uboot_booti` to
  `uboot_decompressed` tick measures LZ4's real cost on the device; revisit
  zstd only if that interval is small and the trimmed kernel is still large.
- **Falcon mode (SPL straight to Linux).** Feasible but not first. It would
  skip U-Boot proper (`uboot_init_f` to `uboot_booti`: relocation, driver
  model, FAT, extlinux). Costs: SPL has the data cache off, so LZ4 in SPL would
  be slow unless SPL gains MMU setup, or the kernel ships uncompressed; SPL is
  at 37 KB of a 48 KB limit; `spl_atf` passes the MPIDR rather than the DTB in
  x0 to BL33, so it needs a patch for a Linux BL33; and the DTB must carry
  bootargs, initrd range and memory baked in at build time. Decide with the
  stage 1 ticks: if `uboot_init_f` to `uboot_main_loop` plus the FAT overhead
  is under about 150 ms after this candidate, falcon is not worth its risk.
- **Kernel side.** The trimmed kernel boots under this U-Boot at any size up
  to 63.5 MB compressed. The current kernel prints `KASLR enabled` under QEMU;
  `nokaslr` or `CONFIG_RANDOMIZE_BASE=n` is a small free kernel-side win for a
  fixed device.
- **Smaller leftovers.** SPL and BL31 still print about 400 characters at
  115200 baud (about 35 ms). Quieting them needs a rebuilt SPL and a TF-A
  build with `LOG_LEVEL=10`; fold that into stage 2.
