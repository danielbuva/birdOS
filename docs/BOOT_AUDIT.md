# What the CPU runs, from the first instruction to a ready app

An audit asked for by the owner: every instruction birdOS runs from reset until an app can start, counted in the finished
files and not in the source. First done on build 15 (2026-12-23), **repeated on build 18 on 2026-12-24**. This page
changes nothing in birdOS. The [boot roadmap](BOOT_STAGES.md#next-boot-work) stays the plan.

* **Counted (G)**: instructions of all four cores in an emulator. Two runs from the same card gave the same count to the instruction.
  **A count is not a time.** Waiting for the card costs few instructions and much time.
* **Measured (M)**: A's own log, build 18 started from memory, medians of eight starts, ms after Linux's clock begins.
* **Estimate (E)**: worked out from the two, seen on no handheld.

## In short

1. **From the menu to applications, 519 million instructions became 129 million.** On A that stretch went from 490 ms (build 17) to 362.
2. **The CPU is no longer what we wait for there. The card is.** In 362 ms A reads about 2.7 MB in about 245 separate reads (G). The
   bus alone needs 115 ms for that, and each small read has its own wait on top.
3. **The largest single wait is the release check: 89 ms (M)** for 69 small files, one by one. [One packed file](BIRD_PACK.md) was to be
   built if the marks show 30 ms or more to gain. They show about twice that.
4. **About 200 of the 362 ms can go** (E), with no check dropped. Applications would then be ready near 290 to 310.
5. **To the menu nothing large is new.** What was found is on for the next build or written. The rest is small.

## What was traced

| Part | Version |
| --- | --- |
| First stage, BL31, U-Boot | Loader 2, `3b970cbb`. First stage and BL31 from [LOADER_WEB](LOADER_WEB.md), not counted again |
| bird-boot | next-b, `1c9d2aa6` |
| Kernel, early archive, SYSTEM | build 18, commit `52d1f6ba`: `0d26b559`, `f1bb35ed`, `b3ce2a17` |

The card was updated from build 15 to 18, started once, unmounted cleanly and then counted.

## The whole start

| Stage | Build 15, million | Build 18, million | A, build 18 (M) |
| --- | ---: | ---: | --- |
| U-Boot of Loader 2 up to Linux | 327.7 (Loader 1) | 327.8 | |
| *bird-boot instead* | | *295.9* | *71 ms sooner to Linux* |
| Linux's entry | 0.7 | 0.7 | before its clock |
| Up to the first kernel process | 15.4 | 15.3 | |
| Up to the menu's program | 163.4 | 150.9 | |
| Menu's program to **usable menu** | 5.5 | 1.8 | 128 ms |
| Usable menu to bird-init | 200.3 | 83.6 | 404 ms |
| bird-init to **applications ready** | 318.5 | 45.4 | 490 ms |

Up to the menu almost all of the difference is the display clock search: 11.7 million became 0.2. After it, these are gone or nearly gone:
the shell's second release check, the shell from SYSTEM for one link, the sound clock search (92 million), the start scripts, and the
sound itself, which no longer runs before applications are ready.

## Menu to applications, step by step

*Correction, 2026-12-24: the times of bird-init's own services on A were read about 14 ms too early (`bird-mounts`, `bird-dev`, `seatd`
and the later ones). bird-init's start at 404 and applications at 490 stand. So the step before the first service is longer and the
rows after 404 begin later than shown.*

| At, ms (M) | Step | ms (M) | Million (G) | Card (G) | What the time is |
| ---: | --- | ---: | ---: | ---: | --- |
| 128 | Rest of `/init` is read | 10 | 14.6 | - | A 44 KB script, most of it for ROCKNIX's updates and network starts. **Free today:** the card only answers at 146 |
| 138 | Card, file check of BIRD | 40 | 4.6 | 15 reads, 180 KB | 8 for the card, **28 for the check itself**, which has 0.6 million instructions. It reads folders one 4 KB piece at a time |
| 179 | Mount BIRD, card mode, release's hook | 14 | 1.3 + | few, small | Two programs, three small files |
| 192 | **Names, sizes and digests** | **89** | 10.9 | about 110 reads, 740 KB | 69 files of 660 KB together. 28 ms of bus, the rest is waiting per file. 6 million instructions look up long FAT names |
| 281 | Links, font, SYSTEM mounted | 17 | 5 | 4 reads | Eight programs. `setfont` looks for a font that isn't in the archive, at every start |
| 298 | `/storage` opened | 28 | | 330 KB | **320 KB of it is one helper list** and the read-ahead behind it, see row 3 below |
| 326 | Folders joined | 26 | 8.7 with the row above | about 10 reads | Four mounts, each two processes |
| 352 | Mounts moved into SYSTEM | 27 | 7.1 | 17 reads, 108 KB | SYSTEM's folder lists, 4 KB at a time |
| 379 | Hand-over | 9 | 6.5 | 1 read | 6 programs for four mounts and one `rm`, and a 13 KB script read again |
| 388 | Link for modules | 10 | 6.5 | 3 reads, 64 KB | A digest over a script in SYSTEM. SYSTEM and the archive come from one build, so the answer is known when we build |
| 398 | BusyBox hands over | 6 | 4.7 | 1 read | |
| 404 | bird-init until its first service | 15 | 6.7 | about 6 reads | **5.0 of the 6.7 million, and most of the reads, fetch two small texts**, see row 5 |
| 419 | `bird-mounts` | 62 (62 to 74) | 2 | | RetroArch's six writable views. It hardly computes, so it waits for the card (E), behind `seatd`, `supervisor.sh`, `modprobe` and `bird-ready warm`, which read at the same time |
| 481 | `bird-ready start` | 12 | 2.6 | in memory | |

