# SD card latency

How reads reach the card, what was changed to make them faster, and what C
still has to confirm. **Installed on A, B and C since 2026-12-21.** Times come
from an emulated guest unless they say C.

SYSTEM is a zstd squashfs file on the exFAT data partition, mounted through
a loop device. A program start goes page fault, squashfs, loop, exFAT, card.

## What one card request costs

Measured on A, build 20 at its menu, 2026-12-25: 200 direct reads of each kind with
[card-request](../tools/bench/card-request.c), twice, equal to a few µs. Medians in µs.
"In a row" starts where the read before it ended.

| One request | 4 KB | 16 KB | 64 KB | 128 KB |
| --- | ---: | ---: | ---: | ---: |
| In a row, whole | 444 | 976 | 3,128 | 5,901 |
| Scattered, whole | 601 | 1,128 | 3,276 | 6,044 |
| of it the bytes on the bus | 170 | 678 | 2,776 | 5,485 |
| Another request already waits, in a row | 397 | 916 | 3,050 | 5,799 |

- **The card itself takes most of it:** 0.21 ms from the command to the first byte in a row, 0.36 ms elsewhere.
  The bytes then come at 24 MB/s, close to the bus's limit.
- **Linux takes 32 µs of a small request** (12 to ask, 3 to the answer, 3 for the interrupt, 14 back), and 12 µs between two when the next one
  waits. A request path of our own could save at most that, about 5 ms of a game's 245 reads.
- **An idle core adds about 40 µs:** the same read is that much shorter while another program keeps the handheld awake.
- **So fewer requests is what pays:** a small read that joins its neighbor saves 0.24 ms, and 0.38 ms if it lay elsewhere. For a first game with
  2.7 MB in 245 reads the bytes take 0.11 s and the requests 0.06 to 0.09 s on top (calculated, if nothing else could run meanwhile). In one piece in
  play order those 0.06 to 0.09 s are the most there is to win from the card.

**Another card, C's Kioxia** (same program, build 25, 2026-12-27, two runs): 333, 1,219, 3,156 and 5,870 µs in a row, 425, 1,225, 3,185 and 5,897
elsewhere. Its first byte comes sooner, after 0.13 and 0.22 ms. But it pauses once in every read of 16 KB and more, for about 0.24 ms in a row and
0.16 elsewhere. So it is quicker at 4 KB and slower at 16, and from 64 KB on the two are within 3%.

**B's card, "SDU1"** (in A, build 24, same day, two runs): 376, 868, 2,921 and 5,664 µs in a row, 478, 987, 3,033 and 5,761 elsewhere. First byte after
0.15 to 0.18 and 0.27 ms, no pauses. From 16 KB on it is the quickest of the three. It wakes slowest from off.

The guest results below assumed 0.15 and 0.5 ms for a request. The real ones are 0.22 to 0.27 and 0.38 to 0.43 ms: an emulated card charges too
little for reads in a row and too much for the others.

## What changed

| Change | Why |
| --- | --- |
| `SQUASHFS_FILE_DIRECT` instead of `FILE_CACHE` | With `FILE_CACHE` and one decompressor, every page fault on SYSTEM goes through one shared 128 KiB buffer, held during the card read. Programs starting together wait for each other. bird-init turned loop read-ahead off, so page faults take exactly this path. |
| `DECOMP_MULTI`, limited to two | One process can unpack while another reads or unpacks. Each decompressor keeps about 0.6 MB once used. The upstream limit of eight kept 1.2 MB more in the guest and was no faster. |
| Kyber and BFQ left out | Nothing selects them. The card keeps mq-deadline, which puts reads ahead of writes. |
| SYSTEM at zstd 19 instead of 15 | 188 KB (0.9%) fewer bytes for the boot and first game files, about 8 ms of bus time. Level 22 gives the same size. Costs build time only. |

The kernel options are in [kernel.sh](../tools/system/kernel.sh), the
compression level in [image.sh](../tools/system/image.sh).

## Guest results

Linux 7.0.11 with a minimal config, four emulated A53 cores, December 21, 2026.
The card is an NBD server that handles one command at a time: 23.8 MB/s, plus
0.15 ms for a sequential and 0.5 ms for any other command. The two command
costs are assumptions. Card read-ahead is 128 KiB. The image holds the
official 20260701 SYSTEM's files in our
[boot order](../tools/system/system-boot-order.txt). Two or four processes
fault in parts of the 181 boot files in a shuffled order (20 MB with the
game files once compressed), then one process does the same for the
first-game files. Milliseconds, median [range], n=8 orders, interleaved:

| | Boot files, two processes | Boot files, four | First-game files |
| --- | ---: | ---: | ---: |
| Before | 1316 [1126–1364] | 1274 [1223–1375] | 713 [681–749] |
| Direct, two decompressors | 1053 [958–1179] | 975 [941–1071] | 692 [622–741] |

