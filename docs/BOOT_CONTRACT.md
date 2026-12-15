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
  (eGON header) at 8 KiB. On current images the FIT with BL31, U-Boot
  proper and its control FDT follows at 40 KiB. The live images use
  about 412 KB, so the remaining space up to 16 MiB is spare.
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
* The live development loaders stage the frame at 0x44000000 and decode
  it straight to 0x40200000, where Linux runs. The compressed limit is
  65,011,712 bytes on 7b7ddd64, c87e6cbd and 250f2996 and 17,563,981 on
  the e739931c control. The decoded Image must also fit below
  0x44000000, so it can be at most 62 MiB.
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
| 4fa00000, 4fc00000–4ff00000 | DTB plus 3000 bytes, script, PXE file, overlay, ramdisk |
| top 96 MiB of RAM | U-Boot relocation, malloc, stack, tables |

RAM size is detected at boot by SPL and must stay that way, because
units differ.

### Boot report ABI (Verified)

U-Boot writes ARM counter readings and file sizes into `/chosen`:
`bird,boot-ticks`, `bird,boot-file-bytes` and `bird,boot-detail`.
`bird-bench.py boot` reads them. These properties are diagnostic only.
The OS must not change behavior because of them.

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
  old one. The live FIT starts at 40 KiB and already runs past 256 KiB,
  so this option also needs the FIT moved, or one FIT per SPL copy.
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

## Open decisions

| Decision | Label | Notes |
|---|---|---|
| Adopt the experimental proper candidate on a card | Owner review | Needs a cold card-write gate and recovery on B |
| LZ4 block size or a zstd kernel | Coordinate | P1, P1b, after the streaming loader is accepted |
| Contiguous boot files and a boot record | Coordinate, Owner review | P2, P3 |
| Spare SPL copy at 256 KiB | Owner review | P4, H700 ROM behavior unverified |
| Falcon mode | Owner review | P5 |