bird-init's stretch has 53 reads of 964 KB. 26 of its 45 million instructions unpack them.
Two of the eight starts stood 30 and 62 ms longer at `/storage`. Not explained.

## What is left, ranked

### To the menu

Already on for the next build, or written: page records (12 ms, M), `fw_devlink=off` (4 ms, M), interrupt files (5, E), smaller tree, the
other pieces of `start_code`, zstd's registers, late archive, bird-boot (71, M). Not listed again. The list with states is in
[LINUX_BEFORE_MENU](LINUX_BEFORE_MENU.md). Beyond it:

| # | Finding | Gives (E) | Owner |
| ---: | --- | ---: | --- |
| M1 | From `/init` to the usable menu A takes 5.4 ms (M). The menu itself is a small part of the 2.6 million instructions, the rest is a shell reading two scripts and a helper. A native first step that starts the menu is [written, off](NATIVE_EARLY_INIT.md) Counted again on 2026-12-24 (G): 1.1 instead of 3.6 million instructions to the menu's first line | 2 to 3 ms | Boot thread |
| M2 | Files in `/sys` for the device tree, on another core. **Written, off**, with three more cuts of this kind: [four cuts](LINUX_BEFORE_MENU.md#four-cuts-that-wait-for-a) | 10 to 15 for all four | Boot thread, on A |
| M3 | Network start fills the table of IPv4 packet numbers (`ip_rt_init`) with 128 KB of random numbers: 2.4 of `inet_init`'s 3.1 million. **On for the build after 20**: `packet_numbers=1` in `kernel.sh` has another core make the same table. It pays only once the wait for the power chip is gone, which `power_chip_first=1` does | about 2 | A53 optimizer |
| M4 | Sound, GPU, HDMI, USB, network before the menu | up to 8 if all move | Paused with [the split](KERNEL_SPLIT.md) |

### To applications

Gains are for each row alone unless it says otherwise. The last column says who could take it.

| # | Change | Gives (E) | Owner |
| ---: | --- | ---: | --- |
| 1 | **BIRD's 69 files as one pack.** The step takes 89 ms (M) and would take about 20. A first half without a new format: fewer files. 14 are systemd units and settings for a system we don't have any more, and five more only take diagnostics. At 1.2 ms per file that is up to 20 ms. Each needs its reader checked first | **60 to 70** | Boot thread, design agreed |
| 2 | **RetroArch's six views leave the line.** Applications wait 62 ms for them. Only RetroArch needs them, and `bird-ready` could start at 436 instead of 481 | **up to 45** | Supervisor thread |
| 3 | **`/storage` without `orphan_file`.** 320 KB, 13 ms of bus, for a list that servers need | 13 to 15 | Supervisor thread |
| 4 | *Two lines, written, off.* The data partition's 64 ms beside BIRD's check. With row 1 it hides BIRD's part instead of its own | *about 35 on top of row 1* | Boot thread |
| 5 | **bird-init looks up two user numbers in `/etc/passwd` and reads `modules.devname`** before its first service: 3.0 and 2.0 million instructions, and pieces of SYSTEM from three places. Both answers are fixed when we build | 8 to 10 | Supervisor thread |
| 6 | **SYSTEM's folder lists in one read.** About 30 small reads between 286 and 480 ms fetch parts of the same 244 KB at the end of the file. One read of all of it, started when SYSTEM is mounted, takes 10 ms beside other work. **Written, off**: [early-tables.c](../tools/system/early-tables.c) asks for all of it and leaves: first what the mount itself reads, at normal priority, then the rest as idle. All of it as idle made SYSTEM's mount wait for the release check when the two lines run together, 47 instead of 26 ms after the data mount began (emulator, medians of 6). Now 21. Linux's `mq-deadline` looks only at the class of a read, not at its level. Switch: `early_tables=1` in `early.sh`. In the emulator 29 reads become 2 for the mount and 150 names | 10 to 15 | A53 optimizer. The call: boot thread |
| 7 | **No digest for the module link**. The build compares the script once and stops if it changed. The checks for a user's own modules and firmware stay. **On main for the next build**, in row 8's program | **rows 7 and 8: 20 on A (M)** | Boot thread, written |
| 8 | **[The hand-over in one small program](NATIVE_EARLY_INIT.md#the-hand-over-in-one-program)**: the moves, the link and the switch to PID 1 instead of six programs, a script and BusyBox. The early files are deleted beside PID 1. **On main for the next build** | with row 7 | Boot thread, done |
| 9 | **The file check of BIRD, 28 ms.** Expected were 10. A has more on BIRD than the test card. **The folders are not it**: on A 13 folders are 2 reads, 48 KB and 4 ms, and asking for them ahead gained nothing (3.9, 4.0 and 4.3 ms, n=8, [check-bird-reads.py](../tools/system/check-bird-reads.py), read-only). Five of the 13 are leftovers of macOS. The file table is still uncounted, because 17's files carry the old form of the seal. Count it with 19's. Row 1 removes the largest folder too | unknown, up to 15 | Boot thread |
| 10 | **`modprobe` for the USB ports** starts in the middle of row 2's reads and brings `kmod` and its libraries. Start it when applications are ready | 0 to 10, less after row 2 | Supervisor thread |
| 11 | **SYSTEM's blocks for the start**: about 28 million instructions read and unpack 16 file blocks of up to 128 KB (1.5 MB unpacked) and 47 list blocks of 8 KB. **Applications wait for only 4 of the 16**: `modules.devname` and `/etc/passwd`, which row 5 removes, and the blocks with `bird-ready` and `bird-dev`. The other 12 belong to `seatd`, `supervisor.sh`, `modprobe` and PipeWire's shell. They still take 450 KB of card time in the same stretch. Tables: `blocks-*.csv`. **On main for the next image:** the seven small files that are waited for, two of them before `bird-init`, move from six blocks into three neighbouring ones, with `seatd` and the library list in the same three ([order](../tools/system/README.md)) | 3 to 5, and 1 to 2 of it stay after rows 5 and 7 | A53 optimizer, written |
| 12 | `/init`'s unused functions. `setfont` and two more steps without work are gone on main for the next build | 1, taken. About 10 for the functions once the card answers sooner | Boot thread |

**Together:** rows 1 to 8 end near 290 to 310 ms (E) instead of 490, plus what the menu gains. Row 4 decides which of the others still count:
with two lines the longer one matters, which is then `/storage` (rows 3 and 6).

**Kept on purpose:** the file check of BIRD before its mount, the digest of everything that runs, the watchdog, live RAM training.

## Build 15's findings

| Findings | State |
| --- | --- |
| 1 to 3: release check that always gave up, shell from SYSTEM for one link, sound clock search | Fixed in build 18, confirmed by the count |
| 4: CPU boost step on other H700 chips | Fixed in source before build 18, not counted on such a chip |
| 5, 6: shell programs | From 68 processes to 48 between the menu and bird-init (the 140 of the first audit counted a program and its fork twice). The start scripts are gone. What is left are rows 7, 8 and 12 |
| 7: devices replayed right after applications | Now only the kinds somebody needs. The largest later job is the index of games, 568 million, about a second after applications |
| 8, 9, 11: serial lines, tree searches, waits in the loader | In Loader 2, the rest in bird-boot |
| 10: RAM trained four times | Written, in no loader |
| 12 to 16 | Clock searches fixed. The others are in the menu list above |

## Every function

In the project's files under `boot-audit/`, too long for the repository. `build18/` has `steps.csv`, `functions.csv`, `programs.csv`, `initcalls.csv`,
`blocks-*.csv` (what is unpacked before applications, for whom), `card-reads.csv` (every read with the files in it). The four tables beside it are build 15's, with a verdict per group.

## What this can't show

* The boot ROM, and real RAM training, whose answers were modelled.
* Time. The emulator runs one instruction per nanosecond, has no caches and a rough card speed. The order of parallel work after bird-init starts can differ on A.
* A's own card. It holds two releases and a larger data partition, so the file check and the mount read more there.
* The emulated card differs in two places: a random seed in the device tree, and 1512 MHz allowed for its speed grade.
* C, and an ordinary restart of build 18. The times are A's, started from memory. The display clock's 10 ms don't show there.
