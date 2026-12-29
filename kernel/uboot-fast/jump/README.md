# birdjump: run a candidate U-Boot proper without writing the card

The card's loader area holds SPL, BL31 and U-Boot proper. Testing a change
to proper normally means writing that area, which needs a recovery path and
physical access. birdjump instead loads a candidate proper from a running
Linux and enters it the way SPL/BL31 would, so the candidate then reads the
real card, decodes the real kernel and boots the installed system. The
normal selector and loader area stay intact. With `lab-fat` the host can
also prepare a disposable FAT image in a regular file on the data volume.
A watchdog reset returns to the card's own chain. Linux stops that watchdog
early, so it cannot recover a later failure.

What it measures: everything from proper's `board_init_f` entry to the
usable menu, on the same card, kernel, initramfs and system as a normal
boot. What it does not measure: ROM, SPL, DRAM training, BL31 and the
SPL→proper load. Those stay card-write experiments. The card and SD
controller are left by Linux, not SPL, so a candidate's card init cost is
matched between arms but not identical to a cold boot.

## How it works

* `main.c`, `tramp.S` (module `birdjump.ko`): reads the payload into a
  kernel buffer and registers a priority-255 restart handler. On restart,
  with only CPU0 online and the module armed, it arms the H616 watchdog
  (16 s), cleans the payload and trampoline to the point of coherency and
  issues `hvc #0` (HVC_SOFT_RESTART) to the Linux EL2 stub. The stub enters
  the trampoline at EL2 with MMU and caches off. The trampoline copies the
  payload to 0x4a000000 and branches to it, which is proper's normal entry
  state after BL31. Before the copy it cleans and invalidates every data
  and unified cache level by set/way. Linux otherwise leaves stale lines
  for the payload's addresses in L2, and a candidate that enables a cache
  before its own invalidate (for example the I-cache with the MMU off)
  executes them. Without this step good early-cache candidates hung. The ARM counter is not reset, so a jumped boot shows
  the previous uptime in `counter_minus_boottime`.
* `fit-payload.py`: turns a built `u-boot.itb` into proper's in-memory image
  (`u-boot-nodtb` + pad to 8 + control FDT), as SPL's `spl_fit_append_fdt`
  places it. The clean recipe reproduces the earlier inline loader's proper
  byte for byte (556c9b7d…).