The first game reads with one process, so it gains little.
Emulated CPU time is not A53 time, so expect the direction on C, not the
size. All 211 files read back with the right contents through `mmap` and
`read`, with four concurrent readers and 128 MB of RAM.

Tried on top of the new kernel with two processes, n=6. Rows were run in
separate groups, where the control read 1073 to 1133 and 690 to 702:

| Variant | Boot | First game | Decision |
| --- | ---: | ---: | --- |
| Read the first 20 MB of SYSTEM in order from the start | 1076 | 324 | Trial on C |
| Card read-ahead 256 KiB (control 1073, 702) | 1058 | 611 | Trial on C |
| Card read-ahead 16 KiB | 1044 | 728 | No: ranges overlap, and large files need read-ahead |
| Loop with direct I/O | 1174 | 781 | No. Saves about 19 MB of page cache, which is reclaimable |
| 64 KiB, 256 KiB blocks, or LZ4 (control 1088, 698) | 1062, 1140, 1153 | 672, 691, 713 | No: within the spread. LZ4 also makes SYSTEM 26% larger |

A 32 MiB file read in 4 or 64 KiB steps, as many cores load a game, took
about 1660 ms with 128 KiB read-ahead, 1540 with 256 and 1515 with 512 (n=2).
Reads of 1 MiB do not change.

## The bus is at its limit

The card runs in High Speed: 50 MHz, four bits, 25 MB/s in theory, 23.8 MB/s
[measured in the loader](../kernel/uboot-fast/README.md). Faster modes need
1.8 V signalling. **The chip could give it** (read, never tried): the H616 manual
says this card controller makes 1.8 V from 3.3 V by itself, and the vendor's
kernel switches it with bit 0 of `0x0300b350`. The vendor's device tree forbids it
for this slot, and so do we. A card leaves the 1.8 V mode only when its power
goes, and its rail, `cldo3`, also feeds most other pins and stays on in every
restart. After a hang the boot ROM would meet such a card at 3.3 V, and nobody
knows that it can read it. What is
left is reading fewer bytes, in longer runs, while something else happens.

## Folders on the data partition

