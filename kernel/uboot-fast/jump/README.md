# birdjump: run a candidate U-Boot proper without writing the card

The card's loader area holds SPL, BL31 and U-Boot proper. Testing a change
to proper normally means writing that area, which needs a recovery path and
physical access. birdjump instead loads a candidate proper from a running
Linux and enters it the way SPL/BL31 would, so the candidate then reads the
real card, decodes the real kernel and boots the installed system. Nothing
on the card changes. A failed candidate is reset by the SoC watchdog and
the next boot is the card's own chain.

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
  places it. The clean recipe reproduces the live inline loader's proper
  byte for byte (556c9b7d…).
* `build.sh`: `OUT=DIR build.sh NAME=ITEM[,ITEM]...` builds variants on top
  of the live inline recipe in the pinned ROCKNIX container. Items: `clean`,
  `ticks` (0002 counters + 0106 + 0107), `0108`/`0109`, `cfg:SYM=VAL`, or
  `patches/ITEM.patch`.
* `device.sh` (on B): refuses unless Linux started at EL2 and only CPU0 is
  online, pins CPU0 at 1008 MHz, loads the module with the payload, arms it
  and requests a normal reboot.
* `run.py OUT LABEL=PAYLOAD ... --rounds N` (host): ABBA order, battery,
  USB, voltage and temperature checks before every trial, waits for the new
  boot and the closed-lid CPU0 state, collects `bird-bench boot-sample
  --clock` and the `bird,boot-jump` / `bird,boot-stream` properties.
  Set `BIRDJUMP_KO` to the built module.
* `report.py OUT`: per-arm median [min–max] of proper's stage intervals,
  the handoff split (`fixup→jump_entry`, `cleanup→handoff`,
  `handoff→linux`) and stream statistics.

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
  property while the MMU is on and write 32-bit halves afterwards:
  after `cleanup_before_linux` every access is Device memory, an 8-byte
  store to a 4-byte aligned property faults, and an uncached libfdt walk
  costs about 24 ms.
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
  Card faults are bounded: 1.5 s without new data (2 s with PIO), one
  controller stop, card restart, identity check and PIO reread per boot,
  then no more card reads, and 10 s for all card work in proper. When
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
* `raw-kernel.patch`: experiment only. Reads the kernel from one known
  extent given by `env:bird_raw_lba` and `env:bird_raw_size`, so a kernel
  format can be tested without changing BIRD.

## Faults found in the harness itself

* An early version cleared the crumb page from the restart handler. That
  page belongs to Linux; clearing it killed the restart path, and every
  candidate, including the control, looked hung.
* Without the trampoline's cache clean (above), early-cache candidates
  hung on stale Linux lines that a cold boot does not have.
* Turning on `USE_ARCH_MEMCPY/MEMMOVE/MEMSET` together hangs (one trial).
  The likely cause is the optimized memset's `dc zva`, which faults on
  Device memory while proper runs with the MMU off; not yet isolated.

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