* `build.sh`: `OUT=DIR build.sh NAME=ITEM[,ITEM]...` builds variants on top
  of the earlier inline recipe in the pinned ROCKNIX container. Items: `clean`,
  `ticks` (0002 counters + 0106 + 0107), `0110`, `0103`, `cfg:SYM=VAL`, or
  `patches/ITEM.patch`. `package` leaves the harness watchdog out and also
  writes `loader.bin` (see [the package](#the-private-package)).
* `device.sh` (on B): refuses unless Linux started at EL2 and only CPU0 is
  online, pins CPU0 at 1008 MHz, loads the module with the payload, arms it
  and requests a normal reboot.
* `beside.py UNIT LAB put FILES OUT` copies a finished build beside the installed one on A, B or C, so that `trial.py` can start it,
  and `remove` erases exactly that. It writes nothing before the unit has shown its own chip and card numbers, runs the build it selects and has room.
* `run.py OUT LABEL=PAYLOAD ... --rounds N` (host): ABBA order, battery,
  USB, voltage and temperature checks before every trial, waits for the new
  boot and the closed-lid CPU0 state, collects `bird-bench boot-sample
  --clock` and the `bird,boot-jump` / `bird,boot-stream` properties.
  Set `BIRDJUMP_KO` to the built module.
* `report.py OUT`: per-arm median [min–max] of proper's stage intervals,
  the handoff split (`fixup→jump_entry`, `cleanup→handoff`,
  `handoff→linux`) and stream statistics.
* `report.py OUT --archive-pairs GBA0:MBA0 GBA1:MBA1` compares consecutive
  control and candidate boots at each of two positions. Give one pair of
  labels per position. Repeat in both orders, keeping any slow samples.
  Use a dedicated series with the same instrumented loader, kernel, DTB
  and installed release. The normal restart goes in a separate directory.
  The report checks the boot chain, healthy samples, clock pairs, completed
  stream, safe-mode flags, CPU state and actual lengths from U-Boot.
  `sysboot_sizes` measures the mounted BIRD files even on a lab boot.
  Verify payload hashes and extents separately. Each saving is control
  minus candidate within one pair. The MMC interval is part of the archive
  interval and the clock origin cancels only within each boot.

Build the module against the installed kernel's exact config and
`Module.symvers` (`modules_prepare` in a 7.0.11 tree); MODVERSIONS is on
and module signing is off on this kernel.

## Patches

* `jump-tick.patch`: two counter readings in `boot_jump_linux()`, at entry
  and after `cleanup_before_linux()` immediately before the EL2 handoff,
  written into `/chosen/bird,boot-jump`.
* `early-caches-ticks.patch` + `early-bisect-b.patch` +
  `early-window-console.patch`: MMU, I- and D-cache on from `initf_dm`
  through `console_init_f`, page tables at 0x48000000, restored to the
  entry state before `dram_init`. `early-window-dram.patch` extends the
  window through `dram_init` (no further gain). Enabling them around the
  whole of `initcall_run_f()` still hangs (cause after `dram_init` not yet
  isolated: `arch_reserve_mmu` or relocation setup). `early-bisect-a`
  (on/off only) is the bisect control.
* `jump-detail.patch`: six counter readings inside the handoff (after
  bootstage, quiesce, the banner, `dm_remove_devices_active`,
  `cleanup_before_linux` and the PSCI/virt switch) in
  `/chosen/bird,boot-jump-detail`. Both handoff patches resolve the
  property while the MMU is on and write 32-bit halves afterward:
  after `cleanup_before_linux` every access is Device memory, an 8-byte
  store to a 4-byte aligned property faults, and an uncached libfdt walk
  costs about 24 ms.
* `fit-direct.patch`: puts the FIT's images behind its header, so SPL reads them
  [straight to their address](../../../docs/LOADER_START.md). The harness cannot
  show it. Not in the package.
* `cleanup-order.patch`: `cleanup_before_linux()` flushes the D-cache
  before turning the I-cache off, so its set/way loops run from the
  I-cache.
* `crumbs.patch`: every tick also written to DRAM 0x48ff0000 (cleaned to
  memory); `insmod birdjump.ko peek=1` prints the page. A watchdog reset
  plus a full Linux boot may overwrite it, so an empty page proves
  nothing.
* `stream.patch`: IDMA card reads in proper (SPL unchanged) and LZ4 kernel
  decode overlapped with the kernel's own read. booti falls back to the
  normal full decode unless the stream finished cleanly for the same
  source and destination. A block starts during a read only if it should
  finish before the bytes still to come. `stream-off.patch` keeps DMA and
  disables the overlap; `stream-verify.patch` adds CRC32 of the staged
  frame and the decoded Image to `bird,boot-stream`.
  A failed block read permits one card restart, identity check and PIO
  reread per boot. See [controller fault replay](#controller-fault-replay)
  for limits of the stall timers and 10 s polling budget. When
  bootcmd returns, `bird_boot_failed()` blinks the power light until a
  serial key instead of sitting at a silent prompt. The light itself has
  not been watched on a unit.
* `stream-faults.patch`: tests that path with `env:bird_fault=N`: 1 dead
  card, 2 data never arrives, 3 another card answers, 4 late controller
  error, 5 a lost small read. It notes that the stop was reached, ends the
  simulated fault and boots, so the result is in `bird,boot-fail`.
  `stream-stall.patch` and `stream-fault.patch` are the earlier single
  faults. The version before the 10 s limit recovered from a stalled clock
  in only 1 of 2 boots.
* `stream-defer.patch` (after `stream-zstd` when both are used): the last
  blocks decode behind the initramfs read instead of holding it back.
* `blkcache-keep.patch`: keeps cached sectors between file opens. Every
  open used to drop them and read the partition table, FAT and directory
  again.
* `cmd-trace.patch`: every card read of a boot, with begin and end, in
  `bird,boot-cmds`.
* `stream-soak.patch`: diagnostic. Rereads the kernel with DMA and with
  PIO, and copies it in RAM without the card, comparing CRCs, so a wrong
  transfer is told apart from a RAM fault. Result in `bird,boot-soak`.
* `stream-zstd.patch` (with `cfg:CONFIG_ZSTD=y` and
  `cfg:CONFIG_ZSTD_LIB_MINIFY=n`, after `stream`): the same overlap for a
  zstd kernel, at the same final address as LZ4. Its flags are set per
  object: U-Boot adds `-mstrict-align` after `ccflags-y`, so a directory
  flag leaves byte loads in the Huffman loops and decoding three times
  slower. Check `DW_AT_producer` after any change.
* `stream-place.patch`: records the entry address, copies, reservation and
  decoded size booti used. `run.py` also records where Linux says its code
  is (`kernel_phys`), which does not depend on the loader.
* `trial-once.patch`: one try of a second system without a card write, see
  [one-use trial](#one-use-trial). Not in the package.
* `cpu-clock.patch`: raises the CPU rail to 1.10 V and then its clock from
  1008 to 1416 MHz at the start of proper, the operating point Linux picks
  later. It uses polled register access, reads the voltage back, never selects
  an unlocked PLL, and stays at 1008 MHz on any doubt. Status, voltages and
  PLL are in `bird,boot-cpu`. Not in the package.
* `card-quick.patch`: shorten the first power-up waits in proper because
  SPL just read the powered card. The [retry](#which-setup-errors-get-a-retry)
  covers only the initial operating-condition exchange. One harness boot
  took 684.6 ms against 690.7 for the same build without it. Physical
  card recovery with it remains untested.
* `safe.patch` (after `card-quick`; needs `REGULATOR_AXP` left on): see
  [safe mode](#safe-mode). `safe-hang.patch` is bench only and hangs at a
  point chosen by one byte.
* `mmc-bounds.patch` after `safe` is for [host replay](#controller-fault-replay).
  Leave it out of card images.
* `stream-size.patch` and `stream-prefix.patch` are separate
  [guest experiments](#fat-and-stream-replay). Apply after `mmc-bounds`.
  Neither is in the installed loader.
* `lab-fat.patch`: bench only. `env:bird_fat_lba` makes the FAT code read a
  copy of BIRD kept in one contiguous file on the data partition, and
  `env:bird_lab_conf` names the selector. Card file changes can then be tested
  through the real FAT path without writing BIRD.
* `raw-kernel.patch`: experiment only. Reads the kernel from one known
  extent given by `env:bird_raw_lba` and `env:bird_raw_size`, so a kernel
  format can be tested without changing BIRD.

## The private package

Superseded by [the current loader](../README.md). In no release. It [cold-started from card B](../../../docs/BOOT_CONTRACT.md#cold-start-of-the-candidate-on-b-experimental)
on 2026-12-18. `build.sh` with the item list below and
`package` writes `loader.bin`: the first 40 KiB (SPL) of the installed
one-copy image unchanged, then a new FIT with the same BL31 and the
candidate proper.

    ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick,
    jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep,
    package,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,
    env:silent=1,cfg:CONFIG_REGULATOR_AXP=n,cfg:CONFIG_ZSTD=y,
    cfg:CONFIG_ZSTD_LIB_MINIFY=n

* `loader.bin` SHA-256
  `64155294f73f25b9423a4688f15e2dd5882bd7821483bd7351048954864d804a`,
  466,433 bytes, the same from two clean builds. It would occupy card bytes
  [8192, 474625), 54,456 more than the installed image.
* It reads LZ4 and zstd kernels. It needs no change to the card's files.
* The harness cannot run `loader.bin` itself. Its twin is the same source
  plus `harness-watchdog.patch`.

Harness results on B, proper entry to usable menu, ABBA, n=8 each, median
[min–max] ms, no hang or slow read in the 24 boots:

| | Entry to Linux | Entry to menu |
|---|---:|---:|
| Original loader code, LZ4 | 1106.70 [1105.25–1108.04] | 1299.64 [1295.46–1301.50] |
| Candidate, LZ4 | 642.34 [641.83–643.04] | 832.47 [830.83–836.43] |
| Candidate, zstd | 546.12 [545.67–547.04] | 738.92 [736.43–741.09] |

Both candidate rows read the kernel from one prepared extent
(`raw-kernel.patch`), which saves about 7 ms against FAT. The package's twin on
today's card files through FAT, LZ4, took 839.34 [835.35–840.13] against
1299.30 [1295.32–1300.77] for the original, n=5 each. A zstd kernel read
through FAT was first measured on the [next build](#zstd-through-fat-and-a-faster-cpu-clock).

What only a cold start on a unit with a recovery card can show, in order:

1. Power rails in Linux after a cold start. `CONFIG_REGULATOR_AXP=n` relies
   on SPL and BL31 having set them. The harness starts after Linux did.
2. Cold card init, SPL loading the larger FIT, and time from power-on.
3. The blinking light after a permanent card fault, and that the recovery
   card still starts.
4. The same on units other than B, with the RAM, rail and panel gates.

U-Boot's own device tree stays complete. An earlier `trim-dtb.py` saved about
20 ms more, but it removed the PMIC node. BL31 2.12.0 finds the PMIC there
(`x-powers,axp717`, `reg` and the parent bus) and without it PSCI power-off
does not cut power. The script now keeps that bus and node and drops only the
regulators and supplies, which BL31 does not read for this PMIC. The tree goes
from 35,784 to 6,309 bytes. **This version does not boot**: its one harness run
fell back to the card's loader through the watchdog (2026-12-18). Which of the
newly dropped nodes matters is open. Do not use it.

### zstd through FAT and a faster CPU clock

The same source plus `cpu-clock` and `lab-fat`, not packaged. All files,
including the kernel, go through U-Boot's FAT code from the contiguous copy.
Harness on B, ABBA, n=4 each, 20 boots, no hang or slow read, median
[min–max] ms:

| | Entry to Linux | Entry to menu |
|---|---:|---:|
| LZ4 | 646.64 [646.39–647.27] | 839.01 [836.66–841.27] |
| zstd | 549.64 [548.34–550.19] | 742.64 [741.34–745.19] |
| zstd, 1416 MHz | 525.31 [525.24–525.40] | 689.82 [689.35–691.26] |
| zstd, `rodata=noalias` | 537.61 [537.05–537.77] | 730.79 [726.77–731.68] |
| zstd, both | 515.51 [515.21–515.83] | 681.01 [678.21–682.83] |

* The clock saves 24 ms before Linux and 28 ms after it, because Linux stays
  at the loader's clock until its own frequency driver starts. Only a few
  boots on one unit: run at least 60, and other units, before adopting it.
* **The CPU rail was at 0.90 V at loader entry in all 9 boots that read it**
  (DCDC1 register 0xa8), with the CPU at 1008 MHz. Linux had left it there,
  and nothing before U-Boot proper is known to raise it on a restart. This
  patch reads it, sets 1.10 V and checks that before touching the clock. The
  boots without the patch ran at 1008 MHz without reading or raising the rail.
  Whether 0.90 V is too low for some units is open. It is one candidate cause
  for the two unexplained hangs of earlier versions, with no evidence for it
  yet. SPL runs before this patch and stays exposed on a restart.
* `rodata=noalias` lets the kernel map RAM with large blocks. It weakens the
  write protection of the kernel's read-only data through its second mapping,
  which the owner accepted on 2026-12-21. The [kernel recipe](../../../docs/IDLE_MEMORY.md#large-pages-for-the-ram-map)
  now does it by default. The rows above without it are the older kernel.
* Each megabyte of compressed kernel costs about 42 ms of reading.

### The kernel before its clock starts

An instrumented lab kernel (same config, counter readings in `start_kernel`,
collected by `run.py` as `early`), one harness boot each at 1416 MHz:

| ms | Today | `DEFERRED_STRUCT_PAGE_INIT` |
|---|---:|---:|
| `mm_core_init` | 53.4 | 6.4 |
| `mm_core_init_early` | 9.9 | 1.1 |
| `paging_init` | 9.4 | 9.4 |
| Handoff to `time_init`, total | 84.1 | 28.3 |
| Linux clock to usable menu | 166 | 181 |
| Entry to usable menu | 691.6 | 651.1 |

Most of this time sets up the records for 2 GiB of RAM pages. Deferring it
moves part of the work behind other boot steps and saved about 40 ms net.
Five more boots each gave the same 39 ms ([table](#the-safe-mode-package)). It
costs no memory on B: 50 s after boot with caches dropped, `MemAvailable` is
1,888,808 kB [1,888,044–1,891,504] with it and 1,881,528 kB
[1,881,196–1,884,032] without (n=3 each, alternating). Linux sets up the rest
in 20 ms before init.

First game start, request to running sound device, 45 s after boot on B, lid
closed, installed system with the instrumented kernel:

| Run | With | Without |
|---|---:|---:|
| Unbalanced, n=5 each | 7119 [7010–7146] | 6958 [6953–7036] |
| Balanced, normal boot before each, n=4 each | 7105 [7040–7135] | 7075 [7025–7088] |

In the first run the kernel with it always booted after the other one, with no
normal boot between. The balanced run shows no clear difference, and CPU, process
start, page touch, copy and random read workloads agree within about 1.5%. A cost
of a few tens of ms is not ruled out.

[kernel.sh](../../../tools/system/kernel.sh) now enables it. The resulting kernel
and image pass the system guest. Module symbol checksums change, so this Image
needs the SYSTEM built with it. The source kernel's own
game start is not measured here.

### Smaller files for the source kernel (Experimental)

Sizes on the Mac, zstd 1.5.7 level 19, source kernel of 2026-12-18:

| Bytes | Today | zstd |
|---|---:|---:|
| Kernel | 8,439,040 (LZ4) | 6,190,547 |
| Early archive, both parts as one | 2,170,235 (gzip) | 1,804,386 |

The smaller kernel saves 2.2 MB of reading, about 95 ms at the 42 ms per
megabyte above, not measured. It needs a loader that reads zstd, which only
card B has.

The archive was measured through the harness on B (2026-12-19, n=5 each,
a zstd encoding of the installed kernel). Linux decodes it, so any loader works. The test adds the
source archive's files, unused, to the installed one, 5.9 MB in all. Median
[min–max] ms:

| | Stored bytes | Read | Linux to usable | Entry to usable |
|---|---:|---:|---:|---:|
| Installed archive alone | 445,154 | 19.0 | 166 | 684.9 [679.2–686.2] |
| Both, gzip | 2,616,034 | 110.3 | 223 | 833.2 [831.5–837.0] |
| Both, zstd (void) | 1,807,507 | 76.8 | 217 | 793.9 [791.6–794.4] |

Carrying the files at all costs 148 ms with gzip. The installed kernel holds
its own copy of such files inside the Image, so this is not the source system's
loss against it. [early.sh](../../../tools/system/early.sh) now replaces `fsck`,
`blkid`, libmount and libblkid with [early-blkid.c](../../../tools/system/early-blkid.c)
and [early-fsck.sh](../../../tools/system/early-fsck.sh), which know the one card
layout. A second run the same day, n=5 each, same method:

| | Stored bytes | Read | Linux to usable | Entry to usable |
|---|---:|---:|---:|---:|
| Both, gzip, as before | 2,616,034 | 110.5 | 222 | 833.0 [832.3–835.1] |
| Small tools, gzip | 2,151,138 | 91.1 | 210 | 800.8 [796.7–803.5] |
| Small tools, zstd (void) | 1,507,212 | 64.3 | 200 | 764.7 [763.3–767.6] |

The zstd rows overstate zstd. The installed archive repeats the source
archive's files, and one zstd frame stored that second copy in 3 KB, which no
real archive has. The source files alone are 1,705,505 bytes with gzip and
1,503,988 with zstd, a saving of 201 KB. A fair run, with the installed part left
in gzip, gave 797.4 ms [794.4–799.0] against 798.4 [797.4–799.7] (n=5 each). The
read is 8 ms shorter and Linux takes 7 ms longer. Keep gzip.

The harness unpacked the source files and ran the installed tools. The
source tools match util-linux on labeled
FAT32 volumes in a container and pass `test-early-volume.sh`. The
source system's guest boot passes with them at 512, 1024 and 2048 MiB, from the
real `/init` and its FAT check through to services. A static BusyBox and
checker were estimated to save about 70 KB more with gzip at that point.

Considered and not pursued: 1.8 V (UHS) card mode. The card slot's supply is
shared and always on, so the card cannot be power-cycled. After a switch to
1.8 V a warm reset could leave the boot ROM unable to read it. The vendor and
Linux device trees both forbid the switch on this slot.

### Early archive comparison

B/B, 2026-12-19 local time. Both source bases used the same guarded FAT
dispatcher and fixed label reader. The first retained glibc. The second
linked BusyBox and dosfstools to a [shared musl build](../../../tools/system/README.md#early-tools).
Both used the same separate gzip overlay. Source-only archives were
1,705,339 and 969,083 bytes. No codec change.

For birdjump the two source members were prefixed under an unused directory
and followed by the identical installed 445,154-byte archive. Keep each
member independently compressed to avoid deduplication. Both arms in the same FAT image
used the same 7,931,849-byte zstd encoding of B's installed kernel, unchanged
DTB, 299-byte selector, same lab proper and 1416 MHz setting. Place two
copies of each archive in opposite order within one disposable FAT image.
Verify every backing sector maps contiguously and the raw readback matches
the image digest. Reject fragmentation before arming. Never retarget the
installed selector.

Ten adjacent pairs with order reversed within each position. All 20
restarts reported fast mode, cleared count, consumed stream, expected file
lengths and kernel placement, usable input and healthy services. Each
kernel decoded all 253 blocks during transfers. No 245 ms stall occurred.
Median [min–max] ms, including every start. Savings use paired differences.

| Interval | glibc | musl | Paired saving |
|---|---:|---:|---:|
| Archive bytes read by sysboot | 2,150,626 | 1,414,882 | 735,744 bytes |
| Archive read | 91.77 [91.46–92.09] | 61.11 [60.63–61.81] | 30.51 [30.08–31.37] |
| Proper entry to Linux | 592.48 [591.66–594.67] | 562.15 [560.47–563.80] | 31.06 [28.52–31.71] |
| Linux to usable | 206 [206–210] | 183.5 [182–187] | 23 [19–27] |
| Proper entry to usable | 799.62 [797.66–803.53] | 746.64 [742.47–750.35] | **53.50 [50.26–58.36]** |

Position medians were 54.71 and 52.86 ms (five pairs each). The interval to Linux
includes the archive read. The harness unpacked the source files and ran
the installed programs. The extra installed member, names, paths, kernel and jump entry
all limit extrapolation to a cold start. Keep the earlier fair 1 ms gzip
versus zstd result separate. Do not add timings from different series.

The installed system took 1177.7 ms from the counter to usable before the
series and 1176.8 ms on the ordinary restart afterward (one sample each).
B kept the same loader, full 16 MiB prefix, selector and release. The test
image was removed after readback.

### Critical path

Earlier candidate with zstd, median ms of the 8 boots above. See the
[later B measurements](#time-outside-file-reads) for the safe-mode build.
Work in one row must
finish before the next row starts unless the last column says otherwise.

| Stage | ms | Owner | Waits for | Overlap |
|---|---:|---|---|---|
| ROM, SPL, DRAM, BL31, proper load | about 336, inferred | SPL, BL31 | power | none. Inferred from other boots (installed loader's counter at Linux minus proper's time), never timed directly |
| Early setup, relocation | 34.4 | proper | DRAM | none |
| Drivers and card init | 22.2 | proper | relocation | none |
| Selector | 25.3 | proper, card | card init | none |
| Kernel read and decode | 329.3 | card bus | selector | decoding runs inside the read and adds about nothing |
| Initramfs, DTB | 22.0 | card bus | kernel read | leftover LZ4 blocks decode here |
| Placement and final DTB | 6.9 | proper | all files | none |
| Handoff | 9.4 | proper | final DTB | none |
| First kernel instructions to its clock | 96.7 | kernel | handoff | not loader work |
| Linux to usable menu | 193 | OS | kernel | not loader work |

The kernel read is now limited by the card bus (about 23.8 MB/s), so the next
large gains are a smaller kernel and the 290 ms after handoff.

## One-use trial

A lab item in no item list. [bird-boot's fallback](../../bird-boot/README.md#a-new-build-that-hangs) uses the same word and replaces it: don't build both into one loader.

An ordinary boot cannot count attempts without a card write, and proper has
no FAT write support. `trial-once.patch` uses an RTC scratch word instead
(`0x0700011c`, Linux `nvmem0` offset 28). Linux arms it after it has
verified the second system. Proper marks the word used and reads it back
before it opens `/extlinux/trial.conf`, starts the 16 s watchdog, and resets
if the trial selector fails. So one arming gives at most one try, and every
failure ends in the normal selector. A boot without a trial costs one
register read.

Checked on B with the harness, once each:

| Case | Result |
|---|---|
| Not armed | normal boot, word untouched |
| Armed, selector good | booted through the trial path, word used |
| Word already used | normal boot, word still used |
| Armed, trial selector missing | reset, installed loader started the normal system, word used |
| Armed word across a plain restart, and across a watchdog reset | word kept |

The good case pointed at the normal selector, because B's card holds no
second system.

Limits: the word is not authenticated and says nothing about the system.
Whether it survives power-off is unknown; losing it only cancels the trial.
Linux's watchdog driver stops the timer, so a trial that hangs later needs
its own userspace watchdog. It needs an adopted loader.

## Safe mode

In the [one loader](../README.md) and on B's card since 2026-12-19. After an
unfinished fast start the next start uses a conservative path. It skips
early caches, keeps SPL's CPU clock, reads without DMA, restores the
card protocol waits, rereads sectors at every open and sets up the rails
again. A real hang with the loader on a card remains untested.

An RTC scratch word (`0x07000118`) counts starts that did not finish. Proper
raises it and starts the 16 s watchdog before anything else, and clears it
right before Linux. No card write. The first unfinished start is followed by a
safe start with the watchdog, the second by a safe start without it, so a
lasting fault stops and shows instead of looping. Switching off in the middle
of a start costs one slow start. `count.patch` (after `safe`, in no loader yet) leaves the
count to a build that says `bird.unfinished=1` and watches later starts too, for a bird-boot
that ends the chain itself ([rule](../../../docs/LOADER_LOCK.md#how-a-chain-of-failed-starts-ends)).
`/chosen/bird,boot-safe` reports the count
and whether the watchdog was armed.

Harness on B, once each, all as designed:

| Case | Result |
|---|---|
| Clean start | fast path, 683 ms to usable with zstd, word cleared |
| One unfinished start before | safe path, 1187 ms with LZ4, 1353 with zstd, word cleared |
| Two before | safe path, watchdog off, word cleared |
| Hang at entry, in the main loop, or at the kernel read | watchdog reset, count 1 |
| Hang in a safe start | watchdog reset, count 2 |

The harness returns to the card's own loader after a reset, so hang and safe
retry in one sequence still need this build on a card. It also needs the
`harness-watchdog` change, because the stock driver stops the watchdog. Not
covered: SPL, BL31, and a hang in Linux after the word is cleared (the
watchdog still resets it, into a fast start).

## The safe-mode package

Today's loader is this item list plus `0110,0103`, with a new first stage.
The [exact command](../README.md#build) reproduces it. This section records
the package before that.

`7b370b2a2bdb219bb90ab6a7870e94a90a6de09a2876b8361fdedc2999557a7a`, 474,169
bytes, the same from two builds. On card B since 2026-12-19
([cold starts](../../../docs/BOOT_CONTRACT.md#the-safe-mode-loader-on-b-2026-12-19-superseded)). Items: those of `64155294` without
`cfg:CONFIG_REGULATOR_AXP=n`, plus `harness-watchdog,cpu-clock,card-quick,safe`.
Its SPL and BL31 are unchanged. Same source through the harness on B
(2026-12-18, five rounds in changing order, one boot per row and round), with a
normal restart through `64155294` on the card as the last row. Median [min–max]
ms, all 20 harness starts on the fast path, no hang or slow read:

| n=5 each | Entry to Linux | Linux to usable | Entry to usable |
|---|---:|---:|---:|
| LZ4, as on BIRD today | 616.2 [615.9–616.3] | 164 | 780.2 [778.9–781.2] |
| zstd | 518.9 [518.4–519.1] | 165 | 683.4 [679.9–685.0] |
| zstd, instrumented kernel | 519.0 [518.9–519.3] | 164 | 683.3 [681.9–686.0] |
| zstd, instrumented, deferred page init | 463.1 [462.7–463.5] | 182 | 644.7 [642.3–648.1] |
| `64155294` from the card, LZ4 | 646.4 [645.5–647.6] | 204 | 850.3 [846.6–850.5] |

The harness rows read a contiguous copy of BIRD, the last row reads BIRD
itself. The deferred kernel refuses `birdjump.ko`, so follow it with a normal
boot.

### Which setup errors get a retry

The [first-setup change](patches/card-quick.patch) retries an error
returned from `__mmc_get_op_cond` once with full protocol waits.
Safe mode uses the full waits on both attempts. Both modes poll the
controller reset bits. The Sunxi driver has no separate `reinit`
callback to repeat the initial controller probe here.

A diskless guest called the linked [block probe](https://github.com/u-boot/u-boot/blob/v2026.01/drivers/mmc/mmc-uclass.c#L501-L516)
with scripted SD commands. In both paths of `7b370b2a`, failing the
first CMD0, CMD55 or ACMD41 led to a second CMD0 and successful setup.
Failing CMD0 twice returned an error. A single failure of CMD3, CMD9,
CMD7 or the first CMD6 capability query returned an error **without**
a new CMD0. CMD2 and ACMD51 had their own command retries. These are
initialization failures before the first file read. The later PIO
reread policy cannot recover them.

The configured `sysboot mmc 0:1` path returns a failed block probe to
the file lookup. Returning from autoboot reaches `bird_boot_failed`.
The [RTC and watchdog](#safe-mode) govern the next start. The guest
tested the probe's return, without a physical controller, power cycling
or a watchdog reset. None of these scripted errors has been identified
as the cause of the intermittent slow reads.

### Time outside file reads

From the first two harness arms above, fast path with the safe-mode
design, n=5 each. Run `report.py OUT lz zs` on paired boot and trial
records. Each row below is the median [range] in ms. Subtract within
each boot before summarizing.

| Interval | LZ4 | zstd |
|---|---:|---:|
| Entry to handoff | 531.51 [531.49–531.58] | 434.07 [434.02–434.10] |
| Four files' recorded reads | 452.49 [452.42–452.50] | 356.84 [356.83–356.86] |
| Entry to handoff outside those reads | 79.07 [79.02–79.08] | 77.23 [77.19–77.24] |
| Handoff to Linux clock origin | 84.65 [84.44–84.71] | 84.82 [84.32–85.01] |

The read counters include successful block reads, stop and any decode
inside them. Other work includes card setup and can include failed
attempts. Keep the cost of loading proper and time after handoff separate.
The report omits the subtraction without all four read counters, valid
nested intervals and the final jump. A smaller n on a row is the
number with that measurement.

Both selector medians were 19.00 ms. About 1.15 ms preceded the
`getfile` call, 2.65 ms was in its reads and 15.20 ms was elsewhere
inside it. The first file access can enter `mmc_blk_probe` and
`mmc_init` after the earlier `mmc_initialize` marker. The selector
completion tick precedes parsing. Do not count the whole interval as
the cost of extlinux.

## Slow card reads

Eight of the first 179 recorded boots on B were slow. Two were ordinary
boots with no command trace. In all six with loader detail, reading the
selector took **245.42–246.69 ms** for eight reads totaling 10 KiB.
The kernel then took 1254–1258 ms in three regular FAT trials (22 reads),
about 825 ms over their controls. In two single-read kernel trials the
excess was 153–156 ms. The sixth was a repeated-read soak. A DTB could
still take just 4 ms. All returned the right data. The stage totals
cannot distinguish a slow command from repeated short waits.

None of the next 108 boots showed it. Writes (64 MiB plus 2,000 small sync
writes) and an 8 GiB read (three boots) did not reproduce it. Joining
the six 10-minute RAM, GPU and card loads by the previous boot ID shows
that the first three were followed by slow starts and the next three by
normal starts. Two normal starts had the same 622–623 second interval
from workload launch to restart as the slow ones. The other followed
after 673 seconds and used a different kernel reader.

The preceding loads ran two concurrent direct readers along with RAM
and GPU work. Their worst **whole 64 MiB** passes ranged from 8.596 to
8.759 seconds before the slow starts and 8.212 to 9.108 before ordinary
starts. Each pass comprised 1 MiB reads, including time waiting for
other work. No individual command was timed. Pre-restart SoC readings
also overlapped (46.6–50.9 versus 47.4–50.1 °C). Neither maximum separates
the groups. The [PHY snapshots and data checks](../../../docs/BOOT_CONTRACT.md#power-rails-across-boot-verified-on-b)
are from the preceding boot, before any restart or retraining.

Match the six detailed slow boots by recorded payload name and loaded
file sizes on the same system. Relative to their ordinary controls
(2–12 per arm), time inside the four files' MMC reads rose by
885–2,619 ms. The two decoder counters together differed by −0.28 to
+0.11 ms and the recorded MMC init interval by less than 0.002 ms.
The old zstd decoder moved 94.88 ms into the read and left 94.77 ms
less at its end. Do not sum concurrent time or apply this split to the
current decoder. These observations localize the excess to the read
intervals. They do not distinguish card, bus, controller or polling.

Across the six matched cases, the extra selector read time was
242.58–243.84 ms. The time before its file call differed by at most
0.002 ms and the rest of that call outside reads by at most 0.009 ms.
In the 11 ordinary command traces (earlier builds), 20.879–20.892 ms
elapsed from the file marker to the first command at LBA 0. Only
0.159–0.167 ms remained outside the recorded reads after that point.
No individual command trace covers a slow start or the later 15.20 ms
interval. Shortening setup alone would leave the observed excess.

#### Looking for shorter pauses

The selector threshold could miss one delayed read later in a boot.
Group the 370 [paired timelines](#a-later-delay-with-prompt-partition-discovery)
with complete file data by recorded payload path, release and the
length, command count and sector count of each file. Compare **all**
pairs within each group, without selecting on elapsed time. Of 79 groups,
52 had repeats (343 starts). Pairs share boots and are not independent.

* Of 1,725 pairs, 1,697 had two ordinary starts. The largest absolute
  differences in cumulative read time were 0.51 ms for the selector,
  1.51 for the kernel, 0.60 for the archive and 0.29 for the DTB
  (rounded up). No pair showed an isolated 30 ms increase.
* All 27 pairs with one slow start differed by at least 242.55 ms on
  the selector and 152.91 ms on the kernel. The one pair of slow
  starts differed by only 0.49 ms on the selector but 185.80 ms on
  the DTB.

These data favor catching an episode from its **first file**. Keep
the later reads too. The totals can hide offsetting changes, a delay
common to a whole group or a changed physical placement. The 27 single
starts have no control by this rule.

#### Bus time in ordinary reads

The tree's 150 MHz maximum is a ceiling. [SD High Speed](https://github.com/u-boot/u-boot/blob/v2026.01/drivers/mmc/mmc.c#L197-L212)
requests 50 MHz. In a diskless guest the linked SPL and both versions
of proper (inline and safe-mode builds) gave the same result with the
default H616 PLL value `0xa8003100` and RAM-backed registers.
At 400 kHz the [module clock](https://github.com/u-boot/u-boot/blob/v2026.01/drivers/mmc/sunxi_mmc.c#L67-L180)
was `0x8000020e` (24 MHz / 60). At 50 MHz it was `0x8100000b`
(600 MHz / 12 after the [fixed divider](https://github.com/gregkh/linux/blob/v7.0.11/drivers/clk/sunxi-ng/ccu-sun50i-h616.c#L432-L441)).
This checks the divider calculation only. Neither card negotiation
nor the frequency at the pins was measured.

At four bits per clock a 512-byte [SD frame](https://users.ece.utexas.edu/~valvano/EE345M/SD_Physical_Layer_Spec.pdf)
takes at least 1,042 clocks (Fig. 3-7). Each line carries one start bit,
1,024 data bits, 16 check bits and one end bit. Even with zero time
for commands and between frames at 50 MHz,
the 19,939-sector read at LBA 38,728 alone takes at least 415.53 ms.
Earlier B command traces give these median [range] times in ms.

| Trace | Large read | Sum of all reads | Minimum for all frames |
|---|---:|---:|---:|
| 28 reads, n=9 | 423.31 [423.28–423.34] | 452.38 [452.05–453.06] | 437.79 |
| 46 reads, n=2 | 423.27 [423.26–423.27] | 456.82 [456.70–456.95] | 438.72 |

At fixed bytes and mode, other costs inside the large command account
for at most 7.82 ms. The slow starts don't fit a uniform loss of
bandwidth either. Scaling each single-pass kernel's excess by the
ratio of selector to kernel sectors read predicts just
0.15–0.83 ms extra on the selector, versus 242.58–243.84 ms observed
across those five starts. Keep looking at discrete waits and their
positions, including the small reads.

### Where to look for a pause

The repeated-read experiment retained maxima for both transfer paths.
In the slow start the five DMA rereads peaked at 1,257.534 ms and the
five PIO rereads at 1,158.024 ms. In the next three starts both maxima
were below 431 ms. Both modes can be slow. Neither a DMA-only explanation
nor an explanation limited to FAT lookups accounts for all the evidence.

One testable model is a wait on entry to each aligned 2 MiB region of
a command. Count a region again on a separate command. Match each slow
arm to its ordinary boots as above.
The six selector excesses divided by eight give a median 30.3765 ms per
request. Use that value unchanged for the kernel. The two ordinary
46-command traces supply the FAT positions, and the two raw arms supply
their own addresses. The slow boots recorded only stage totals.

| Single-pass kernel | Starts | Requests | Regions | Model excess | Observed excess |
|---|---:|---:|---:|---:|---:|
| FAT LZ4 | 3 | 22 | 27 | 820.17 ms | 823.98–827.53 ms |
| One extent LZ4 | 1 | 1 | 5 | 151.88 ms | 152.94 ms |
| One extent zstd | 1 | 1 | 5 | 151.88 ms | 155.59 ms |

Counting just commands misses by up to 159.25 ms. Counting 2 MiB chunks
from each request start misses by up to 37.74 ms. Aligned regions miss
by up to 7.36 ms. This is a fit to five earlier cases. The size is not
identified. Of integer widths from 128 to 32,768 sectors, 121 fit within
10 ms. Some later files had zero excess. Neither the duration of a slow
episode nor an internal card boundary can be inferred from these totals.

Card B actually advertises a **4 MiB** allocation unit. Its cached
SD Status bits 431:428 held 9 ([Linux decoding](https://github.com/torvalds/linux/blob/v7.0/drivers/mmc/core/sd.c#L268-L281),
[size table](https://github.com/torvalds/linux/blob/v7.0/drivers/mmc/core/sd.c#L49-L55)).
Linux reported a preferred erase size of 4,194,304 bytes. This is an
[erase hint](https://github.com/torvalds/linux/blob/v7.0/drivers/mmc/core/core.c#L1392-L1406).
Counting 8,192-sector regions from LBA zero gives 25 waits for FAT and
three for each raw read, missing by 61.81–68.12 ms. Even shifting the
origin, 15,492 sectors can intersect at most three such regions. The
zstd residual alone stays at least 64.46 ms. Keep allocation policy
separate from the pause hypothesis.

A discriminator is the **position** of each wait within a long read.
At LBA 38,728 the first interior 4,096-sector boundary is 2,232 sectors
in. A 64 KiB descriptor covers sectors 2,176–2,303 of this command.
In the earlier raw zstd case the first boundary is five sectors in, so
two waits could share the first descriptor. Look for the initial gap,
then successive gaps, accounting for CPU work. A late response, a wait
after the last descriptor, a whole gap spent decoding, or pauses drifting
with request starts would point elsewhere. Do not realign files, change
timeouts or infer savings from the fit.

#### Repeated reads during one slow start

The [soak](patches/stream-soak.patch) retained maxima, not the order in
which they occurred. In the linked build the kernel interval covers the
first read and ten alternating DMA and PIO rereads, 242 commands and
220,418 sectors in total. Each whole-file timer contains its own MMC
intervals. It excludes the following RAM check. The three controls and
one slow start used the same payload and passed all copies.

| Time in ms | Ordinary range | Slow start |
|---|---:|---:|
| Sum of successful MMC reads over 11 loads | 4724.31–4725.75 | 7102.03 |
| Longest DMA reread, entire file call | 430.637–430.793 | 1257.534 |
| Longest PIO reread, entire file call | 429.769–429.907 | 1158.024 |

Even assigning both longest calls entirely to reads and allowing
1 µs rounding each leaves at least 4686.47 ms across nine loads.
At least **one more** call took 520.71 ms or longer. We cannot locate
it in the sequence. A constant 27 waits per load over all 11 loads
would add 9022 ms at the selector-derived rate. The observed excess
over the median was 2377 ms. A future replay must allow the delay
to disappear during a series. Neither a single outlier nor a permanent
per-command charge describes this run.

As a check, let one episode start before the selector and stop after
any number of the 297 kernel regions. At 30.3765 ms each, compare the
sum and both maxima with their respective excesses over the ordinary
medians. Minimize the largest absolute difference. The best count is
78 (27 initial, 27 DMA, 24 PIO), with differences of 7.59, 6.67 and
0.85 ms. The next best count misses by 31.23 ms. The best count stays
78 using any one ordinary control or any one selector rate. This
depends on the assumed order. Even limiting delays to those three
counts, 75 assignments to the eleven calls give the same predictions
if pauses can resume.

In a host replay of this example, the last scripted wait was in read
73 counting from the selector, 10,424 sectors into the first large PIO
reread. The [diagnostic buffer](#sd-read-observations) stopped at read
64. Changing the last count from 24 to 23, 25 or 27 gave the same
retained gaps. The replay excludes RAM checks and work between calls.
Use a single ordinary pass to locate intervals on B. The soak is a
poor fit for both the trace capacity and the current 10 s budget.

#### Ordinary restarts outside the jump harness

Two successive B/B software restarts of the earlier inline loader,
`n-ctl-1` and `n-ctl-2`, used the normal selector and `v6.23-full`.
The second followed a ten-minute combined load. Counter start to Linux
was 1444.06 and 3123.47 ms, an increase of **1679.40 ms**. Card message
to partition listing was 2.79 and 33.19 ms. Neither boot recorded
individual commands. Both are in the [411-start sample](#partition-discovery-after-a-slow-read).

For an offline comparison, run the [linked SPL reader](../../../docs/BOOT_CONTRACT.md#firmware-reads-before-u-boot-proper-guest)
and call the resulting proper's partition, FAT and decoder functions
in the same guest. Reconstruct B's file positions in RAM, substitute
an equal-length selector and compare all file bytes and the expanded
Image. Use the ordinary card path and both RTC cases for safe mode.
The earlier FIT rebuild matched `44985c20` byte for byte. The 46-read
paths matched both traces with cache invalidation on open. The 28-read
path matched all nine with cache reuse. These traces came from earlier
diagnostic builds.

| Saved loader, RAM replay | FIT reads | Selector / kernel / archive / DTB reads | 4096-sector regions including FIT |
|---|---:|---|---:|
| Inline 250f2996 | 2 | 8 / 22 / 8 / 8 | 53 |
| Safe-mode loader 7b370b2a, fast | 2 | 7 / 17 / 2 / 2 | 35 |
| Same, either safe case | 2 | 8 / 22 / 8 / 8 | 53 |

Charging each region 30.3765 ms gives 1609.95 ms for inline. That leaves
69.45 ms of the increase unexplained (63.98–72.30 ms across the six
selector-derived rates). This extrapolation assumes the pauses span
every read, which the repeated-load trial contradicts on longer runs.
The replay omits ROM, card setup, DRAM, BL31 execution, relocation,
selector parsing and all bus timing. The residual does not locate a
delay. No current fast or safe start on B has a matched stall trace.

### Equal-length SD read control

The sequential [sdlat](../check/sdlat.c) summary can miss this effect.
At 23.8 MB/s a 1 MiB request takes about 44 ms. After the first 64
requests, a fourfold threshold would suppress even an extra 30 ms.

The Linux bench mode `sdlat --regions FILE FIRST_LBA REGION_SECTORS`
records every read. Both numbers are in 512-byte sectors relative to the
start of the opened file, multiples of eight and at least 192. Each group
reads 64 KiB ending 32 KiB before the proposed boundary (L), straddling
it (X), and starting 32 KiB after it (R). Advance two regions per group.
Use each ordering once, six groups, 18 disjoint reads, 1.125 MiB total.
CSV output follows the last successful read. A short read fails the batch.

Compare X with its two neighbors within a group, retaining order, start
time, elapsed time and thread CPU time. In the original 24 MiB example
(starts 4096 and 4608, width 4096), a scripted 30.4 ms penalty on each
crossing affected six X reads and none of the other 30. The same pattern
fits 25 integer widths even with the first boundary fixed at sector zero.

The [host test](../../rocknix/tests/test-uboot-sdlat.py) now uses a
disposable 52 MiB file with four disjoint schedules. Keep the stride
parameter at 4096. For a periodic delay at multiples of 4096 sectors
the expected results are

| First sector | Comparison | Delayed reads out of 18 |
|---:|---|---:|
| 4096 | Odd multiples | 6 X |
| 2048 | Half-width control | 0 |
| 53184 | X ends just before a boundary, R starts on it | 0 |
| 8192 | Even multiples | 6 X |

A start or end exactly on the boundary costs no extra region. An
8192-sector period shifted by 4096 matches the first three rows and
predicts no delay in the fourth. Checking all integer widths of at
least 128 sectors and all offsets leaves only 4096 at offset zero for
the full 72 scripted observations. This requires exact crossing events
and absence of any other delay. Linux AArch64 completed all 72 direct
reads on a temporary regular file. These test the method only. Linux
may split reads, file offsets need not be physical LBAs, and host
scheduling can inflate elapsed time.
Neither an isolated Linux result nor an absence of stalls there can
locate a pause in firmware. Keep the loader trace as the primary test.

### SD read observations

Bench only. Append `sd-phases` after `mmc-bounds`. Start with the
[ordinary FAT walk](#fat-and-stream-replay) and exact stream length.
The ordinary harness collects `bird,boot-sd` after startup. Neither the
control nor its diagnostic is installed. The controller loops and
cache layout change under instrumentation. Keep an uninstrumented control.

For retained trials, including the older `cmd-trace` format, run

```sh
python3 -B kernel/uboot-fast/jump/sd-report.py "$OUT" --window-sectors 4096
```

The report joins trials to Linux samples by boot ID. One JSON object
per traced boot includes card-to-partition time and the selected disk.
Window counts are optional arithmetic over recorded commands. The old
format measures only the outer command interval. All 344 commands in 11
old traces reproduced their LBAs, lengths and intervals. None was slow.

Check coverage before interpreting an empty gap list. `omitted_reads`
counts commands beyond the trace limit. It is unknown for an untraced
boot or a full legacy buffer. `omitted_gaps_in_recorded_reads` counts
only gaps lost in the first 64 commands. In a diskless 128 KiB split
LZ4 replay the safe path issued 102 reads. A 246 ms pause outside the
first 64 left **no gap record**. With region waits, 66 gaps occurred
within those 64 reads and 64 fit. Neither total covers the last 38 reads.

A timeout need not end in another data event. `tail_us` spans the last
observed progress through driver exit, or issue through exit when no data
arrived. It is null before issue. The scripted MBR timeout gave
2,001,000 µs and zero gaps. This interval includes CPU work and cleanup.
It cannot identify how long the card held the bus.

Use `--timeline` to include ordinary controls without a command trace.
An untraced boot has null `reads` and `total`. With four valid file
intervals, `file_reads` includes the lengths reported by the loader,
read time, sectors and command count per file. The mounted release
can have different lengths. A retry spanning file boundaries can leave
only the Linux results. Compare `linux_steps_ms` and `ready_ms` separately
from `cumulative_tf1`, which includes the diskstats sampling uptime.
The [read milliseconds](https://docs.kernel.org/6.18/admin-guide/iostats.html)
sum request times, including concurrent waits. Never add them to elapsed
time. A trial without a matching boot ID stops the report for that arm.

Within `file_reads`, `from_selector_ms` measures from the selector's
getfile marker to the start of this file call. `call_ms` spans the
whole call and `ms` covers its reads. With a paired, frequency-matched
counter sample, `linux_origin_from_selector_ms` gives both bounds on
the Linux clock origin. The three Linux log stamps in `sd_milestones_us`
mark host initialization, the card message and the partition listing.
They include kernel work and logging and cannot time individual reads.
When the kernel also prints a unique matching disk announcement,
`card_to_disk_us` and `disk_to_partitions_us` split the last interval.
[Linux prints the disk capacity](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/block.c#L2641-L2650)
before registering the disk and scanning partitions. On one ordinary
installed B boot the two intervals were 761 and 2,051 µs. None of the
older slow records has this split. Keep both parts in the next capture.

Add `--files` to compare the command intervals to the four file calls.
This needs a complete trace with successful reads, no retries, matching
command and sector counts and nonoverlapping times inside each call.
Drop the flag to inspect partial or failed traces. For each file,
`first_read` is the zero-based index in `reads` and `before_first_us`
starts at the file marker. The phase timer uses the same physical
counter as the markers, converted to whole microseconds and then
truncated to 32 bits.

`read_outside_commands_us` subtracts command durations from recorded
read time. It includes wrapper work and any separate stop. It excludes
work between block reads, such as FAT processing. On the old traces
this residual summed to 11.37–12.38 **µs** per boot, including
6.29–7.00 µs for the kernel. The new phase stamps are further inside
the driver and quantized. Allow up to one microsecond per command in
either direction and measure their own control before comparison.

* Both versions use big-endian 32-bit cells. Seven header cells give version,
  row width, total and retained requests, gap threshold in microseconds,
  and observed and retained long gaps within those requests. Keep the
  first 64 reads and the first 64 gaps of at least 10 ms. The maximum
  is 6,940 bytes (6,428 on v1), optional after required tree fixups.
  Omit it if page rounding and reservations would exceed the allocation.
* [Row fields](sd-report.py) use a wrapping 32-bit microsecond start and
  offsets from it. An unobserved event stays null. Flags distinguish DMA,
  safe mode, reads after recovery and failures. The end includes final
  decoder work but precedes any manual stop or retry. Time between reads
  includes other work by the loader.
* ACK and completion are the first observed command and data interrupt
  bits. Busy release is sampled only if busy at issue. No new wait is
  inserted. Progress means a returned DMA descriptor (up to 64 KiB) or
  first FIFO data and then each completed PIO sector. CPU time in the
  overlap callback can coincide with a transfer. The longest interval
  and the list of long gaps cover issue through observed data progress.
  Each interval's `outside_callback_us` subtracts time in the callback.
  The row's `gap_outside_callback_us` refers to the longest wall interval.
  Neither measures time spent waiting for the card. Check the signed
  `done_minus_last_us` separately. Completion can be observed before
  the last descriptor, and end minus last also includes cleanup.
* Each v1 gap has five cells for request index, completed sectors, start,
  end and decoder time. Version 2 adds an optional sample time and the
  raw controller status. After at least 10 ms of waiting outside decoder
  work, reuse the empty-FIFO observation in PIO or take one status read
  in DMA. This reuses the timeout clock. No sample means polling did not
  observe the interval in time. A zero status can be a real sample.
  The [H616 manual, pp. 373–377](https://www.scs.stanford.edu/~zyedidia/docs/allwinner/h616.pdf#page=373)
  describes the FIFO level, DMA request and controller states. It limits
  the two transferred-byte counters to completed transfers. Never use
  them to locate a live pause. A queued FIFO with DMA requesting service
  and an empty FIFO suggest different next checks. A single observation
  cannot attribute the delay or tell when a descriptor actually closed.

Scripted MMIO passed 35 cases on both controls and 45 on the diagnostic
build on macOS and Linux AArch64. These include a delayed first return,
three 30 ms waits in one command, PIO pauses, delayed completion and CPU
overlap. The three waits took one status sample each. A 245 ms decoder
burst followed by 1 ms of other work took none. The linked command
function spans 55 cache lines (50 on v1), so measure probe cost.
QEMU compared both versions to the untraced combined build in 52
matched sets. All read and decoder counts matched. The traced runs exercised
the actual tree writers on a scratch board DTB with full and insufficient
space. Fresh and incremental builds matched. This establishes the reporting
path only. A slow command on hardware is still missing.

#### Distinguishing decoder work from an SD wait

Start with the ordinary LZ4 reader. The [host fixture](../check/mmc-replay.c)
replays the 19,939-sector command at LBA 38,728 with three decoder calls
at the positions where the linked LZ4 reader produced output in the
guest. Each call takes 12.866 ms in the model, one fourth of the median
51.464 ms across four overlapped blocks in five earlier harness starts.
The fourth block ran during the archive read. Individual callback times
on B are unknown.

At a scripted 22 µs per sector plus 30.4 ms per aligned 4096-sector
region, the trace showed nine gaps of 10 ms or more. Three coincided
with decoder work at offsets 5120, 9984 and 14208. The other six each
had a status sample, at descriptor offsets 0, 2176, 6272, 10368, 14464
and 18560. These are sectors from the start of the command.

In a separate host replay we kept B's file starts and used the installed
and source inputs in turn. We divided the measured decoder totals
(51.464 ms LZ4, 257.949 ms zstd) by input bytes, output bytes or blocks
per callback and applied the same rates to the source frames. With the
same scripted pauses, 195 of 195 injected LZ4 positions and 170 of 174
zstd positions had at least 10 ms outside callbacks across six runs per
codec. In the 12 controls without pauses, none of the 32 long gaps met
that condition.
These are sensitivity checks. Long callbacks can hide a pause, and
unrelated long intervals can fill the trace. Keep the unfiltered events.

### How long the slow reads lasted

Two slow B/B trials (`r28` and `n-cand-2`, both `all6t`) used the same
recorded payload path, release and file lengths. The counts were 8,
22, 8 and 8 reads for the selector, kernel, archive and DTB, with the
same byte totals per file. Their two ordinary controls had the same
counts. The [offline report](#sd-read-observations) pairs each boot
with its own Linux record. Times below are in milliseconds.

| Interval | Ordinary range | r28 | n-cand-2 |
|---|---:|---:|---:|
| Selector call start to DTB call start | 486.98–487.40 | 1801.37 | 1801.81 |
| DTB reads | 4.12–4.17 | 60.87 | 246.68 |
| Linux card message to partition listing | 2.73–2.88 | 2.83 | 33.20 |
| Linux disk check after selection | 123.35–123.47 | 123.66 | 1186.75 |
| Storage ready from Linux origin | 657–659 | 644 | 1758 |

Nearly equal start offsets and identical read counts led to very
different final reads. A fixed wait before opening the DTB has no
support here. Keep tracing through the last small file and Linux
enumeration. A fast final read also cannot exclude a later pause.

Of six detailed slow starts, three had 242.53–243.69 ms excess in
DTB reads. Only those three had a late listing. Against the same
ordinary controls per payload and file length (n=2, 12 and 5), the
listing interval increased by 30.391, 30.473 and 30.581 ms. The
other three differed by −0.055 to +0.046 ms. The similarity to the
30.38 ms selector model is a lead. Neither Linux log stamps nor DTB
totals show a specific command, its response time or the cause.

### Partition discovery after a slow read

Matching additional series by boot ID gave 411 distinct B/B starts on
`fc7b9924`, including the eight above. These span different loaders and
experiments. They are not an estimate of the current loader's failure rate.
The installed archive at `81c05367` contains the same 50 ms TF1 helper as
the original source build.

| Linux observation | Starts | Card message to partition listing | Disk check after target selection |
|---|---:|---:|---:|
| Other starts | 403 | 2.65–7.73 ms | 122.76–124.20 ms |
| Slow firmware, normal listing | 3 | 2.73–2.83 ms | 123.19–123.66 ms |
| Slow firmware, late listing | 5 | 33.19–33.45 ms | 859.39–1602.69 ms |

On all five late listings `check_disks` fell back to
`LABEL=BIRD` after 51.26–51.42 ms. Linux reported p1 at 63.50–69.31 ms
from the start of that step. The listing precedes creation of the node.
All other boots selected the fixed TF1 path. The five read 13,522 sectors
on p1 through collection, versus 9,316 on the matching normal layout.
These totals include other Linux activity. They cannot time an SD command
or attribute all the extra work to fsck.

Since 2026-12-25 the [early helper](../../rocknix/stock-root/bird-wait-tf1.c) has one limit of 500 ms instead of
the two below: [a faster start ran into them on A](../../../docs/KERNEL_SPLIT.md#the-card-came-too-late-for-the-shell).

The helper before that
kept the 50 ms event wait. If the whole disk exists at expiry it allows
one more 32 ms for partition discovery. It still checks the block node and
label in the caller. No polling or sleep was added to a normal arrival.
A present disk with no partition can take up to 32 ms longer to fall back.

In paired source guests, a whole-disk node at about 29 ms and p1 at 37 ms
used the direct path in both builds. At 64 and 69 ms the original fell
back and incurred the 500 ms retry. The new helper stayed on the direct
path (three RAM sizes, 18 boots). Tests with no disk, an absent partition
and unrelated events kept the two budgets separate. The combined archive
grew by 67 gzip bytes. The installed dispatcher differs from the source
one. This mitigates a consequence of late enumeration. The original
stall and the actual time saved on B remain open.

#### I/O after the fallback

The [partition guest](../check/partition-io.py) uses the matching
`/init` functions, checker and mount tools on a single sparse disk
created in guest RAM. Separate loop devices change discovery and the
read counts. No host drive, network or card is attached. Use an
uncompressed kernel and its own overlay. Omit `--base` only with a
built-in early userspace. Add `--populated` for 120 synthetic entries
and 51,926 used clusters in place of the empty volume.

```sh
python3 -B kernel/uboot-fast/check/partition-io.py "$GUEST/linux/Image" \
    "$GUEST/overlay/card/bird-initramfs.cpio.gz" --base "$GUEST/early/base.cpio.gz" --ram 512
```

The first run presents the disk immediately. The second presents it
at the first 500 ms retry after the device is missing. The guest checks
the selected path, clean result, read-only FAT mount and zero partition
writes. Counts below are **sectors read**, through mount, for the empty
128 MiB FAT32 partition with 1 KiB clusters and an empty exFAT partition.

| Guest inputs | FAT direct | FAT late | Extra through check | Extra at mount | Extra exFAT |
|---|---:|---:|---:|---:|---:|
| B kernel and overlay | 4,141 | 8,347 | 4,144 | 62 | 2,136 |
| Source kernel and musl archive | 4,149 | 4,211 | 0 | 62 | 48 |

Both input pairs gave the same increases with the populated FAT at
512, 1024 and 2048 MiB (24 boots across both volumes and paths).
Delaying disk publication by about 170 ms in a separate empty-volume
test also gave these totals. This accounts for the exact 4,206-sector
increase on p1 in the five late B records. The guest added 61 p1
requests. Physical request counts vary and p2 includes other activity.

Isolating the installed tools in the guest gave 32 sectors for the
direct label probe and 4,104 for the checker. The generic dispatcher
on a device node added 2,088 on p1. Resolving the label added another
2,088 on each partition. The late path skipped the original 32.
The source tools already avoid both broad scans. Neither result
explains the original firmware stall or measures how much of the
disk-check delay was transfer, retry or other work.

The guest also records the initial partition `scan` and the whole
`disk` at each stage. **Disk counts include the partitions.** Keep
them separate when comparing totals. Both direct paths read 4,157
sectors on the empty fixture, including discovery. With a late card
the installed inputs read 10,779 and the source inputs 4,531. The
increases of 6,622 and 374 were unchanged with the populated volume.
Both late mounts added 264 whole-disk sectors outside p1 and p2.
The older B measurements retained only the partitions.

In Linux 7.0.11 the [EFI check](https://github.com/gregkh/linux/blob/v7.0.11/block/partitions/efi.c#L596-L610)
rejects an ordinary MBR without a protective partition. The
[DOS parser](https://github.com/gregkh/linux/blob/v7.0.11/block/partitions/msdos.c#L581-L601)
also asks for sector zero through the same
[page cache](https://github.com/gregkh/linux/blob/v7.0.11/block/partitions/core.c#L713-L727).
With the two primary partitions the guest recorded one eight-sector
request before either partition was opened. Both kernels gave the
same count using generated entries (6 starts) or the four partition
entries from B's retained prefix (12 starts). Forcing the GPT check
on the synthetic disk gave two requests and 16 sectors (6 starts).
These are loop requests. They cannot establish an MMC command count
or exclude scheduling, card setup and retry time in Linux.

#### Read-ahead during the FAT check

**Guest experiment only.** The normal checker reads both tables in
[dosfstools 4.2](https://github.com/dosfstools/dosfstools/blob/v4.2/src/fat.c#L114-L151).
Here each read requests 520,168 bytes. Linux can predict a further
sequential read. The [test patch](../check/dosfstools-tables.patch)
requests [random access](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html)
on that file descriptor for the two table reads, then restores normal
read-ahead before checking directories. The [kernel](https://github.com/torvalds/linux/blob/v7.0/mm/readahead.c#L557-L583)
can still batch the requested pages. There is no change in check order,
repair policy or the device queue. Both reads still run if the kernel
declines the advice.

For an isolated pair build the ordinary source base and a second in a
fresh private build directory. In the second copy only, insert
`patch --fuzz=0 -p1 < /diag/dosfstools-tables.patch` just after
`cd dosfstools-4.2` in [early.sh](../../../tools/system/early.sh).
Mount this repository's `kernel/uboot-fast/check` read-only at `/diag`.
Use the same kernel and overlay in the partition guest above with
each base in turn. The default build never applies this patch.

| Checker alone, 128 KiB read-ahead | Ordinary reads / sectors | Table hint reads / sectors |
|---|---:|---:|
| Empty FAT | 6 / 4,104 | 5 / 2,104 |
| 120 entries | 10 / 4,896 | 12 / 2,224 |
| 12 directories with 1,280 empty files each | 8 / 5,640 | 50 / 4,072 |

On the populated 120-entry fixture, a guest page-cache snapshot after
checking showed the initial resident range ending at sector 4,863
versus 2,175. The latter also read two separate eight-sector ranges.
Across seven read-ahead settings (8–1024 KiB) and three queue limits
(128, 512 and 1280 KiB), the hint saved 504–2,944 sectors and added
up to four requests. B's 4096 KiB maximum was outside the loop device's
range. With 512-byte clusters instead of 1 KiB the hint saved no
sectors in five layouts. Applying it to the entire checker increased
the last row to 137 requests.

The hint adds 185 gzip bytes within existing padding. Both combined
archives were 969,150 bytes. Two candidate builds matched. The two
clean bases passed 101 paired status, diagnostic and resulting-volume
comparisons and booted the release guest at all three RAM sizes.
Keep the default unchanged until matched card tests include extra
request cost, repair, recovery input and storage readiness. These
counts do not establish latency or change any pre-Linux measurement.

### A later delay with prompt partition discovery

Of those 411 B/B records, 405 paired with trial records in complete
arms. Two arms with inconsistent boot IDs were excluded from this
comparison. Of the 405, 370 had complete file read totals, including
the six slow starts with loader detail. None of the six had a command
trace. One of them listed p1 promptly, then slowed again.

| Same payload and file lengths, ms | Slow start (1) | Other starts (3) |
|---|---:|---:|
| Kernel reads in proper | 1254.68 | 429.78–430.28 |
| Linux card message to partition listing | 2.79 | 2.74–2.92 |
| Disk check on the fixed TF1 path | 123.38 | 123.32–123.79 |
| Loop capacity to writable ext4 mount | 243.27 | 26.52–27.89 |
| Storage ready from Linux start | 1726 | 649–655 |
| Init completion to systemd banner | 3871 | 513–520 |

By Linux +42.95 s, p2 had read 67,826 sectors in 9,834 summed request
ms. The three controls read 67,626–68,626 in 3,098–4,685 summed ms by
Linux +37.92–38.11 s. The different collection times and lack of a bus trace
prevent attribution to any command or process. Across all 411 Linux
samples, six other ext4 mounts took 107–267 ms but the interval from
init completion to the banner remained below 537 ms. Keep the later
readiness measurements even when FAT checking is quick. Waiting longer
for p1 cannot address this case.

## Controller fault replay

Host only. Run `./run-host-tests.sh uboot-mmc` with the same pinned
U-Boot source as `build.sh`, or pass its tarball directly to
`python3 kernel/rocknix/tests/test-uboot-mmc.py --sanitize` from the
repo root. The test composes the actual driver, block read and retry
functions for the reference, bounded and instrumented readers. A register
script supplies card states, time and re-identification. All three runs
cover the same 35 cases. The instrumented reader adds ten timing cases.

* On the reference path, a nonempty FIFO reporting zero words can spin
  forever. A level larger than the remaining request can overwrite the
  next word. Continuous input and the command, busy and clock waits can
  run past 10 s. A stuck DMA reset can still publish a complete buffer.
* The bench patch checks the shared budget in those loops and on command
  completion. Progress renews only the local stall timer. It selects CPU
  access before a PIO command, waits for both DMA resets before use and
  publishes the tail after command and data checks. The single retry
  requires a completed controller reset and the same CID, capacity, block
  length and addressing mode. An engine that fails to stop takes the
  failure path without letting the caller reuse the destination.
* A 246 ms pause still succeeds. Masked receive status stays optional.
  Confirm the actual ordering of IDST, ownership and final data on hardware
  before depending on a receive indication. [SyterKit](https://github.com/YuzukiHD/SyterKit/blob/57ceca30962ef992aa756bdbfab378920fa80b55/drivers/mmc/sdhci.c#L825-L860)
  also waits for reset, but enables the receive indication separately.

The pinned reference and bench rebuilds had byte-identical scratch
SPL binaries and stripped SPL controller objects. The proper FIT grew
from 433,209 to 437,305 bytes at a 4 KiB section boundary. The harness
continues to extract only the proper payload.

The 10 s target begins at the first command in proper. It bounds polling
decisions, with a separate 10 ms wait to establish DMA shutdown. It cannot
preempt a blocked register read, an in-progress decoder block, CPU work
between polls or the final failure indication. No new device timing,
cold qualification or proof of electrical behavior follows from replay.

## FAT and stream replay

The original streaming decoder can start during the first FAT read. The
fallback only knows the whole staging window. On a second selection the
decoder can still own the previous result and allocate another zstd
workspace. The two optional patches keep the file reader in charge of
the input extent.

* `stream-size` takes the length from the selected FAT directory entry
  before the first data read. Require a complete read and one frame in
  both modes. Consume a result once. On a transfer failure discard the
  overlap and use the complete reread for normal decoding. Reinitialize
  the same zstd workspace. This only covers the fixed FAT staging path.
* `stream-prefix` also uses the start of the next DMA command to process
  complete blocks in the previous extent. With short runs the next
  descriptor may never close before the transfer ends. The readable
  prefix and the time available to decode it are separate quantities.

Build the **proper only** variants in a fresh directory. From the root,
`GUEST` is a private source-test directory from
[`trial.sh compose`](../../../tools/system/trial.sh). Use the pinned
toolchain for [build.sh](build.sh), then clang, ld.lld, zstd and QEMU.

```sh
base=ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick
base=$base,jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep
base=$base,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,env:silent=1
base=$base,cfg:CONFIG_ZSTD=y,cfg:CONFIG_ZSTD_LIB_MINIFY=n,cpu-clock,card-quick,safe
base=$base,mmc-bounds,stream-size
OUT="$OUT" sh kernel/uboot-fast/jump/build.sh "exact=$base" "prefix=$base,stream-prefix" \
    "tail=$base,stream-prefix,fat-tail" "predict=$base,stream-prefix,fat-window" \
    "window=$base,stream-prefix,fat-window,fat-tail"
python3 -B kernel/uboot-fast/check/stream.py "$GUEST" "$OUT/exact" "$OUT/prefix" "$OUT/tail" "$OUT/window"
python3 -B kernel/uboot-fast/check/stream.py --late-split "$GUEST" \
    "$OUT/prefix" "$OUT/tail" "$OUT/predict" "$OUT/window"
```

For the SD comparison use a separate empty output directory and the
same base and guest. This keeps the ordinary sector sequence. The tail
comparison can use the same commands with `,stream-prefix,fat-tail`
appended to `base`.

```sh
OUT="$OUT" sh kernel/uboot-fast/jump/build.sh "plain=$base" "timed=$base,sd-phases"
python3 -B kernel/uboot-fast/check/stream.py "$GUEST" "$OUT/plain" "$OUT/timed"
python3 -B kernel/uboot-fast/check/stream.py --late-split "$GUEST" "$OUT/plain" "$OUT/timed"
```

The exact and timed builds passed 104 ordinary and 48 late-split cases.
In a separate replay of B's layout with a substitute selector, both
reproduced the positions and lengths of all 344 reads in 11 ordinary
traces (9 fast and 2 with cache invalidation). The clean timed build
matched the incremental ELF, FIT, proper payload, symbol map and config.

The [guest](../check/stream.c) runs the linked RTC decision, partition
lookup, FAT reader, stream, full decoder and booti placement code. It
compares the selector, kernel output, combined archive and board DTB
byte for byte. It switches to QEMU's hardware tree and appends the
ordinary guest checks after the archive. The 128 MiB volume and MBR
are in memory. The stub exposes only completed bytes to the decoder.

The guest backs the RTC and watchdog registers with RAM. It checks the
first write, requested timer mode, reported state and clearing before
handoff. No real timer runs. The test does not parse the selector,
simulate the card bus or exercise actual reset, clock or rail changes.
The original FAT-only replay started after partition lookup. That
missed the safe invalidation on each open. The current counts include
the initial MBR probe and every file open. Expect one MBR request on a
fast start and five on a safe start.

All 156 runs passed. Three builds, two codecs, four layouts, both paths
and 512, 1024 and 2048 MiB give 144 Linux boots. Six more start with
two unfinished boots in the mock RTC (safe, watchdog off, contiguous files, 512 MiB).
Six decoder runs check short, extended and interrupted reads, repeated
selections, destination changes and failures retrieving later files.
The Image was 15,990,792 bytes and the archive 969,150. Requests cover
all four files. The last column counts fast decoder blocks remaining.

| Frame | Layout | Fast requests, exact or prefix → window | Safe requests, all | Left, exact → prefix |
|---|---|---:|---:|---:|
| LZ4, 8,439,040 B | contiguous | 23 → 14 | 38 | 0 → 0 of 4 |
| | split every 128 KiB | 87 → 86 | 102 | 0 → 0 of 4 |
| zstd, 6,207,824 B | contiguous | 20 → 14 | 35 | 0 → 0 of 235 |
| | split every 128 KiB | 67 → 66 | 82 | 170 → 84 of 235 |

These are QEMU scheduling counts with a virtual counter. Real command
boundaries, descriptor timing and decoder cost can change the result.
The kernel on B was contiguous. Measure idle gaps between commands and
total time through the menu before choosing either change.

### Combined controller and FAT replay

Use the plain and timed builds above and the pinned 2026.01 source
archive under `ROCKNIX_SOURCE`. The same test also accepts the tail
reader. Leave the predictive reader out of controller comparisons.

```sh
python3 -B kernel/uboot-fast/check/stream.py --controller "$GUEST" "$OUT/plain" "$OUT/timed"
python3 -B kernel/uboot-fast/check/stream.py --controller --late-split "$GUEST" "$OUT/plain" "$OUT/timed"
```

The [register model](../check/stream-mmc.h) now feeds the FAT reader
through the controller driver and retry code from the matching patch
series. It releases FIFO words or completed descriptors one at a time.
On a restart it changes the first byte of the interrupted transfer and
the decoded image. A successful handoff has to replace both. The guest
checks the retry count, DMA shutdown, PIO fallback, decoder state,
placed bytes and RTC count. It compares the timed build's device tree
with the command and gap records and checks that tracing leaves the
transfer sequence unchanged.

All 864 runs matched across both builds, LZ4 and zstd, contiguous and
late-split kernels, three RAM sizes and prior RTC counts 0, 1 and 2.
The last two use safe mode. Only count 2 leaves the timer unarmed.

* 576 reached Linux. These cover ordinary reads, one 246 ms pause,
  30.4 ms waits per 4096-sector region touched by a command, and a
  single timeout in the MBR, FAT, kernel, archive or DTB.
* 288 stopped before handoff with the unfinished count preserved.
  These cover a second kernel timeout, exhaustion of the polling
  budget, and an archive or DTB timeout after using the kernel retry.

In a separate 96-case replay of B's file positions with a substitute
selector, 64 reached handoff and 32 stopped as expected. The ordinary
clean path issued 28 reads fast and 46 safe. Joining the last kernel
sector gave 27 and 46. The fast kernel timeout interrupted LZ4 after
three blocks. These are scripted waits. Card identification, cache
maintenance, time and reset hardware remain simulated. A successful
retry here cannot establish a physical deadline or explain a card stall.

### Batching FAT reads

**Keep prediction in the guest.** An unreadable sector outside the
kernel's FAT chain can stop the predictive reader. Use the ordinary
reader as the SD control. The final-sector change can be tested separately.

The ordinary reader looks up six sectors of FAT at a time. It copies a
partial final sector through a scratch buffer because its caller may
own only the exact requested length. For the fast kernel path only,
`fat-window` follows 768 consecutive FAT32 links before fetching one
predicted run of metadata into the existing cache. The limit is 16 cache
entries (48 KiB). Each link still determines the next data cluster.
`fat-tail` reads the last sector with its run into the reserved kernel
window. File length and decoder input still end at the directory size.
Neither patch changes safe reads.

Splitting every 128 KiB in increasing, reverse and shuffled order saved
one request each. Sector counts matched the control within each mode.
Safe counts matched at every RAM size with either timer setting tested.
A clean rebuild matched the incremental ELF, payload, FIT, symbol map
and scratch SPL.

Reconstructing B's directories and cluster positions in RAM gave 28
fast requests before batching and 17 after, both at 21,007 sectors.
The initial 28 matched nine retained traces, including every LBA and
length. Safe mode kept 46 requests at 21,052 sectors, matching both
older traces with cache invalidation. The 13 FAT reads together took 4.40 ms median
(4.18–4.81) on those ordinary starts, including data transfer. No timing
of the new reader on a card is available.

Separating the changes on B's reconstructed layout gave 27 requests
with `fat-tail` alone and 18 with `fat-window` alone. Joining the tail
only changed 19,939 + 1 sectors into 19,940 at LBA 38,728. The separate
last read took 0.198 ms median (0.182–0.215, n=9). Its transfer still has
to happen. This is a small opportunity on ordinary starts. The tail
build with and without tracing matched across 52 guest cases each. The
52 prefix controls gave one more request on each fast path, with matching
sector counts and unchanged safe reads.

#### Late split and failed reads

A long first extent does not prove a contiguous file. Reversed 1 MiB
zstd extents cost 30 extra sectors and shuffled 2 MiB LZ4 extents cost
36 (512 MiB guest, one layout each). The `--late-split` fixture skips
24,000 clusters after 769 KiB, just after the predictor starts. Counts
include all four files. Request counts for LZ4 / zstd through FAT were

| Reader | Fast requests | Extra sectors | Safe requests |
|---|---:|---:|---:|
| Prefix control | 25 / 22 | 0 / 0 | 40 / 37 |
| Tail only | 24 / 21 | 0 / 0 | 40 / 37 |
| Prediction only | 26 / 23 | 54 / 36 | 40 / 37 |
| Both | 25 / 22 | 54 / 36 | 40 / 37 |

All 60 ordinary cases reached Linux (four readers plus traced tail,
two codecs, fast and safe, three RAM sizes). Then the memory disk
returned a final block error when a request covered a selected sector
(60 cases, 512 MiB). All readers stopped on required FAT sector 38 or
the last data sector. None allowed a partial stream to reach handoff.
Only the predictive fast readers stopped on **unused** sector 44 in
either codec. All other 16 cases for that sector reached Linux.
An earlier LZ4-only example used sector 80, beyond the shorter zstd
prediction. Sector numbers here are relative to the partition. These
checks model the result after retries, without exercising the physical
controller, reset or watchdog.

#### Padding the last sectors during construction

Keep the archive and DTB unchanged. On nine ordinary B traces their
separate final single-sector commands together took 0.427 ms median
(0.406–0.457). Both sectors still need transferring. There is no
measured saving on the card.

In temporary copies, extend each file with zeros to the end of its
512-byte sector. Leave the kernel frame, FDT header and all other bytes
unchanged. B's archive gains 286 bytes and the 969,150-byte source
archive gains 66. The 49,090-byte DTB gains 62. No new sector or
cluster is necessary. At B's file positions this took 28 fast requests
to 26 and 46 safe to 44. The scripted region model removed two waits
when applied throughout. A delay that clears earlier may miss both files.

* The four combinations of original and extended files passed 384
  controller replays at B's positions (256 completions and 128 expected
  stops). With the source guest, 432 of 480 runs reached the Linux
  completion marker and 48 stopped as intended. The last group failed
  on the final archive or DTB transfer after a kernel retry.
* Linux accepts [zero padding](https://docs.kernel.org/driver-api/early-userspace/buffer-format.html).
  Moving the test files before the last gzip member gave identical
  partition read counts in 24 guest pairs with B and source inputs.
  Apple gzip 487.40.2 returned status 2 for the extended B archive and
  0 for the original. On the two-member source archive it stopped at
  the existing padding between members in both cases. Check extraction
  tools separately before changing any producer.

Fewer reads need not remove waits. In 256 host replays with the two
codecs and paths, we stopped the scripted waits either after a set
count or at a time limit. For example, charge 30.4 ms on the first
43 region entries of the safe LZ4 path. Padding both files moved one
wait from the archive to the DTB (8 + 0 became 7 + 1). All 43 remained.
Charging on every entry instead gave 51 versus 49. Neither schedule
predicts when a real card will recover.

### LZ4 frame choices

Run the [offline report](../check/frame.py) with the uncompressed Image
and one or more candidates. No guest, build tree or hardware is needed.

```sh
lz4 -qc -BI -T1 -12 -B6 "$IMAGE" > "$OUT/one.lz4"
lz4 -qc -BI -T1 -12 -B7 "$IMAGE" > "$OUT/four.lz4"
python3 -B kernel/uboot-fast/check/frame.py "$IMAGE" "$OUT/one.lz4" "$OUT/four.lz4" --detail
```

The independent frame parser checks the decoded Image and returns each
block end including any checksum. A [block can be short](https://github.com/lz4/lz4/blob/ebb370ca83af193212df4dcbadcc5d87bc0de2f0/doc/lz4_Frame_format.md#L262-L272).
For one aligned bulk read on the fast path assume the completion bit
is visible at the last descriptor. The next descriptor must close before
the decoder sees data. With N descriptors, only the first N−2 full
descriptors can feed it before completion. The partial sector normally
uses a separate PIO request. `--joined-tail` models `fat-tail`.

* `remaining_by_input` counts output whose block ends exceed this limit.
* `remaining_by_budget` also applies the loader's 91 decode ticks per
  KiB of **maximum** block size and 1041 ticks per KiB still in flight.
  This is a lower bound on output remaining under those assumptions.
  The earliest callback ignores time spent on preceding blocks.
* Neither predicts time, actual descriptor returns, other extents or
  work covered by the archive and DTB. Compare those with the linked
  guest and ultimately on the card.

LZ4 1.10.0, independent blocks, one worker. Both level 9 B7 controls
reproduced exactly. B's Image `3f6708687259` and 445,154-byte archive,
source Image `49bad7e55100` and 969,150-byte archive. The last two
columns are remaining output bytes in a linked guest with a memory
disk and the ordinary FAT reader.

| Input | Level and block | Frame bytes | After kernel | After all reads |
|---|---|---:|---:|---:|
| B | 9 B7 (4 MiB) | 10,209,151 | 5,054,472 | 860,168 |
| B | 12 B7 | 10,181,309 | 5,054,472 | 860,168 |
| B | 9 B6 (1 MiB) | 10,233,570 | 1,908,744 | 0 |
| B | 12 B6 | 10,206,069 | 1,908,744 | 0 |
| Source | 9 B7 | 8,439,040 | 3,407,880 | 0 |
| Source | 12 B7 | 8,410,882 | 3,407,880 | 0 |
| Source | 9 B6 | 8,462,270 | 2,359,304 | 0 |
| Source | 12 B6 | 8,434,387 | 2,359,304 | 0 |

The budget column of the report matched the pre-archive result for all
12 B6 and B7 frames, including level 12 favoring decode speed. B4 and
B5 at level 9 left 524,288–1,048,576 bytes more than the bound. Joining
the final sector changed no budget result in the 16 inputs.

The [layout on B](../../../docs/BOOT_CONTRACT.md#p2-contiguous-aligned-boot-files-proposed-coordinate)
constrains the comparison. B6 at level 9 needs 48 additional sectors.
In RAM, moving its start back to fit before the directory gave 28 fast
requests. Keeping the original start and adding a second extent gave
30 requests and six extra FAT sectors. These layouts are synthetic.
No free space on B is assumed. The 42 fast and safe replays checked
exact outputs through placement, with a substitute selector.

All 32 source guest boots passed with eight frames, two modes and the
ordinary and traced tail readers at 512 MiB. The level 12 B6 and B7
frames then passed 120 Linux boots with the ordinary reader, with and
without SD timing, across both modes, five layouts (including a split
last sector) and 512, 1024 and 2048 MiB. No encoder change has physical
qualification.

## Faults found in the harness itself

* An early version cleared the crumb page from the restart handler. That
  page belongs to Linux; clearing it killed the restart path, and every
  candidate, including the control, looked hung.
* Without the trampoline's cache clean (above), early-cache candidates
  hung on stale Linux lines that a cold boot does not have.
* Turning on `USE_ARCH_MEMCPY/MEMMOVE/MEMSET` together hangs (one trial).
  The likely cause is the optimized memset's `dc zva`, which faults on
  Device memory while proper runs with the MMU off; not yet isolated.

## Trying a build from memory

`trial.py` starts a build on the card without selecting it. Set `BIRD_USB_SLOT`
for the card and `CHIP_JSON` to the intended handheld's identity file. Its
`sid` field is the SHA-256 digest of the chip's first 16 identifier bytes.
The remote shell compares that digest before each trial command. The trial
also checks the power supplies, charge limit, temperature and watchdog
before writing its image and again before starting it.

Any restart returns to the selected build, because
the selector never changes. The trial's device tree disables Linux's watchdog
driver, so the loader's 16 s timer keeps running and the Mac feeds it over USB.
A hang before the USB link is up restarts the unit without anyone touching it.

1. Build `birdjump.ko` against the kernel that is **running**, and a payload with
   these items (`harness-watchdog` is added by itself, don't list it):

   ```
   ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick,jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,env:silent=1,cfg:CONFIG_ZSTD=y,cfg:CONFIG_ZSTD_LIB_MINIFY=n,cpu-clock,card-quick,safe,lab-fat,env:bird_fat_lba=11111111,env:bird_lab_conf=/trial.con
   ```

   `trial.py` replaces the `11111111` with the place of its own small FAT image on the card.
2. The build must be in the card's other slot: install it, then go back to the working build.
3. First run it with `--hang`. Nobody feeds the timer, so the unit must return by itself.
4. Run it without `--hang`. It feeds the timer, checks the menu, then restarts normally.
5. Remove `Bird/lab/trial.img` from BIRD-DATA afterward.

To try another kernel on the installed build, pass `--kernel FILE`: the card is
still compared with BOOT, and only the trial's own image carries FILE.
`--append TEXT` adds kernel arguments. Run the hang test with
`--hang --append "rdinit=/none panic=0"` so the kernel stops before mounting anything.

`--sample` keeps bird-bench's boot sample and clock reading in `OUT/sample.json`.
The host builds the probe before the trial. The handheld runs it in `/run`
after startup. Both readings must come from the same chip, boot and release.
The probe brackets a read of Linux's boot clock with two reads of the 24 MHz
counter. Subtract `uboot_init_f` from `counter_to_usable` for the time to the
menu from entry to bird-boot. On a two-part loader this includes the locked
part's work before START. The counter keeps running across a jump from
memory. Its absolute reading cannot date a press of the power button.

For a split kernel with a middle part, name the output folders by arm and round,
such as `plain-01` and `changed-01`. Alternate which arm starts first. A sampled
trial writes `good` after it returns to the selected build. Run
`python3 trial-report.py OUT plain changed --rounds 10` to compare ten pairs.
The report checks the boot and release, a digest identifying the handheld and
card, the trial image within each arm, the four CPUs and the card and kernel
logs. It refuses an incomplete round. It measures the menu, storage, PID 1's
first schedule and the application contract separately. The last is rounded
down to 10 ms. The screen interval measures time between two driver messages.
The table includes all rounds. When only some pairs took the same path through
the FAT check, a separate line shows their median differences after the menu.
Missing or repeated check marks count as unknown and enter only the full table.

When every start recorded the card marks, three intervals divide the time
from choosing the build to finishing the kernel read. They cover the work
before asking the card, the card setup itself and the time left to finish
the read. START can read part of the kernel during its speed check. Comparing
only the last interval would miss those bytes.

Use `--legacy` only with older samples taken without a clock pair. The time
between the loader's last mark and the origin of Linux's boot clock is then
unknown. These totals are lower bounds and cannot be pooled with paired clocks.

When the selector or the added words name a panel, the trial checks it against
the single SPI panel in the device tree and puts the archive last on the trial
volume. Use the same START and `--archive-last` without the panel word to
measure what reading the kernel first changes at the same file positions.

It writes that image to the data partition and nothing to BIRD or the loader area.

The trial checks the kernel log, the card speed that START reported and the
driver's current mode before restarting. A card or file system error, an
unreadable log or a fallback to a slower clock stops the trial. A deliberate
start of the whole kernel or a handoff to U-Boot uses the lower speed by
design. Both still check the log. A failed readiness or trial check also
stops the run. An ordinary restart requires the same boot and a watchdog
register that reads zero.

The watchdog feeder makes the same check when its lease expires, even if
the USB link is down. On failure it leaves a mark in memory at
`/run/bird-trial-hold`, stops its timer and leaves the trial running. Keep
the trial image and the clock words for diagnosis. A hang before the feeder
starts can still cause a hardware reset. If the card's own build answers
in place of the trial, the host leaves the hold in that boot's new
`/run` as well. It checks the boot ID before leaving a mark, feeding
the watchdog or running a check. If it loses the link, it cannot confirm
a hold. Read the failure record before any further start.

`--installed` and `--way-back` try [bird-boot](../../bird-boot/README.md#before-a-unit) in U-Boot's place.

## Safety

The module never writes storage. It refuses to arm with secondary CPUs
online. A hang or a bad candidate ends in a watchdog reset into the card's
own loader. This needs `harness-watchdog.patch`: the stock `sunxi_wdt` probe
stops the watchdog in `init_r`, so a candidate that failed later (a kernel
read error, then the U-Boot prompt) left B waiting for a manual power cycle
once, in r23. `build.sh` always applies the patch and `run.py` refuses a
payload without it. The 16 s cover U-Boot and Linux up to its own watchdog
driver, which stops the timer. Remove the module (`rmmod birdjump`) and `/run/birdjump` after a
series. On B, reapply the closed-lid timer guard after every series
(device-lab README).