**Found on 2026-12-24. The fix is in build 21 and later (`folder_pages` in [kernel.sh](../tools/system/kernel.sh)), [measured on A](#all-three-together-on-a).**
[card-line](../tools/bench/card-line.c) wrote down on A what the card does in each millisecond of a start. Between the menu and
applications (92 to 375 ms) it is busy most of the time and brings about 3.5 MB, much of it in single reads of exactly 128 KB, 6 ms each.
Those are folders. When Linux's exFAT looks at the first name in a folder it asks for the whole cluster, up to 128 KB, and
the caller waits for all of it. Our clusters are 128 KB, and nearly every folder's names fit in 4 KB. So each folder of
a path costs 5.4 ms the first time, at the start and in front of every game, save and cover.

[exfat-folder-pages.patch](../tools/system/exfat-folder-pages.patch) asks for 4 KB, and for the rest only when the walk reaches the second
page. In a test Linux on a new volume with 128 KB clusters ([check-exfat-folders.c](../tools/cloud/check-exfat-folders.c)), same files found, volume clean afterward:

| Read from the card | Before | After |
| --- | ---: | ---: |
| Mount | 142 KB | 18 KB |
| `Bird/runtime/RELEASE/SYSTEM`, three folders | 384 KB | 12 KB |
| `MUOS/runtime/STORAGE`, two folders | 256 KB | 8 KB |
| A folder with 120 games | 256 KB | 132 KB |
| The last of 3,000 games | 642 KB | 518 KB |

The large folder needs one request more than before, all others fewer or the same. Before the fix had run on A, [folder-first](../tools/bench/folder-first.c)
showed a part of it without a new kernel: it brings the first 4 KB of each folder into memory in the form that makes Linux leave out the 128.

On A with the parts of build 19, started from memory, medians of 8, 2026-12-24: applications ready at 360 ms instead of 375, storage at 304 instead of 312,
menu unchanged at 92. Reads of 128 KB until 375 ms fall from 11 to 4, the whole from 3.86 to 3.23 MB. The helper itself reads one sector
at a time for about 40 ms, which the kernel fix does not, so that should gain more (estimate, 20 to 35 ms).

**No risk for data found (2026-12-24, emulator).** The patch only changes what is asked for early. Every name is still read before Linux uses it.
[check-folder-writes.py](../tools/cloud/check-folder-writes.py) does the same work with both kernels on copies of one card: folders that grow and get holes,
full volumes, memory dropped in between, clusters from 512 bytes to 128 KB. In 60 rounds both ended the same byte for byte, but for times.

### A folder read only to count it

**On for build 25 (`folder_links` in [kernel.sh](../tools/system/kernel.sh)).** On A, eight starts with it and eight without, by turns: `bird-ready` has the
storage 9.5 ms sooner and is done with the applications 10.4 ms sooner (medians, 378 to 368 ms). That kernel lacked the repair for folders that grow, named
below, so the first starts of build 25 have to cover it. Every folder has a link count, two and one more
for each folder inside. exFAT does not keep that number, so Linux reads the folder from its first to its last entry when somebody first
looks it up, though nobody asked what is in it. At every start that is `Bird/log`, which
grows to 220 files: 44 KB, while applications wait. In front of a first game it is the folder with that system's games.

[exfat-folder-links.patch](../tools/system/exfat-folder-links.patch) gives every folder the count 1. It means that the number is not known, as on btrfs and overlayfs, and
programs such as `find` then look for themselves. Nothing of ours reads it.

| Read from the card (clusters of 4 KB, emulator) | Before | After |
| --- | ---: | ---: |
| Open a folder of 220 files | 36 KB | 4 KB, which are its parent's |
| Open a folder of 3,000 games | 484 KB | 4 KB |
| Find the last of 3,000 games | 484 KB | 488 KB: here every name has to be read |

**What the walk also did:** a damaged folder whose clusters run in a circle was refused as soon as it was looked up. Now it opens, and whoever lists it, looks
for a name in it, makes one or removes it gets the same error, within a few rounds of the circle and without reading more. One bad place in a
folder no longer hides the whole folder, only what comes behind it.

- [check-exfat-links.py](../tools/cloud/check-exfat-links.py): folders made, moved, replaced and removed, `fsck.exfat` clean, and folders with three kinds of circles, each ended in
  under 3 s for all of it together. A folder that grows after it was walked to its end must not be taken for a circle: with clusters of 512 bytes one long name is
  enough to show it, and the first version of the patch failed there and made the card read-only.
- [check-exfat-replace.py](../tools/cloud/check-exfat-replace.py), saves replaced while power is cut: passes with it.
- [check-folder-writes.py](../tools/cloud/check-folder-writes.py), the same work with both kernels: 48 of 48 rounds end the same byte for byte, but for times, once
  both give freed space back at a fixed moment. As they are, Linux gives it back a little later, by the clock, so on a full volume with clusters of 512 bytes
  one of 40 rounds had files in other places. All of them were whole and `fsck.exfat` found nothing.

### The map of free space

**Found on 2026-12-27, on for build 25 (`map_later` in [kernel.sh](../tools/system/kernel.sh) and, the same, in [early.sh](../tools/system/early.sh)).** On A with a card of 32 GB eight starts with it
ran well and gained less than the spread. Its gain on a large card is an estimate until one is measured. exFAT keeps one bit for
each cluster of the card, used or free. Linux reads all of it when the card is opened, and the start waits. So the start grows with the card, though nothing has to know
what is free before something is stored:

| Card, clusters of 128 KB | The map | At the 23.8 MB/s of A's card |
| --- | ---: | ---: |
| 32 GB | 31 KB | 1.3 ms |
| 128 GB | 122 KB | 5 ms |
| 512 GB | 488 KB | 20 ms |
| 1 TB | 954 KB | 40 ms |

[exfat-map-later.patch](../tools/system/exfat-map-later.patch) reads the map for the first one who takes or frees a cluster or asks how much is free. In a start that is
`supervisor.sh` when it keeps the last start's logs, after applications are ready. Some of our own programs had needed it earlier, and no longer do:

- `bird-ready` called `statvfs` to learn whether the games are mounted read-only. The answer also holds the free space. `statmount` says only what was asked.
- `bird-ahead` asks for what the mount is about to read. With the switch on it leaves the map out.
- `bird-powerstate` emptied and wrote a log on the card. The same lines are in memory, as `/run/bird/log/powerstate`, so the copy is gone. That also
  spares a write at each percent of battery while the menu waits.
- `supervisor.sh` began with a line about the screen's brightness, which is in memory now too, and emptied two logs eight seconds before it filled them. When the
  data partition is read-only that first line could not be written, and the script ended there, so no game could be started.

| Emulated card of 512 GB at the speed of A's | Before | After |
| --- | ---: | ---: |
| Open the data partition | 528 KB, 43 ms | 16 KB, 10 ms |
| `/storage` ready in a complete start, SYSTEM of build 18, median of six by turns | 295 ms (287 to 303) | 267 ms (260 to 287) |
| Applications ready | 563 ms (523 to 587) | 530 ms (510 to 567) |

A's own card has a small map, so A can show that nothing broke, but hardly the gain.

**A damaged map.** Linux checks when it reads the map that the map's own clusters are marked as used. If they aren't, or if the card can't give it, the card was not opened
at all until now: the start stopped with "Could not mount" and the handheld went off. With the change it starts, games
and saves can be read, and the first attempt to store something makes the data partition read-only. So `bird-crashlog`, which runs at every start once applications are ready, asks for
the free space at its end. If there is no answer, or the data partition is read-only for whatever reason, the menu says that [saves may be lost](#a-card-that-refuses-writes)
and the next game asks first. Whether that is a worn card or a good one with damaged files is told by the count of refused writes, so the build
refuses `map_later` without `write_errors`.

- [check-exfat-map.py](../tools/cloud/check-exfat-map.py): what opening reads, eight ways to need the map first, four programs at once among them, each time the right free space, whole files and a
  clean `fsck.exfat`, and three damaged maps with the real `bird-crashlog`. Also passed with Linux's own lock checker built in.
- A complete emulated start with a damaged map: applications ready, the menu says that saves may be lost, and the mark for the next game is there.
- [check-exfat-replace.py](../tools/cloud/check-exfat-replace.py), saves replaced while power is cut: 11,820 cards, no save lost.
- [check-folder-writes.py](../tools/cloud/check-folder-writes.py), the same work with both kernels, freed space given back at a fixed moment: 47 of 48 rounds end the same byte for byte, but for times.
  In the other one the old kernel does not repeat itself either: twice in three times it ended with files in other places than before.

## The FAT read for nothing

**Found on 2026-12-24. The fix is in build 21 and later (`loop_read_only` in [kernel.sh](../tools/system/kernel.sh)), [measured on A](#all-three-together-on-a).** The same recording shows
506 KB more at 180 to 205 ms of every start, 21 ms of the card, just before the data partition opens. No program asks for them.
When a file is attached as a loop device, Linux asks its file system for the block size, for discards. FAT answers together with its
free space, and if nobody has counted that yet, it reads the whole table. Here the files are `bird.sqfs` and SYSTEM, attached read-only, which never discard.
[loop-read-only.patch](../tools/system/loop-read-only.patch) leaves the question out for a read-only device.

In a test Linux with a FAT of about the same size ([check-loop-fat.c](../tools/cloud/check-loop-fat.c)), attaching the file reads 507 KB before and nothing after.
The mount option `usefree` has the same effect and showed the gain on A without a new kernel: parts of build 19 with the folder helper, from memory,
medians of 8 each, alternated, 2026-12-24, in ms. The 506 KB are gone, no new kernel message.

| | Menu | Storage | Applications ready | Shell takes over |
| --- | ---: | ---: | ---: | ---: |
| As before | 92 | 305 | 360 (360–370) | 535 |
| With `usefree` | 92 | 280 | 340 (330–390) | 515 |

`usefree` is not the fix: it trusts the free space noted on the
card, which another system may have left wrong, and the updater writes there. The first `df` of BIRD after a start then takes the 21 ms.

**No risk for data found**, in the same 60 rounds, where an update then wrote to BIRD, also until it was full. Linux doesn't trust the
free space noted on the card without `usefree`: whoever asks for room makes it count then, and a full table is noticed while writing. One thing differs: a wrong
note stays wrong until somebody asks, or until the start's `fsck.fat` corrects it after a change.

**A's card is slower than a new one here.** The check of BIRD reads each folder by itself, about 0.42 ms. A has 31 folders there: 4 of build 18, 4 of 17, 3 of the
trial, 4 above them, and 16 that macOS left (`.Spotlight-V100`, `.fseventsd`), about 7 ms.

## A large file in many pieces

**Found on 2026-12-26. The way chosen is the updater's: it is to give SYSTEM one free place itself, as it does for the kernel file on BIRD. That also helps with an update installed under an older kernel.
Two kernel patches are written and stay off (`chain_ahead` and `one_piece` in [kernel.sh](../tools/system/kernel.sh)): don't turn them on beside it without a card that needs them. A file in one piece is opened as before with either.**
exFAT needs no list for a file in one piece. For one in several pieces it keeps a chain in its table, with an entry for each 128 KB, and Linux walks it one 512-byte block at a time and
waits for each. squashfs has its tables at the end of the file, so attaching SYSTEM goes through the whole chain. The last 4 KB of three such files on A's card, read with nothing in memory:

| SYSTEM of | Pieces | Blocks with its chain | Reads | Time |
| --- | ---: | ---: | ---: | ---: |
| Build 20, and 23 as the updater wrote it | 1 | none | 1 | 0.4 to 0.6 ms |
| Build 18 | 5 | 21 | 22 | 6.5 to 6.8 ms |
| A copy of 23 made for a trial, 444 MB | 156 | 59 | 60 | 16.3 to 17.2 ms |

Which one a card gets is luck. After a start Linux gives a new file the first free places of the card, so an update fills the holes that deleted games left, and that then costs time at every start until the next one.
A SYSTEM of 148 MB in the holes that the copy had filled would lie in 63 pieces, about 4 ms (worked out, not measured).

- **[exfat-chain-ahead.patch](../tools/system/exfat-chain-ahead.patch)** asks for the blocks the walk still needs together: 4 KB after a jump, twice as much each time the chain runs on, 64 KB at most.
  Played with the places of the 156 pieces it needs 7 reads instead of 59, about 3.5 ms (an estimate).
- **[exfat-one-piece.patch](../tools/system/exfat-one-piece.patch)** looks for room for the whole file when its length is given at once, as the updater does for SYSTEM. Linux begins at the next free place and fills every
  hole behind it. Without room for all of it the file begins in the largest free place. Files that grow while they are written, saves among them, are placed as before.
  It counts from the first update that is installed with it, and until then a card keeps the pieces it has.

Neither changes what is written, only where a new file begins. [check-exfat-pieces.py](../tools/cloud/check-exfat-pieces.py) has both kernels do the same work, with clusters of 512 bytes to 128 KB (guest, 24 rounds each): with the read-ahead alone both volumes end
the same byte for byte but for times, files in hundreds of pieces are read right with a third fewer to six times fewer reads, and with a damaged table both give the same bytes and the same errors.
With the second patch a file whose length is given at once lies in one piece whenever the volume has a free place that long, and holds what is written also when it has none, down to the last free cluster.
With both patches the [append check](../tools/cloud/README.md#exfat-append-check) (11,000 power cuts) and the replace check (14,900) lose no save, and a complete emulated start to applications ready gives the same
names, numbers and values. No handheld has run either.

## All three together, on A

The two fixes above and [`/storage` without its empty list](STORAGE.md#storage-without-orphan_file) (`closed_list`) in one kernel, against the same kernel without them.
2026-12-24, parts of build 19 with drivers side by side and `early_warm=2`, from memory, eight starts each, nobody beside it, 70 % and 46 °C. Medians (ranges):

| | Without | With the three |
| --- | ---: | ---: |
| Menu, ms | 92 (91–98) | 92 (91–94) |
| Storage ready, ms | 312 (308–362) | **240 (239–242)** |
| Applications ready, ms | 380 (360–420) | **300 (290–300)** |
| Shell takes over the menu, ms | 560 (550–590) | **500 (480–510)** |
| Read at 180 to 205 ms, KB | 669 | 98 |
| Read while `/storage` opens, KB | 428 | 186 |
| Reads of 120 KB or more until 375 ms | 18 | 10 |
| All reads until 375 ms | 183, 3,672 KB | 222, 3,392 KB |

The whole falls little because work that waited now fits in front of the 375 ms. No new kernel message, no recovery of `/storage`, and the card check afterward found nothing.

## The order of files in SYSTEM

**Done, installed with build 18, and what is left is small** (2026-12-25, worked out from build 18's image and its [recorded reads](BOOT_AUDIT.md), on a computer). The build sorts SYSTEM by
[system-boot-order.txt](../tools/system/system-boot-order.txt): first what the start reads, then what a first game opens. On C that gave (n=3, 2026-12-21) 1740 instead of about 1820 ms to applications
and about 40 ms to a game's sound ([how](../tools/system/README.md)).

| Build 18 | Until applications are ready | A first Game Boy game, all its files |
| --- | ---: | ---: |
| Blocks read, packed | 18 blocks, 0.66 MB | 315 blocks, 13.9 MB |
| Pieces they lie in | 11, ten of them in the first 15 MB | 22, twenty of them in the first 27 MB |
| Gain if all lay in one piece and were asked for at once, at 0.24 to 0.38 ms a request | at most 4 ms (E) | at most 8 ms (E) |
| Packed bytes that belong to files nobody asked for | in the blocks that applications wait for: gone on `main`, three full blocks instead of six | 0.25 MB of 13.9, 11 ms (E) |
| Size of SYSTEM | the same | the same |

- **Lying together joins nothing by itself.** Linux asks for each block of SYSTEM when a program needs it. Only somebody who asks for a whole stretch saves the commands, and for a game `bird-ready unpack` reads ahead anyway: once that has run, the order no longer counts for a game.
- **The larger gain was inside the programs:** blocks that hold a few used functions among many unused ones, next section.
- **Two files of a first game are missing in the list** and lie 80 MB behind the rest: `libpipewire-module-session-manager.so` and `libspa-dbus.so`. Add them when the list is recorded again, under 1 ms (E).

## Programs laid out by use

**In build 20 and later.** A cold Game Boy start on A (build 15) takes 14.4 MB
of packed blocks. RetroArch is 3.5 MB of that and Panfrost 2.6 MB, because both keep the code
of a start in small pieces between code it never runs, and one byte of a block brings all
128 KiB. English menu words even lay in the translations: the linker folds a word into the
tail of a foreign sentence.

[start-order.awk](../tools/system/start-order.awk) puts the functions of a start into one
stretch, the section `.start`, by the lists [retroarch-start.txt](../tools/system/retroarch-start.txt),
[mesa-start.txt](../tools/system/mesa-start.txt) and [psp-start.txt](../tools/system/psp-start.txt). The translations get a section of their
own, `.later`, and address fix-ups are packed. Nothing is left out, no function changes.

| One start, x86-64 | Blocks touched | Packed | Memory for them |
| --- | ---: | ---: | ---: |
| RetroArch before | 63 of 133 | 3.3 MB | 7.8 MB |
| RetroArch now | 30 of 129 | 1.5 MB | 3.7 MB |
| Panfrost before | 73 of 109 | 3.3 MB | 9.0 MB |
| Panfrost now, shaders cached | 35 of 105 | 1.3 MB | 4.4 MB |
| Panfrost now, shaders new | 45 of 109 | 1.7 MB | 5.5 MB |

Counted with `mincore` after a start with read-ahead off, each program alone, blocks packed
with zlib 9. **PPSSPP** is larger: 21 MB of code, of which a start runs 1.6 MB. Those functions lay in 121 of
168 blocks, about 7 MB packed, and now in 25, ten of them only for x86. Here the functions of a callgrind recording were
counted, because this kernel reads ahead for code in any case. Behind them come whole files that a
real game uses and the tiny test game doesn't, 4.8 MB in all. Code that nothing calls is left out, 1.5 MB. The kiosk and every other GPU program use the same driver.

`bird-ready unpack` reads both programs too. [start-blocks.py](../tools/system/start-blocks.py)
finds the blocks worth reading from those sections and the build adds them to the list, so it
reads 3.0 instead of 10.0 MB of the two and keeps 10.5 instead of 30.1 MB of page cache.

**Record a list again** when RetroArch or Mesa changes version, or when the settings pick
another driver. A stale name costs nothing, a missing one costs a block.

1. Build RetroArch on x86-64 with `-O2 -ffunction-sections`, for C and C++, and Mesa with
   `-Dgallium-drivers=panfrost,kmsro -Dtools=drm-shim -Dplatforms=wayland`.
2. Run a game with `--max-frames=30` in a headless Weston under
   `valgrind --tool=callgrind --demangle=no`, on Mesa's stand-in for the GPU:
   [no-gpu.c](../tools/cloud/no-gpu.c). Once with an empty shader cache, once with a full one.
3. [start-list.py](../tools/cloud/start-list.py) turns each recording into names.

For PPSSPP: build it and SDL as `providers.sh` does, on x86-64, and start the disc that
[check-psp-resume.py](../tools/cloud/check-psp-resume.py) makes, under the same callgrind for 90 seconds.

What the recordings miss shows on a handheld: after `bird-ready unpack`, start a game and ask
[page-replay.c](../tools/bench/page-replay.c) what it added. On A with build 20 a first Game Boy game still took 26 blocks
of RetroArch and Panfrost from the card, 3.4 MB of code; in memory beforehand, its first picture came after 395 ms instead
of 491 (medians of five each). [block-names.py](../tools/system/block-names.py) turns such block numbers into function
names, with the build's copy of the program that still has its symbols, and the names go into the lists: the numbers fit
one build only.

RetroArch's list also names whole files for what this run cannot see: PipeWire, pads,
messages, saved places. On A the page tables of a running game tell what is missing.

## A card that refuses writes

At the end of its life a card can still be read but stores nothing more. Some cards say so at every write, others
answer as if all were well and later give back what was there before. Until 2026-12-27 only the log knew: games ran, and
no save was kept. Now the menu says "Card problem: saves may be lost" for ten seconds as soon as it is known, or when the game is
left, and before the next game a screen asks once whether to play anyway. In no build yet.

One refused write is enough. It can also be a single bad place while other saves still arrive, so no text says that nothing is saved.
The advice is the same for both: copy the saves to a computer, then use a new card.
A good card whose files are damaged gets [other advice](#good-card-damaged-files).

| The card | Who notices | When |
| --- | --- | --- |
| Refuses a write | [card-write-errors.patch](../tools/system/card-write-errors.patch) counts it in `/sys/block/mmcblk0/write_errors` when the last try has failed. bird-init sleeps on that file and is woken | At once, for whatever program wrote |
| Drops writes and says nothing | `bird-crashlog` writes its note at each start and reads it back from the card itself, past Linux's memory | At each start, after applications are ready |

- Nobody looks again and again, and nothing waits for it. bird-init opens the file only when applications are ready.
- Both leave the mark `/run/bird/card-refuses` ([bird-refuses.h](../tools/system/bird-refuses.h)) and
  tell the menu once a start. `supervisor.sh` asks before the next game; after "Play anyway" not again until the next start.
- A full card is no such card, and neither is one that was pulled out.
- **Neither is a damaged file system.** After pulled power Linux may find one, on BIRD for example, and make the partition read-only. Programs
  then get the same errors, EROFS and EIO, from a healthy card, and the next start checks and repairs BIRD. So an error in a program says
  nothing here. Only what the card itself refused is counted, and only what it gives back wrong. One case is told all the same, because nothing repairs it at a
  start and every save would be refused: the data partition itself is read-only, or its [map of free space](#the-map-of-free-space) can't be read.
- <a id="good-card-damaged-files"></a>**A good card with damaged files needs no new card.** When the data partition is closed and the kernel counted no refused write, the mark holds the
  word `files`, and the screen before the next game says that nothing can be saved, to copy the saves to a computer and repair the card there, and to use a new card only if this happens again.
  If the card itself then refuses or drops a write, the mark becomes empty and the advice is a new card.
- **The second card is not watched.** Nothing a person would lose is only there: games run from it [read-only](SECOND_CARD.md), and all saves
  are on the first card. The one program that writes on it is the [backup app](../apps/backup/README.md). It reads each file back from
  the card before the file takes its name. On a card that refuses or drops writes the older copy there stays as it was, the app lists the
  save under "Didn't work", and the save on the first card is not touched. A backup in the background after a game notes it in its log only.
- **Known limit:** a card that begins to drop writes in the middle of a session, without a word, is found at the next start.
- With `late_super=0` a card that refuses from the first write on stops the start before the menu can say anything: `/storage`
  can't be opened, a line says that switching off and on should help, and the handheld goes off after 30 seconds. With
  [late_super](STORAGE.md#storage-without-a-write-when-it-opens) it starts, tells, and the saves can be copied away.

| Emulated complete start with a real SYSTEM | Applications ready | The mark |
| --- | --- | --- |
| A good card | after 0.47 s, with this and without it (medians of four) | never |
| Refuses everything from power-on (`late_super=1`) | 0.2 s later: Linux tries each refused write several times | 0.1 s after applications are ready |
| Drops everything from power-on | as before | when `bird-crashlog` reads its note back |
| Begins to refuse later | as before | 17 ms after the write began, retries included |

Power off takes 0.23 s with the refusing card and 0.18 s with the good one there. [check-card-refuses.py](../tools/cloud/check-card-refuses.py) repeats
the four cards with the kernel and the real `bird-crashlog` in 20 s. Not tried with a real worn-out card.

## Needs C

1. **The new kernel.** `bird-bench.py boot` and a cold first game launch,
   before and after, n=5 alternated. Check idle PSS, `VmallocUsed` in
   `/proc/meminfo` (expect up to about 0.6 MB more) and that
   `/sys/block/mmcblk0/queue/scheduler` reads `[mq-deadline]`.
2. **Sequential prefetch: adopted, installed since build 12.** bird-init's
   `bird-readahead` reads the first 20 MB of SYSTEM at nice 19 and idle card
   priority after `bird-coldplug`. Only page cache, dropped when memory is short. C, Game Boy,
   request to sound in seconds, alternated after real restarts:

   | | Without | Idle priority | Normal priority |
   | --- | ---: | ---: | ---: |
   | Launch 9 s after start, n=3, n=5 for normal | 1.28 | 1.00 [0.99–1.01] | 1.05 [1.01–1.05] |
   | Launch as the read starts, n=5 | 1.16 [1.13–1.17] | 1.17 [1.13–1.19] | 1.13 [1.10–1.14] |
   | All caches dropped first, n=4, n=3 for normal | 1.34 [1.33–1.35] | | 0.99 [0.97–0.99] |

   Idle priority matters to everything else: 4 KiB random reads made while it
   runs take 0.59 ms median, p95 0.83, against 0.58 and 0.84 alone, and 11.8
   and 23.0 at normal priority (n=360 each). The read takes 0.67 s after a
   restart, 0.39 s at normal priority. Not measured in the boot itself, or
   before a large game.
   **In build 20 and later: by exact list, and unpacked.** That read left the unpacking to
   the game's start, and stopped before the driver's end. `bird-ready unpack` now reads one
   byte of every 128 KiB of the [files a first game opens](../tools/system/first-game.txt),
   which leaves them unpacked in memory (53 MB of page cache, dropped when memory is short).
   It runs as soon as a game can start, before `bird-coldplug`, so Wi-Fi, Bluetooth and a
   Bluetooth controller come a second later. A read that hangs holds them back 4 seconds and no
   longer. If a game is chosen meanwhile, `bird-coldplug` waits its usual 4 seconds after the read.
   `bird-ready last` then reads the program and the file
   of the game played last, up to 32 MB (192 MB for arcade and N64 with the setting "Read ahead"), and the kiosk that shows every program but RetroArch.
   It stops when another game starts. **A game that is chosen before all of this is read** (the start goes straight into one, or
   somebody presses A at once; 2026-12-27, host and emulator, on no handheld yet): a PSP or DS game or a port has its program, the kiosk and its file read
   before what only RetroArch's games share. For one of RetroArch's games the core and the game come right after that. Both go on beside the game they belong to. A start without a
   chosen game reads as before (13 emulated starts each, by turns: applications 400 and 394 ms, `unpack` 0.45 and 0.44 s). A, 1416 MHz, press to the game's own first frame, medians of 4 in ms. SNES
   and N64 on build 17 with `bird-ready` itself, 2026-12-24, Game Boy on build 15 with a stand-in. Game Boy
   begins with a picture, the other two with black:

   | | SNES, 6 MB | N64, 8 MB | Game Boy |
   | --- | ---: | ---: | ---: |
   | Nothing in memory | 1602 | 1638 | 1087 |
   | After `unpack` | 848 | 914 | 288 |
   | After `unpack` and `last` | 559 | 476 | |
   | Second start | 499 | 448 | 242 |
   | Pressed as `unpack` and `last` begin, another game played last | 1296 | 1434 | 779 |

   Which blocks of a program [laid out by use](../tools/system/start-order.awk) count is worked out from its sections at each
   build, by [start-blocks.py](../tools/system/start-blocks.py). It stops the build if a new version has left its list behind.
   `unpack` takes 0.9 to 1.0 s and `last` 0.3 to 0.5 s. `last` ends within 1 ms of a game's start. `unpack`
   goes on for what the game itself needs next and ends before its first frame. Nothing is left running. Only
   the blocks a start really touches (42 MB) save 50 ms. Two processes at the list were no faster in the first trial, but on build 24 they are, because the card brings a block while another is
   unpacked: in whole starts on A (2026-12-27, 8 with and 8 without, by turns) `unpack` is done 0.12 s sooner and `last` 0.16 s, applications no later. Off until a game that is opened at once
   has been tried with it: `readers=2` in [console.sh](../tools/system/console.sh).

   PSP on A, build 17 with its own PPSSPP, the lines `PSP` and `kiosk` of the list, a stand-in again,
   medians in ms. The whole list takes 2.3 s to read and holds 58 MB until memory is short:

   | | Nothing in memory | Files unpacked ahead |
   | --- | ---: | ---: |
   | First buffer of the kiosk | 652 | 131 |
   | Sound opens | 930 | 348 |
   | First picture of the game | 1969 | 1300 |

   **Its idle priority has no effect on SYSTEM.** That is a loop device over the page cache, and the kernel's loop
   worker reads the card at normal priority, whatever the reader's is ([loop.c](https://github.com/torvalds/linux/blob/v7.0/drivers/block/loop.c#L391)
   passes it on for direct I/O only). But one block at a time is on its way, so the harm is small: 4 KiB random
   reads beside it take 0.64 ms in the median instead of 0.60, and one in six waits for a whole block, 6.5 ms at
   p95 and 11.6 at worst (0.67 and 4.0 alone). With normal priority it is the same. Owed: the read after a
   real restart, and the time to Wi-Fi.
3. **Card read-ahead: keep 128.** 256 in `/sys/block/mmcblk0/queue/read_ahead_kb`
   gave 1.33 s against 1.34 (n=4, caches dropped). Large ROMs not tried.
4. **Write-back limit: rejected, keep the kernel's defaults.** A copy over USB
   leaves up to 185 MB waiting, and a `sync` after it takes 10.8 s. Starting the
   write-out at 16 MB, with or without a 64 MB maximum, did not help play. C,
   during a continuous USB copy, n=3 each, seconds from the request to sound
   and from the exit signal to the menu and to the finished save:

   | | Defaults | Early write-out | With a maximum |
   | --- | ---: | ---: | ---: |
   | Dreamcast launch | 0.67–0.75 | 0.67–0.94 | 0.67–1.48 |
   | Dreamcast menu | 0.39–0.43 | 0.40–0.45 | 0.39–0.77 |
   | Dreamcast saved | 2.23–3.35 | 2.38–4.02 | 2.97–4.85 |
   | N64 launch | 0.72–0.99 | 0.68–0.93 | 0.74–1.06 |
   | N64 menu | 0.73–0.94 | 0.63–1.08 | 0.62–0.81 |
   | N64 saved | 1.54–1.92 | 1.71–2.69 | 1.98–2.44 |

   A 400 MB burst made on the device, with all caches dropped, is the one case
   where the maximum won: a launch took 1.36, 1.86 and 8.10 s without it and
   1.31 to 1.36 s with it. An exit during such a burst saved in 19 s with it
   against 12 s.
5. **Host sleep: keep 50.** A 4 KiB read after a 250 ms pause takes 1.083 ms
   with `power/autosuspend_delay_ms` at 50 and 1.037 at -1 (n=40, alternated).
