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

RAM size is detected at boot by SPL and must stay that way, because
units differ.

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
rails alone, because Linux sets them up itself; rail states in Linux were
identical. The decoded kernel matched bit for bit. Two of 13 boots of
earlier versions hung before the kernel read and one read the card about
3× slower. The current version has not hung or slowed down in 18 boots;
the cause of the early hangs is still open. A failed DMA read does not
recover yet. None of
this changes the files on BIRD, the selector or the memory map, except
that early setup puts temporary page tables at 0x48000000. They are
gone before relocation.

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

### P1b. A zstd kernel decoded while it is read (Proposed, Coordinate)

The card bus is the bottleneck. With decoding overlapped, compressed
size matters more than decode speed, as long as decoding keeps up with
the 23.8 MB/s read. zstd -19 makes the kernel 7,931,849 bytes instead of
10,209,151, which is about 96 ms less reading. Decoding it on B took 329
ms at -O2 (CPU0 at 1008 MHz). That is about the same as the 333 ms the
smaller file takes to read, so a streaming decoder should roughly keep
pace. The estimate is about 340 ms for read plus decode, against 442 ms
for the current streaming LZ4. It is not built or measured yet. It needs a
streaming zstd path in U-Boot built at -O2 and a KERNEL format change,
which belongs to the OS and update workstreams. Run without overlap, zstd
is much slower than LZ4 (329 vs 65 ms of decoding), so it only makes sense
together with a streaming loader.

### P2. Contiguous, aligned boot files (Proposed, Coordinate)

The card bus limits reads to about 23.8 MB/s. Today U-Boot walks the FAT
chain in 1 KiB clusters and alternates file reads with FAT-table reads
(23 reads for the kernel). If the installer wrote KERNEL, the initramfs
and the DTB as contiguous runs aligned to the card's erase or allocation
unit, the loader could read each file with one or two large DMA
transfers. The FAT filesystem would stay valid for every other reader.
Expected gain: small (FAT and command overhead, roughly 5 to 10 ms),
still to be measured. Needs: an installer that preallocates contiguous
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

### P4. Loader updates without reflashing (Proposed, Owner review)

Today a loader change means rewriting raw sectors in place
(`firmware/bird-uboot-flash.sh` saves the old 1 MiB area first). An
interrupted write can leave a card that needs a host to repair it. Two
options keep users from ever reflashing:

* A second SPL copy. Allwinner ARM64 boot ROMs also look for an eGON
  header at a high offset when the copy at 8 KiB is missing or fails its
  checksum. For the H616 family that offset is 256 KiB, not the 128 KiB
  used on older SoCs. U-Boot already handles both when SPL reports that it
  booted from the high copy (`arch/arm/mach-sunxi/board.c`,
  `SUNXI_BOOTED_FROM_MMC0_HIGH`). Nobody has checked this on the H700 ROM
  yet, and checking it needs a card write. If it holds, an update can
  write the inactive copy, verify it, and switch only by invalidating the
  old one. The current FIT overlaps both the proposed 256 KiB SPL
  and its [expected high FIT location](https://github.com/u-boot/u-boot/blob/127a42c7257a6ffbbd1575ed1cbaa8f5408a44b3/arch/arm/mach-sunxi/board.c#L343-L370)
  at 296 KiB for a 40 KiB SPL. Prove both complete layouts disjoint
  before considering any write. SPL's sector calculation cannot
  establish ROM fallback behavior.
* Keeping SPL and BL31 fixed and replacing only the FIT. This would need
  SPL to choose between two FIT copies, which is new SPL code.

Either way the update workstream should reserve the 8 KiB–16 MiB area for
the loader and never put filesystem data there. Loader images should
carry a version and the OS should report the running loader's prefix
hash. Both already exist as release bindings.

### P5. Direct SPL-to-Linux boot (Proposed, Owner review)

Falcon mode would skip U-Boot proper entirely. SPL would load a prepared
kernel, DTB and initramfs at fixed offsets. That would remove most of
proper's remaining 400+ ms of non-read work, but it moves selection,
fallback and the boot report into SPL, and it requires card writes and
a physical recovery path to test. It fits well with P3 (prepared offsets)
and P4 (safe loader updates). It is not started.

The [pinned SPL configuration](../kernel/uboot-fast/base.config) selects
tiny FIT, which [excludes the generic SPL_ATF path](https://github.com/u-boot/u-boot/blob/127a42c7257a6ffbbd1575ed1cbaa8f5408a44b3/common/spl/Kconfig#L1628-L1636).
Allwinner [BL31](https://github.com/TrustedFirmware-A/trusted-firmware-a/blob/4ec2948fe3f65dba2f19e691e702f7de2949179c/plat/allwinner/common/sunxi_bl31_setup.c#L41-L104)
uses a fixed BL33 entry and searches the image header for the attached
control FDT used in PMIC setup. Any replacement needs to preserve or
replace that contract as well as pass Linux its final DTB in x0.

## Open decisions

| Decision | Label | Notes |
|---|---|---|
| Adopt the experimental proper candidate on a card | Owner review | Needs a cold card-write gate and recovery on B |
| LZ4 block size or a zstd kernel | Coordinate | P1, P1b, after the streaming loader is accepted |
| Contiguous boot files and a boot record | Coordinate, Owner review | P2, P3 |
| Spare SPL copy at 256 KiB | Owner review | P4, H700 ROM behavior unverified |
| Falcon mode | Owner review | P5 |
