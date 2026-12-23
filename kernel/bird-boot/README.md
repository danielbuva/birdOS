# bird-boot

birdOS's own step between BL31 and Linux, for the RG34XX-SP only. It is
meant to take U-Boot proper's place at `0x4a000000`. U-Boot stays behind it
on the card and starts whenever bird-boot meets something it does not know.

**State: experiment.** It starts Linux on the
[emulated board](../../tools/cloud/README.md#boot-order-guest). It started
A from memory once, on 2026-12-23. A loader file with it can be built and passes
the emulated checks. It is on no card, and that needs dani's yes for the exact file.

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
| A kernel that fails its checksum, has none, or is not an Image we know | U-Boot at once, as a first try |
| A read error, an error the card reports, data that never reached RAM, or no data for 1.5 s | Restart by the watchdog, then U-Boot in its safe mode |
| An exception in bird-boot | The same |
| U-Boot's own copy damaged | Restart, at most twice, then the light blinks |
| Linux hangs before it says it runs | With `bird.unfinished=1` in the selector's arguments: restart by the watchdog, then U-Boot in its safe mode. Without: bird-boot again |

The word `bird.unfinished=1` means: this build's Linux clears the count itself.
`bird-crashlog` does, after the menu and the applications are ready. No build's selector has the word yet.
It has to come with the first loader that holds bird-boot. A build without it (15 and 16) works as before.
Until Linux's own driver takes the watchdog, a hang restarts. After that it doesn't, with either loader.

U-Boot is read the way the first stage reads, without DMA, and its CRC-32 is
compared first. SPL and BL31 run earlier and are not covered.

## Files

`start.S` the first and last instructions. `boot.c` the order of things.
`card.c` the controller. `files.c` FAT32, read only. `choice.c` the selector.
`unpack.c` zstd during the read, and `branch.h` with `branch.py`
for the smaller kernel file. `cpu.c` 1416 MHz. `lib.c`, `compat.h` what
zstd, xxhash and libfdt need. Those three come from the pinned U-Boot
archive at build time and keep their licenses. The rest is ours.

## Build and test

```sh
kernel/bird-boot/build.sh UBOOT_TGZ UBOOT_BIN UBOOT_SECTOR DIRECTORY
./run-host-tests.sh bird-boot
tools/cloud/check-bird-boot.py QEMU UBOOT_DIRECTORY UBOOT_TGZ IMAGE DTB REVISED_DTB
```

The host test reads real FAT32 cards, whole, scattered and with 4,000 random
damages. The emulated check has thirteen starts: five that bird-boot
finishes, five that U-Boot finishes and three where nothing can start. Emulated times say nothing about speed.

## A smaller kernel file

`branch.py IMAGE OUT` rewrites calls (BL) and page addresses (ADRP) from distances to
places, so repeated calls to one function become repeated words. zstd's file of the
same Image falls from 5,929,573 to 5,567,245 bytes, about 15 ms less reading at 23.8 MB/s
(estimate). bird-boot undoes it block by block (`branch.h`) while it waits for the card.
xz has the same idea as its ARM64 filter. This code is our own.

Such a file starts with `MARK`, 16 bytes in front of the zstd frame. **Only bird-boot reads it.**
U-Boot refuses it, also the one behind bird-boot, so a card would need the
ordinary KERNEL beside it, named for U-Boot, or the same step in U-Boot. Open until
bird-boot is in a loader. It starts Linux on the emulated board. Its time on a unit is unknown.

## Into a loader file

```sh
package.py split loader.bin uboot.bin
build.sh UBOOT_TGZ uboot.bin 384 DIRECTORY
package.py join loader.bin DIRECTORY new-loader.bin
```

`loader.bin` comes from `uboot-fast/jump/build.sh` with `fit-direct`. Its first
stage and BL31 stay as they are, to the byte. U-Boot moves to sector 384 of the
card. Add `,bird-boot` to the `items` file next to the new loader, then run
`fel-image.py` and `spl-read.py --linked` on it as for every loader.

- **BL31's tree.** BL31 looks for the power chip in the tree behind this program and
  needs it to switch the device off. U-Boot's tree is 35 KB, ours (`tree.py`) 336
  bytes. It ends at the same register access with the same settings, after 48,000
  instructions instead of 4.26 million.
- **A failed read of the tree.** The first stage goes on after one. The tree is
  therefore read next to its place and moved there only when whole (`link.ld`).
  bird-boot looks for its first word and restarts into U-Boot if it is missing.
- **USB recovery (FEL)** keeps using a loader with U-Boot in first place. bird-boot
  expects the card the way the first stage leaves it.

## Before a unit

- The first stage has to leave the card as Loader 1 and `fe50103b` do.
  Both were read, neither was run in front of this code. The linked first stage
  was replayed only up to BL31's first instruction.
- The caches. The emulator has none, so every cache operation is only
  reviewed. [birdjump](../uboot-fast/jump/README.md) starts it from RAM on A,
  which needs no loader write: `check/jump-payload.sh UBOOT_TGZ DIRECTORY` makes
  `jump.bin`. Linux switches the card off before it, so that payload sets the
  card up first, as the first stage would. Without a U-Boot behind it, every
  stop there ends in a watchdog restart into the card's own loader. The payload
  starts Linux on the emulated board.
