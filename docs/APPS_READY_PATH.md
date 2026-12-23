# From the menu to applications: who waits for whom

A study of 2026-12-23 of main at 343933b. **Analysis only, nothing here is built.** The [boot roadmap](BOOT_STAGES.md#next-boot-work)
stays the plan. Numbers are ms after Linux starts. **M** measured on A, **S** a sum or difference of measured values, **E** estimate,
**G** counted in the emulator, which shows bytes and order but not A's times.

## In short

1. **It is one long line.** The menu is usable at 130 and applications at 715 (M). In between nearly every step waits for the one before,
   though half of them don't need it. The one real overlap today is mounting the data partition beside the release check.
2. **What is already on main should bring 715 to about 400 to 480** (E). It has run on no handheld.
3. **Largest rearrangement left: two lines instead of one.** Everything on BIRD and everything on the data partition can run side by side. About 40 ms (E).
4. **New find: opening `/storage` reads a helper file nobody needs.** Without it Linux reads 372 KB less (G), about 15 ms (E).
5. **About 300 is in reach** (E), so 170 ms after the menu.
6. **"Applications ready" may not be the end.** A chosen game also needs `supervisor.sh`, which on A took over the menu at 810 in the one start
   with a log (M, build 15, n=1). Once the rest is faster, that shell can be what a game waits for.

## The line today

A, eight starts from memory, medians, most within 5 ms: build 15's early archive with the kernel and start-up of the build after 16. The raw files are
`A-three/*-TN` in the Mac's device lab. Card bytes are from build 15 in the emulator (G). At 23.8 MB/s, 100 KB take 4 ms.

| From | Step | ms, M | Card reads, G | What it really needs | On main, E |
| ---: | --- | ---: | ---: | --- | ---: |
| 97 | Card answers, partitions known | 50 | | The card. Runs beside the menu's start | 50 |
| 150 | File check of BIRD | 57 | 0.8 MB, 1.3 on A | The card | 10 |
| 207 | Mount BIRD, card mode, release's hook | 13 | 30 KB | The check. The L2+R2 answer | 13 |
| 220 | Names and sizes | 38 | 10 KB | BIRD | 5 to 10 |
| 257 | Hashes. The data partition is mounted beside these two | 88 | 1.5 MB | BIRD | 40 |
| 346 | Binds, SYSTEM mounted | 11 | 30 KB | **Only the data partition**, waits for the hashes by choice | 11 |
| 357 | `/storage` opened | 28 | 390 KB, one write | **Only the data partition** | 28 |
| 385 | Folders joined | 25 | 80 KB | `/storage` | 25 |
| 410 | Update looked for, menu's answer | 28 | 100 KB | `/storage`. The menu needs 1 ms | 5 |
| 438 | Hand-over to PID 1 | 180 | 2.3 MB up to the first services | SYSTEM and a passed check | 45 to 80 |
| 619 | PID 1 until its first service | 14 | | | 14 |
| 633 | `bird-mounts`, six writable views | 48 (39 to 53) | not split | `/storage`, SYSTEM. **Only RetroArch uses the views** | 40 to 50 |
| 681 | `bird-ready start` | 34 | not split | 20 small files. Waits for `bird-mounts` | 10 to 34 |
| 715 | Applications ready | | | | **400 to 480** |

**Everything in this table is on the critical path.** Beside it, and not waited for: `bird-dev` (13 ms), `seatd`, the buttons, `powerstate`,
the storage check, `supervisor.sh`. PipeWire starts in the same millisecond as `bird-ready` and reads from the same card.

**The hand-over is the largest step and is mostly reading programs.** With the module folder's link made directly, as main does, the emulator reads
1.15 instead of 2.3 MB there and is 80 ms faster (G). Main also has PID 1 without the C library. The split on A comes with build 18.

## Why `/storage` is slow to open

[storage_seed.py](../kernel/rocknix/storage_seed.py) makes it with ext4's `orphan_file`, a 128 KB list for servers that delete many files at
once. Linux reads all of it at every mount, block by block, and read-ahead on the image adds the blocks behind it. In the emulator, same card with
and without the feature:

| | Now | Without |
| --- | ---: | ---: |
| Read while opening `/storage` | 388 KB | 80 KB |
| Read while joining the folders | 81 KB | 17 KB |
| Both steps, emulated time | 22 ms | 10 ms |

Without it Linux keeps that list in the superblock, as ext3 and older ext4 do. The file system passed `e2fsck` after the change, and the
emulated start went on as before. Smaller inode read-ahead (`inode_readahead_blks`) was tried too and changes nothing.

## What could change, ranked

| # | Change | Gain, E | Kind | Risk and proof | Owner |
| --- | --- | ---: | --- | --- | --- |
| 1 | **Two lines.** From the moment the card is there, one process does BIRD (file check, mount, release check), another the data partition (mount, SYSTEM, `/storage`, folders). They meet before the hand-over. PID 1 and every program still run only after a passed check | 30 to 50. The card is shared: together both lines read about 1.5 MB, 60 to 70 ms | Overlap | `mount-storage.sh` has to move into the early archive, because today it is one of the files being checked. L2+R2 must be answered first, card mode needs the partition free. A failed check must undo the mounts, as it does today for the data partition. Proof: the damaged-release test and power cuts | Boot thread, with Dot's native `/init` |
| 2 | **`/storage` without `orphan_file`** | 15 | Drop | New cards: one word in the seed and a new pinned digest. Cards in use: `tune2fs -O ^orphan_file` once while `/storage` is not mounted, so in the updater's early step, with `e2fsck` behind it. Linux can't do it on a mounted file system | Supervisor thread |
| 3 | **RetroArch's six views leave the line.** Applications without RetroArch don't need them. For RetroArch, show SYSTEM's folder at once where the writable one is empty, and mount the writable view after the start | up to 40 | Move | A program that writes there in the first moments would be refused. First list what RetroArch opens and writes before its first picture. Nothing else in our source uses the views, but ports from elsewhere were not looked at. Cards with own files keep today's order | Supervisor thread |
| 4 | **BIRD's small files as one pack** ([design](BIRD_PACK.md)) | about 30 after main's cuts, 10 to 15 with 1 | Merge | The design counts 47 ms for names and sizes in build 18. The [native check gave up on every build](BOOT_AUDIT.md) until e4a34b2a, which is on main, so that part should already be 5 to 10 there. Measure before building | Boot thread |
| 5 | **`bird-ready` compares beside `bird-mounts`** and waits for it only before it announces | 5 to 20, not on top of `bird-ready warm`, which aims at the same time | Overlap | Small. If RetroArch's views leave the line (3), there is nothing left to wait for | Supervisor thread |
| 6 | **PipeWire starts when applications are ready**, or when a waiting game asks | 0 to 15 | Move | Sound comes that much later. Worth it only if A shows the two competing for the card. Try with 7 | Supervisor thread |
| 7 | **The codec powers up in the early archive** | nothing to applications, up to 0.2 s to a first game's sound | Overlap | It takes 0.27 s, needs no card, and its driver is ready at 104. A small program would open it and hold it until PipeWire is there. Listen for a click | Sound's owner |
| 8 | **A small program takes the menu over**, not `supervisor.sh` | unknown, first measure | Rethink | Bash reads itself and 30 KB of script before it can see a choice. Add a mark at "adopted" to the bench, so "a game can start" is what we measure | Supervisor thread |

**Order I suggest:** build 18's marks on A first, as planned. Then 2, because it is small and independent. Then 1, which decides how much 4 is still worth. Then 3 with 5.

**What must stay:** the release check before PID 1, the watchdog that is only disarmed when the mount has moved, the menu has answered and
the data folder is there (8e04ef6c), and one full file check after BIRD was written.

## Not known

- The inside of the hand-over on A. Marks are on main.
- Why joining the folders takes 25 ms on A and 9 to 11 in the emulator. A part is the read-ahead of the row before it.
- How much `bird-ready warm` gains, and whether it slows `bird-mounts`, since both read the card.
- When `supervisor.sh` is ready in the 715 ms series. Its log was not kept.
