# ParaLLEl N64 as a trial core

**State: the N64 core of build 20** (commit 4c580f41, December 25), played on C before the build was signed:
[14 games with the exact file](#build-20s-core-on-c). `main` is ahead of it for the build after.

- **Source:** `libretro/parallel-n64` at `7c5fcd0`, archive 7,211,545 bytes, SHA-256
  `fbc32797e66f54007784a93fa7f2972227f086f862edaa1203efd29a80eb55a6`.
- **Patch:** [parallel-angrylion.patch](../../system/parallel-angrylion.patch), `patch -p1 --fuzz=0`, and since then
  the ones named below. After it two folders are deleted before the build, so nothing in them can be
  compiled: `mupen64plus-video-angrylion` and `mupen64plus-rsp-paraLLEl`.
- **Build,** in the SDK of the installed build, with `CFLAGS` and `CXXFLAGS` `-mcpu=cortex-a53 -O2`
  as in `cores.sh` (its Makefile adds `-Ofast`):

```sh
make platform=unix ARCH=aarch64 FORCE_GLES=1 GLES3=1 HAVE_PARALLEL=0 HAVE_PARALLEL_RSP=0 \
  HAVE_THR_AL=0 "GIT_VERSION=\" 7c5fcd0\"" CC=… CXX=… AR=…
```

- **Options:** none needed. With the patch the core's own defaults are what the trial set: gln64,
  640x480, automatic RSP, Expansion Pak on. The patch also puts a Controller Pak in port 1, as our
  settings do for the present core. Without it, games that save only there could not save.
- **Core info:** `parallel_n64_libretro.info` is in the pinned `info.tgz`.

## On A: three games

Build 15, 1416 MHz, `n64cmp.py` with the same presses for both, 640x480. F-Zero X twice, the others once.

| | speed | sound breaks a minute | press to picture, median | memory |
| --- | --- | --- | --- | --- |
| F-Zero X, Mupen64Plus-Next | 53 / 53% | 1726 / 1733 | 70 / 72 ms | 187 / 176 MB |
| F-Zero X, ParaLLEl | 97 / 97% | 58 / 43 | 41 / 41 ms | 201 / 193 MB |
| Super Mario 64, Mupen64Plus-Next | 100% | 0 | 54 ms | 146 MB |
| Super Mario 64, ParaLLEl | 100% | 0 | 49 ms | 182 MB |
| Mario Kart 64, Mupen64Plus-Next | 94% | 271 | 71 ms | 171 MB |
| Mario Kart 64, ParaLLEl | 100% | 0 | 46 ms | 197 MB |

- F-Zero X in ParaLLEl loses half a second when the race loads and then stays at 58 to 60 pictures a
  second. Nobody steers, so both cores crash out at the same moment, and the presses fall in "Retire".
- The sound has the right pitch and speed in Mario Kart 64. The two recordings match best at the same pitch
  (0.82, against 0.28 at 20% higher; Super Mario 64 0.96). ParaLLEl starts at 32,040 samples a second and
  tells RetroArch the game's own rate once the game sets it. The meter read only the first one, which gave
  84% from sound samples and scenes 7 to 10 s apart between the cores. The 100% is from pictures and right.
  `run.c` follows the change now.
- Eight pairs of pictures: a light blue outline around the car on F-Zero X's settings screen is wrong
  in ParaLLEl. No other fault seen.
- The save file has one layout in both cores (296,960 bytes). Each leaves the other's new file as it
  was. Not tried yet: a save with progress in it, states, 320x240, more games.

## What the switch needs

- **It keeps the name `mupen64plus_next`.** Folders, every card's catalog, the pack and the going-back
  build use that name. So battery saves stay in `Saves/mupen64plus_next_p2`, and going back finds
  what was saved since. Only once saves with real progress have passed in both directions.
- **States get format 2,** `States/mupen64plus_next_p2_s2`. The two cores can misread each other's. A game
  with only an old position then starts from its battery save, and the old position stays on the card.
- **ROCKNIX's three patches are not used.** Two no longer apply to this revision. That is why
  `cores.lock` names the package `parallel-n64`, not `parallel-n64-lr`.
- **After the first build:** regenerate `docs/GAMING_INVENTORY.md`, set the pack size, take
  `ParaLLEl N64.opt` out of `console.sh` (nothing reads it), and drop the parts of
  `GAMING_STACK.md` and `build.sh` about the two patches of the core before it.

## What the patch does

Upstream's unix build always turned Angrylion on, whatever the command line said, and other
parts leaned on it. The patch lets `HAVE_THR_AL=0` count, takes Angrylion (and GLideN64, which
this build has not) out of the graphics option with gln64 as the default, and links the thread
helpers gln64 and Rice need. **One line matters for speed:** without Angrylion, `auto` chose
low-level graphics emulation for the fast renderers. The patch keeps high-level, as upstream
does when Angrylion is built in.

`mupen64plus-video-gliden64` stays in the tree: gln64 uses its `CombinerKeyJournal`.

## Files it writes

[parallel-files.patch](../../system/parallel-files.patch). The core kept a list of the shaders each game
uses, so that they are built before they are needed, in `bios/ParallelN64`. They go to
`/storage/.cache/ParallelN64` now, with the other things that can be made again. gln64 also wrote a
settings file at the first game and read it ever after. A card would then keep the values of the version
that wrote it, and on a full card the core crashed there. Its values are fixed now, no file is read or
written. From the trials on A, `bios/ParallelN64` and `bios/gles2n64.conf` are left over if they reached
the card. The trials saved to memory only, so they should not have.

## Starting a game

[parallel-start.patch](../../system/parallel-start.patch), after the first one. The core read all of the
file, copied it, summed it and swapped it before the first picture. The card gives 23.8 MB a second
([SD_CARD](../../../docs/SD_CARD.md)), so a 32 MB game waited 1.3 s for that alone. Now a thread brings the
file in while the game starts, and a part the game asks for sooner is fetched at once. This also works for a
zip with one game in it. 7z, more files in one zip and arcade sets come in whole, as before.

On x86 with a 32 MB game of our own, file already in memory: opening it 85 ms before, under 1 ms now.
70 MB less memory, because the core no longer clears the space of a 64DD disk, and the file no longer
lies in memory twice. After 60 pictures the whole machine is the same byte for byte with the old and
the new start, with 3 MB copied and 64 KB read from far parts of the cartridge at once.
[check-n64-start.py](../../cloud/check-n64-start.py) feeds the reader all three byte orders, zipped and
plain, a file cut short and a damaged zip, under the thread and address checkers, and compares the
settings of all 3185 games that have a number in the core's table. **Owed on A:** cold and warm starts
against both the present core and this one without the patch, and memory.

A game whose table entry shares its number with others of the same settings now gets these
settings, also when the file itself is not in the table, such as a translation. Before, it got the defaults.

Games that go to GLideN64 started about 3 s later on C than with build 19's core, every time.
[parallel-programs.patch](../../system/parallel-programs.patch) opens the renderer once instead of twice and no longer
builds 68 programs a game hardly uses. Here a start takes 0.37 s instead of 0.89 and a second one 0.18 instead of 0.45.
Not measured on C yet.

## Brightness

[parallel-gamma.patch](../../system/parallel-gamma.patch). Star Fox 64 came out much too dark on A. It
draws a dark picture and lets the console brighten it on the way out, and no renderer here did that
(upstream's master of 2026-12-23 doesn't either). The last copy of a finished picture is now a draw with
the console's curve while the game asks for it, so it needs no further pass. Upstream's own test, extended by
the patch, passes with GL and GLES 2 on software drawing:
`make test_glsm_draw_target_gles && EGL_PLATFORM=surfaceless ./test_glsm_draw_target_gles`.
**Owed on A:** Star Fox 64 beside the present core, and the speed.

## A page that is drawn once

A menu or a card is often drawn once, and after that only what moves on it. glN64 and Glide64 keep the page in the
graphics chip alone, so it was missing after leaving a game and coming back: on C, Pokemon Stadium's page for choosing
Pokemon stayed black until the next page. [parallel-return.patch](../../system/parallel-return.patch) puts the picture behind
the saved position (614 KB before packing) and back on the screen when it is loaded, for every game with these renderers.
[check-n64-return.py](../../cloud/check-n64-return.py): glN64 shows the right pictures after coming back, before it showed none.
Build 20's positions load with it, and build 20's core loads the new ones. Off (`n64_page=0` in cores.sh), run on no
handheld: how much longer leaving a game takes is owed on C. GLideN64
takes such a page back from the console's memory by itself, though what was drawn last can be missing.

## The same picture again

[parallel-repeat.patch](../../system/parallel-repeat.patch), last. Most games draw 30 or 20 pictures a
second, but the core handed over 60: in each slice without a new one it copied the last again, and RetroArch
drew and queued it again. It now says "the same picture", as our patch for the core before it did, and
[bird-repeat.patch](../../system/bird-repeat.patch) leaves out the copy, the drawing and the flip. The same
test covers it, also for a frontend that takes turns between framebuffers. **Owed on A:** speed, sound
breaks and time from press to picture of Star Fox 64 and Mario Kart 64, with and without.

## Games with their own graphics program

[parallel-microcode.patch](../../system/parallel-microcode.patch), after the ones above. Rare and a few others
wrote their own program for the console's graphics processor, and gln64 knows them by a checksum. That sum
started from the wrong value, so it found none of them: **that was Diddy Kong Racing's blue screen and Perfect
Dark's torn shapes on A.** Behind it, the triangles of Diddy Kong Racing and Jet Force Gemini were read and never
drawn. Upstream's master of 2026-12-23 has both mistakes.

[check-n64-microcodes.py](../../cloud/check-n64-microcodes.py) draws two cubes the way each of five games does and
compares gln64 with GLideN64. Before the patch all five are wrong, with the same blue screen and torn shapes as
on A. With it, only the pixels along edges differ. **Owed on A:** Diddy Kong Racing, Perfect Dark, Jet
Force Gemini, Conker, Wave Race 64 and Shadows of the Empire.

**Not in gln64 at all** are the programs of Rogue Squadron, Battle for Naboo, Indiana Jones, World Driver
Championship, Stunt Racer 64 and the two Toukon Road games. The present core draws them with GLideN64. So the
core is now built for OpenGL ES 3 (`GLES3=1`), which adds GLideN64, and
[parallel-renderer.patch](../../system/parallel-renderer.patch) uses it when the cartridge's number is one of
these seven. On x86 with OpenGL ES 3 each of the seven numbers gets GLideN64's picture and others gln64's.
**Owed on A:** gln64's speed and memory in a build for ES 3 against one for ES 2 (`GLES3` left out), and
Rogue Squadron against the present core.

**Conker and Majora's Mask go to Glide64**, by the same list. Five games on A (2026-12-24, build 18, the four
renderers of the new core, 1416 MHz, muted, from starting the game to about 85 s in, up to seven pictures a run
looked at). Speed, then how long the sound was silent in 82 s:

