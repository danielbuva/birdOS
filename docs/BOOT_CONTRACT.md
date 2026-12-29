# Boot contract between the loader, the OS and updates

This page is for the three workstreams that meet at boot. The loader
workstream owns the chain from ROM to the Linux handoff. The OS
workstream owns Linux, the initramfs and everything after it. The update
workstream owns how images are built, packaged, installed and recovered.
Detailed loader evidence lives in [kernel/uboot-fast/README.md](../kernel/uboot-fast/README.md)
and [kernel/uboot-fast/jump/README.md](../kernel/uboot-fast/jump/README.md).

Every item has one of these labels:

* **Verified**: what shipping or development loaders rely on today, with
  hardware evidence.
* **Experimental** means a lab result. B/B and C/C have the named
  safe-mode candidate. No experimental loader is an accepted update target.
* **Proposed**: a design for discussion. Nobody depends on it yet.
* **Coordinate**: needs agreement between workstreams before anyone
  depends on it.
* **Owner review**: needs the owner's decision.

No loader is frozen. Nothing here is a release commitment. Change this
page in the same commit as any change to a contract it describes.

## Pre-release architecture pass (Deferred)

Keep the installed experimental loader on B/B and C/C. Revisit the long-term
loader and hardware choices once the rest of birdOS is better understood.
There is no first-image decision.

