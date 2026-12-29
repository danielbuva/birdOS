# From the menu to applications: who waits for whom

A study of 2026-12-23 of main at 343933b. **Analysis only. Of all this [the test](#the-test) is built, and [one piece](#an-emulator-before-its-game-is-chosen) is written and off.** The [boot roadmap](BOOT_STAGES.md#next-boot-work)
stays the plan. Numbers are ms after Linux starts. **M** measured on A, **S** a sum or difference of measured values, **E** estimate,
**G** counted in the emulator, which shows bytes and order but not A's times.

## In short

1. **It is one long line.** The menu is usable at 130 and applications at 715 (M). In between nearly every step waits for the one before,
   though half of them don't need it. The one real overlap today is mounting the data partition beside the release check.
2. **What is already on main should bring 715 to about 400 to 480** (E). It has run on no handheld.
3. **Largest rearrangement left: two lines instead of one.** Everything on BIRD and everything on the data partition can run side by side. About 40 ms (E).
4. **New find: opening `/storage` reads a helper file nobody needs.** Without it Linux reads 372 KB less (G), about 15 ms (E).
5. **About 300 is in reach** (E), so 170 ms after the menu.
6. **A game has to be able to start by 380 to 530** ([deadlines](#deadlines-when-could-a-person-first-need-it)), from 256 logged starts (M).
   Main should be about there (E). After that the first game's own start is worth more, and its files are read too late today.
7. **"Applications ready" is not the end.** A chosen game also waits for `supervisor.sh`. On A, in eight starts of build 18
   from memory, applications were ready at 490 ms and the shell had the menu at 700 (medians, measured). Making applications
   ready 130 ms sooner than in build 17 moved the shell by only 40. Row 8 below.

## The line today

A, eight starts from memory, medians, most within 5 ms: build 15's early archive with the kernel and start-up of the build after 16. The raw files are
`A-three/*-TN` in our private device lab. Card bytes are from build 15 in the emulator (G). At 23.8 MB/s, 100 KB take 4 ms.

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
| 2 | **`/storage` without `orphan_file`** | 15 | Drop | New cards: done on `main`. Cards in use: [a way without converting them](STORAGE.md#storage-without-orphan_file). First idea: New cards: one word in the seed and a new pinned digest. Cards in use: `tune2fs -O ^orphan_file` once while `/storage` is not mounted, so in the updater's early step, with `e2fsck` behind it. Linux can't do it on a mounted file system | Supervisor thread |
| 3 | **RetroArch's six views leave the line.** Applications without RetroArch don't need them. For RetroArch, show SYSTEM's folder at once where the writable one is empty, and mount the writable view after the start | up to 40 | Move | A program that writes there in the first moments would be refused. First list what RetroArch opens and writes before its first picture. Nothing else in our source uses the views, but ports from elsewhere were not looked at. Cards with own files keep today's order | Supervisor thread |
| 4 | **BIRD's small files as one pack** ([design](BIRD_PACK.md)) | about 30 after main's cuts, 10 to 15 with 1 | Merge | The design counts 47 ms for names and sizes in build 18. The [native check gave up on every build](BOOT_AUDIT.md) until e4a34b2a, which is on main, so that part should already be 5 to 10 there. Measure before building | Boot thread |
| 5 | **`bird-ready` compares beside `bird-mounts`** and waits for it only before it announces | 5 to 20, not on top of `bird-ready warm`, which aims at the same time | Overlap | Small. If RetroArch's views leave the line (3), there is nothing left to wait for | Supervisor thread |
| 6 | **PipeWire starts when applications are ready**, or when a waiting game asks | 0 to 15 | Move | Sound comes that much later. Worth it only if A shows the two competing for the card. Try with 7 | Supervisor thread |
| 7 | **The codec powers up in the early archive** | nothing to applications, up to 0.2 s to a first game's sound | Overlap | **No longer worth it:** with build 18 the codec needs about 40 ms at the first open and 2 later ([measured on A](AUDIO_SESSION.md#start-up)), not 0.27 s. It needs no card, and its driver is ready at 104. A small program would open it and hold it until PipeWire is there. Listen for a click | Sound's owner |
| 8 | **The last boot's logs are copied after the take-over**, by `supervisor.sh` itself | about 25 for a game chosen early (2 starts each), 35 for the menu's take-over (4 each), both in the emulator | Move | It ran up to five small programs before it looked at the menu. This boot's first lines wait in memory until a menu is up | Written, on. A with build 19 (medians of 8, from memory): menu adopted at 595 ms, build 18 at 690 |
| 9 | **An early game starts beside `supervisor.sh`** | about 80 (emulator, 3 starts each). On A with build 19 applications are ready at 420 ms and a chosen game waits for the shell until 595, so up to 175 there (estimate) | Overlap | Loading bash is the largest part, about 100 ms in the emulator. A program that is there sooner owns the game, and the shell waits for its result | On for build 25 ([bird-first.h](../tools/system/bird-first.h)), and only where the menu has already asked for a game when PID 1 comes to it: a start straight into the last one. Any other start doesn't run it. On B (24's files against these, from memory, 4 starts each, medians) the game's first picture came at 1509 ms instead of 1542, and with `/init`'s [quick hand-over](NATIVE_EARLY_INIT.md#the-hand-over-in-one-program) at 1445 (1 start). **It leaves the game to the shell** for another player or a guest, a link or what one left behind, the second card, ports, music, films and books, another menu, a screen limit, and an app that does work after a game. Playtime without a limit it keeps itself. A start straight into the last game (docs/RECENT_GAMES.md) goes this way too. `test-first-game.py` fails when the shell gets a new step before a game that isn't on that list. Owed: check B42 on the finished build |
| 10 | **`bird-ready`'s files are asked for as soon as `/storage` is open** | **45 on A** to applications ready, 10 to the menu's take-over (below). Emulator: 44 | Overlap | `bird-ready start` reads about twenty small files in a row, each a wait for the card. A program of 3 KB in the early archive opens them all and only asks for the contents, so the reads wait in the card's queue together, beside mounts that are on the line already. It judges nothing: `bird-ready` still compares every file. Since 2026-12-26 it first asks for the folders that `/init` opens next, because `/storage` answers one request at a time, in order: 3 to 5 sooner in the emulator | Written, on for build 20 with row 11 ([early-warm.c](../tools/system/early-warm.c)). `test-early-warm.py` keeps its list equal to `bird-ready`'s |
| 11 | **The same program goes on with bash, the C library and `supervisor.sh`** | **On A 40 to applications ready and 35 to the take-over**, both rows together. On top of row 10: 25 to the shell's first line and to the take-over | Overlap | Bash, the loader and the C library are 1.36 MB in 27 packed blocks, 3.3 MB unpacked (build 18's reads), so 57 ms of card. In the emulator applications came 16 to 32 ms later than with row 10 alone, 27 even with a card that takes no time: that was unpacking, which its shared clock charges to everybody. A does it on a free core, and it cost 5 there, less than one step of the clock. Asking 40 ms later gave the shell almost nothing | Written, on for build 20: `early_warm=2` in `early.sh`, 1 for row 10 alone, 0 for neither. Linux reads SYSTEM's blocks in the order they were asked for, so `/init`'s one look at SYSTEM before PID 1 waited 8 to 11 ms behind the reads for the files of `/storage` (four recorded starts on A, 2026-12-28). `early_warm=3`, off, asks for that folder and for PID 1's program before those files |
| 12 | **The card's reads on the way to `/storage` are asked for while `/init` still gets ready** | Emulated card like the owner's, medians of 4: `/storage` ready 41 ms sooner (107 to 66), with the release's files 52 (107 to 55) | Overlap | The check of BIRD and both mounts read lists 512 bytes at a time, each a wait for the card, while the card stood idle until then. And BIRD's lists came twice: Linux forgets what it read of a partition when the last program closes it, and when a mount changes its block size. A program of 4 KB asks for all of them at once and keeps both partitions open until the check of the release is over. When `/init` has mounted BIRD, it asks for the release's five files too: the pack alone is 9 ms of card on A, and began only when the shell had read its scripts. It judges, writes and mounts nothing. `/init` stops it before card mode and the first start's larger partition, which need the partitions closed, and after a check that repaired something | On for build 24, in no build yet: `early_ahead=1` in `early.sh` ([early-ahead.c](../tools/system/early-ahead.c)). On A, eight starts of each kind by turns against build 23: applications ready after 220 ms instead of 270, `/storage` after 160 instead of 191, the menu after 70 instead of 71. Opening the data partition's files early as well gave nothing more in four forms. In two of six recorded starts on A the card answered 3 to 7 ms later than usual, after the shell. `/init` then ended the program, because it had not made its mark yet, and `/storage` came after 185 ms again. Now the shell, which has to wait for the card anyway, also waits until the mark is there, at most 10 ms after the card. Emulated, with a card that comes just behind the shell: `/storage` 6 to 23 ms sooner in four pairs |
| 13 | **`/init` without what an ordinary start never calls** | Emulator: `/storage` 2 to 6 ms sooner in four pairs of four starts | Drop | The shell read 1,400 lines before it looked at the card, after the menu's start, so it never showed in the menu's time. Its 24 functions for starts over a network, other machines, foreign updates and repairs now lie in `/init-rest`, unchanged. One that is called after all brings that file, and works as before. Without the file, or with half of it, the start goes on as if the function had done nothing. Comments are gone too | Written, on for the build that takes it. [Marker test](../kernel/rocknix/tests/test-early-initramfs-markers.sh), and emulated starts ([check-two-lines.py](../tools/cloud/check-two-lines.py)): a foreign update gives the same text and mounts as before, BIRD is repaired after /init asked, and with the file missing or cut off the start and card mode still work |
| 14 | **`/storage` opens without writing to the card** | On A 2.6 (12 starts with and 12 without, by turns). The 28 to 60 that 4 of 24 starts took longer on another day came in neither kind | Overlap | Opening it writes one block, the mark that the volume is in use, and waits until the card has it. It is the only write on the way. The mark matters only before the first change, so it comes then, or by itself after two seconds | On for build 25: `late_super` in `kernel.sh`. [Reasons and checks](STORAGE.md#storage-without-a-write-when-it-opens) |
| 15 | **The log folder opens without a walk through it** | On A 9.5 at `bird-ready`'s storage, 10.4 at the end of applications (8 starts with and 8 without, by turns) | Drop | exFAT reads a folder to its end when it is first looked up, only to count the folders inside. Nobody asks for that number. The same walk stands in front of the first game: 500 KB, about 20 ms, for a system with 3,000 games | On for build 25: `folder_links` in `kernel.sh`. A's starts of 25 have to cover its last repair. [Reasons and checks](SD_CARD.md#a-folder-read-only-to-count-it) |
| 16 | **The card's map of free space is read when something is stored** | Grows with the card. Estimate: 1.3 for 32 GB, 5 for 128 GB, 20 for 512 GB. On A with 32 GB inside the spread of eight starts. Emulated card of 512 GB, medians of six: `/storage` 295 to 267, applications 563 to 530 | Overlap | Linux read it whole when the data partition was opened, and `/storage` waited. Nobody needs it before the first write, which is the last start's logs, after applications are ready. `bird-ready` and `bird-powerstate` needed it earlier without a reason and no longer do | On for build 25, not measured on a large card yet: `map_later=1` in `kernel.sh` and `early.sh`. [Reasons and checks](SD_CARD.md#the-map-of-free-space) |
| 17 | **The part of SYSTEM's folder lists that a start reads is asked for at once** | On A 15 (8 starts with and 8 without, by turns): applications ready 230 to 215, SYSTEM takes over 202 to 185, the release check no later. Emulated card, 22 and 24 starts: 10 | Overlap | On the way to applications Linux fetches about 17 pieces of 4 KB of these lists, one after the other, each a wait. 134 KB around the place where the names begin hold all of them ([check-start-lists.py](../tools/system/check-start-lists.py) reads that from a built SYSTEM). A program of 1 KB asks for them when the data partition is open, and leaves. The menu is usable before the card is open, so it pays nothing | On for build 25: `early_tables` in `early.sh`. If SYSTEM is made in another way, a piece may be left out, which costs one wait and nothing else |
| 18 | **The reader ahead asks only for folders that a start opens** | About 13 of the card's time in front of the release check on C, from a record of its reads (estimate). Two records of one kind of start, nothing measured with the change yet | Drop | Row 12 asked for the first piece of every folder beside the way to SYSTEM, because Linux read each folder it met only to count what was inside. Since row 15 it doesn't. On C those were 25 pieces of 0.75 each, one after the other, and the release's files stood behind them in the card's queue. Now the seven on the way to SYSTEM and `/storage` come first, then the release's files, then five folders that a start opens later | Written ([early-ahead.c](../tools/system/early-ahead.c)), in no build. A folder that is missing in the list costs one wait where it is opened |
| 19 | **What the hand-over and PID 1 look at on `/storage` is asked for first** | E: 5 to 15. On a handheld the two folders that the hand-over looks through took 20 (one start, card at 3.3 V) and 3 to 14 (five starts, 1.8 V), PID 1's folders 9 (3.3 V) | Overlap | `/storage` answers in the order it is asked, and these looks stood behind row 10's files. Now row 10's program asks for them right after `/init`'s own folders. `test-early-warm.py` takes the names from `bird-hand-over.c` and `bird-init` | Written, on for the next build ([early-warm.c](../tools/system/early-warm.c)), measured nowhere yet |
| 20 | **`/storage`'s lists are read while the release is still being checked** | Emulated cards, nine rounds by turns: opening it, the looks behind it and `bird-ready`'s files together 21 to 27 sooner. E on a handheld: 10 to 25 | Overlap | Opening `/storage` reads one small piece after another, and so does everything on it. It's a file system in one file, so what is read of that file early is in memory when Linux asks. The copy that row 17's program leaves behind goes from the file system's first blocks to each path that a start opens, one level of folders at a time, and asks for all of a level before it waits. It opens nothing and writes nothing, so nothing on `/storage` changes before the check has passed. If the check fails, `post-flash.sh` tries to unmount once more after 0.2 s, because the copy may still be reading. The hook tells the program where the file is, because the tools that make a card rename it | On for build 38, tried on A together with other changes: `early_tables=2` in `early.sh` ([early-tables.c](../tools/system/early-tables.c)). `test-early-tables.py` compares what it asks for with `debugfs`, and damages 150 volumes |
| 21 | **A stored setting no longer costs the next start** | On a handheld with the card at 1.8 V `bird-ready` took 394 instead of 81 to 88, and applications were ready about 320 later (one start; its reason wasn't kept, a later slow one named this) | Drop | `bird-ready` wanted `system.cfg` sorted, because the scripts' setup sorts it. Whoever stores a setting puts its line at the end: the volume keys, Bluetooth's switch, Picture. So the start after a press of a volume key ran all the scripts. Nobody reads the file by its order, so `bird-ready` takes it as it is | Written, on for the next build. `test-bird-ready.py` stores settings with the real function, then starts |
| 22 | **One program for the ordinary way from the menu to PID 1** | E: 30 to 50 at applications and at `/storage`. On A the way takes 80 (four recorded starts from memory with the kernel in two parts, card at 1.8 V), and Linux's own work in it is about 20 | Join | The script starts about 25 programs one after the other, each with its own new process, and reads five texts. [early-onward.c](../tools/system/early-onward.c) makes the same checks and the same mounts itself, with the code of the small programs that the script calls. It lies in the second part of [the early archive](KERNEL_SPLIT.md#the-archive-in-two), so the menu loads nothing for it. It only does the ordinary start: at anything else it takes back what it did and the script begins as if nothing had been. Card mode, updates, a first start, a repair and every message stay the script's. It knows the texts on the card by their digests, so after a change of one of them it does nothing until somebody has compared the two again (`test-early-onward.py`) | Written, off: `early_onward` in `early.sh` with `ONWARD` in `provision/payload.py`. Emulated: PID 1 finds the same mounts, files, environment and open files as from the script, also when the program gives up at each of its 15 checks. No handheld yet |

**Rows 10 and 11 on A** (build 19 started from memory, 2026-12-24, ms after Linux starts, median and range of 8 starts each, nothing installed):

| | Without | Row 10 | Rows 10 and 11 |
| --- | ---: | ---: | ---: |
| Usable menu | 100 | 100 | 98 |
| `/storage` and folders done | 312 | 314 | 316 |
| Hand-over | 344 | 354 | 353 |
| PID 1's first line | 351 | 358 | 357 |
| `bird-mounts` ends | 409 | 394 | 413 |
| `bird-ready` has read its files | 423 (414 to 478) | 380 | 382 (377 to 392) |
| **Applications ready** | **420** (410 to 470) | **375** (370 to 380) | **380** (370 to 390) |
| Shell's first line | 530 | 515 | 490 (490 to 500) |
| **Menu adopted** | **595** (580 to 660) | **585** | **560** (550 to 570) |

The hand-over and PID 1 come 6 to 10 ms later, probably because these reads share the card with theirs.
Asking for PID 1's own files first changed nothing (emulator, medians of 8, three orders).

**What the shell still does until the take-over** (emulator, with both rows): before its first line it loads. It touches 10 of bash's 12 blocks and all of
the C library's, and the line comes 3 ms after the reader's last block. So only fewer bytes help, or no shell, which is row 9. After that line it
started `readlink` three times to look at the menu's process. It now reads `/proc/PID/maps` itself: about 10 ms (2 starts), more on A, where
`readlink` is coreutils and comes from the card (estimate). For the build after 20.

**Row 1 is written, off, on no handheld** (2026-12-24). It turned out smaller than the row says: [two_lines.py](../kernel/rocknix/provision/two_lines.py)
lets the hook's own mount worker go on with SYSTEM, `/storage` and the folders. The loader has checked that text before it runs, so
`mount-storage.sh` need not move, and `/init`, PID 1 and `supervisor.sh` stay as they are. The file check of BIRD stays in front.
A failed check takes every mount back, and a step that fails is done again the old way. Switch: `TWO_LINES` in `payload.py`.
[check-two-lines.py](../tools/cloud/check-two-lines.py) starts the real early archive both ways: same mounts, and nine kinds of damage stop both with
the same reason and nothing left mounted. SYSTEM is a stand-in there. **The gain is open:** the emulator's four cores share one clock, so
it shows only 5 ms of overlap (n=3 each). On A the steps that leave the line took 64 ms. A can try it from memory with 18's files on the
card and the changed hook in the early archive. With SYSTEM's early folder lists (`early_tables`) on top, all kinds of damage
stop the same way too, and so they do with `/storage`'s lists (2026-12-28, forms `pack-lists-warm` and `pack-both-lists-warm`).
**Less is left of it than the row says.** Marks of five starts on a handheld with the card at 1.8 V: the check of the release
ends 4 to 5 ms after the data mount began, and that mount needs 7. So both lines would save only the steps in between, 4 to 6 ms (E).
**Measured on C (2026-12-28), from memory, split kernel, three starts each: nothing.** Applications 193.2 ms with one line and with two. It stays off and can go.

**Order I suggest:** build 18's marks on A first, as planned. Then 2, because it is small and independent. Then 1, which decides how much 4 is still worth. Then 3 with 5.

**What must stay:** the release check before PID 1, the watchdog that is only disarmed when the mount has moved, the menu has answered and
the data folder is there (8e04ef6c), and one full file check after BIRD was written.

## Deadlines: when could a person first need it?

The owner's idea of 2026-12-23. One table, not a scheduler: the order is fixed when we build, nothing is decided at start-up.

- **A deadline says when to be finished, not when to start.** Each step starts as early as it can without delaying one with an earlier deadline.
- **Leaving work to the moment of use is a cost**, because then the person waits for it.
- **The card decides.** Nearly every step waits for it, so what reads with a late deadline must not run before what reads with an early one.
- **Safety has deadlines too**, and they are not about a person's speed.

### How quickly people really press

The menu has always logged each step, so no new run was needed. We have logs of 256 starts of our handhelds, most from before December 11, the newest from build 13. In 103
a button was pressed within 10 s, in 31 a game was chosen within 10 s. Times are after the usable menu (M):

| | Quickest | One in ten is quicker than | Half are quicker than |
| --- | ---: | ---: | ---: |
| First button that moved something | 108 | 492 | 1420 |
| A on a game, four presses of A | 404, then 410 and 830 | 889 | 2047 |
| Between two presses on the way to a game | 119 | 144 | 186 |

- These are mostly the owner's own tests, often of exactly this, so ordinary use is slower. No sign of a script: the times differ on every start.
- Then the menu came at 520 to 1240 ms, so there was time to have a thumb ready. It comes at 130 now. No start with today's early menu had a game chosen within 10 s.
- **Recent needs two presses** (Menu, A), so about 250 after the menu is possible (E: the two quickest first presses plus one gap). It is on main, on no handheld.
- Every future start logs the same lines, so this can be repeated without asking anyone.

**So a game has to be able to start 250 to 400 ms after the menu, 380 to 530 on the clock of this page.** Today's 715 was late for 2 of those 31 people.
Main's 400 to 480 (E) would be late for none of the 31, and by at most 100 ms for a quickest press through Recent.

### The table

Deadlines are ms after Linux starts with the menu at 130, and move with it. Time and card bytes are the ones of the table above.
"Waits" means it uses next to no CPU.

| Step | Needs | First user | Deadline | Earliest safe start | Time | Card | CPU | Today |
| --- | --- | --- | ---: | --- | ---: | --- | --- | --- |
| Picture and buttons | Kernel, early archive | The person | **130**, as early as possible | Now | - | In the archive | One core | At the front, right |
| L2+R2 answered | Buttons, not the menu | Someone whose card is damaged | **Safety:** before BIRD is mounted | With the buttons | 1 | No | - | Right |
| File check of BIRD | Card | The first write to BIRD, and every file read from it | **Safety:** before the mount | Card answers, 147 | 57, main 10 (E) | Yes | Waits | Right |
| Release check | BIRD | The first program run from it | **Safety:** before PID 1 | BIRD mounted | 126, main about 45 (E) | Yes | Hashing | Right |
| Data partition, SYSTEM, `/storage`, folders | Card | **The second press:** the lists of games, Recent, favorites | **380** | Card answers | 64 | Yes | Waits | 428 (M), main about 290 (E) |
| PID 1 and hand-over | SYSTEM, passed check | Everything after it | None of its own | Now | 180, main 45 to 80 (E) | Yes | Some | On the line |
| `bird-mounts` | `/storage` | RetroArch's start | **380 to 530** | PID 1 | 48 | Yes | Waits | On the line |
| `bird-dev` | PID 1 | Sound, and the first app with a window | **380 to 530** | PID 1 | 13 | Little | Some | Beside, right |
| `bird-ready start` | `/storage`, for a game also `bird-mounts` | Any game or app | **380 to 530** | PID 1 | 34 | Yes | Some | 715 (M), main 400 to 480 (E) |
| `supervisor.sh` takes the menu over | Folders | Any game or app | **380 to 530** | Folders are there | not measured on main | Yes | Bash | 700 (M, build 18 on A, median of 8, 680 to 760). **Latest of all** |
| Sound, with 0.27 s of codec power-up | `bird-dev` | A game's first sound, a launch waits for the socket | A game's first picture, about 0.5 s after the press | Codec driver, 104 | 270 | Yes | Waits | Starts with `bird-ready` |
| **Files every first game reads** (RetroArch, its libraries, Mesa) | SYSTEM | The first game | **530 to 2200** | Applications ready | up to 0.84 s for 20 MB | **Much** | Unpacking | **After the device replay**, so from about 1.6 s |
| Device replay: Wi-Fi, Bluetooth, crash log | `bird-dev` | Someone opening Wi-Fi settings, a Bluetooth pad | About 2 s: three pages into Settings | Applications ready | 716 (M, build 15) | Yes | **Much** | **Before the files of the first game** |
| USB link | `bird-ready` | Us | None. **Safety:** has to come when the menu fails | PID 1 | 550 (M, build 15) | Little | Some | After applications |
| Menu's background, full digest | BIRD | The next menu | First game left | Applications ready | not measured | Yes | Hashing | Idle priority, right |
| A new random seed | `/storage` | The next start | Power off | 10 s | small | One write | - | 10 s later, right |
| Save adoption, library check, card check | Folders | A card changed on a computer | The next menu. A result survives a restart | 8 s | seconds | **Much** | Python | After 8 s, steps aside for a game, right |

Being canceled matters in two rows only: the last one, which already stops for a game, and the files of the first game.
[Stopping that read](FIRST_GAME_PREFETCH.md) for a chosen game was tried in a guest and gained nothing, because it already runs at idle priority.

### What follows

| | Step | Why |
| --- | --- | --- |
| **Move first**, on main in no build | **The first game's files before the device replay**, by exact list and unpacked ([result](SD_CARD.md#needs-c)) | The one clear mistake in the order. The replay keeps the card and the CPU for 0.7 s for something nobody needs within 2 s, and the files are all there only at about 2.4 s (E), when more than half of the 31 had chosen. When they were read in time, the first game started 0.2 to 0.3 s sooner on C ([M](SD_CARD.md)). An exact list instead of SYSTEM's first 20 MB is the next step (row 3 there). Dot's [early trial](FIRST_GAME_PREFETCH.md) moved them before applications are ready and was rejected. This is after it |
| **Measure, then move** | `supervisor.sh` taking over | It is what a quickly chosen game waits for (build 18's logs on A). Rows 8 and 9 above |
| **Overlap** | The codec's power-up in the early archive | The only long wait that needs no card. Row 7 above |
| **Defer** | Wi-Fi, Bluetooth and crash log behind the game's files | They stay automatic, about 0.5 s later. Nobody who opens Settings at a normal speed sees it (E) |
| **Later, by what is on the screen**, written, off | The emulator of a console once somebody rests on it or on one of its games | The card is idle while someone reads a list. [Below](#an-emulator-before-its-game-is-chosen) |
| **Drop** | `orphan_file` | Row 2 above |
| **Leave** | Library check, background digest, seed, all four safety rows | They are where they belong |
| **Not worth it for a person** | Applications ready much before 380 | Nobody can press that soon. The two lines (row 1) and the pack (row 4) then only bring the first game's files forward by what they save. Decide them after build 18's marks |

**So the target changes:** once applications are ready at about 400, the time from A on a game to its first picture is worth more than the time from the menu to ready.

### An emulator before its game is chosen

Written for the build after 20. **Off unless the person turns on Settings > Games > Load early** (dani, 2026-12-25: a user option, off by default). It holds from that press on; off, nothing is read or started for it. The setting is `Bird/state/read-ahead`.

**What there is to gain** (C, 2026-12-25, first start with nothing in memory, the emulator as a part, without against with its files read before):

| | Without | Read before |
| --- | ---: | ---: |
| PSP, press to first picture (35 starts) | 2.17 s | 1.82 s |
| FBNeo, loading alone | 0.71 s | 0.12 s |
| DS, loading alone | 0.25 s | 0.03 s |
| ScummVM, loading alone | 2.37 s | 0.19 s |

So reading early matters far more than whether the emulator lies in SYSTEM (PSP 2.09 s) or beside it. The small ones have less to give: Gambatte is
0.2 MB packed, mGBA 0.5, Genesis Plus GX 0.7, Mupen64Plus 1.4, so 10 to 60 ms of card (E) and the unpacking. They are read too, because that costs as little.

**How.** Somebody rests 0.4 s on a console, on its list or on a game of it (Recent and Favorites too). The menu writes that game's path to
`/run/bird/ahead` and asks PID 1 for `bird-ahead` ([bird-ahead.h](../launcher/bird-ahead.h)). `bird-scope ahead` finds the emulator as a launch does, the chosen one
included, and mounts its part. `bird-ready ahead` then reads its files at idle priority, one block of 128 KB at a time: the emulator's own, the
kiosk's when it is not a core, and what all games share. The start has read the last two already, so they cost nothing unless a long game pushed them out. When
they are gone they matter: with only PPSSPP's own file read before, PSP still took 7 MB from the card and showed its picture at 1.82 s, with everything in memory at 1.33 (C).

| Limit | How it is held |
| --- | --- |
| Nothing before applications are ready | PID 1 starts it only after `bird-last-game` |
| Off means off | `bird-last-game` looks for the switch once, at the start, and leaves the mark `/run/bird/ahead-on` in memory. The menu and PID 1 look only for the mark, so a card that hangs holds up neither |
| Never in the way of the menu | One wake-up more for each rest, none while idle. Idle priority for card and CPU. The menu does nothing but one small write in RAM |
| A game or app chosen meanwhile | The menu takes the file away as it leaves. The reader looks for it before every block, so at most one block is still read. A launch that needs the same part waits for its mount, and never mounts twice |
| One console at a time | A new wish ends the reader of the one before. Each console is asked for once until the next menu |
| Memory | Only page cache, which the kernel takes back first, and only while 64 MB are free. So it pushes nothing out. When games have filled the memory it does nothing |
| Parts that can be deleted | A deleted or damaged part is not mounted. Deleting one leaves the menu first, which ends the reader, and a mounted part without a reader can be let go |

**What it costs with the file:** the first rest on each console reads its emulator from the card once, PSP and three small ones together 20.2 MB, so about 0.9 s of card in the background
on C (E). The second reads and starts nothing. A new menu after a game asks again, and finds the files in memory (G). About 0.65 MB of kernel memory stays for each part mounted, until power off (C). The menu program is 800 bytes larger, 432 packed,
on every card (clang 18), about 0.02 ms at start (E). Without the file each rest on another console costs the menu one wake-up
and one lookup in memory, and the start one lookup on the card.

`bird-last-game` is on in every build and reads the same list, so DraStic's three new lines there also help a DS game that was played last.

**What such a game needs first comes first** (2026-12-27, host only, in no build yet). For a game that was played last `bird-last-game` read its emulator, then the game, and the kiosk last of all, although PSP and DS
games can't show a picture without it. Now the kiosk comes before the game, unless RetroArch plays it. And for PSP it read eight libraries whole, 11.1 MB on the card, most of them FFmpeg and OpenSSL.
A start only links them: the loader reads their lists of names, their data and a few functions. Those blocks are 2.1 MB (worked out from SYSTEM 18 by
[start-blocks.py](../tools/system/start-blocks.py), and seen in `ppsspp --version` under QEMU, but for one block). The rest is read after everything else, for films and sound in the game. So
the kiosk's files are there about 0.4 s sooner at the speed of A's card (estimate), which counts for somebody who opens the game as soon as the menu is there.

**Checked** in the emulated handheld with PSP as a part ([check-emulator-ahead.py](../tools/cloud/check-emulator-ahead.py)): without the file five consoles rested on
mount nothing and read nothing. With it PSP is mounted and read, looking again reads nothing, two consoles passed in 0.1 s each are not asked for, and a PSP
game chosen 50 ms into the reading ends it at once and runs from the part. The part can then be let go, and one whose file is gone stays unmounted.
Its times say nothing about the handheld.
**Owed:** B44 on C.

### The game under the cursor

Behind the same setting (2026-12-25). Resting 0.2 s on a game asks for its own file after the emulator's: the menu writes the path with a
second line, `game`, and `bird-ready ahead` reads the file if it is at most 32 MB (a bigger one is a disc, read as the game goes). Arcade sets
(CPS1 to 3, FBNeo, HBMAME, MAME, Neo Geo) and N64 games are read up to 192 MB, here and, with the setting on, by
`bird-ready last` for the game played last (without it 32 MB, as before), while 64 MB stay free: their cores read all of such a file before the first picture, so there is no smaller part to read. On C with build 20 a
CPS3 game showed its picture after 3.95 s from the card, 3.55 s with programs in memory and 1.03 s with its own file there too. Moving
off the game takes the request away, so the reader stops within one block, and scrolling never rests long enough to ask. On A with build 17
a SNES game not read before took 848 ms to its picture and 559 read ahead, N64 914 and 476 ([the table](GAME_LAUNCH.md#the-everyday-case-beside-it-a)).
A Game Boy file is too small to matter.

| Price | |
| --- | --- |
| Menu | One timer wake-up for each rest on a game, one write in memory, one `unlink` when moving off. About 150 to 200 bytes of program |
| Card and battery | Every game rested on is read once, up to 32 MB (about 1.3 s of card), an arcade or N64 game up to 192 MB. Not measured |
| Processor | A new `bird-scope` process for each rest, at idle priority. Not measured |
| Memory | Page cache only, and only while 64 MB are free |

**The large file after a start.** On A with a 128 MB game played last and the setting on, `bird-ready last` read for 6.2 s
(135 MB; 0.3 s and 3.8 MB without it). It is page cache only, and RetroArch read before stayed in. A Game Boy game pressed 1 s
into it showed its picture 37 ms later (505 to 542 ms, medians of five), before the reader looked for a game at every block,
which is not measured again. The battery cost could not be measured with the cable in.

### The test

[test-bird-init.py](../kernel/rocknix/tests/test-bird-init.py) starts the real service table with a stand-in for every program, once for each
service that others need, with that one half a second late. It fails when something starts before what it uses is there, or when a step without a deadline
runs before a game can start. Three wrong tables were tried and all were caught. What a step uses is written in `USES` there and
changes with this table. What comes before PID 1 has its own tests: the early archive's markers, damaged releases, and a game chosen before storage.

**It found two orders that hold only by luck of timing.** `bird-ready` can announce applications before `bird-dev` has written the device records, and
before `seatd` has its socket. Today both are done some 40 ms sooner. A game with sound is covered anyway, because it waits for PipeWire, which waits for
`bird-dev`. A book or another silent app is not. **The first is closed on `main`**, on no handheld yet:
`rocknix-autostart` now waits for `bird-dev`. `seatd` stays listed as known in the test, because closing it takes a check every 5 ms for a socket that is long there when
a program opens. **If RetroArch's views leave the line (row 3), look at it again.**

### What a delay on A shows

2026-12-24, build 18's SYSTEM and early archive from memory, a kernel with `delay_test=1` that sleeps 100 ms before one program starts. Three rounds each,
control and delay in turn, 48 of 48 starts clean. Controls (n=24): menu 129, storage 351, applications 480 ms (480 to 500, in steps of 10).

| 100 ms before | Applications later by | Reading |
| --- | ---: | --- |
| `/init` | 100 | Menu and storage move too, so the method works |
| PID 1, and `bird-mounts` with it | 160 | PID 1 is on the line to its last ms. `bird-mounts` gave the other 60 |
| `bird-ready`, all four jobs | 150 | `start` is on the line. `storage` has 50 to 60 ms of slack behind `bird-mounts` |
| `bird-dev`, restore and watch | 50 | About 50 ms of slack behind `bird-mounts` |
| `supervisor.sh` | 20 | Not on the line, as `seatd`, `bird-powerstate` and PipeWire (10 each, one step of the clock) |

**So in build 18 `bird-mounts` was the last thing applications waited for,** 72 ms after PID 1. The next, storage and the device records, are there
after 25. That is what 94399419 takes off the line for build 19: 45 ms at most, now from a measurement. **After it, storage and `bird-dev` come next.** The
early archive's own steps are not in this, because they are not programs of their own.

## Not known

- The inside of the hand-over on A. Marks are on main.
- Why joining the folders takes 25 ms on A and 9 to 11 in the emulator. A part is the read-ahead of the row before it.
- How much `bird-ready warm` gains. It does slow `bird-mounts`: without it beside them the views took 26 ms, not 58 (A, below).
- How A's 160 ms between "applications ready" and the shell's start line split into loading bash and copying logs. `/run/bird/log/first-frame-prep` tells it, and is on the list for A's next slot.