| Game | gln64 | Glide64 | Rice | GLideN64 |
| --- | --- | --- | --- | --- |
| Majora's Mask | 100 %, 0.1 s, **part of the mask missing** | 100 %, 0.5 s, right | 85 %, 1.0 s, **title black** | 49 % |
| Paper Mario | 99 %, 0.3 s, right | 100 %, 2.6 s, right | 100 %, 0.5 s, right | 50 % |
| Banjo-Kazooie | 100 %, 0.2 s, right | 95 %, 8.7 s, right | 100 %, 0.4 s, right | 52 % |
| Banjo-Tooie | 100 %, 0.1 s, right | 98 %, 2.0 s, right | 100 %, 0.2 s, right | 89 %, 8.8 s, right |
| Conker | 100 %, 1.0 s, **torn, surfaces missing** | 100 %, 1.4 s, right | 100 %, 2.7 s, noise behind the pause page | 67 %, 18 s, blue bars |

"Right" means nothing wrong in the scenes seen, and the four weren't always at the same scene. A flat green block
in Paper Mario with gln64 still wants a look. gln64 stays the renderer for every other game: it is the fastest and has the
fewest holes. On x86 the numbers of the two games get Glide64's picture, another number gln64's, and a renderer that a
person chose stays. On C the finished core
does the same by itself: Conker 100 % with short stretches of 74 to 92, Majora's Mask 100 %, both right, and both go on from their position.

Three more go there since December 25, seen on C with the core frozen for build 20. Runs of 85 s, muted, 1416 MHz.
19 and GLideN64 draw all three whole. "Middle" is half of the seconds, breaks are in 82 s of sound:

| Game | 19 | GLideN64 | the same, no copy back | gln64 |
| --- | --- | --- | --- | --- |
| Kirby 64 | 93 %, 6.6 s | 92 %, 9.3 s | 94 %, 7.8 s | 97 %, 5.7 s, **text box mostly black** |
| Mario Tennis | 67 %, 23.6 s | 79 %, 14.3 s | 83 %, 12.4 s, **portraits on the pause page broken** | 97 %, 1.8 s, **menus narrow and cut off, court black** |
| Harvest Moon 64 | 93 %, middle 99.9 %, 5.3 s | 79 %, 13.5 s | 87 %, 7.2 s | middle 99.7 %, 1.8 s, **black wedges, titles and buttons missing** |

GLideN64 now draws at the console's own size, as build 19 does. The core's own default was 640x480, four times the points.