**Earlier stock-root measurements on B.** The [recorded times on B](#the-safe-mode-loader-on-b-2026-12-19-superseded)
are 1311.6 ms to a usable menu on power-up and 1177.4 ms on restart.
In a separate [paired harness experiment](../kernel/uboot-fast/jump/README.md#early-archive-comparison)
the smaller musl payload saved 53.50 ms loading and unpacking. B still
executed its installed tools during those boots. Do not subtract that
result from those historical times or add gains from different experiments.

**What the investigation established.** The [cold difference](#where-cold-and-safe-boots-spend-time)
is already 133.36 ms at the first marker in proper. The intermittent
delays are a separate observation. Six detailed slow starts spent an
extra 885–2619 ms inside the file reads. No slow start has a command
trace. Both DMA and PIO can slow down. The apparent 30 ms intervals
and alignment model leave the cause open. The guest tests, bounds
checks and offline reports improve diagnosis. None establishes a new
boot time on the installed system.

**Highest-value measurements when work resumes** require stable
power, physical recovery and a matching set of artifacts.

1. Compare power-ons and restarts using one loader, kernel, DTB, early
   archive and SYSTEM. Record actual power-on, first firmware marker,
   Linux origin, usable menu and storage separately. If early tracing is
   approved, split ROM, DRAM setup, card readiness, FIT reads and BL31.
   Record the negotiated width and rate in SPL and proper independently.
2. Pair an ordinary untraced start with a [single-pass SD trace](../kernel/uboot-fast/jump/README.md#sd-read-observations)
   at the same file placement. Keep the first and last small reads,
   response, progress, decoder and completion intervals. Follow the
   same boot through Linux disk registration, partition listing and the
   FAT check. Check trace coverage and overhead before attributing gaps.
3. Qualify the [read bounds](../kernel/uboot-fast/jump/README.md#controller-fault-replay),
   late TF1 wait, watchdog handoff and recovery separately. Then assess
   [RAM variants](#open-decisions) and the [first-image options](#first-image-proposed-owner-review)
   together with partition size and the future loader replacement path.

## Current contract

### Card layout (Verified)

* The raw loader area runs from byte 8192 to the first partition at
  16 MiB, outside every filesystem. The Allwinner boot ROM reads SPL
  (eGON header) at 8 KiB. The FIT with BL31, U-Boot proper and its
  control FDT starts 40 KiB into the loader image,
  at **48 KiB on the card** (byte 49,152, LBA 96). The loader
  occupies [8192, 482361). Reserve the whole loader area even where
  no image bytes are present.
* **The raw prefix is immutable.** Updates, installers and the running OS
  do not write it. A second SPL at 256 KiB would land inside today's
  image. KNULLI uses a different layout, so it is no proof that the H700
  ROM falls back to that offset.
* The first partition is BIRD (FAT32, 512-byte sectors, 1 KiB clusters).
  U-Boot reads `/extlinux/extlinux.conf` from it, then the kernel,
  initramfs and DTB that the selector names, in that order.
* Releases bind the exact loader prefix by SHA-256. The update verifier
  only allows combinations that were tested together (see
  [OFFLINE_UPDATE.md](OFFLINE_UPDATE.md#two-kernel-builds-on-layout-a)).
  A loader change therefore also needs a signed edge for the new prefix.

#### Firmware reads before U-Boot proper (Guest)

The [diskless SPL test](../kernel/uboot-fast/check/spl-read.py) starts
after DRAM setup and stops before executing BL31. It uses the unchanged
40 KiB SPL from a saved loader file. Compare an initialized block device
with a simulated SDHC card using the linked `mmc_init` and `mmc_bread`.
The linked reader fetches
[one header sector](https://github.com/u-boot/u-boot/blob/v2026.01/include/spl_load.h#L17-L27)
and then [the whole FIT](https://github.com/u-boot/u-boot/blob/v2026.01/common/spl/spl_fit.c#L703-L739)
including the first sector again. All three components are embedded.
A [proposed loader](LOADER_START.md) puts them behind the FIT header instead.

| Loader | FIT bytes | Requests at LBA 96 | Temporary FIT bytes |
|---|---:|---:|---:|
| `fe50103b` | 433,209 | 1 + 847 sectors | 433,664 bytes |

The fixture allocates the FIT at 0x4fd00000 with an existing device.
Creating the card first uses 512 bytes and moves that buffer to
0x4fd00200. The expanded replay now fails
each read in every mode, including a warm reset with an old control DTB header
when the images are external. The scripted host
exercises these
decisions in the linked SPL.

* Identification used one data line at 400 kHz. With both capabilities
  advertised the SPL selected four at 50 MHz. When the card refused
  four lines, the [mode search](https://github.com/u-boot/u-boot/blob/v2026.01/drivers/mmc/mmc.c#L1870-L1928)
  selected one at 50 MHz. When only High Speed failed, it selected
  four at 25 MHz. When both failed, it selected one at 25 MHz.
* [ACMD41](https://github.com/u-boot/u-boot/blob/v2026.01/drivers/mmc/mmc.c#L661-L708)
  succeeded on response 1,001 after 1,000 busy replies. Another busy
  reply at that point ended initialization before any firmware read.
  The loop counts attempts. In addition to the 1 ms between attempts,
  two 48-bit commands and their two [48-bit replies](https://users.ece.utexas.edu/~valvano/EE345M/SD_Physical_Layer_Spec.pdf)
  need at least 0.48 ms per pair at 400 kHz. With 1 ms waits the
  resulting minimum for 1,000 retries is 1.48 seconds.
* The SPL issued CMD16 for 512 bytes before each read. Four consecutive
  failures of the first CMD16 recovered on the fifth attempt. Five
  failed attempts or a failed data read stopped loading.

The host callbacks stand in for the controller. ROM reads, signal
quality, hardware resets and actual card times remain unmeasured.
Both requests precede the birdjump interval. A
[combined replay through kernel placement](../kernel/uboot-fast/jump/README.md#ordinary-restarts-outside-the-jump-harness)
still leaves 69 ms of one earlier restart unexplained under the
4096-sector pause model. Run the SPL test with
`python3 -B kernel/uboot-fast/check/spl-read.py kernel/work/loader/loader.bin`.

For the first-stage proposals, `--linked`
instead binds the ELF to the packaged SPL and starts at `_main`. It
models the PMIC, RAM and MMC registers, including the
DMA engine when present.
The quiet BL31 check runs separately
on the actual FIT payloads. The installed loader and update contract
remain unchanged.

### Kernel representation and limits (Verified)

* KERNEL is one LZ4 or zstd frame, and the loader reads both. Current builds
  store zstd level 19 with a checksum ([why](BOOT_STAGES.md#next-boot-work)).
  Builds up to 13 stored lz4 level 9 with
  4 MiB blocks (the "B7" frame, 10,209,151 bytes for
  the 17,637,384-byte Image).
* The loader stages the frame at 0x44000000 and decodes straight to
  0x40200000, where Linux is entered. It accepts up to 65,011,712
  compressed bytes. The updater allows 17,563,981.
  The decoded Image and its ARM64 reservation must fit the 62 MiB
  low window.
* The loader does not verify signatures. Integrity comes from the signed
  manifest that the OS checks, plus exact-length and end-marker checks
  done before installation. A size cap is not an integrity check.

### Memory map at handoff (Verified, 2 GiB unit; smaller units not yet measured)

| Range (hex, end exclusive) | Owner |
|---|---|
| 40000000–40040000 | Secure firmware (BL31) |
| 40200000–44000000 | Decoded kernel |
| 44000000–47e00000 | Staged LZ4 frame |
| 47fff000 | Reserved page |
| 4a000000 | Initial U-Boot proper image |
| 4fa00000, 4fc00000–4ff00000 | DTB plus 0x3000 bytes, script, PXE file, overlay, ramdisk |
| top 96 MiB of RAM | U-Boot relocation, malloc, stack, tables |
| 58000000–58020000 | [Crash log](CRASH_LOG.md) window, reserved by the final DTB, installed on A, B and C. The loader must leave it alone |

### RAM geometry and RAM timing (Verified, Owner review)

These are two different facts and must never share a cache entry.

* **Geometry** is ranks, bus width, columns and rows. SPL detects it live
  on every boot because units differ. Keep that until the loader review. It is
  the one exception to [hardware discovery only in setup](PROVISIONING.md#per-unit-initialization).
* **Timing** is the electrical delay of each data lane. It depends on the
  unit. birdOS stores no timing and must not start to without per-unit
  training and a check on every cache hit.

The live SPL trains less than its name suggests. `TPR10 = 0x402f6633`
enables read calibration, and it leaves write leveling, read training and
write training off. The per-lane delays are build-time presets (`TPR11`,
`TPR12`, `ODT_EN`). On B the installed SPL contains these values and the
live PHY registers hold exactly the presets on all lanes
(`kernel/uboot-fast/check/dram-training.py`). This is the inherited
H700 default. [BaseOS #48](https://github.com/pvaibhav/BaseOS/pull/48)
fixed silent corruption on some RG35XX Plus units that came from relying
on presets. No such fault has been seen on an RG34XX-SP. Enabling the
missing training steps needs a new SPL, so it is the owner's decision.

#### DRAM probe failures (Source and host replay)

Run `./run-host-tests.sh uboot-dram-probe` with the pinned U-Boot source.
The [fixture](../kernel/uboot-fast/check/dram-probe.c) runs the actual
geometry helpers, calibration loop and lane writes against arrays. It
scripts register status and memory aliasing. It cannot measure timing
margins, controller resets, voltage or temperature.

Up to four rank and width probes check the result of
`mctl_core_init`. A failed combination can be expected. The two later
calls in [sizing](https://github.com/u-boot/u-boot/blob/127a42c7257a6ffbbd1575ed1cbaa8f5408a44b3/arch/arm/mach-sunxi/dram_dw_helpers.c#L87-L126)
and the final call before computing capacity ignore the result. The
corresponding calls in B's saved SPL match this control flow. The
U-Boot proper watchdog starts too late to cover any of them.

In 63 scripted cases on macOS and Linux AArch64, a fifth successful
calibration was accepted after four explicit failures. After five
failures the original sizing path still touched memory and the final
setup path still reported capacity. With neither completion nor error,
the host guard stopped polling before any retry. Changing one gate tap
changed the derived calibration value while all 72 DQ settings stayed
fixed. The address map and capacity calculation both assume eight banks.
With neither sizing probe seeing an alias, the full-width, two-rank
model returned 16 GiB. The later 4 GiB limit in U-Boot proper cannot
establish that this memory exists. None of these failures was seen on B.

(`spl:dram-known`, which [trains once](LPDDR3.md#trained-once), is not used: decided 2026-12-25.)

For a future SPL decision, keep the initial geometry search. Require
each subsequent initialization to succeed before accessing DRAM or
publishing a size. This stop rule passed in the host model. Also require
a bounded status wait and an independent check of the final mapping,
including bank count, both ends of each rank and preservation of data
across resume. Reject implausible results in SRAM. A changed board, RAM
part, lane mapping, firmware setup, clock, rail or reset path requires
fresh validation. Include temperature extremes and cold, warm and wake
behavior before considering retention. Keep electrical timing uncached.

### Power rails across boot (Verified on B)

| Rail | SPL sets | U-Boot device tree | Linux device tree | Linux live |
|---|---:|---:|---:|---:|
| vdd-dram (dcdc3) | 1.10 V | 1.10 V | 1.10 V ([1.1–1.2 V](LPDDR3.md) in the development build) | 1.10 V |
| vdd-gpu-sys (dcdc2) | 0.94 V | 0.94 V | 0.90–0.96 V | 0.90 V |
| vdd-cpu (dcdc1) | not set | 0.90–1.16 V | 0.90–1.16 V | follows CPU speed |

`START` of a build sets vdd-cpu to 1.15 V before it raises the clock to 1416 MHz ([cpu.c](../kernel/bird-boot/cpu.c)). U-Boot, when it starts instead, sets
at least 1.10 V, and Linux's speed driver gives 1.15 V then.

RAM is initialized with vdd-gpu-sys at 0.94 V and Linux then runs it at
0.90 V. That happens with every loader. The GPU's 648 MHz step would ask
for 0.96 V, but the OS caps the GPU at 600 MHz on B.

**Gate for any cache or rail change:** compare the full training record
and both later device trees, then pass sustained memory, GPU and card
load with data checks (`kernel/uboot-fast/check/load.sh`). B passed six
10-minute runs, the original two per path plus two repeats. Across
3,518 GiB of RAM copies, 10,785 GPU frames and 83.96 GB of card reads,
the checks reported no mismatch. All six preceding PHY snapshots agreed
on geometry, read calibration and lane presets. The disabled training
steps give no measured eye margin. These runs span one board and one
observed Linux rail setting. They cannot qualify a rail or timing change
or rule out a transient during the [next start](../kernel/uboot-fast/jump/README.md#slow-card-reads).
Before blaming DMA for a transfer error, repeat the card hashes and check RAM
copies on their own (`stream-soak.patch` in the loader, `integrity.c` in
Linux).

### The one loader

Every unit's card gets [`fe50103b`](../kernel/uboot-fast/README.md), 474,169
bytes at 8192, and nothing else is supported (2026-12-22).
[LPDDR3](LPDDR3.md) holds its measurements on A, B and C. The unfinished-boot
policy is [safe mode](../kernel/uboot-fast/jump/README.md#safe-mode). The
measurements below are from the loaders before it.

### Cold start of the installed systems (Verified on B and C)

Five power-ons by hand on 2026-12-18, installed `v6.23-packs1` and its
one-copy loader, lid open, at least four on USB power. ARM counter start to
usable menu: median 2022.8 ms [2010.4–2053.0]. Restarts of C measured 2034 to
2059 ms earlier, so a cold start costs no extra time after the
counter starts. Linux to usable was 201 to 207 ms every time, so the whole
43 ms spread comes before Linux. No failed unit or startup step. The time from
the power button to the counter's start is not in any log and is unmeasured.

B, same day, installed `v6.23-full` and its inline loader, on USB power, lid
open, n=5 each, median [min–max] ms:

| | Counter start to Linux | Counter start to usable menu |
|---|---:|---:|
| Power-on by hand | 1563.0 [1562.8–1582.3] | 1765.8 [1762.8–1784.3] |
| Restart | 1443.9 [1442.8–1444.3] | 1645.2 [1642.9–1647.8] |

A cold start of B costs about **119 ms more**, all before Linux. C shows no
such cost. B and C differ in card, handheld and loader, so the cause is open.
One possible cause is the card's own power-up time, which a restart skips
because the card keeps its power. The birdjump harness starts from a running
Linux and cannot see this cost. Never present its totals, or restart totals,
as cold start times.

### Boot report ABI (Verified)

Instrumented U-Boot builds can publish ARM counter readings and file
sizes in `/chosen` via `bird,boot-ticks`, `bird,boot-file-bytes` and
`bird,boot-detail`. `bird-bench.py boot` reads them when present.
These properties are optional. The OS must behave the same without them.

The first-stage proposal adds
an optional `bird,spl-ticks` to this node. Its six big-endian 64-bit
physical counter readings are SPL entry (the first instruction after
the two entry branches), rails ready, RAM ready, card ready, last
successful block read and jump to BL31. The frequency and the next
sample still come from `bird,boot-ticks`. The bench accepts the six
only in increasing order between zero and proper's first reading at
24 MHz. The intervals subdivide the time to that reading. The final
interval also includes early code in proper.

A first stage with [`spl:card-session`](BOOT_ROM.md#written-splcard-session)
(in no loader yet) also leaves nine 32-bit words at `0x200a0`, behind the
marks and in the header's skipped bytes: a magic, the outcome, the ROM's
OCR and RCA words as found, the card's CMD13 status and four of the ROM's
counter readings (low words). `bird-boot` passes the last eight on as
`bird,spl-card`, big-endian cells. The 56-byte mark record is unchanged.
Without the magic, which is how every other first stage leaves it, the
property is absent. Nothing needs it: it says what a trial did.

## Cold start of the candidate on B (Experimental)

On 2026-12-18, with the owner's approval and the owner at the device, the packaged
loader `64155294…` was written to card B's raw loader area (bytes 49,152 to
475,136 changed, SPL untouched, whole 16 MiB prefix read back as
`e13d807f…`). Same card files, LZ4 kernel, USB power, lid open. Median
[min–max] ms from the ARM counter's start to the usable menu:

| | Original inline loader | Candidate |
|---|---:|---:|
| Power-on by hand | 1765.8 [1762.8–1784.3], n=5 | 1355.7 [1354.2–1363.0], n=5 |
| Restart | 1645.2 [1642.9–1647.8], n=5 | 1231.7 [1226.4–1236.2], n=60 |

The 60 restarts ran back to back on 2026-12-18 (lid closed, on USB power) with
no hang and no slow read. Three earlier restarts gave 1232.1 [1231.0–1233.1].

* The owner chose to keep it on B. It was replaced on 2026-12-19, see below. A and
  C kept their loaders during that trial.
* All 8 boots were clean. Power-off worked after the cold starts. The rails
  in Linux match the original loader's once Linux has switched off unused
  ones (about 30 s after boot). One read of them, on one boot.
* The [first firmware marker](#where-cold-and-safe-boots-spend-time)
  already shows the extra time on power-up.
* Still not shown: other units, the fault light, rare hangs.

## The safe-mode loader on B (2026-12-19, superseded)

On 2026-12-19, with the owner at the device, `7b370b2a…` replaced `64155294…` on
card B. The last changed 4 KiB page ended at 483,328. SPL and BIRD stayed
unchanged. The new proper adds
[safe mode](../kernel/uboot-fast/jump/README.md#safe-mode), the 1416 MHz CPU
clock and shorter first card waits. Same card files, LZ4 kernel, USB power, lid
open. Median [min–max] ms from the ARM counter's start to the usable menu:

| | `64155294…` | `7b370b2a…` |
|---|---:|---:|
| Power-on by hand | 1355.7 [1354.2–1363.0], n=5 | 1311.6 [1310.0–1314.0], n=5 |
| Restart | 1231.7 [1226.4–1236.2], n=60 | 1177.4 [1172.4–1182.1], n=60 |
| Safe start, count preset to 1 | | 1587.3, n=1 |
| Safe start, count preset to 2, watchdog off | | 1579.4, n=1 |

* No hang and no slow read in the 60 restarts in a row. All stayed on the fast
  path, judging by their times.
* The count was cleared and the watchdog off in Linux in each boot checked.
* A real hang with this loader on the card is untested. Simulated hangs ran
  through the harness only.
* The lid was closed for the 60 restarts of `64155294…` and not for these.

### Where cold and safe boots spend time

The first timestamp is in U-Boot proper's `board_init_f`. In
`7b370b2a` it follows the RTC and watchdog setup in `bird_safe_begin`.
These are the power-ons and restarts above, read from their saved
`bird-bench` records. All used the same file sizes and 28 reads.
Medians [min–max] in ms, computed per boot before summarizing.

| Loader and start | Counter to first marker | First marker to Linux clock origin | Four files' reads within that interval |
|---|---:|---:|---:|
| `64155294` power-on, n=5 | 507.61 [504.36–509.19] | 646.34 [645.92–647.19] | 452.19 [452.02–452.38] |
| `64155294` restart, n=60 | 381.79 [381.28–382.14] | 646.51 [644.94–647.86] | 452.31 [451.81–452.88] |
| `7b370b2a` power-on, n=5 | 519.70 [518.33–522.80] | 615.84 [615.45–616.76] | 452.54 [452.38–452.77] |
| `7b370b2a` restart, n=60 | 386.35 [385.95–386.74] | 615.21 [614.55–616.49] | 451.96 [451.50–452.78] |

On `7b370b2a` the cold difference is **133.36 ms at the
first marker**. Only 0.63 ms separates the medians from there to Linux.
This puts the cold question before the FAT reads and second card setup.
The counter origin is uncalibrated. These records cannot separate ROM,
SPL card readiness and transfer, DRAM setup, BL31 or the start of proper.
The two loaders also differ in FIT size and were measured on different
days. Do not infer SPL throughput from their difference.

The two preset safe starts took 455.17 and 455.27 ms in 46 file reads
versus 451.96 ms on the ordinary restart path. The larger differences
were from the first marker to the main loop (335.12 and 335.11 versus
48.00 ms) and the remaining decode (61.78 and 61.59 versus 1.63 ms).
These single observations per preset include multiple changes to clocks,
caching and overlap. Keep the conservative fallback. Its extra time
does not identify a card stall.

## Harness measurements on B (Experimental)

The candidate is packaged privately and part of no release:
`loader.bin`, SHA-256 `64155294…`, 466,433 bytes. It keeps the installed SPL
and BL31 and changes U-Boot proper only. Identity, build items and the
physical test list are in [the package record](../kernel/uboot-fast/jump/README.md#the-private-package).
It is not part of the integrated build or of any update.

These numbers come from running proper from memory on B (birdjump harness).
The loader area was unchanged. They cover proper's entry to the usable menu
only, not ROM, SPL, DRAM training or BL31. Alternating runs, median ms:

| Kernel source | Loader and codec | Entry to Linux | Entry to usable menu | n |
|---|---|---:|---:|---:|
| Prepared extent for the candidates | Original, LZ4 | 1106.7 | 1299.6 | 8 |
| | Candidate, LZ4 | 642.3 | 832.5 | 8 |
| | Candidate, zstd | 546.1 | 738.9 | 8 |
| Today's files through FAT | Original, LZ4 | | 1299.3 | 5 |
| | Candidate, LZ4 | | 839.3 | 5 |

A later build adds a faster CPU clock and reads every file through FAT, from
a contiguous copy of BIRD on the data partition (n=4 each, LZ4 and zstd at the
old clock as controls): LZ4 839.0, zstd 742.6, zstd at 1416 MHz 689.8 ms to the
usable menu. It is [not packaged](../kernel/uboot-fast/jump/README.md#zstd-through-fat-and-a-faster-cpu-clock).

The packaged candidate combines caches during early setup, a silent U-Boot console, a reordered
cache cleanup before the jump, cached sectors between file opens, and DMA
card reads with decoding that overlaps the reads. It also leaves the PMIC
rails as SPL set them. Rail states in Linux were identical, but the harness
starts after Linux has already set them, so a cold start has to confirm it.
The cache and rail parts stay unaccepted until the gate above passes.

**Not proven:** the fault light, other units, and RAM, rail and panel
qualification. A cold start on B is covered above.

* Trimming U-Boot's own device tree saved about 20 ms more in an earlier
  trial. It is not part of the table. Linux gets its own device tree, which
  does not change.
* **U-Boot's device tree must keep the PMIC node** (`x-powers,axp717` with its
  `reg`, under its I2C bus). BL31 looks it up there, and without it power-off
  does not cut power. The earlier trial had removed it. Any loader build that
  trims this tree has to keep it.
* The card policy targets 1.5 s without DMA progress, 2 s for PIO, one
  restart and same-card reread, and 10 s across commands. In the harness
  15 of 15 runs over five simulated faults booted or reached the stop path
  within 4.4 s. Earlier code recovered from a stall in only 1 of 2 tries.
  The 10 s target is **not a worst-case bound**. [Host replay](../kernel/uboot-fast/jump/README.md#controller-fault-replay)
  found polling and DMA shutdown gaps in the current code. No such fault
  has been identified on a card. The separate fix is unqualified.
* The optional [FAT and stream replay](../kernel/uboot-fast/jump/README.md#fat-and-stream-replay)
  binds overlap and safe fallback to one complete FAT read. Both modes
  booted the source guest with contiguous and fragmented kernels. The
  guest backs RTC and watchdog registers with RAM and runs the linked
  path selection, partition discovery and cache invalidation.
  In a [combined controller replay](../kernel/uboot-fast/jump/README.md#combined-controller-and-fat-replay)
  576 runs reached Linux and 288 stopped as expected after a second
  read failure or budget expiry. Actual reset and card recovery remain
  untested for this variant.
  [Batching FAT reads](../kernel/uboot-fast/jump/README.md#batching-fat-reads)
  cut 28 fast requests to 17 in a RAM reconstruction of B. Keep prediction
  guest-only. With a late split it read unnecessary sectors and stopped
  on a simulated error in one of them. Joining the last kernel sector
  alone took 27 requests at the original sector count. Safe mode kept
  all 46, including the repeated partition reads omitted by the earlier
  FAT-only test. Neither change has card timings. B still uses the
  original reader and decoder.
* Two of 13 boots of earlier versions hung before the kernel read. The
  cause is open.
* The CPU rail was at 0.90 V at 1008 MHz on loader entry in all 9 harness
  boots that read it, left there by Linux. By their build settings no loader in use sets this rail. A loader
  should set the voltage before it relies on any clock. The CPU clock patch
  does, but only from U-Boot proper on; SPL is earlier.
* [Slow card reads](../kernel/uboot-fast/jump/README.md#slow-card-reads)
  occurred on more than one loader. Eight of the first 179 recorded boots
  on B were slow, two through the installed loader, and none of the next
  108. The six instrumented cases spent 245–247 ms reading the selector.
  Later files varied. Earlier rereads slowed under both DMA and PIO.
  [Matched file totals](../kernel/uboot-fast/jump/README.md#looking-for-shorter-pauses)
  show no separate 30 ms jump in ordinary starts. In the
  [repeated kernel read](../kernel/uboot-fast/jump/README.md#repeated-reads-during-one-slow-start)
  at least three of eleven calls took over 520 ms, but a constant
  delay on every load would greatly overpredict the measured excess.
  At the modeled 50 MHz, the largest ordinary command already finishes
  within 7.82 ms of the [bus minimum](../kernel/uboot-fast/jump/README.md#bus-time-in-ordinary-reads).
  A single reduction in throughput across the boot cannot explain the
  extra time in the selector and kernel reads.
  [Aligned 2 MiB regions](../kernel/uboot-fast/jump/README.md#where-to-look-for-a-pause)
  fit five kernel stage totals but other widths fit too. No slow boot
  has command-level evidence. The optional [SD trace](../kernel/uboot-fast/jump/README.md#sd-read-observations)
  passed scripted and guest tests only. It tracks progress in the first
  64 reads. Check for omitted reads and time after the last progress
  event before treating an empty gap list as evidence. Keep placement and timeout
  decisions open until the positions of pauses are measured. Of six
  starts after a 10-minute heavy load the first three were slow and the
  next three normal. Three after an 8 GiB read were also normal.
  In [two slow trials of the same payload](../kernel/uboot-fast/jump/README.md#how-long-the-slow-reads-lasted)
  the DTB call started within 0.45 ms of the same offset from the
  selector, yet its reads took 60.87 and 246.68 ms. Keep the last
  small reads in any comparison of kernel and archive loading.
  Five of the eight also missed [TF1 partition discovery](../kernel/uboot-fast/jump/README.md#partition-discovery-after-a-slow-read)
  in Linux. The development archive extends its existing event wait once
  when the whole disk is present. Only the guest has tested this change.
  The [partition guest](../kernel/uboot-fast/jump/README.md#io-after-the-fallback)
  reproduced the extra 4,206 FAT sectors with B's tools. With the
  source tools a forced retry added 62 FAT sectors, all at mount.
  Across the entire guest disk the increase was 6,622 sectors with
  B's tools and 374 with the source tools, including whole-disk reads.
  The [collector](../DEV_WORKFLOW.md) now also retains the optional
  disk announcement before the scan. The older captures cannot tell
  which side of that announcement accounted for the extra 30 ms.
  A separate [read-ahead experiment](../kernel/uboot-fast/jump/README.md#read-ahead-during-the-fat-check)
  reduced normal checker traffic in the guest, with more requests on
  some layouts. It remains outside both installed and source builds.
  A different slow start listed partitions in 2.79 ms and checked the
  disk in 123.38 ms, then [reached storage late](../kernel/uboot-fast/jump/README.md#a-later-delay-with-prompt-partition-discovery)
  at Linux +1726 ms (three matched controls 649–655 ms). Keep measuring
  beyond partition discovery. The two delays may have different causes.
* In-loader soak on 4 boots: 20 DMA rereads, 20 rereads without DMA and
  96 RAM round trips of the kernel, no wrong CRC.

None of this changes the files on BIRD, the selector or the memory map,
except that early setup puts temporary page tables at 0x48000000. They
are gone before relocation.

## Proposals for build, install and update time

### P1. Smaller LZ4 blocks for the kernel frame (Proposed, Coordinate)

The original estimate of 12 ms left after the kernel read predates
overlap with the next files. In five B harness starts with the safe-mode
design, four of five LZ4 blocks decoded during reads. Median decoder
time after the last file was 1.62 ms (1.60–1.63). Smaller blocks change
both the compressed size and when the controller can feed the decoder.
At level 9, 64 KiB blocks add 496,908 bytes to B's kernel.

[Host and guest comparison](../kernel/uboot-fast/jump/README.md#lz4-frame-choices).
For the installed input, level 12 with 1 MiB blocks fit the same run
and moved the last block under I/O in the guest. For the source input,
4 MiB blocks already left no work after the other files. Keep the current
frame. Measure complete fast and safe starts with the actual archive and
extents before changing the producer. No card timing of these alternatives.

### P1b. A zstd kernel decoded while it is read (Experimental, measured on B)

zstd -19 saves 2.3 MB of reading. With equal placement it reached the menu
about 94 ms sooner than LZ4 in the table above (n=8 each). Linux's own memory
map confirmed the kernel at 0x40200000. Earlier slower totals are void: one
set copied the Image back and entered elsewhere, another was built with
strict alignment. A comparison counts only when final address, copies,
reservation and decoded bytes match in the clean and retry paths.
Reading the same file through FAT took 742.6 ms against 738.9 from a raw
extent in the earlier build. `fe50103b` includes both
decoders. Moving the kernel to zstd is now possible once every unit runs it.

### P2. Contiguous, aligned boot files (Proposed, Coordinate)

On B these files **already have one extent each**. The ordinary FAT
walk still needs the directory and allocation chain. In nine fast
traces the kernel needed two directory reads, 13 FAT reads, one
19,939-sector data read and a final sector. The earlier 442.6 to
435.2 ms comparison (n=3 and 4) bypassed the FAT walk with a known raw
extent. Contiguity alone cannot claim that 7 ms.

The board tree and archive occupy sectors [34,872, 34,968) and
[34,968, 35,838). The kernel starts at 38,728 and ends just before a
directory at 58,668. Reading all three as one range would transfer 2,890
unrelated sectors (about 62 ms at 23.8 MB/s) before accounting for
placement and copying. Preserve separate reads. Recheck allocation
after every file change. Card B's advertised 4 MiB allocation unit
does not explain the [read pauses](../kernel/uboot-fast/jump/README.md#where-to-look-for-a-pause).
No alignment rule follows from the current evidence.
In a [guest test of sector padding](../kernel/uboot-fast/jump/README.md#padding-the-last-sectors-during-construction)
the archive and board tree used two fewer requests together. The two
separate commands on B took 0.43 ms combined in ordinary traces. Keep
both files unchanged pending evidence from slow reads and host tools.

### P3. A versioned boot record (Proposed, Owner review)

The [safe-mode harness](../kernel/uboot-fast/jump/README.md#time-outside-file-reads)
on B took 19.00 ms from the main loop through the selector. Only
2.65 ms was in the selector's recorded reads, including partition and
FAT metadata. The first file call also probes the block device. The
selector has yet to be parsed at the end of that interval.
An installer-written record could replace the
directory walk and text parsing without weakening integrity. It would be
a fixed-format, versioned, CRC-protected block holding, for each file,
its starting sector, length and SHA-256, plus a generation counter. Two
copies would let an interrupted update fall back to the previous record.
The loader would use the record only when it is valid and every file it
names still matches the FAT entry. Otherwise it would follow today's
extlinux path. The signed manifest would stay authoritative. The record
would only be a cache that update preparation computes.

### P4. Loader changes (Owner review)

The raw prefix is immutable, so ordinary updates must work with the loader
that is already on the card. Kernel format, size and placement changes
have to stay inside the limits of every loader still in use. A spare SPL
at 256 KiB is not available: it overlaps the current image, and fallback
on the H700 ROM is unproven. If a loader ever has to change, that is a
separate, deliberate operation with its own recovery path.

U-Boot's [expected high FIT location](https://github.com/u-boot/u-boot/blob/127a42c7257a6ffbbd1575ed1cbaa8f5408a44b3/arch/arm/mach-sunxi/board.c#L343-L370)
at 296 KiB for a 40 KiB SPL overlaps the current FIT too. SPL's sector
calculation cannot establish ROM fallback behavior. The update workstream
should reserve 8 KiB–16 MiB for the loader and never put filesystem data
there. Loader images should carry a version, and the OS should report the
running loader's prefix hash. Both already exist as release bindings.

### P5. Direct SPL-to-Linux boot (Proposed, Owner review)

Falcon mode would skip U-Boot proper. SPL would load a prepared kernel,
DTB and initramfs at fixed offsets. On B, proper spent
[77–79 ms outside the four files' recorded reads](../kernel/uboot-fast/jump/README.md#time-outside-file-reads)
on the fast path. This supersedes the 400+ ms estimate. The replacement
still needs selection, memory setup, decoding, fallback, the boot report
and handoff. Loading proper itself is outside the harness. The first
85 ms after handoff belong to Linux. Measure the entire change from
cold before crediting a saving. A card trial needs owner approval,
physical access and a restore path.

The [pinned SPL configuration](../kernel/uboot-fast/base.config) selects
tiny FIT, which [excludes the generic SPL_ATF path](https://github.com/u-boot/u-boot/blob/127a42c7257a6ffbbd1575ed1cbaa8f5408a44b3/common/spl/Kconfig#L1628-L1636).
Allwinner [BL31](https://github.com/TrustedFirmware-A/trusted-firmware-a/blob/4ec2948fe3f65dba2f19e691e702f7de2949179c/plat/allwinner/common/sunxi_bl31_setup.c#L41-L104)
uses a fixed BL33 entry and searches the image header for the attached
control FDT used in PMIC setup. Any replacement needs to preserve or
replace that contract as well as pass Linux its final DTB in x0.

## First image (Proposed, Owner review)

Recommend qualifying the [safe-mode design](#the-safe-mode-loader-on-b-2026-12-19-superseded)
for the first image. Keep the FAT selector, the current BL31 interface,
live geometry detection and a single LZ4 frame as the compatibility case.
A failed fast start can take the slow path without writing the card.
The [one-copy loader](#kernel-representation-and-limits-verified) remains
the installed reference for comparison. Neither the experimental binary
on B nor a new build has first-image approval.

Before choosing an exact image, require cold and restart results for the
same loader, kernel, DTB, archive and SYSTEM. Include other cards, RAM
and panel variants, clock and rail checks, data integrity under load,
bounded card recovery, a visible permanent stop and a demonstrated
restore. Check watchdog ownership through Linux startup. Safe mode
covers only part of that interval and cannot revert an OS release.
The update verifier must recognize the exact tested combination.

BIRD stays at 128 MiB (2026-12-25), and [each build gets at most 56 of it](UPDATE_SPACE_BUDGET.md#a-builds-half-of-bird).
An ordinary update cannot replace the prefix or resize BIRD. Today's
roughly 10 MB kernels fit. On the [two-tree space fixture](OFFLINE_UPDATE.md#two-kernel-builds-on-layout-a)
a maximum-size tree on 128 MiB BIRD left 66,153,472 bytes free, short
of the 81,503,135 needed to stage an equal successor. Larger fresh
layouts need their own qualification. Existing cards keep their layout.

## RAM types in shipping units (public sources)

Researched 2026-12-20 from public reports. Nothing here was measured on
our units. B and C are 2 GiB LPDDR4.

| When | What | Source |
|---|---|---|
| May 2025 | Launch with 2 GiB LPDDR4 | [Held Games](https://heldgames.com/guides/anbernic-ram-downgrade-2026) |
| 19–21 Jan 2026 | Anbernic's listing changes to 1 GB at the same price | [Retro Handhelds](https://retrohandhelds.gg/get-a-new-rg34xxsp-it-might-not-be-what-you-thought/), [Android Authority](https://www.androidauthority.com/anbernic-rg34xxsp-ram-downgrade-3634945/) |
| Jan–Mar 2026 | 1 GB units bought in early January start stock firmware and muOS (vendor boot0) but not Knulli 2025-08-13 or ROCKNIX (mainline SPL). A Knulli alpha fixed it in March | [Knulli #481](https://github.com/knulli-cfw/distribution/issues/481) |
| May 2026 | A 512 MB unit has one Samsung K4E4E324EE, a 512 MB LPDDR3 part. Anbernic calls 1 GB the standard and 512 MB an error, and did not address the memory type | [Tom's Hardware](https://www.tomshardware.com/video-games/handheld-gaming/gaming-handhelds-are-quietly-losing-ram-vendors-aggressively-trim-memory-specs-as-supply-dries-up), [Android Authority](https://www.androidauthority.com/anbernic-rg34xxsp-ram-downgrade-again-3672016/) |
| Oct 2026 | A ROCKNIX fork boots LPDDR3 and LPDDR4 from one image: like Anbernic's boot0 it reads PH6 with the pull-up on (high LPDDR4, low LPDDR3), then sets vdd-dram to 1.1 V or 1.2 V and that type's parameters. It names the RG SP and newer RG34XXSP as LPDDR3 boards. Tested only on LPDDR4 at release | [h700-dram-detect](https://github.com/Jacob-Matthew-Cook/distribution/releases/tag/h700-dram-detect-20261006) |

Conclusion: LPDDR3 RG34XX-SP units exist, at least the 512 MB one with a
chip photo. The 1 GB revision almost certainly is too: the only reported
difference was that mainline LPDDR4-only SPLs stay dark while vendor boot0
starts. No 1 GB chip marking was published. Our loaders would show nothing
on these units. Nothing later in the chain can recover, because no code
runs from DRAM.

**Installed on A, B and C, all LPDDR4:** [one loader for both types](LPDDR3.md)
covers items 1 to 3 below. The LPDDR3 path has emulator results only. Items 4 to 6 are open.

What one image for both would need, in order:

1. **SPL**. Read PH6 with its pull-up before DRAM init, as boot0 does.
   Link both the LPDDR3 and LPDDR4 paths of [U-Boot's H616 DRAM driver](https://lists.denx.de/pipermail/u-boot/2023-June/519611.html)
   (LPDDR3 is upstream since 2023, but chosen at build time) and pick one
   at run time, like the unreviewed [GPIO profile patches](https://lists.denx.de/pipermail/u-boot/2026-March/612298.html).
   Check that both fit the SRAM limit next to our fast loader. LPDDR3
   parameters (clock, TPR, ODT) should come from the boot0 `dram_para` of
   an LPDDR3 unit's stock image, not from another board.
2. **vdd-dram before training.** 1.2 V for LPDDR3 and 1.1 V for LPDDR4,
   set on the AXP717 by the SPL.
3. **Linux keeps the voltage.** Our DTB pins `vdd-dram` (DCDC3) at exactly
   1.1 V with `regulator-always-on`, so Linux would lower an LPDDR3 unit's
   rail. Either the SPL patches the DTB from the strap, or the DTB stops
   setting DCDC3 and Linux only leaves it as found.
4. **Smaller RAM.** The [crash log](CRASH_LOG.md) window and handoff map
   fit 512 MiB, and Linux [starts with it](LPDDR3.md#less-memory-after-the-loader) in the emulator.
   Memory budgets and cores at 512 MiB need the unit.
   RAM size stays probed live and geometry may be cached, per the RAM rules.
5. **Recovery.** A wrong strap reading leaves a dark unit, so the strap
   read needs a recovery path (card swap or FEL) proven before release.
   [FEL tools](FEL.md) are host-tested and wait for the device checks there.
6. **Proof** on a real LPDDR3 unit. The owner has spare consoles; check whether
   any is a 1 GB revision. This needs a new loader, so it is the owner's
   decision.

## Open decisions

| Decision | Label | Notes |
|---|---|---|
| RAM type | Needs a unit | The [loader for both](LPDDR3.md) is on B and C, its successor on A. No LPDDR3 unit ([public evidence](#ram-types-in-shipping-units-public-sources)) has run it. |
| Put the packaged candidate on another unit | Owner review | It stays on B's card, per the owner on 2026-12-18. [Result](#cold-start-of-the-candidate-on-b-experimental) |
| One-use boot trial | Owner review | Separate patch, not packaged. One register word, no card write. 4 of 4 harness cases correct, but no second system was tried and power-off is unknown. [Design](../kernel/uboot-fast/jump/README.md#one-use-trial) |
| zstd or LZ4 kernel | Coordinate | P1b, only with an adopted loader that reads zstd |
| LZ4 block size | Coordinate | P1, after the streaming loader is accepted |
| Full per-unit RAM timing training | Owner review | Needs a new SPL. Today only read calibration runs live |
| Contiguous boot files and a boot record | Coordinate, Owner review | P2, P3 |
| Falcon mode | Owner review | P5 |
