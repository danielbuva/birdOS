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
* **Experimental**: measured on B, not installed on any card.
* **Proposed**: a design for discussion. Nobody depends on it yet.
* **Coordinate**: needs agreement between workstreams before anyone
  depends on it.
* **Owner review**: needs dani's decision.

No loader is frozen. Nothing here is a release commitment. Change this
page in the same commit as any change to a contract it describes.

## Current contract

### Card layout (Verified)

* The raw loader area runs from byte 8192 to the first partition at
  16 MiB, outside every filesystem. The Allwinner boot ROM reads SPL
  (eGON header) at 8 KiB. The FIT with BL31, U-Boot proper and its
  control FDT starts [40 KiB into the loader image](../kernel/uboot-fast/bird-dram-cache.py),
  at **48 KiB on the card** (byte 49,152, LBA 96). The four images
  below occupy card bytes [8192, 420169). Reserve the whole loader
  area even where no image bytes are present.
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

### Kernel representation and limits (Verified)

* KERNEL is one LZ4 frame. The frame used today is lz4 level 9 with
  4 MiB blocks (the "B7" frame, 10,209,151 bytes for
  the 17,637,384-byte Image).
* Match the [loader digest](../kernel/uboot-fast/headroom.py) before
  assigning buffers. Control e739931c and wide 7b7ddd64 stage at
  0x40200000, decode at 0x44000000 and copy back once. Direct c87e6cbd
  and inline 250f2996 stage at 0x44000000 and decode straight to
  0x40200000. All four enter Linux at 0x40200000. The compressed limit
  is 17,563,981 bytes on control and 65,011,712 on the other three.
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
| 44000000–47e00000 | Decode scratch on control and wide, staged LZ4 frame on direct and inline |
| 47fff000 | Reserved page |
| 4a000000 | Initial U-Boot proper image |
| 4fa00000, 4fc00000–4ff00000 | DTB plus 0x3000 bytes, script, PXE file, overlay, ramdisk |
| top 96 MiB of RAM | U-Boot relocation, malloc, stack, tables |

### RAM geometry and RAM timing (Verified, Owner review)

These are two different facts and must never share a cache entry.

* **Geometry** is ranks, bus width, columns and rows. SPL detects it live
  on every boot because units differ. Keep that. The optional, uninstalled
  `BIRDDRAM` record caches geometry only, bound to the SoC ID.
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
missing training steps needs a new SPL, so it is dani's decision.

### Power rails across boot (Verified on B)

| Rail | SPL sets | U-Boot device tree | Linux device tree | Linux live |
|---|---:|---:|---:|---:|
| vdd-dram (dcdc3) | 1.10 V | 1.10 V | 1.10 V | 1.10 V |
| vdd-gpu-sys (dcdc2) | 0.94 V | 0.94 V | 0.90–0.96 V | 0.90 V |
| vdd-cpu (dcdc1) | not set | 0.90–1.16 V | 0.90–1.16 V | follows CPU speed |

RAM is initialized with vdd-gpu-sys at 0.94 V and Linux then runs it at
0.90 V. That happens with every loader. The GPU's 648 MHz step would ask
for 0.96 V, but the OS caps the GPU at 600 MHz on B.

**Gate for any cache or rail change:** compare the full training record
and both later device trees, then pass sustained memory, GPU and card
load with data checks (`kernel/uboot-fast/check/load.sh`). On B the load
part passed: two 10-minute runs after the candidate and two after a
normal boot, about 2.3 TiB of RAM copies, 7,200 GPU frames and 56 GB of
card reads in total without a wrong value. Other units are untested, and
the preset RAM delays above limit what one unit can show. Before a
transfer error is blamed on DMA, repeat the card hashes and check RAM
copies on their own (`stream-soak.patch` in the loader, `integrity.c` in
Linux).

### Boot report ABI (Verified)

Instrumented U-Boot builds can publish ARM counter readings and file
sizes in `/chosen` via `bird,boot-ticks`, `bird,boot-file-bytes` and
`bird,boot-detail`. `bird-bench.py boot` reads them when present.
These properties are optional. The OS must behave the same without them.

## Measured on B, not installed (Experimental)

These numbers come from running a candidate U-Boot proper from memory on
B (birdjump harness). The card was never written. They cover proper's
entry to the usable menu only, not ROM, SPL, DRAM training or BL31.
Alternating runs, n=6 each, median ms:

| | Control | Candidate |
|---|---:|---:|
| Proper entry to Linux | 1106.8 | 659.9 |
| Proper entry to usable menu | 1299.8 | 849.3 |

The candidate combines caches during early setup, a silent U-Boot
console, a reordered cache cleanup before the jump, and DMA card reads
with LZ4 decoding that overlaps the kernel read. It also leaves the PMIC
rails as SPL set them, because Linux sets them itself; rail states in
Linux were identical. The decoded kernel matched bit for bit. The cache
and rail parts stay unaccepted until the gate above passes.

* Trimming U-Boot's own device tree from 36 to 12 KB saves about 20 ms
  more. It is not part of the table. Linux gets its own device tree, which
  does not change.
* If a DMA read fails, the loader stops the transfer, restarts the card
  and repeats the read without DMA. Forced failures recovered in 5 of 5
  boots and added about 180 ms.
