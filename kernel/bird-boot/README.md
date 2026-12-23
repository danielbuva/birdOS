# bird-boot

birdOS's own step between BL31 and Linux, for the RG34XX-SP only. It is
meant to take U-Boot proper's place at `0x4a000000`. U-Boot stays behind it
on the card and starts whenever bird-boot meets something it does not know.

**State: experiment.** It starts Linux on the
[emulated board](../../tools/cloud/README.md#boot-order-guest). It has not run
on a unit, no loader image contains it and nothing installs it. A loader
needs dani's yes for the exact file.

## What it does

78 KiB, against 393 KiB for U-Boot proper with its tree.

1. Caches and MMU on, with a page table that is part of the image.
2. Power light, the count of unfinished starts, the 16 s watchdog and the
   CPU's voltage. The clock follows during the first reads.
3. Files. The first stage has just read this program, so the card is
   selected, on four lines at 50 MHz. The first command is a read. There is no
   second identification.
4. `/extlinux/extlinux.conf`, the device tree, then the kernel and the early
   archive by DMA. The CPU unpacks the zstd kernel in the meantime and the
   [panel](../uboot-fast/panel/README.md) wakes.
5. The device tree gets the memory size, the arguments, the early archive's
   place, the panel's mark and the timing reports `bird-bench.py` reads.
6. Caches written back and off, then Linux at EL2.

Linux finds the same registers as after U-Boot proper on the emulated board,
and the same device tree apart from the reports, `u-boot,version` and the
early archive's address.

## When U-Boot starts instead

| What bird-boot finds | What happens |
|---|---|
| A start before this one did not finish | U-Boot at once, which counts on and starts in its safe mode |
| An LZ4 kernel, a selector in another form, a card that is not our FAT32, a file in more than 64 pieces, not 2 GiB of RAM | U-Boot at once, as a first try |
| A kernel that fails its checksum or is not an Image we know | U-Boot at once, as a first try |
| A read error, or no data for 1.5 s | Restart by the watchdog, then U-Boot in its safe mode |
| An exception in bird-boot | The same |
| U-Boot's own copy damaged | Restart, at most three times, then the light blinks |

U-Boot is read the way the first stage reads, without DMA, and its CRC-32 is
compared first. SPL and BL31 run earlier and are not covered.

## Files

`start.S` the first and last instructions. `boot.c` the order of things.
`card.c` the controller. `files.c` FAT32, read only. `choice.c` the selector.
`unpack.c` zstd during the read. `cpu.c` 1416 MHz. `lib.c`, `compat.h` what
zstd, xxhash and libfdt need. Those three come from the pinned U-Boot
archive at build time and keep their licenses. The rest is ours.

## Build and test

```sh
kernel/bird-boot/build.sh UBOOT_TGZ UBOOT_BIN UBOOT_SECTOR DIRECTORY
./run-host-tests.sh bird-boot
tools/cloud/check-bird-boot.py QEMU UBOOT_DIRECTORY UBOOT_TGZ IMAGE DTB REVISED_DTB
```

The host test reads real FAT32 cards, whole, scattered and with 4,000 random
damages. The emulated check has twelve starts: four that bird-boot
finishes, five that U-Boot finishes and three where nothing can start. Emulated times say nothing about speed.

## Before a unit

- A loader image: where U-Boot goes, and that the first stage loads this
  program and its tree the way BL31 expects.
- The first stage has to leave the card as Loader 1 and `fe50103b` do.
  Both were read, neither was run in front of this code.
- The caches. The emulator has none, so every cache operation is only
  reviewed. [birdjump](../uboot-fast/jump/README.md) starts it from RAM on A,
  which needs no loader write: `check/jump-payload.sh UBOOT_TGZ DIRECTORY` makes
  `jump.bin`. Linux switches the card off before it, so that payload sets the
  card up first, as the first stage would. Without a U-Boot behind it, every
  stop there ends in a watchdog restart into the card's own loader. The payload
  starts Linux on the emulated board.