**Each picture once.** GLideN64 drew the screen and handed it over at every refresh, 60 times a second, also when the game
drew 20 or 30 pictures. Each repeat cost the graphics chip a whole drawing and took a turn on the display, so a picture that
came a little late waited a refresh more. That is why Harvest Moon 64 stood at 50, 67 and 80 % for long stretches while its main
thread was only 63 % busy. 19's core had `mupen-repeat.patch` for it, which went out together with that core.
[parallel-again.patch](../../system/parallel-again.patch) is that repair for this core.
[check-n64-again.py](../../cloud/check-n64-again.py) draws a picture every 2, 3 and 6 refreshes: the same pictures at the same
time as before, handed over 31, 21 and 21 times in 60 runs instead of 60. The same holds with run-ahead, a loaded state and a
context that comes and goes. **On C** (December 25, the core's own settings, 85 s): Harvest Moon 64 95.3 %, lowest 75 %, 3.3 s of
broken sound, against 92.6 %, 64 % and 5.3 s with 19. Its opening film runs at 84 % (19: 75 %), the rest at full speed. A setting
left over from an older trial (`ParaLLEl N64.opt` in RetroArch's config folder) wins over the core's own: with 640x480 in it the
same file gave 89.8 %.

**What lies on a floor.** GLideN64's shader wrote the depth of each pixel by default. On the Mali-G31 the depth a shader reads
lacks the polygon offset, the small push that lifts a shape off the floor it lies on. So the floor won: Kirby 64's first level had no
path, feet or shadow. 19's settings had the option off (`EnableFragmentDepthWrite`), and it is off here now. No check on a computer shows it, because there the offset is part of what a shader
reads. It was found by laying 19's picture beside the new one. **A picture judged alone looks right.**

**Only the lines a game asks for.** Rogue Squadron's menus are about 170 lines high. The core's option `RemoveFBBlackBars`, on by
default, showed 240 lines all the same, and below the menu stood what the memory held: noise, or a torn piece of the picture before.
It is off now, as in 19's core ([check](../../cloud/check-n64-lines.py)). The other two renderers stretch a picture of fewer lines
over the whole screen; whether a game they draw does that is not looked at yet.

**The copy back.** GLideN64 copies each finished picture into the console's memory, for games that read their own picture. 19
does that, and all its graphics calls, on a second thread. This core has one thread for everything, so the copy costs the game
about 4 ms a picture. The core's own table of settings per game can switch it off (`copyToRDRAM=0`). **Harvest Moon 64** has
that line. Switching the depth copy off as well changes nothing.
Seen whole without the copy: the book, the page of letters, the inside of the house, the tool menu. Mario Tennis keeps the copy:
without it, the two portraits on its pause page turn into scraps of the court. So **look at the pause page of a game before giving
it this line**.
Mesa's own second thread (`mesa_glthread`) is no way out: Panfrost doesn't allow buffers to be mapped from another thread.

**Next:** the same three with gln64 once a build has [parallel-screen.patch](#the-screen-as-a-texture-and-pictures-in-the-memory-for-depth).
Before it, a game that fills the depth memory with anything but "far away" never got it cleared, and shapes then go missing.

**Harvest Moon 64 joined them** until December 25. With gln64 it stayed black at 9 %. Two games on C (2026-12-24, build 17, muted, 1416 MHz):

| Game | gln64 | Glide64 | Rice | GLideN64 |
| --- | --- | --- | --- | --- |
| Harvest Moon 64 | 9 %, **black** | 100 %, 2.4 s, playable, **letters of the name page, hand and text box missing** | **graphics chip hung**, recovered by itself | 39 %, 33 s, complete |
| Tsumi to Batsu | 100 %, none, spaces read as "U", strip at the edge in one scene, **menu background black** | 100 %, 9.0 s, menu background in wrong colors | 100 %, 0.1 s, menu background missing | 60 %, 28 s, complete |

Tsumi to Batsu stays with gln64, because no renderer is both right and fast. The black backgrounds have [a cause of
their own](#nintendos-program-for-flat-pictures), found after these runs. What Glide64 leaves out there may come from its own setting for this game: `zmode_compare_less` in `Glide64_Ini.c` drops
whatever lies at the same depth as what is already drawn. To try with the next core that is built: the same game without that line. **Owed on C:** the rest of the 36.

### Build 20's core on C

**The signed file** (`94e531e0`), December 25, one run each of about 85 s with its start, own settings, muted, 1416 MHz. Mounted over build 17. Build 19's
core played the same presses up to a day earlier. No crash, no hang and no lost save; every game closed by itself and went on where it was left. "Silent" is
the share of the run without sound, a game's own pauses included.

| Game | Renderer | Speed, 20 (19) | Silent, 20 (19) | First picture, 20 (19), s | Leaving in play, 20 (19), ms | Leaving after coming back, 20 (19), ms | Picture beside 19's |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GoldenEye 007 | gln64 | 98 (81) | 1.5 (18) | 0.49 (0.85) | 422 (1510) | 396 (532) | right |
| Perfect Dark | GLideN64 | 87 (70) | 6.3 (24) | 0.61 (1.07) | 382 (802) | 372 (515) | right |
| Jet Force Gemini | gln64 | 100 (97) | 0.1 (2.0) | 0.48 (1.06) | 263 (737) | 262 (463) | right |
| Wave Race 64 | gln64 | 99 (70) | 1.5 (28) | 0.46 (0.60) | 354 (696) | 272 (516) | right |
| 1080 Snowboarding | gln64 | 99 (96) | 0.1 (2.8) | 0.75 (0.65) | 309 (973) | 253 (536) | right |
| Shadows of the Empire | gln64 | 97 (55) | 0.2 (18) | 0.44 (0.91) | 416 (800) | 619 (586) | right in play, a thin bright line right and below in the pause menu |
| Yoshi's Story | gln64 | 99 (64) | 1.0 (31) | 0.47 (0.72) | 366 (1378) | 238 (407) | **texts of two pages are bands of dots** |
| Pokemon Stadium 2 | gln64 | 99 (59) | 0.5 (37) | 0.51 (1.95) | 424 (1820) | 270 (519) | right |
| Mario Party 3 | gln64 | 99 (92) | 0.2 (6.7) | 0.95 (1.09) | 326 (803) | 275 (557) | right |
| Turok: Rage Wars | gln64 | 98 (80) | 1.5 (18) | 0.52 (0.58) | 459 (2628) | 230 (539) | menus right, in play another arena |
| Ridge Racer 64 | gln64 | 99 (91) | 0.9 (7.1) | 0.48 (1.43) | 405 (1267) | 347 (730) | right |
| Paper Mario | gln64 | 98 (69) | 0.8 (22) | 0.44 (1.70) | 264 (859) | 270 (504) | right |
| Banjo-Tooie | gln64 | 100 (99) | 0.1 (0.6) | 0.64 (0.98) | 281 (756) | 421 (488) | right |
| Conker's Bad Fur Day | Glide64 | 98 (94) | 1.6 (5.2) | 0.66 (1.97) | 313 (721) | 293 (498) | right where the scenes match |
| Majora's Mask | Glide64 | 98 (95) | 0.3 (2.7) | 0.60 (0.72) | 484 (1555) | 280 (448) | right where the scenes match |
| Pokemon Stadium | GLideN64 | 81 (69) | 18 (28) | 0.60 (1.20) | 422 (3494) | 260 (3009) | right |
| Kirby 64 | GLideN64 | 93 (94) | 26 (22) | 0.70 (1.05) | 372 (791) | 361 (406) | right |

**Kirby 64 is the one that got no better.** Its two films run at 59 to 89 %, in play both cores are at 96 to 100 %. Ours does everything in one thread,
95 to 98 % of a core in the first film. 19 spreads the same over two, up to 164 % together. So a second thread for the drawing is the lever for
GLideN64's games, more than any smaller function. About 15 s of the silence are the game's own.

**Before the signed file**, with files that differ from it in single games, December 25, mounted over build 17's, own settings, nothing saved before, muted, 1416 MHz. The same presses for
both, one every two seconds, one run each (Mario Tennis four). No crash and no fault of the graphics chip in any run. Speed is the mean of the whole
run with its start. "Silent" is the share of a run in which the sound broke off.

| Game | Speed, 20 (19) | Silent, 20 (19) | Picture beside 19's |
| --- | --- | --- | --- |
| Super Mario 64 ¹ | 99 % (98) | 0 % (0.7) | right |
| Mario Kart 64 ¹ | 99 % (96) | 2 % (3) | right |
| F-Zero X ¹ | 97 % (66) | 2 % (32) | right |
| Smash Bros. ¹ | 99 % (77) | 2 % (19) | right |
| Ogre Battle 64 ¹ | 98 % (85) | 1 % (5) | a thin line at two edges, see below |
| Mario Tennis | 85 % (69) | 13 % (28) | right |
| Majora's Mask, 3 min | 98 % (94) | 0.3 % (3) | right |
| Banjo-Kazooie, 3 min | 99 % (90) | 0.1 % (8) | right |
| Kirby 64, first level | 95 % (96) | 16 % (13) | right |
| Harvest Moon 64 | 94 % (91) | 4 % (6) | right |
| Harvest Moon 64, farm, 3 min | 93 % (93) | 6 % (5) | right, but 87 % among the stones (98) |
| World Driver Championship | 63 % (59) | 34 % (37) | better: 19's cars are gray |
| Stunt Racer 64 | 77 % (74) | 21 % (21) | better: 19's car is a white shape ² |
| Rogue Squadron | **59 %** (71) | 37 % (31) | right |
| Battle for Naboo | **29 %** (49) | 56 % (38) | right, only its film seen |

¹ The file before the last, 39bba11d. The code is the same, and the one default that differs doesn't reach these games.
The figures of Kirby 64 and Harvest Moon 64 come from it too, their pictures from the last file.

² In the race the track has two dark stretches: a regular grid of beams with the blue lane marks on it and snow between, the same in three runs and with
either setting. It looks like a bridge, but 19 never got that far, so nothing is beside it yet.

**Depth left to the graphics chip costs nothing.** Mario Tennis in the order off, on, on, off: 84.4, 82.9, 82.9, 85.0 %. Harvest Moon 64's farm: 93.5
off, 93.4 on.

**Why Rogue Squadron and Battle for Naboo are slower** (recorded on B, December 25): not the driver, which has 6 to 9 % of the thread. About 40 % goes
to cxd4, which works out their graphics program one instruction at a time. `mupen64plus-rsp-hle/src/hle.c` sends them there, and Indiana Jones, World
Driver and Stunt Racer too, because it knows a short way only for Angrylion, which we take out. GLideN64 has a short way of its own for all five.
[It takes that way now](#factor-5s-own-program), for the build after 20. So the second thread that 19 uses for its graphics calls would win 10 to 15 % at most.

**The line in Ogre Battle 64.** Its picture is 320 by 240, but it draws and wipes only up to column 319 and row 239: a console never shows
lines 237 to 239, and blanks about three columns at each side. gln64 shows them all, so what an earlier scene had left there stayed.
[parallel-edges.patch](../../system/parallel-edges.patch), for the build after 20, takes such a wipe for one of the whole screen.

## Nintendo's program for flat pictures

[parallel-backgrounds.patch](../../system/parallel-backgrounds.patch). Menus, letters and backgrounds of many
games come from S2DEX, Nintendo's own program for flat pictures. gln64 drew **every background of it black**:

- The copy out of the console's memory took the size of that memory for a mask, so each byte landed on the first place.
- The texture kept a chance number of smaller copies. Any but 0 makes it black, in some runs and not in others.

It also drew "load and draw a rectangle" with the matrix of turned pieces, left out the lists a game chooses by a
status, and never set that status. All of it is in upstream's master of 2026-12-23 too.

[check-n64-sprites.py](../../cloud/check-n64-sprites.py) uses each command of versions 1 and 2 in ten scenes and compares with
what Nintendo's description asks for. Before: 18 of 20 wrong. Now: none, with OpenGL and OpenGL ES 3, four runs each. Glide64 leaves out
the chosen lists. GLideN64 reads the status of version 1 from the wrong place. Both are left alone.
**Seen on C** (December 25): Harvest Moon 64 is no longer black, but shapes are missing. **Owed:** Tsumi to Batsu with gln64.

## Slower the longer it runs

[parallel-textures.patch](../../system/parallel-textures.patch). gln64 compared each new texture with every one it
kept. It keeps 8 MB, which is up to 16,000 small ones, each somewhere else in memory. Now 1024 short lists by their sum
hold them. With a cartridge of our own that makes 60 new textures a picture, 600 pictures took 16.5 s on x86 and take
1.35 s, and they are the same. On the A53 with its slower memory such a walk is likely a millisecond or more, so
this was likely Harvest Moon 64's 9 % (99.7 % on C since) and some of the dips in other games. **Owed on C:**
the lowest speeds of the 36 games again.

## Nintendo's own program, taken for Gauntlet Legends'

[parallel-ordinary.patch](../../system/parallel-ordinary.patch). The core tells a graphics program by what its bytes add up
to. One such sum was entered as a private program of Gauntlet Legends, whose tasks must run in the interpreter for the
console's graphics processor. It is Nintendo's F3DEX fifo, versions 2.04H to 2.07. So every game with it went through the
interpreter, with every renderer. A scan of 103 cartridges finds it in eleven: Harvest Moon 64, Kirby 64, Pokemon Stadium,
Castlevania: Legacy of Darkness, Hybrid Heaven, Rocket, Snowboard Kids 2, Vigilante 8, BattleTanx: Global Assault,
International Superstar Soccer 2000, Choro Q 64 2. More have it packed, Super Smash Bros. among them by its name.

Recorded on C with main's core before the patch (December 25), at the slowest place of Harvest Moon 64's farm: 97 % of one
core busy, 26 % of that the interpreter's loop alone, more in its vector sums and in the single triangles it
hands on. Now only the cartridge named GAUNTLET LEGENDS goes there. The check draws with a program of that sum
([check-n64-commands.py](../../cloud/check-n64-commands.py)): before, the cartridge stood still, now it is right with gln64 and
GLideN64. **Owed on C:** the farm's speed, and these games' pictures against 19's.

## Factor 5's own program

In build 20 and on main. Without the repair of [late pictures](#late-pictures)
Rogue Squadron stood still with it. On C with both (December 25, 1416 MHz, muted), percent of full speed over the first 84 seconds:

| Game | Build 19 | Interpreter | With both |
| --- | --- | --- | --- |
| Rogue Squadron | 71 | 47 | 79 |
| Battle for Naboo | 50 | 33 | 42 |

Both play into their first level, are left there and come back. Naboo's films stay behind 19: about a third of the emulator's thread
goes into switching the console's interrupts off and on. That repair is for the build after 20.

[parallel-factor5.patch](../../system/parallel-factor5.patch) sends the graphics lists of Rogue Squadron and Battle for Naboo
to GLideN64, which reads them itself, when GLideN64 draws. Any other renderer keeps the interpreter, and so does Indiana Jones: it
has such a program too, but we don't have the game to see it drawn.
[parallel-pixels.patch](../../system/parallel-pixels.patch) goes on top: pictures go to the console's memory and back sixteen
pixels at a time ([check](../../cloud/check-n64-pixels.py): 53 million pixels, none different).

Measured on B (December 25), 1416 MHz, 5,400 pictures with the same buttons, one run each. Milliseconds of the busiest thread
for a picture, main's core with parallel-ordinary against the same with one and with both patches:

| Game | Before | Factor 5 | And pixels |
| --- | --- | --- | --- |
| Rogue Squadron | 24.1 | 15.0 | 14.6 |
| Battle for Naboo | 42.5 | 26.5 | 26.0 |
| World Driver Championship | 20.5 | | 20.0 |
| Stunt Racer 64 | 10.6 | | 10.4 |
| Mario Tennis | 20.4 | | 19.5 |

The games run faster, so the same buttons land in other places: the two Star Wars games are judged by their menus,
films and opening text, which look right, and no level was played. Twelve positions, six a game, saved while such games ran and loaded into a
fresh start, all went on. World Driver, Stunt Racer and Mario Tennis show the same scenes before and after. **Owed on
C:** 19's pictures from inside both levels, to lay beside ours.

## Boss Game Studios' program

**Off on main** (`n64_boss=0` in `cores.sh`, [one of nine switches](#one-switch-for-each-repair-after-build-20)). World Driver Championship and Stunt Racer 64 run a graphics program that speaks with
the game: twice a list it stops until the game has answered. They ran in the interpreter with every renderer.
[parallel-boss.patch](../../system/parallel-boss.patch) lets GLideN64 read the lists, which it always could (`ZSortBOSS.c`):
this copy of it was handed the wrong status register, and the emulator called each task finished at its first stop.
[check-n64-boss.py](../../cloud/check-n64-boss.py) has a cartridge that uses such lists; GLideN64 and Angrylion draw the same.

The low-level folder of this archive has a second reader of the program, which writes the chip's own commands. It lies among
Angrylion's files, which name no license and are neither built nor passed on, so it is no choice here.

**Owed on C,** `n64_boss=1` against `0` in otherwise the same core: the pictures of both games beside the interpreter's (cars, road,
sky, menus), the sound, which this program mixes too, three positions a game saved in a race and loaded in a fresh start, and speed.

A fault of gln64 came to light with it: it lost every triangle given to the drawing chip itself whose long edge lies at the right
([parallel-left.patch](../../system/parallel-left.patch), `n64_left`, [off](#one-switch-for-each-repair-after-build-20)). That is what games in the interpreter send, Gauntlet Legends among
them. Whether it is right now has not been seen.

## Late pictures

[parallel-late.patch](../../system/parallel-late.patch) (in build 20 and on main) repairs a crash that any game drawn by
GLideN64 with the copy back can meet when it changes pages. The console has a picture in its memory when the game hears that it is
finished. This core copies it there at the end of a later list, and to the place it was drawn. If the game has given that memory
away in between, the copy lands on the new owner. 19's older GLideN64 writes the older picture to the current one's place
instead: a picture behind, but never late.

Found in Rogue Squadron, standing still on C after a level is chosen. Its own thread had crashed in its memory manager: a
block had the size `00010001`, two black pixels, right behind 110 KB of the page that had faded out. The emulator goes on
at full speed, so a black screen at 100 % is the sign.

With the patch every 4 KB of the memory a picture will land on gets a sum when the copy is asked for. When it lands, a piece with
another sum stays as the game left it. [check-n64-late.py](../../cloud/check-n64-late.py) runs the core's own code with a stand-in
for the graphics chip and a made-up game: 20,000 pictures and as many
writes by the game, nothing of the game's lost, five planted faults found.

Measured on B (December 25), Rogue Squadron from the page before the level's, 1,800 pictures, a press every 78 pictures:

| Presses begin | Without | With |
| --- | --- | --- |
| at 0 | **stands still** | goes on |
| 13 later | goes on, 3 late pictures met changed memory | |
| 26 later | **stands still** | goes on |
| 39 later | **stands still** | goes on |

Then every N64 game on B from its start with the patch, 9,060 pictures each (2.5 minutes at full speed), counting the late pictures that met
memory the game had changed. Without the patch each of them writes over something, whether the game still needs it or not. None stood still.

| Game | Late pictures on changed memory | Cost of looking, a picture |
| --- | --- | --- |
| Kirby 64 | **11** | 0.24 ms |
| Rogue Squadron | 4 | 0.66 ms |
| Battle for Naboo | 3 | 0.71 ms |
| World Driver Championship | 1 | 0.47 ms |
| Mario Tennis, Stunt Racer 64 | 0 | 0.30 ms |
| F-Zero X, Mario Kart 64, Super Mario 64 (gln64) | not affected | none |

On C the presses that stood still three times out of three went on in four runs out of four, five times past the place, into the
first level. **Owed on C:** every GLideN64 game through several changes of page.

## Shorter ways for the translator

Two patches to the translated code itself (`n64_shorter=0`, **off on main**):

- [parallel-interrupts.patch](../../system/parallel-interrupts.patch): a game's system turns interrupts off and on around nearly
  everything it does, and each time the translator went through the interpreter. In Battle for Naboo that was about 32 % of the
  game's thread (samples on B). Now the control registers are read where they lie, and the usual write to Status takes a short way.
- [parallel-joined.patch](../../system/parallel-joined.patch): a conditional branch to another block looked its target up every time,
  because its reach is too short to be joined. Now it goes through a plain branch, which can be.

Measured on B (December 25), six games from their start, 9,060 pictures, processor time of the game's thread a picture:

| Game | Before | Interrupts | Both |
| --- | --- | --- | --- |
| Battle for Naboo | 25.0, 25.0 ms | 18.3, 18.3 ms | **18.1, 18.1 ms** (28 % less) |
| Rogue Squadron | 14.7 ms | 14.5, 14.5 ms | **13.3, 13.4 ms** (9 % less) |
| Kirby 64 | 7.5 ms | 7.4 ms | 7.1 ms (6 % less) |
| World Driver Championship | 19.9 ms | 19.9, 19.8 ms | 19.1, 19.1 ms (4 % less) |
| Stunt Racer 64 | 10.3 ms | 10.2 ms | 10.0 ms (3 % less) |
| Mario Tennis | 19.6, 19.6 ms | 19.4, 19.4 ms | 19.1, 19.1 ms (2 % less) |

Two rounds, the second ended early. Rogue Squadron's first run before the change (16.5 ms) is left out: it was the first after a
change of core and played other scenes, as its speeds along the way show.

Naboo runs at 41 instead of 33 pictures a second over the whole run. The first column is build 20's core with Factor 5's lists read by
GLideN64. The last also had a larger table for returns, which alone brought nothing in any game and was dropped.

The same: from two saved positions of Naboo and of Mario Tennis the memory stays the same to the byte for 930 pictures (18 sums, the
interrupts patch, on B). From the start even the old core never plays the same twice, so that says nothing. Without a game,
[check-n64-jumps.py](../../cloud/check-n64-jumps.py) runs two cartridges of our own that try interrupts, exceptions, the timer and
every kind of branch, while code is rewritten and mapped to other places: whole memory the same, two planted faults found.
**Owed on C** after build 20: the N64 list with the switch on.

## Pauses while a game is translated

What a game does for the first time is first turned into the handheld's own code. When a level or a page begins, many new pieces come at
once, and the picture stands still for 0.1 to 0.5 seconds. Measured on B (December 26): in six games the translator has 55 to 65 % of every
such pause. Graphics programs that aren't in the cache yet are not the cause: a full cache against an empty one changes 3 %.

Upstream's translator goes over each piece about ten times, and at every step looks through the 29 registers one after the other, often once
for each of them. [parallel-translate.patch](../../system/parallel-translate.patch) (`n64_translate=1`, on since build 25) asks one question about
all 29 at once: which of them hold this, which are the same in both lists. `regmaps.h`, new in the patch, has the six questions. The code that comes
out is the same, instruction for instruction, over four pieces of made-up program (emulated). The work for it goes from
7,407 to 1,597 million instructions (counted).

[check-n64-jumps.py](../../cloud/check-n64-jumps.py), three times each of its two programs, 900 pictures: the console's whole memory is the
same to the byte, with 40,738 pages of code rewritten while they run (emulated).

Measured on B (December 26), the opening and the first minutes of six games, 5,400 pictures, keys by the picture's number, two rounds, today's
translator and then the new one:

| Game | Pictures over 100 ms | over 60 ms | Time beyond 25 ms a picture, together | The game's thread, a picture |
| --- | --- | --- | --- | --- |
| KC | 5, 5 → **2, 2** | 6, 8 → **3, 3** | 2.8 → **1.9 s** | 6.94 → 6.90 ms |
| MT | 10, 10 → **4, 4** | 25, 27 → 19, 20 | 20.7 → 20.3 s | 17.73 → 17.55 ms |
| BN | 10, 9 → **2, 2** | 951, 949 → 945, 958 | 89.5 → 88.0 s | 32.61 → 32.42 ms |
| SR | 3, 4 → 2, 2 | 14, 14 → **4, 4** | 24.2 → 23.4 s | 9.82 → 9.79 ms |
| WD | 2, 2 → 2, 2 | 11, 9 → **3, 3** | 25.3 → 24.2 s | 18.99 → 18.94 ms |
| RS | 77, 78 → 80, 74 | 450, 446 → 433, 433 | 49.5 → 48.6 s | 23.97 → 23.85 ms |

The same pauses picture by picture (the shorter of both rounds, the longest pause that the translator causes in each game):

| Game | Before | After |
| --- | --- | --- |
| WD | 405 ms | **137 ms** |
| SR | 334 ms | **106 ms** |
| KC | 327 ms | **121 ms** |
| BN | 319 ms | **115 ms** |
| RS | 295 ms | **109 ms** |
| MT | 274 ms | **86 ms** |

In all six games together 160 pictures of more than 40 ms became shorter by more than 4 ms, 5.3 s altogether, 19 became longer, 0.2 s. The speed between the pauses
stays. What is left has other causes: RS shows one scene at a picture every 117 ms because it is that slow, and MT
stands still four times when a match begins ([textures](#textures-larger-than-what-is-drawn)). The new one always ran after the old one,
so a part of the difference could be the order.

The memory of all six games is the same with both (B, December 26): 77 looks up to picture 4,200, each in pieces of 64 KB, 10,759 sums a run.
Today's translator ran twice and the new one once, with the saves put back before each run. Without that, five of the games differ from themselves.
The new emulator of that run also held the quicker textures that were dropped since.
C's pictures, together with the smaller textures: [below](#textures-larger-than-what-is-drawn).

## Textures larger than what is drawn

MT stands still four times when a match begins. Picture by picture the cause is textures: 21 to 30 new ones in one picture, each of 1,024 by
256 dots, 3.3 ms to decode and 3.2 ms in the driver (B, December 26, build 23). What the game draws are strips of 274 by 3 dots. It leaves each
strip's far corner at the limit, 1023 and 255, and GLideN64 took it at its word.

[parallel-corner.patch](../../system/parallel-corner.patch) (`n64_corner=1`, on since build 25) makes only the part that a rectangle reads: 512 by 8
dots for such a strip. A side is only ever halved, so a coordinate divides to the same bits. Textures that texture memory could hold
(8,192 dots) stay as they are, and so do those of triangles, which use a tile more than once.
[check-n64-corner.py](../../cloud/check-n64-corner.py) draws rectangles by dice, seven formats, turned, backward, with one and two textures. 300 pictures are the
same to the last bit as with the corner just past the rectangle, and as today's core (emulated). A second rectangle and
triangles then read more of the same tile. A build that leaves out the filter's next dot fails.

Measured on B (December 26, build 23), three rounds by turns, 5,400 pictures each, the middle one of the three:

| MT, picture | Before | After | Forecast |
| --- | --- | --- | --- |
| 3251 | 162 ms | **29 ms** | 30 ms |
| 3255 | 162 ms | **27 ms** | 30 ms |
| 3267 | 246 ms | **58 ms** | 55 ms |
| 3271 | 247 ms | **59 ms** | 55 ms |

No picture of the match's start takes longer than 64 ms any more, and the game loses 16.7 s instead of 17.8 s beyond 25 ms a picture. KC and WD stay
as fast as they were, one round each. BN showed another scene in each run, so its times say nothing.

C, 2026-12-27, build 24's driver, both changes against neither, from the same positions, pictures side by side: MT's match start, court, score board
with the players' pictures and two menu pages, BN's text, logos and a flight. Nothing is missing or shifted. Longest picture in the first 10 s after loading:
MT 285 to 397 ms before, 168 to 238 after (three runs each), BN's text 293 and 64, its logos 168 and 79 (one run each). Speed between the pauses and the sound stay
as they were. The same in KC's first level (84 and
39 ms), a race in WD (125 and 67), BN's first level (110 and 63) and MT after a point (231 and 133), one run each. Positions open both ways. In both
emulators MT now and then leaves out the far base line of the court.

Two quicker ways to make the large textures came first and are not on main. Copying the first repeat of a small tile gained nothing in MT. Turning
16-bit textures for the driver eight dots at a time (Mesa) took 18 % off the same four pauses, and nothing more once the textures are small. Over
5,400 pictures all of that hardly shows in the sum: pauses have to be compared picture by picture.

## Leaving in the middle of a picture

Until December 25 the core played one more picture when a game was left, from the time when it had a thread of its own to bring to
an end. The graphics context is gone by then. A graphics program that waits for the chip to take its list, as Factor 5's does, was
started again and again until the picture's time was up: on a computer 2,561 times for one picture. Battle for Naboo once did not
end within 20 seconds on C (drawn by the interpreter, 6981ab5f).
[parallel-leave.patch](../../system/parallel-leave.patch) takes that picture out, so every N64 game is also left about one picture
sooner. RetroArch has written the battery save and the position before. [check-n64-leave.py](../../cloud/check-n64-leave.py) stages
the case: 607 ms before, 6 ms after, on a computer. C still has to leave Battle for Naboo with it.

## Pictures a game wants back

Rogue Squadron, Battle for Naboo, World Driver Championship and Stunt Racer 64 need the finished picture in the
console's memory. GLideN64 read it out of the graphics chip's buffer one pixel at a time, and the driver maps such
buffers without a cache: 20 to 70 % of the main thread on C.
[parallel-readback.patch](../../system/parallel-readback.patch) fetches a row in wide loads first. For a 320x240 picture
on C, outside a game: 16.9 ms before, 2.9 ms now, the same bytes. What the four games gain is not measured yet.

**The depth.** For games that read it, GLideN64 draws each triangle's depth a second time on the processor, in every game on its
list. Each point went through a table of 512 KB. [parallel-nearer.patch](../../system/parallel-nearer.patch) works the console's
number out instead, eight points at a time. The same bytes in 60,000 random triangles
([check-n64-pixels.py](../../cloud/check-n64-pixels.py)). `n64_nearer`, [off](#one-switch-for-each-repair-after-build-20). **Owed on C:** Perfect Dark's hall and
Mario Tennis, speed and the share of `gli_Rasterize`, with and without it.

## What the games' own graphics programs do differently

[parallel-commands.patch](../../system/parallel-commands.patch). Instead of repairing one game after the other,
this takes over what GLideN64, in the same archive, knows about the programs the games bring along. Upstream's
master of 2026-12-23 lacks all of it.

| Games | What gln64 did |
| --- | --- |
| All | Hid a list whose first corner alone is in the picture, so things vanish at the edges |
| All | Stretched a texture's height by the number for its width, and kept an old scale until the colors changed |
| All | Mirrored evenly spread reflections, dropped the sign and the fraction of numbers put into a matrix, drew triangles with both sides hidden |
| Mario Kart 64 | Read the corners that hide a list by its successor's count |
| Zelda | Chose the near or far shape by depth instead of distance |
| F-Zero X | Drew a reflection, turned, where the shine of a car comes from a table |
| GoldenEye | Took a command that sets a word for "drop a matrix" |
| Turok 2 and 3, Armorines, South Park | Had no lights at a place |
| Kirby 64 and others with a version H | Multiplied matrices by itself instead of when told |

[check-n64-commands.py](../../cloud/check-n64-commands.py) names each program as the games do and uses these commands in
19 scenes. All were wrong and all are right now, on x86 with OpenGL. GLideN64 passes too. Not run on a handheld.

Left out because few games need it: the programs of T3DUX, F3DTEXA, F3DSETA and F3DAM, lights at a place in Majora's
Mask (it draws with Glide64), upside-down viewports, and games that draw nearer than the front of the picture. World
Driver, Indiana Jones, Rogue Squadron and the like go to GLideN64 already.

## Against the drawing chip itself

[check-n64-drawing.py](../../cloud/check-n64-drawing.py) draws random shapes with random settings of the drawing chip, once
with the renderer and once with Angrylion, which works the chip out bit by bit. Nobody has to know what should come out,
and no game is needed. Wrong cells of 192, on x86 with OpenGL:

| What varies | gln64 before | gln64 now | GLideN64 |
| --- | --- | --- | --- |
| How colors are mixed, one pass | 66 | 0 | 14 |
| The same, two passes | 84 | 1 | 31 |
| The same with the numbers for film colors and cutting out | 150 | 0 | 8 |
| How much of a smaller copy of the texture is mixed in | 164 | 0 | 22 |
| How a pixel goes over the picture, one pass | 77 | 51 | 69 |
| The same, two passes | 135 | 58 | 71 |
| Fog | 145 | 41 | 63 |
| Texture formats | 25 | 0 | 0 |
| The same picture with other palettes | 138 | 0 | 0 |
| How a texture goes on at its edge | 4 | 4 | 8 |
| Flat pictures | 38 | 0 | 24 |
| The same at any size, mirrored too | 103 | 10 | 43 |
| Depth | 64 | 16 | 15 |
| Everything at once | 112 | 54 | 60 |

[parallel-drawing.patch](../../system/parallel-drawing.patch) repairs this and
[parallel-lookups.patch](../../system/parallel-lookups.patch) ends the search for a texture before every batch of triangles,
which had never stopped after the first change. [parallel-memory.patch](../../system/parallel-memory.patch) tells palettes
apart by all their colors, not only the first two of each, and keeps every load inside the memory.
[parallel-rectangles.patch](../../system/parallel-rectangles.patch) lays menus, text and icons where the chip lays them:
enlarged, they were up to three quarters of a texel off, and a mirrored one was held to its texture's edge.
[parallel-colors.patch](../../system/parallel-colours.patch) lets a sum of colors run over as in the chip.
Not run on a handheld: whether they cost or save time there is open.

What is left is mostly meant. The console draws the soft edge of a leaf or a fence whole and smooths it on the way to the
TV, here it is cut at half. Light added past white stays white here and starts again from black there. Then flat pictures
shrunk to half and less, and the fade between copies of a texture, where the largest is used.

**Build the exact core from an empty tree with `HAVE_THR_AL=1`.** One built first without it still takes the name
`angrylion` and answers with Glide64. The check now refuses such a core.

## Beside build 19's pictures on C

Every scene was laid beside the same one from build 19's core (December 25). A picture judged alone had looked right in
most of these. Each fault was then rebuilt in a cartridge of our own, repaired and checked on x86.

| Seen in | Cause | Repair | On C |
| --- | --- | --- | --- |
| BattleTanx - Global Assault, Vigilante 8, Castlevania: haze too weak | gln64 took the haze for 256ths of its strength, it is counted in 255ths | [parallel-haze](../../system/parallel-haze.patch) | right in BattleTanx |
| BattleTanx, Choro Q 64 2: rings around every dot of a sign | gln64 smoothed pictures that are laid out dot for dot | [parallel-dots](../../system/parallel-dots.patch) | right in both |
| ISS 2000: boxes with parts missing | gln64 held a texture to its edge for a rectangle and never let go | [parallel-wrap](../../system/parallel-wrap.patch) | right |
| Found on the way | gln64 mirrored what was laid out exactly twice | [parallel-twice](../../system/parallel-twice.patch) | |
| Vigilante 8: trails and old pictures in the sky | A corner with W = 0 is lost in the handheld's driver, and its triangle with it | [parallel-sky](../../system/parallel-sky.patch) | owed |
| Snowboard Kids 2: one color in the round blend before a race | The hole, drawn into the memory for depth, came onto the screen | [parallel-mask](../../system/parallel-mask.patch) | owed |
| GoldenEye: turned words on the tabs of the briefing page are faint boxes | gln64 swapped the steps of a turned rectangle | [parallel-turn](../../system/parallel-turn.patch) | owed |
| GoldenEye, BattleTanx, Jet Force Gemini: a thin line at the right or lower edge | The game leaves out column 319 or row 239, which the N64's video chip hides and our window shows | [parallel-border](../../system/parallel-border.patch) | owed |
| Perfect Dark: no glow at the lamps | The game reads its own depth back to learn whether a lamp is hidden; gln64 never writes it to the console's memory | GLideN64's list | words, pictures and cable right, glow owed |
| Yoshi's Story: bands of dots for the texts on the page after losing a Yoshi and in the pause menu | The game puts them together in a second picture, a byte for each point; gln64 copied the wrong bytes | GLideN64, 99 % on C against 64 in build 19. gln64 repaired in [parallel-second](../../system/parallel-second.patch), [off](#one-switch-for-each-repair-after-build-20) |
| Choro Q 64 2 with GLideN64: torn signs | GLideN64 took the frontend's row length for its own | [parallel-rows](../../system/parallel-rows.patch) | right |

All but the last are scenes of [check-n64-commands.py](../../cloud/check-n64-commands.py), that is
[check-n64-rows.py](../../cloud/check-n64-rows.py).

Vigilante 8 stays on GLideN64's list: gln64 is faster there (91 against 82 %) but still draws noise under the title's sign,
cause not found.
Of 19 kept positions only Vigilante 8's have corners at W = 0. parallel-sky and parallel-mask have [a switch each](#one-switch-for-each-repair-after-build-20).

What gln64 kept from an earlier shape was missed because each shape of check-n64-drawing.py came with everything set anew.
Its group "carried on" now changes one to three things from shape to shape: 29 of 2880 wrong before parallel-wrap, 0 after.
Still open, seen in no game so far: gln64 draws a texture without a filter half a texel off on triangles.

Also open: the console blends the corners' colors evenly across the screen. gln64 and Glide64 blend them with the distance,
which differs on large shapes that reach close to the camera. GLideN64 blends evenly, and is off only where such a shape was
cut behind the camera. The shapes themselves are right in all three (150 random ones with corners behind the camera).

## The crash that build 19's emulator had

Three times on C (Yoshi's Story after 16 s, Majora's Mask after 34 s, Shadows of the Empire after coming back) the
emulator of builds 17 and 19, Mupen64Plus-Next, ended in play with a bad read. The return address and the length in the
registers name the place: `wrDrawArrays` in its GLideN64's threaded drawing copies `(count + 1)` vertices where there are
`count`, 19 for 18 and 28 for 27. Where a list ends at the edge of its memory, the one too many isn't there. Any game of that
core could meet it. The core of build 20 has an older GLideN64 without that layer, and the function isn't in it (searched in
its symbols and disassembly).

## Lists without a graphics program

A few games write a list's place into the drawing chip's own registers and sleep until its signal comes. glN64 compared the
places of those registers instead of what is in them and skipped every such list, the core passed the signal on only for
a renderer we don't ship, and the picture was shown only after an ordinary list.
[check-n64-direct.py](../../cloud/check-n64-direct.py) gives nine, each after the signal of the one before: none of the three
renderers showed one, with [parallel-direct.patch](../../system/parallel-direct.patch) all do. It may be why Harvest Moon 64 waits
for a signal with glN64, which C has to show.

## Small pictures beside the screen

For a shadow, a mirror or a portrait a game draws into a small picture of its own. glN64 has one window and drew that into
the corner of the screen as well, and clearing it cleared all that had been drawn.
[parallel-aside.patch](../../system/parallel-aside.patch) keeps it off the screen, and
[parallel-small.patch](../../system/parallel-small.patch) gives it a buffer of its own, whose content goes back into the console's
memory when the game takes a texture from there. Three scenes of
[check-n64-commands.py](../../cloud/check-n64-commands.py) show it. Reading back waits for the graphics chip: **owed on C**, what
a game with such a picture pays. Build 20's core has the first patch only.

## The screen as a texture, and pictures in the memory for depth

The large picture never went back into the console's memory. A game that takes a texture from it, for a TV in the scene or
what stands still behind a pause menu, got one flat color, and so did one that draws a picture as wide as the screen to a
place that is never shown. [parallel-screen.patch](../../system/parallel-screen.patch) puts it there when such a texture is
taken, at most three times in eight pictures because it waits for the graphics chip. Rows the game's processor has
written to since are left alone. **Owed on C:** the cost, and Zelda's pause menu.

The same patch keeps a picture drawn into the memory for depth off the screen (Mario Tennis). Before, filling that memory
with anything but "far away" cleared the screen, which **may** be why Donkey Kong 64 is black: the recording on the Mac must
show it. Not in build 20's core.

## Any numbers a game may send

[check-n64-memory.py](../../cloud/check-n64-memory.py) puts random commands between ordinary ones and runs the renderer
under AddressSanitizer, which stops at the first byte outside its memory. Of 100 runs with Nintendo's usual program 17
stopped before [parallel-memory.patch](../../system/parallel-memory.patch), of 100 with its program for flat pictures 58.
With the patch none of 2,590 does, nor any of 400 with lists of the kind above, with the names of the twelve cartridges glN64 treats in ways of its own among them. GLideN64 reads a little past the texture memory in some runs, and Glide64 leaves its
memory in 9 of 120 and can hang on odd flat pictures. Only the few games in the list use them, and those tried on C did not crash.

One fault stayed inside the console's memory, where no such check sees it: the blocks of Ogre Battle 64's film were
written twice as large as they are, over the game's own data behind the picture. "Blocks of a film" in
[check-n64-sprites.py](../../cloud/check-n64-sprites.py) shows it. It fits both crashes on C, 44 and 46 seconds after the start:
in the second the renderer read a sprite whose rows were 51,367 words long, as two bytes of the film's picture in its
place would make them, and ran out of its memory while it summed 166 MB. A row now keeps the nine bits the chip has, and the sum ends with the texture memory.
Yoshi's Story has a way of its own as well: glN64 took every rectangle of the game for a copy in memory and drew none.
Only those into a picture with a byte for each point are ("a second picture" in the same check).

## All games at once, without a handheld

[check-games.py](../../cloud/check-games.py) plays every game of a folder with each renderer and lays the pictures of the
same moments side by side. The very file of a build runs in an arm64 container on the Mac, where nothing
has to be installed, no screen is needed and several games run together. It counts the moments that are black or far
from GLideN64's picture, which is the most complete renderer. So a missing background shows up in every game at
once, and the handheld is left with what only it can tell: speed, heat, sound and feel. Its pictures are of games: keep them beside
the games and delete them after.

Where a game stays black, [n64-trace.patch](../../cloud/n64-trace.patch) writes down what each command of one picture drew
and what nine points of the screen look like after it. The command that wipes the picture then has a line of its own.

## Licenses of what is compiled

From the headers of all sources and headers the compiler read.

| Part | License | Files without a notice |
| --- | --- | --- |
| `mupen64plus-core` | GPL-2.0-or-later, few MIT, BSD, zlib | 9 |
| `mupen64plus-rsp-hle` | GPL-2.0-or-later | 4 |
| `mupen64plus-rsp-cxd4` | CC0 | 3 |
| `gles2n64` (the renderer we want) | LGPL-3.0, by its `src/COPYING` | nearly all |
| `glide2gl` | GPL-2.0-or-later | 24 of 63 |
| `gles2rice` | GPL-2.0-or-later | 2 |
| `libretro-common` | MIT, few public domain | 1 |
| `libretro` | MIT, GPL | 14 of 20 |
| `CombinerKeyJournal` | none in the file; it lies in GLideN64's folder | all |
| `mupen64plus-video-gliden64` | "GNU General Public License version 2", says [the project](https://github.com/gonetz/GLideN64/blob/master/LICENSE); nothing in this archive | nearly all |
| two files of `mupen64plus-video-paraLLEl` | MIT | 0 |
| **`Graphics`** | **none stated in any file** | **all** |
| Angrylion | not compiled | |

**What others concluded:** Debian packaged this core's predecessor
([copyright file](https://metadata.ftp-master.debian.org/changelogs/main/libr/libretro-mupen64plus/stable_copyright)):
GPL-2.0-or-later for everything not listed apart, `libretro` and `gles2n64` GPL-3.0-or-later, and
**Angrylion taken out**, as here. libretro's own page says
[GPLv2](https://docs.libretro.com/library/parallel_n64/). So the core as a whole would ship as
GPL-3.0-or-later, like RetroArch, with its source and our patch.

**To settle before a public build:** GLideN64 says version 2 and doesn't add "or later". gles2n64 is LGPL-3.0. Read
strictly, one file can't hold both. libretro ships it that way for everyone, and GLideN64 itself holds parts of
gles2n64. If that isn't enough, the seven games get a core of their own without gln64, about 1 MB packed.

**Still thin:** `Graphics` (the shared RDP and RSP code) names no license, and Debian's file has no line for it either. No file
read by the compiler forbids selling or commercial use. LGPL-3.0
fits with it because the GPL parts say "or later", `rsp-hle` in every source but
`resample_hq.c`, which has no notice.

## Saves, from the source

- **Battery saves fit both ways:** same order and size in both cores (296,960 bytes: EEPROM
  2 KB, four controller paks, SRAM, FlashRAM). Not tried yet, including the byte order inside.
- **Positions don't.** Both write `M64+SAVE`, but ours is version `0x00010900` and ParaLLEl's
  `0x00010009`. ParaLLEl refuses ours cleanly. **Ours checks only the leading 1, so it would
  read a ParaLLEl position wrongly.** Each core has its own folder, so they meet only if files
  are moved. Changing the core would leave everyone's N64 positions behind.

## One switch for each repair after build 20

Build 21 has build 20's Nintendo 64 emulator and one line more: Yoshi's Story goes to GLideN64 (`65556cf0`, played on C). What was
written after it has a switch each in
[cores.sh](../../system/cores.sh), off unless named otherwise below: `n64_second`, `n64_area`, `n64_sky`, `n64_mask`, `n64_nearer`, `n64_left`, `n64_boss`, `n64_page`,
`n64_shorter`, `n64_translate` and `n64_corner`. One goes on per build, when C has played the games it changes beside the day's build
(which games). Then its switch goes away and its patch is an ordinary line
of the recipe.

[check-n64-switches.py](../../cloud/check-n64-switches.py) runs the recipe on the locked source: all 2,048 mixes apply, and with all off
the source is build 21's, byte for byte.

### A second picture with a byte for each point

[check-n64-second.py](../../cloud/check-n64-second.py) puts texts together out of letters in 13 ways and asks Angrylion what is right.
Build 20's gln64 draws 4 of them right in Yoshi's Story and none in a game of another name: the first piece of a second picture was cut
at the window's drawing area, and a copy was drawn as colors. With `n64_second` all 13 are right, in every game. GLideN64 and Glide64
have the same special case for Yoshi's Story and fail most of them too; the game itself uses only ways they can (C, December 25).