* A stalled read is different from a failed one. The first recovery for a
  stalled card worked in 1 of 2 tries. In the other, Linux never started and
  the watchdog returned B to its installed loader. A 10 s total limit with
  five fault tests is being built. **No candidate is ready to package until
  those pass.**
* Two of 13 boots of earlier versions hung before the kernel read. The
  cause is open.
* Slow card reads hit every loader, **including the installed one**. Two
  normal card boots reached Linux at 3,121 and 3,124 ms on the counter
  against about 1,443 ms for the rest, and four harness boots had the same
  pattern. Card setup takes its normal time, then single reads take
  about 245 ms longer and the kernel read about 830 ms longer. DMA and
  non-DMA reads stall alike and the data is correct. All three boots that
  followed 10 minutes of heavy card reads were slow. The cause is open;
  the leading idea is internal work in the card after heavy use.
* In-loader soak on 4 boots: 20 DMA rereads, 20 rereads without DMA and
  96 RAM round trips of the kernel, no wrong CRC.

None of this changes the files on BIRD, the selector or the memory map,
except that early setup puts temporary page tables at 0x48000000. They
are gone before relocation.

## Proposals for build, install and update time

### P1. Smaller LZ4 blocks for the kernel frame (Proposed, Coordinate)

Overlapped decoding can only start a block once that block has been
read. With 4 MiB blocks, 2 of the 5 blocks still decode after the read
ends (about 12 ms on B). With 1 MiB or smaller blocks, about 3 ms would
remain. 64 KiB blocks also decoded faster on their own (59.4 vs 65.5 ms)
but make the file 497 KB larger, which costs about 21 ms of reading at
the card's 25 MB/s limit. 1 MiB blocks decoded in 65.2 ms (65.5 for the
current frame) and add only a few KB. This is a packaging choice for the update and
OS workstreams. The loader accepts any block size up to 4 MiB. Nobody
should change it before the streaming loader is accepted on hardware.

### P1b. A zstd kernel decoded while it is read (Experimental, measured on B)

zstd -19 saves 2.3 MB of reading. From U-Boot's start to the usable menu the
candidate took a median 747 ms with zstd (n=6) against 848 ms with LZ4 (n=5).
A sixth LZ4 boot is excluded because the test loader never started. Linux's
own memory map showed the kernel at 0x40200000 in all 12 boots. Earlier totals
are withdrawn: one set copied the zstd Image back and entered at another
address, and one build left strict alignment on for the zstd files. A
comparison counts only when the final address, copy count, reservation and
decoded bytes match in the clean and the retry path (`stream-place.patch`
records them). Installed loaders cannot read zstd, so keep LZ4 until a
zstd loader passes the fault tests and is adopted.

### P2. Contiguous, aligned boot files (Proposed, Coordinate)

The card bus limits reads to about 23.8 MB/s. Today U-Boot walks the FAT
chain in 1 KiB clusters and alternates file reads with FAT-table reads
(23 reads for the kernel). If the installer wrote KERNEL, the initramfs
and the DTB as contiguous runs aligned to the card's erase or allocation
unit, the loader could read each file with one or two large DMA
transfers. The FAT filesystem would stay valid for every other reader.
Measured gain on B: 7 ms (442.6 to 435.2 ms for the kernel, n=3 and 4). Needs: an installer that preallocates contiguous
files, plus a check in the verifier.

### P3. A versioned boot record (Proposed, Owner review)

U-Boot spends about 26 ms between its main loop and the first file
(card init plus parsing the selector). It then looks each file up
through FAT directories. An installer-written record could replace the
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

Falcon mode would skip U-Boot proper entirely. SPL would load a prepared
kernel, DTB and initramfs at fixed offsets. That would remove most of
proper's remaining 400+ ms of non-read work, but it moves selection,
fallback and the boot report into SPL, and it requires card writes and
a physical recovery path to test. It fits well with P3 (prepared offsets). It is not started.

The [pinned SPL configuration](../kernel/uboot-fast/base.config) selects
tiny FIT, which [excludes the generic SPL_ATF path](https://github.com/u-boot/u-boot/blob/127a42c7257a6ffbbd1575ed1cbaa8f5408a44b3/common/spl/Kconfig#L1628-L1636).
Allwinner [BL31](https://github.com/TrustedFirmware-A/trusted-firmware-a/blob/4ec2948fe3f65dba2f19e691e702f7de2949179c/plat/allwinner/common/sunxi_bl31_setup.c#L41-L104)
uses a fixed BL33 entry and searches the image header for the attached
control FDT used in PMIC setup. Any replacement needs to preserve or
replace that contract as well as pass Linux its final DTB in x0.

## Open decisions

| Decision | Label | Notes |
|---|---|---|
| Adopt the experimental proper candidate on a card | Owner review | Needs passing fault tests, then a cold card-write gate and recovery on B |
| zstd or LZ4 kernel | Coordinate | P1b, only with an adopted loader that reads zstd |
| LZ4 block size | Coordinate | P1, after the streaming loader is accepted |
| Full per-unit RAM timing training | Owner review | Needs a new SPL. Today only read calibration runs live |
| Contiguous boot files and a boot record | Coordinate, Owner review | P2, P3 |
| Falcon mode | Owner review | P5 |
