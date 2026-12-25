# The build after 20: what is in it, what it costs, what it owes

Build 20 is `1a3123b3`. This page compares `main` with it as a whole, for whoever freezes the
next build. Take a row out when a build that has it is installed; the page goes when the build is out.
Last looked at: `main` of 2026-12-25 (`git log --oneline 1a3123b3..`, 860 files; most are looks and tests).

Everything here was run on a computer and in the emulated handheld. Nothing of it is installed.
The mixed sessions, power cuts and update chain used build 20's cores and base libraries. Since then `main` has
been [built whole on the Mac](#the-first-whole-build), and those runs are owed on its files.

## What the changes share

| Moment | Changes that meet there | Shared files |
| --- | --- | --- |
| Start | three card reads fewer, watchdog driver last, new first-picture background, converted themes and a look's digits at start, start picture | `kernel.sh`, `bird-init.h`, `supervisor.sh`, `bird-launcher.c` |
| Menu | quick panel on Menu, Search out of Play, emulator and patch rows, looks | `menu.tsv`, `bird-quick.h`, `bird-menu-tree.h` |
| Starting a game | save carry-over, patches, ScummVM's two parts, second card, "why it can't start" notice | `bird-scope.c`, `bird-run.h`, `supervisor.sh` |
| Leaving a game | closing earlier, save written behind the menu, sound without a click, exFAT order | `bird-pair.h`, `bird-handover.h`, `bird-audio`, `exfat-*.patch` |
| Saves | carry-over, sync of the emulator in use, Sega CD's three files, import, small player | `bird-save-queue.h`, `bird-carry.h`, `apps/backup` |
| Sleep and power off | lid while a game closes, power off inside a game, goodbye picture (on main, off), empty battery (not on main) | `bird-standby.c`, `bird-suspend.sh`, `bird-powerstate.c` |
| Updates | themes renewed or left off with a reason, more room for the next build, looks and languages in the file | `offline.py`, `handheld.py`, `themes.py` |

## What has to be built

**The base, with the security updates, is built:** both ABIs, in the trial below. Its volumes
(`bird-parts-trial` and `-armhf`) are kept as the start for this build. Use them in place of `bird-source-21`
and begin at `fetch`; it says so if a base input has changed since. Only then, or if the volumes are gone,
the base is built alone first, from a clean checkout of a pushed commit, when Docker is free:

```sh
BIRD_SOURCE_VOLUME=bird-source-21 BIRD_CACHE_VOLUME=<volumes of 20> \
    tools/system/release.sh OUT-base 21 15 KEYS prepare base
```

It makes the image and a new pair of volumes, copies the checked downloads, fetches what is new and
stops after the two bases. About 45 minutes for the bases (measured on build 19) plus the downloads.
Space: a pair of volumes as large as the one before it (`docker system df -v`); the Mac had 283 GB
free on 2026-12-25. If a base fails, the same command with `base base` tries it again. Nothing is signed.

**Then the whole build**, at the commit of the freeze, in the same volumes and a new folder:

```sh
BIRD_SOURCE_VOLUME=bird-source-21 tools/system/release.sh OUT 21 15 KEYS fetch
```

About one hour, by build 19's times: kernel 6 minutes, cores 14, apps and saves 4, providers, ports and
reader 15, system with its checks 8. In the trial the cores took 30 minutes instead of 13, cause not known, so allow
a quarter of an hour more. If a base input changed since, it says so and wants a fresh pair.
Until the freeze says otherwise 21 may replace 15 and newer, as 20 does.

- **Base, both ABIs:** Buildroot 2025.02.21, glibc, FFmpeg 6.1.7, curl 8.24, libarchive 3.8.12, wlroots
  patch. Everything after it is built again for that reason.
- **Kernel:** `folder_pages`, `loop_read_only`, `closed_list`, `small_parts`, `zstd_registers`, `copy_ahead`, `power_chip_first`, `packet_numbers`, `early_records`, `records_beside`, `card_find` and `late_archive` (with its two words in the selector, [why safe with older loaders](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives)) on; the watchdog's driver
  last; two security patches, the pin supply patch, `exfat-new-file.patch`. All other start switches stay off.
  Three more save reading but change the modules' checksums, so only a whole build can try them on A: `nameless`
  ([23 ms](KERNEL_SPECIALIZATION.md#names-and-unused-exports)), `unused_calls_off` and `only_a53`, 35 ms together (E). A build of our own for A with
  all three on, before the freeze, would settle them together.
- **RetroArch:** `bird-early.patch` and the changed save headers. **Reader:** `reader.patch`.
- **Cores:** mGBA, Gambatte, N64 (`parallel-*.patch`), Saturn (switch off), ScummVM and its two new parts.
- **SYSTEM:** new `bird-carry` and `usr/share/bird/bird-patch.py`; `bird-scope`, `bird-ready`, `bird-store`,
  `bird-game-menu`, PipeWire and `bird-audio` changed.
- **Looks:** the menu's tree changed, so every look, converted theme and language file made for 20 is
  made and signed anew. An old one is refused, not half drawn.

## The first whole build

`main` at `8d04ab9c`, all steps on the Mac, 2026-12-25, signed with the development key. A trial: it goes on no
handheld. Reported by the thread that ran it. Its folder stays on the Mac until this page's runs are through.

**It proves:**

- The security updates build, in both ABIs, and everything after them builds on top.
- All tests of the whole SYSTEM pass. The SYSTEM with parts plus its parts is the same files as the whole one.
- `release.sh` makes, signs and starts a build with parts: the menu, all parts, PSP deleted, a part lost.

**It does not prove** real emulation: RetroArch is a stand-in in the guest with parts, so real cores and a PSP game
in play need a handheld. Nor any time, nor sessions, power cuts and updates on these files. Changes after
`8d04ab9c` (N64 patches, the longer wait for the card, `card_find`, off) were not in it.

**It found two faults,** both repaired on `main`: every book, film and song crashed when opened (`4978f812`, with a
host test that opens one of everything, `651b6e82`), and `release.sh` stopped when it signed a build with parts
(`c66da189`). My sessions had missed the first: they only opened games.

### Why the update file grew

499,370,005 bytes against build 20's 435,325,112, so 64.0 MB more. All of it is storage and download, the last priority.

| Part of the difference | MB |
| --- | ---: |
| 64 looks (55,888,262 bytes) and 2 language files (113,123). Build 20's file carries none | +56.0 |
| SYSTEM divided into parts: 435,810,304 together, against 427,237,376 whole | +8.6 |
| The whole SYSTEM itself, against build 20's 427,024,384 | +0.2 |
| Kernel, early archive and the start's other files | -0.8 |

**Dividing cost 8.6 MB because two parts were packed another way.** SYSTEM is zstd; 32-bit ports and DS were still
LZ4. Packed from build 20's files both ways: 32-bit ports 18.10 to 11.59 MB, DS 8.07 to 6.62 MB, together 7.95 MB.
Both are zstd now, on `main`, so the next file is about 491 MB. The last 0.6 MB, each part's own tables and blocks,
is not worth work. Games don't start slower for it: build 20 reads the same files as zstd too, and on C zstd parts
load faster than LZ4 ones ([numbers](CHOICES.md#what-became-a-pack-before-that)). It takes about 0.6 MB more memory
while one of the two is attached. DS and a 32-bit port were not timed themselves.

**Should the file carry every look?** One file serves every card, so it can't hold just the looks one card has. A look
fits one menu tree, so one that doesn't come along is off after the update until somebody fetches it.

| Way | Download | What it means |
| --- | ---: | --- |
| A. All 64, as now | +56 MB for everybody | Built and tested. Every card keeps its look, also without Wi-Fi. A card copies only the looks it has, about 0.9 MB each |
| B. All 64, packed together | about +13 MB (E) | The looks share most of their bytes: ten of build 20's are 9.65 MB one by one and 2.26 MB together. The updater must unpack them, so new code there, read by the supervisor, with the power-cut cases again |
| C. None, each look fetched by itself | 0 | A card updated without Wi-Fi loses its look until the person adds it again |
| D. Over Wi-Fi only what the card needs | 0.9 MB for each look on the card | Also skips the parts a card left out, up to 128 MB for ScummVM. The file for a computer stays whole. The most new code: a download with gaps |

Proposed: A for this build, B after it. dani decides.

## Prices

Order: latency, memory, battery, storage. Each row is something the next build does more than 20.
"Counted" is the emulated handheld or a program's own bytes, "estimate" is arithmetic from the card's
measured speed, "handheld" is a unit. Nothing with "no" in the last column goes in silently.

| Change | Price against 20 | How known | dani agreed |
| --- | --- | --- | --- |
| Save carry-over | one lookup that finds nothing at each game start; the program itself only runs after a switch | counted | told |
| Saves safe from a power cut on a new file (`exfat-new-file.patch`) | none in writes: the same 534 card writes for the same saves. A game that loads does not wait for a save longer than on 20 | counted; on A no difference beyond the spread, two runs each ([P4b](HANDHELD_CHECKS.md)) | nothing to agree to |
| Deleted and emptied files can't come back on other files' blocks after a power cut (`deleted_names`) | none to wait for: the blocks are freed in the background, 717 card writes where there were 790 for saves close together, one more later in the background after a single save or delete. A sync right after a delete takes one step more | counted in the emulator, and timed on A: no difference beyond the spread, 100 deletes 0.3 ms longer in all ([P4b](HANDHELD_CHECKS.md)) | nothing to agree to |
| The menu program | 6.4 KB larger, 646,448 bytes in the early archive: quick panel 4.1 KB, app store 1.2 KB, haptic tick 1.0 KB, the rest 0.1 KB. 3.4 KB more to read at start, about 0.15 ms | counted with the Mac's compiler (LLVM 22.1.8 gives 20's program byte for byte), estimate | **no** (inside the 370 KB saved below) |
| Supervisor's new notices | 4 KB more in the file every start reads and hashes, about 0.2 ms; a few lookups in RAM at each start and game | counted, estimate | **no** (same) |
| `start-look` | one lookup that finds nothing at power off | counted | **no**, far below 0.1 ms |
| ScummVM's two parts | two mounts more before a ScummVM game, only with those parts on the card | read in code | with the parts |
| Library list, version 3 | one full look through the games, in the background of the first start after the update | read in code | **no**, once |
| Start picture, converted theme | up to 376 KB or 512 KB more read at start | counted | yes, only if chosen |
| Emulators as parts, in a build that uses none | none since `20462adc` on `main`. Before, about 34 ms of work at each start | counted | nothing to agree to |
| The big emulators as parts (dani's choice: PSP, DS, arcade, ScummVM and the like; the small ones stay in SYSTEM), `67dc3f04`, on `main` | at start only the last game's part is attached, beside the first reads. Apps ready 0.36 to 0.38 s against 0.40 to 0.42 on 20, last game's read-ahead starts at 0.84 to 0.88 s against 0.95 to 0.97. Kernel memory 0.1 to 0.5 MB more with one part attached. A big emulator's first game after a start attaches its part after the press; the difference was within the spread. Power off the same | counted against 20 on the same card with 6,000 games, two sessions for each case and four starts; stand-in game, so real start times are owed | layout yes, the 0.1 to 0.5 MB **no** |
| An emulator read ahead from its console's list (branch, off) | off: 432 bytes more to read in the menu program, one wake-up and one lookup in memory when somebody rests on a console, one lookup on the card at the start. On: each emulator is read from the card once, PSP about 20 MB, and 0.65 MB of memory for each part mounted | counted; the memory on C | off |
| Empty battery (branch, off) | one lookup in RAM at each game start | read in code | told |
| Patched games | the patched copy lies beside the original on the card | by design | yes |
| Looks and languages in the update file | 56.0 MB more in the file, all 64 looks | counted on the trial build | told; [which way](#why-the-update-file-grew) is open |
| DS and 32-bit ports packed like SYSTEM | about 0.6 MB more memory than as LZ4 while one is attached, as for every big part; 8 MB smaller | memory measured on C with other parts | with the parts |
| SYSTEM | 427.0 to 427.2 MB whole; divided, 0.6 MB more | counted on the trial build | **no** |

Same as 20, counted over whole sessions: memory in use, number of programs, wakeups in the idle menu
and in a game, card reads until the menu has settled, A to the game's start, leaving.

**What is faster:** first picture 12 ms sooner on the emulator's clock (the early archive is 494 KB
instead of 864 KB), storage about 18 ms sooner on that clock, apps ready 300 instead of 380 ms on A, started
from memory. F-Zero X starts 78 ms sooner on A.

**Found and removed:** `bird-patch.py` was in `bird/`, so in `bird.sqfs`, which every start reads and
hashes whole: 11 KB, about half a millisecond, for a program that runs 8 s later if at all. It is in
SYSTEM now. The rule: what only a background job uses never goes into `bird/`.

## Run with everything together

| Run | Result |
| --- | --- |
| Host tests in one checkout | pass; two timing tests need a quiet computer, `test-play-trace.py` cannot run in this cloud |
| Session: games, saves, sleep in a game, in the menu and while a game closes, power off in a game, next start | passes on 20 and on three candidates (`7bd9b4dd`, `b51b2f82` with the three card reads fewer, `9dc1f10a` with the programs of `20462adc`), same counts |
| The big emulators as parts, signed with their 8 parts: `check-parts-guest.py` (PSP attached at the start, Game Boy and arcade games, PSP deleted, a lost part), a mixed session and 14 power cuts with an arcade game | pass, no save lost (`82c7f06d` and `ef074e63`) |
| Power cut at 58 random moments, start, compare the save | no save lost, every start fine |
| Through Manage > Updates: 20 to the candidate, play, go back, play, install again, keep, play | pass; every save is there on both builds, and keeping removes 20. Repeated with the third candidate, and with `ef074e63` signed with its 8 parts, which all arrive: pass |

## Clashes found

- **The build would have stopped at its first command:** copying the downloads ran in the new image before
  anything had built it. Fixed, with `test-release-steps.sh`.
- **The build would have stopped** in its system stage: the game menu's patches screen was not mounted
  into the container. Fixed. `test-recipe-mounts.py` now checks every file a recipe names.
- **Backup and sync against emulator choices:** they copied only the usual emulator's save. Fixed on `main`.
- **Sega CD's three files** were three saves to the sync. Fixed on `main`.

- **The menu program looked over its size limit**, in the cloud only: clang 18 writes it 4.3 KB larger than the
  Mac's compiler. The limits had been raised for that. They now count for the shipping compiler and are 2.5 KB lower;
  another compiler gets a fixed allowance. Clang 23 refused the source, so a Homebrew upgrade would have stopped
  the build. Fixed.

## What the freeze still needs

If this build is the first public one, it must hold the `wireless.py` that is on `main` now. Build 20's refuses, as a
damaged answer, an update file over Wi-Fi that brings looks along ([M9](ALPHA.md#alpha)). Our own units aren't
affected: only a release build looks over Wi-Fi.

1. Done: the security updates' first Docker build.
2. `check-pairs.py` and `check-handover.py` on the RetroArch of that build.
3. This page's runs again on the real files of the Mac's build: mixed sessions, now also with a book, a film and a
   song, power cuts, the update chain from the final 20. The cloud's candidates carry 20's emulators and a trial kernel
   without `exfat-new-file.patch`. Asked for on the trial's files, after build 20.
4. One whole build at the commit of the freeze: the trial needed repairs on the way, and `main` has moved on since.
5. dani's word on the prices marked **no** that remain.
6. First starts of the new kernel from memory on A, then the [checks owed](HANDHELD_CHECKS.md) for features that are on.
7. On a handheld: a game in each big emulator from its part, first start after power-on timed, one deleted and added back.
8. The known limits in [ALPHA](ALPHA.md) that this build fixes come out only when it is installed.
