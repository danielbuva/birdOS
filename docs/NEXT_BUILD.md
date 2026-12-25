# Build 21, after 20: the plan, what is in it, what it costs, what it owes

Build 20 is `1bb4ab6a`. This page compares `main` with it as a whole, for whoever freezes the
next build. Take a row out when a build that has it is installed; the page goes when the build is out.
Last looked at: `main` of 2026-12-25, 14:45 UTC (`git log --oneline 1bb4ab6a..`; most are looks and tests).

Everything here was run on a computer and in the emulated handheld. Nothing of it is installed.
The mixed sessions, power cuts and update chain used build 20's cores and base libraries. Since then `main` has
been [built whole on the Mac](#the-first-whole-build), and those runs are owed on its files.

## Plan for 21, the first small build

Taken over by the coordinator on 2026-12-25, for the new way of working (dani, 2026-12-25): a small build every day with what is ready,
"done" means it runs on a handheld and everything else is "written", C always has the newest build, and no new feature
starts while more than five wait for a handheld. dani can't help by hand for a while, so everything below has to work without hands.
21 is larger than the ones after it: it carries all of `main` since 20. The coordinator decides what goes in and when it freezes.

**Where it goes:** C only. A keeps 20, because the next loader needs it there, and B keeps 20 for the measurements.
**When:** frozen on the coordinator's word, once 20 runs on C and C's first checks have passed. On C the next day at the earliest.

### What goes into 21

"C, alone" is what C shows over USB with nobody there: starts, pressed buttons, pictures of the screen, times, sound breaks.

| Part | In 21 | C, alone | Marked untested until somebody holds the handheld |
| --- | --- | --- | --- |
| Security updates in the base | on | A game of every kind, a film, a song, a book | Books and films as a person uses them |
| Kernel: the start's changes, `card_find` among them | on | A start from memory first, then five real restarts, timed | Start from switched off, other makes of card, a card in the second slot |
| `late_archive` | **off**, `=0` and without its two words | | It does nothing with C's loader. It comes with the new loader |
| exFAT: new files, deleted files | on | A save, a state and a delete, timed, then the card checked | |
| Updater, looks beside the file | on | 21 itself, with C's looks and a language beside it | L2+R2 on a card without a build to go back to |
| Big emulators as parts, Add or delete | on | First game of each from its part, timed. PSP deleted and added again | |
| N64: 20's core, with Yoshi's Story on GLideN64 (its texts were bands of dots in 20). The [later repairs](HANDHELD_CHECKS.md#n64-repairs-one-at-a-time) are off, one switch each | that one line on | Yoshi's Story: the pause menu's lines are readable in a picture of the screen. Each repair comes in a later build, once C has played the games it changes | |
| Holding Power in a game: the next start opens it again (`00af0f39`). In 20 the note was lost 10 of 10 times in the emulator, so this part must be in | on | Twenty times: hold Power in a game, start, the game opens by itself (`hold.py`). In the emulator first | A real finger on the button (H1 to H4) |
| The menu's own list of games is empty in the source (`c4d4a30b`), every look built anew | on | The menu before the card's list is read, and each look of C once | |
| `RESUME GAME: LAST` (`7d26a297`) | a third choice; what a card has now stays | Off, ON and LAST, one start each, timed against 20 | H7 |
| DraStic is in no build, the card's own copy counts (`a53349b1`) | on. **C needs its copy on the card first**; it has one since 20 went on | One DS game, first start timed against 20 | |
| Updater: knows `START`, lets files of later builds pass (`cc3f2268`) | on | The update itself | |
| `bird-ready` clears the loader's count of unfinished starts after applications are ready (`eb08b7cb`) | on; nothing to clear before 22 | The time to ready applications, which must not move | |
| Gearsystem: one Master System game no longer crashes (`889b15ba`) | on | That game | |
| In-game menu, performance display, with the repairs of `1c7638e5` | on. **C's numbers with 20 are fine:** [no late picture and no later press](PERFORMANCE_DISPLAY.md#on-c-with-build-20) in 24 runs, 88 visits without a fault | The three repairs, GM10 to GM13 | How they look and feel |
| The first PSP game on a card, or after its settings were changed, keeps its place (found on C with 20) | on | With PPSSPP's settings folder moved away: start, leave, start again, it goes on | |
| Saves that move with the emulator | on | SC1 to SC3, with a test game | |
| Quick panel, notices, patches, new background | on | M10, PA1 to PA3, a broken game file, SP6 | How the panel feels |
| Haptics | off until chosen, as built | The motor's times | Whether it feels good |
| ScummVM's two parts, reader with the safer archive library | on | One game with the fonts, a CBR | |

**Not in 21:** the split loader, the start into a game without the menu (`BIRD_STRAIGHT`), `START` in a build (it is [on for 22](#on-main-for-22)), the two-half kernel, charger start, empty battery, the sound wait of a first game (`b7e87cb9`), states of mGBA behind `mgba_rest`,
and every switch in
[the last table](#features-that-wait-for-a-handheld) that is off today. `extras.sh off` runs on C before 21 goes on, and what C passed with 20 goes back on after:
the in-game menu and the performance display first. **Bezels stay off in 21** ([one plane for three](#clashes-found)) unless the repair is on `main`
and checked by the freeze. The system draws one only after a choice in the Game picture app, so off means that this app isn't put on C.

### On main for 22

- **`START` beside the kernel and `bird.unfinished=1` in the selector**, on together (`card.py`, `extlinux.conf`). About 116 KB more on BIRD for each build. `fe50103b` passes over both.
  `1c9d2aa6` on A reads the word: a start that hangs or is cut off before applications are ready sends the next one through U-Boot, about 0.8 s longer, once.
  An ordered switch-off never counts, `bird-init` clears it. [Tried on A from memory](../kernel/bird-boot/README.md).
- **22 goes only over 21, or over USB with `main`'s updater.** 20's own updater refuses a build with `START`. So B needs 21 first.
- **A build that shows the menu but never gets applications ready is not counted** when a person switches it off normally. The way back from it is Manage > Software > Updates, or L2+R2 at the start.

- **DraStic keeps what its own menu sets, for the build's notes.** Up to 21 every start wrote DraStic's `hires_3d` and `threaded_3d`
  as 0, because `system.cfg` has no line for them. From 22 that happens once for each profile, and then DraStic's menu decides
  (`start_drastic.sh`, [why both stay 0](DSPERATE.md#drastics-3d-settings)). On B a change made in that menu was still there after the next start. Turning on threaded 3D there helps
  a game that runs too slowly, and costs about 13 ms from press to picture in 3D. dani picks `hires_3d` from a pair of pictures.
- **Found on C with build 20 and repaired after 21 was frozen:** ports start the quick way and get the in-game menu, and a guide's `.txt` beside a PSP or DS game
  no longer takes that game's menu away (`2f885849`, tried on C); the game switch sees a second card's games (`6b24f99a`) and
  shows the next game's name in RetroArch while Menu is held, which zoom and brightness need as well (RetroArch from `main`, [why](GAME_SWITCH.md#on-c)).
- **Leaving a GBA, PlayStation or arcade game is one picture sooner,** and one that draws nothing at that moment keeps its place ([RETURN_PATH](RETURN_PATH.md#counted-again-2026-12-24)). Time it on C against 21.

### One day

**In the cloud, before the freeze and beside it.** It takes nobody's machine.

| Check | When | Time |
| --- | --- | --- |
| All host tests, GitHub | every commit that is frozen | 16 to 27 minutes |
| Power cuts after every write, all cases, small builds with today's updater | every build | 10 minutes to over an hour, by cases. Split over several machines it fits into the hour of the build |
| Mixed session, 14 power cuts in play, update chain, parts guest | every build, with its programs on 20's base and emulators | ? |
| Compilers, look checks, one emulator's own checks | when that part changed | with its thread |

**On the Mac, one thing at a time.** Times are 20's and the trial's; those with "?" were never timed alone.

| Step | When | Time |
| --- | --- | --- |
| Base | only when an input of it changed. It says so itself | 45 min |
| Kernel | when it changed | 6 min |
| Emulators | when one changed. One alone is `build.sh cores NAME` | 14 to 30 min for all |
| Programs, saves / providers, ports, reader | when they changed | 4 / 15 min |
| SYSTEM, its tests, the first start in the emulator, signing, the signed parts started | **every build** | 8 min, signing ? |
| Two complete starts of the signed files through C's loader | **every build** | 10 min |
| First press, with a cut in the first game | **every build** | 10 min |
| Sessions on the signed files: games, a book, a film, a song, sleep, power off | **every build** | ? |
| Power cuts on the signed files: install, go back, repair | **every build, before C gets it** | repair 23 min, the others ? |
| The same: install again, keep, keep with an older build, go back with L2+R2 | **every build, before the next one goes on** | keep 91, keep-old 50, going back 22 min |

So a usual day, without a new base, is about two hours of the Mac before C gets the build (estimate) and three more behind it. Nothing of
starting, saves or updates is left out. Only the order changes: "Keep" is not pressed on C until its own cuts have passed, and the next build needs it.
For 21 itself add an hour: everything after the base is built anew.

**On C, without hands:** saves copied off, the signed files started from memory (when the kernel or the early archive changed, on B or A as well), installed through Updates (about 75 s),
five restarts and one game of every kind against the day before, then as many as fit from the list below.
A slower start, game start, return or power off is a fault like any other.

**What no check here removes:** if 21 starts from memory but not from the card, C stays dark until somebody holds L2 and R2. That is why the
loader is left alone, the start's files are tried through exactly C's loader first, and the first real restart waits until C has nothing urgent to do.

**Which steps to run** says `tools/system/changed-steps.py BUILT`, because no step after the base notices a changed recipe by itself
([why](SOURCE_SYSTEM_HANDOFF.md#reuse-before-rebuilding)). What it can't place counts as changed.
`release.sh` keeps in the volume which commit each step was built from, and packs nothing that is out of date. For 21 every step after the base runs.

### When something is at fault

1. Whoever finds it switches it off: its line in the recipe to 0, its menu row to `later`, or its commit taken back where there is no switch.
   One commit, no repair on the way. The day's build goes on from that step.
2. The feature's own thread hears what was seen. The repair goes into the next build, which tries it from the beginning.
3. Starting, saves and updates are the exception. If the fault stays after the switch is off, there is no build that day, and C keeps the one it has.
4. After the second fault of a day the build stops as well. A day without a build is fine.
5. A fault found on C after the install: switched off in the next day's build. C goes back by itself through Updates only if a save, a start or the way back to the menu is at stake.

### Features that wait for a handheld

Counted from [HANDHELD_CHECKS](HANDHELD_CHECKS.md), the menu and the switches. A feature is something a person sees.
Speed work, repairs and trials of the start are not in it. All themes count once, and so do all apps. **55 wait**: 25 are in 20, 7 hidden in 20,
10 come with 21 and 13 are off. Of the first 42, C can try 32 alone; 10 need a person or a thing we don't have at hand.
A feature leaves the list when it ran on C and its pictures were looked at. What only dani can judge stays as a question and doesn't hold it back.

With five as the limit no new feature starts for now. At six to eight a day (a guess) C needs about a week for those it can try alone.

**In 20** (25)

| # | Feature | C alone | What it needs |
| ---: | --- | --- | --- |
| 1 | Collections, Add to on Y, a random game on X | yes | M9 |
| 2 | Players and a guest | yes | PL2 passed on C with 20 for seven systems. PL1 and PL3 to PL10 owed |
| 3 | Kid and kiosk lock | yes | M7 |
| 4 | Search | yes | M8 |
| 5 | Emulator and power for a system or a game | yes | M9, second part |
| 6 | Languages | yes | M5 with the two files. A native speaker for the words |
| 7 | Start picture and its colours | yes | SP1 to SP5 |
| 8 | Pictures of games in the lists | yes | M4, after the Scraper has run |
| 9 | Themes, 59 of them | yes | TH1 to TH8, each opened once. dani feels them |
| 10 | Apps, 25 of them | yes | A1 to A7, M3, each opened once. RomM, own cloud, Tailscale and Moonlight need an account, a server or a PC |
| 11 | Bezels and screen filters | yes | F1 to F7, with the Game picture app |
| 12 | Super Game Boy borders, Watara Supervision | yes | one game each |
| 13 | New systems, ScummVM, RPG Maker | yes | one free game each on C's card |
| 14 | A missing BIOS is named | yes | an Atari ST or Lynx game without its file |
| 15 | PSP games go on where they were left | yes | PR1 to PR4 |
| 16 | Recent and its length | yes | B21 |
| 17 | Licenses, problem report | yes | B9 |
| 18 | Menu sounds, music, screensaver, clips of games | no | MS1 to MS11, ears |
| 19 | Time left | no | unplugged play |
| 20 | Red light at | no | B40, eyes |
| 21 | Holding Power and going on, Auto sleep, Off after | no | H1 to H6, B37, hands |
| 22 | Games on a second card | no | C1 to C5, a second card |
| 23 | Import saves | no | B11, an old card |
| 24 | Play > Together | no | N1 to N11, two handhelds and two people |
| 25 | Bluetooth controllers and headsets | no | the pad and a headset |

**Hidden in 20, on with extras.sh** (7)

| # | Feature | C alone | What it needs |
| ---: | --- | --- | --- |
| 26 | The menu inside a game, with zoom | yes | GM1 to GM13, Z1 to Z4 |
| 27 | Performance display | yes | PD1 to PD6 |
| 28 | Notes | yes | NT1 to NT3 |
| 29 | Game guides | yes | G1 to G6 with a file on the card. The download stays off |
| 30 | From game to game | yes | GS1 to GS8 |
| 31 | Keep this song | yes | KS1 to KS7. Ears for the tune |
| 32 | Last time, the short film | yes | LT1 to LT6 |

**New in 21** (10)

| # | Feature | C alone | What it needs |
| ---: | --- | --- | --- |
| 33 | Quick panel on Menu | yes | M10 |
| 34 | Saves that move with the emulator | yes | SC1 to SC3 |
| 35 | Patched games, and looking patches up | yes | PA1 to PA3, Wi-Fi for the lookup |
| 36 | Add or delete a big emulator | yes | one of them, both ways |
| 37 | A game that didn't start, a save that isn't on the card | yes | a broken file, a full card |
| 38 | The quail as background | yes | SP6, a picture of the screen |
| 39 | ES-DE and Batocera themes | yes | TH9, TH10 |
| 40 | Updates that bring looks and languages | yes | 21 itself |
| 41 | Repair with L2+R2 without an older build | no | hands |
| 42 | Haptics | no | MS12, hands |

**Off** (13)

| # | Feature | C alone | What it needs |
| ---: | --- | --- | --- |
| 43 | The last 30 seconds as a video | yes | CL1 decides the rest |
| 44 | The small player | yes | SP1 to SP9, dani plays for SP7 |
| 45 | Goodbye picture | yes | times of power off beside today's |
| 46 | App store | yes | A1 to A7 again when dani opens it |
| 47 | Updates over Wi-Fi | yes | UW1 to UW4, needs a published file |
| 48 | Web browser | yes | never drawn on the real graphics chip |
| 49 | Brattoi | no | its author's yes to the logo |
| 50 | Achievements | no | an account, and RetroAchievements told first |
| 51 | Picture and sound on a TV | no | TV1 to TV13, a TV and a cable |
| 52 | Saving before the battery is empty | no | B32, B45, an empty battery |
| 53 | Starting from the charger to hold the limit | no | B38, a branch |
| 54 | Deep sleep | no | needs the new loader and dani's yes |
| 55 | Tangi's welcome | no | not joined to the first start yet |

**dani's ten minutes for 21,** whenever they come: press Menu and use the quick panel; give a Game Boy game another emulator and see the save come along;
choose Haptics and say which strength is right, or none.

## What the changes share

| Moment | Changes that meet there | Shared files |
| --- | --- | --- |
| Start | three card reads fewer, watchdog driver last, new first-picture background, converted themes and a look's digits at start, start picture | `kernel.sh`, `bird-init.h`, `supervisor.sh`, `bird-launcher.c` |
| Menu | quick panel on Menu, Search out of Play, emulator and patch rows, looks | `menu.tsv`, `bird-quick.h`, `bird-menu-tree.h` |
| Starting a game | save carry-over, patches, ScummVM's two parts, second card, "why it can't start" notice | `bird-scope.c`, `bird-run.h`, `supervisor.sh` |
| Leaving a game | closing earlier, save written behind the menu, sound without a click, exFAT order | `bird-pair.h`, `bird-handover.h`, `bird-audio`, `exfat-*.patch` |
| Saves | carry-over, sync of the emulator in use, Sega CD's three files, import, small player | `bird-save-queue.h`, `bird-carry.h`, `apps/backup` |
| Sleep and power off | lid while a game closes, power off inside a game, goodbye picture and empty battery (on main, off) | `bird-standby.c`, `bird-suspend.sh`, `bird-powerstate.c` |
| Updates | themes renewed or left off with a reason, more room for the next build, languages in the file, the card's looks beside it | `offline.py`, `handheld.py`, `themes.py` |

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
stops after the two bases. An older download of the same name (`providers/reader-libarchive.tar`, every
core) is replaced once the locked one is here. Nothing has to be deleted first, but no older build may use the same download folder meanwhile. About 45 minutes for the bases (measured on build 19) plus the downloads.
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
- **Kernel:** `folder_pages`, `loop_read_only`, `closed_list`, `small_parts`, `zstd_registers`, `copy_ahead`, `power_chip_first`, `packet_numbers`, `early_records`, `records_beside` and `card_find` on (`late_archive` is off until the new loader comes, [why](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives)); the watchdog's driver
  last; two security patches, the pin supply patch, `exfat-new-file.patch`. All other start switches stay off.
  Three more save reading but change the modules' checksums, so only a whole build can try them on A: `nameless`
  ([23 ms](KERNEL_SPECIALIZATION.md#names-and-unused-exports)), `unused_calls_off` and `only_a53`, 35 ms together (E). A build of our own for A with
  all three on, before the freeze, would settle them together.
- **RetroArch:** `bird-early.patch` and the changed save headers. **Reader:** `reader.patch`.
- **Cores:** mGBA, Gambatte, N64 as in build 20 but Yoshi's Story on GLideN64 (its [nine later switches](HANDHELD_CHECKS.md#n64-repairs-one-at-a-time) off), Saturn (switch off), ScummVM and its two new parts.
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

**The file carries no looks** (dani, 2026-12-25: people should only have the themes they decided to add). The next file is
then about 435 MB, as large as build 20's. Each look lies beside it, and a card
[gets only a new version of those it has](ONE_BUILD_UPDATE.md#looks-and-languages-that-come-along). In the trial build they were still in the file.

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
| Empty battery (on `main`, off) | one lookup in RAM at each game start | read in code | told |
| Patched games | the patched copy lies beside the original on the card | by design | yes |
| New versions of looks and languages | 0.1 MB of languages in the file. About 0.9 MB of download for each look the card has. Nothing at a start | counted on the trial build | yes: only the looks a person chose |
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
| **The Mac's own files of the first whole build** (`8d04ab9c`: its SYSTEM, parts and kernel), 2026-12-25: five games, sleep in a game, in the menu and while a game closes, power off in a game, next start; 18 power cuts in play in three rounds, one with an arcade game from its part | pass, no save lost; memory in use and wakeups in the menu and a game as on 20 |
| A book, a film and a song on the same files | film and song open and close as on 20, with `main`'s starter (this commit is older than `4978f812`). **No book opened:** its part was looked for under a wrong name, and the person read that PortMaster could not be set up. Repaired in `cb8572f0`, with a test that opens one of everything without its part, and the book opens with the real part. 20 has no parts and no such fault |
| Start of those files beside 20, emulator's clock, two each | first picture after 107 and 111 ms against 117 and 120, storage 193 against 214 and 216, apps ready 0.36 and 0.37 s against 0.41 and 0.43 |
| Power held in a game on those files, then the next start | **the game did not open again, 10 of 10 times**, as 20's code has it too: the switch-off ends `bird-standby` before it has its answer, and it takes its note back. The save was safe every time. With the one-line repair (`00af0f39`) it opened 20 of 20 times and every save counted on |
| **21's own signed files** (`b3817e71`), 2026-12-25: five games, three sleeps, power off in a game, next start; the in-game menu's button and the first PSP game with stand-ins for the emulators; a song, a book, a film; 18 power cuts in play in three rounds | pass, no save lost, memory in use and wakeups as before. The first film of a card closes after 7 s because the slow emulator misses the display's start limit; 20 does the same there, the second film plays |
| Power held in a game on 21's files, then the next start | the game opened by itself 20 of 20 times and every save counted on |
| Start of 21 beside the signed 20 (`1bb4ab6a`), emulator's clock, six each in turn | first picture at a median of 110 ms against 120, apps ready 0.36 s against 0.41. The 0.4 ms of small extras, estimated, is inside that and too small to see by itself |
| The real signed 20, the loader of C on the card and 21's real update file, through Manage > Updates: install, play, go back, play, install again, keep, play | pass: every save is there on both builds, keeping removes 20 and the update file. A card without a known loader is refused, so this run needs the loader's own file at 8 KB |
| The kernel with `late_archive=0`, compiled on the Mac by `release.sh ... boot boot` from `c7ad6e3e` (firmware 38 s, kernel 403 s, early tools 31 s) | starts in the emulator, a game plays and saves |
| Power cut at 58 random moments, start, compare the save | no save lost, every start fine |
| Through Manage > Updates: 20 to the candidate, play, go back, play, install again, keep, play | pass; every save is there on both builds, and keeping removes 20. Repeated with the third candidate, and with `ef074e63` signed with its 8 parts, which all arrive: pass. The same on the Mac's own files (`8d04ab9c`): pass |

## Clashes found

- **The build would have stopped at its first command:** copying the downloads ran in the new image before
  anything had built it. Fixed, with `test-release-steps.sh`.
- **The build would have stopped** in its system stage: the game menu's patches screen was not mounted
  into the container. Fixed. `test-recipe-mounts.py` now checks every file a recipe names.
- **Backup and sync against emulator choices:** they copied only the usual emulator's save. Fixed on `main`.
- **Sega CD's three files** were three saves to the sync. Fixed on `main`.
- **One plane above the game, three that want it** (planes looked at on C, 2026-12-25): a bezel, the performance display and
  the in-game menu. The display took the plane from a chosen bezel until the game ended. Repaired on `main`, on a pretend
  display only: with a bezel the text is drawn into the bezel's own picture, and the menu borrows the plane and gives it back.
  In 21 the menu and the display still come first. PD1 and GM5 on C say whether bezels may be on as well.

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
   Before signing, no program may still know the old trial file of the in-game menu: `strings` finds no `/run/bird/game-menu` in
   RetroArch, `PPSSPPSDL`, `libdrastouch.so`, `bird-kiosk` and `bird-fixed-controls`. One of 20's in 21 would open two menus at once.
3. This page's runs again on the real files of the Mac's build: mixed sessions, now also with a book, a film and a
   song, power cuts, the update chain from the final 20. Done on the trial's files (`8d04ab9c`), above. Of 21's own files only
   what changed since then is owed again.
4. One whole build at the commit of the freeze: the trial needed repairs on the way, and `main` has moved on since.
5. dani's word on the prices marked **no** that remain.
6. First starts of the new kernel from memory on A, then the [checks owed](HANDHELD_CHECKS.md) for features that are on.
7. On a handheld: a game in each big emulator from its part, first start after power-on timed, one deleted and added back.
8. The known limits in [ALPHA](ALPHA.md) that this build fixes come out only when it is installed.
9. Before it goes on a unit of ours that has [extras.sh](../tools/device/extras.sh) on: run `sh extras.sh off` there, or
   check that its four names still mean the same. The switches lie on `/storage` and stay through updates.
10. **Every look anew from the frozen commit**, which has to hold `c4d4a30b`: looks built before it carry the games and media of
   one person's card in both menu programs and are never published or passed on. The `sign` step builds all of them and refuses a
   finished file with such a list; `python3 -B tools/apps/names.py OUT/along/apps/*.birdapp` looks once more, also at
   files from elsewhere. All 64 take 2.4 minutes on the cloud's four cores, checks included (they were built one after the other
   before, about four times as long); not timed on the Mac. With 21 the new ones go onto C in place of the old, then onto A
   and B by the same files. `artbook` and `phoebe` are never built by that step: whoever put them on a unit builds them again by name.
