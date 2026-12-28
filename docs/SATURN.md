# Saturn

What birdOS changes in the Saturn emulator (YabaSanshiro), what each part gave, and what has to pass before the
parts that are off go on. Upstream's own work is judged in [SATURN_UPSTREAM_REVIEW](SATURN_UPSTREAM_REVIEW.md).

| Part | State |
| --- | --- |
| [Save states that go on exactly](#saturn-save-states) | On |
| [No fixed pauses when a game opens or a state is made](#no-fixed-pauses) | On, 240 ms sooner on C |
| [The whole sound of a picture at 50 Hz](#sound-at-50-hz) | On, never heard on a handheld |
| [Speed: three patches, our translator, our drawing](#saturn-games-at-speed) and [twelve smaller changes](#twelve-smaller-changes) | On main, off, one switch for all |
| [The sound chip in batches](#saturns-sound-chip-in-batches) | An option of the core, off |

## Saturn games at speed

2026-12-24. **On main, off, in no build:** `saturn_fast=1` in
[cores.sh](../tools/system/cores.sh) takes every change in its list `saturn_changes`. The first three are
from nuubOS, the waiting loop is ours and now the last. The largest cost of the game's own thread was copying: 14 to 36% of its time. The core
keeps the parts of a picture in one large image, wrote it straight into the GPU's memory,
and the driver read it back from there, which is slow memory without a cache.

| Patch | What changes |
| --- | --- |
| [atlas](../tools/system/saturn-nuub-atlas.patch) | The image stays in ordinary memory. Four textures take turns, so an upload doesn't wait for the GPU |
| [dirty bitmap](../tools/system/saturn-nuub-dirty-bitmap.patch) | A write to memory finds changed code by a bit, not a search |
| [idle](../tools/system/saturn-nuub-scsp-idle.patch) | The sound thread sleeps 50 microseconds at a time when it has caught up, and no longer keeps a whole core busy |
| [waiting loop](../tools/system/saturn-wait-loop.patch) (ours) | A loop that only waits for the other processor is counted instead of run when it reads a byte at an offset, [to the cycle](#a-waiting-loop-to-the-cycle) |

Measured on B from memory, build 19's RetroArch, the games playing their own openings,
the same emulated frames. Medians of three starts for Virtua Fighter 2 (its last 3,000
of 9,000 frames, the heavy part) and two for the others. Full speed is 60:

| Game | Speed before | Speed after | Game's thread, ms a frame | Sound thread, ms a frame |
| --- | ---: | ---: | --- | --- |
| Virtua Fighter 2 | 19.9 | 30.9 | 34.0 to 23.5 | 30.4 to 10.2 |
| Sega Rally | 24.1 | 35.1 | 41.8 to 29.4 | 40.2 to 7.6 |
| NiGHTS | 47.5 | 56.4 | 19.3 to 15.9 | 16.5 to 5.4 |

This table is without the waiting loop. In Sega Rally the second processor spends 56%
of all SH-2 cycles waiting for the first in one small loop. With the loop skipped,
measured on B, two starts each over 7,000 frames, means: Sega Rally 37.5 to 41.3 and
20.7 to 24.7 pictures drawn a second, its game thread 29.3 to 24.6 ms a picture.
Virtua Fighter 2 (50) and NiGHTS (57) stay the same. Dot's shorter code for the sound
chip's effects (branch `dot/saturn-dsp-review`, bdf19e77) was in the same runs and added
nothing (Rally 41.2), so it is not taken.

One patch at a time in Virtua Fighter 2: atlas 29.5, dirty bitmap 20.5, idle 19.9.
Our own [sound in batches](#saturns-sound-chip-in-batches) alone changed nothing (20.0),
and together with the three it was no faster (30.9) or slower (NiGHTS 53.8): it stays
off. Memory use is the same.

**Checked.** The core with all four passes its own check: eight generated programs, 0
of 960 frames differ between its sound threads, 0 after a resume, and older states load
(`check-saturn.py source`, on the host, nothing drawn). Against the core without them
only one patch at a time was compared, with
[equal states and frames](SATURN_UPSTREAM_REVIEW.md#independent-target-object-results-verified-arm64-qemu-user-only).
The pictures in the three games show no visible damage, also with the waiting loop.
Saved positions and save files go both ways between today's core and the one with
nuubOS's three patches: 24 of 24 starts on B, and all 12 save files come back unchanged.
What is owed before it is switched on: [the list below](#before-the-saturn-changes-go-on).

**Our translator (`sh2` in the list), measured on B** with the four before it in both. Build 19's RetroArch,
the first 7,000 pictures of each game's own opening, two rounds by turns, both within 2%:

| Game | Game's thread, ms a picture | Speed (full is 60) | Memory of the player, MB |
| --- | --- | --- | --- |
| Virtua Fighter 2 | 19.9 to 16.1 | its heavy end 31 to 38, the middle draws 60 instead of 27 pictures | 254 to 172 |
| Sega Rally | 24.5 to 20.9 | its heavy part 29 to 38, now 34 to 45 | 293 to 196 |
| NiGHTS | 15.9 to 13.5 | 52 to 59, now 60 nearly everywhere | 261 to 143 |

Translated code is now 2% of the thread in Sega Rally and 16 to 19% in the other two. The largest parts left are
the graphics driver (15 to 29%, [MESA_UPLOAD](MESA_UPLOAD.md)), copies (6 to 13%) and the sprites and tiles below.

What it does: it puts
[our own SH-2 translator](../tools/system/saturn-sh2.patch) into the core. After the three
patches about half of the game's thread is translated code of the console's two processors.
The core's translator copies a fixed piece of code for each instruction: registers come
from memory and go back, each memory access is a call, each block returns to C++ to find
the next one. Ours keeps all sixteen registers in processor registers, also from block to
block, reads and writes the work RAM directly, and jumps on by itself. What a block costs
the game, where a time slice ends and what a saved position holds stay the same to the bit.

[check-saturn-translator.py](../tools/cloud/check-saturn-translator.py) runs both side by
side in the emulator: random programs on both processors, all instructions covered, and the
whole console with its test program and a saved position. 240 runs with
109,000 translated blocks and four consoles: the same everywhere, emulated, no measure of speed.
Two faults of the core turned up. Its table for code in the cache was written past its end
when a game used an address above the cache's 32 KB: fixed in the patch. `mac.w` without
saturation loses the upper half of the sum: kept as it is, so that both give the same
results, and to be corrected in both at once.

**Tiles and sprites (`draw` in the list):**
[shorter code](../tools/system/saturn-draw.patch) for turning the console's tiles and sprites
into a picture's parts. In the recordings from B that is 18% of the game's thread in NiGHTS,
8% in Virtua Fighter 2 and, with backgrounds that scroll line by line, 11% in Sega Rally. The core asks the same questions for every
pixel; within one tile only the pixel's number changes, so ours asks once and turns eight or
sixteen numbers into colors at a time. What hangs on the single pixel stays with the core.
[check-saturn-drawing.py](../tools/cloud/check-saturn-drawing.py) compares both, byte by byte:
60,000 random tiles, bitmaps, sprites and scrolling maps, 0 different, and all three planted faults found
(emulated, no measure of speed). Saved positions don't hold any of it.

Measured on B on 2026-12-25 together with [the shorter upload in the graphics driver](MESA_UPLOAD.md), two rounds
of the same scenes, the translator and the four before it in both. Time of the game's own thread for one picture:

| Game | Old driver, old drawing | New driver, new drawing |
| --- | --- | --- |
| Sega Rally | 20.8 ms (47.3 pictures a second) | 14.8 ms (57.2) |
| Virtua Fighter 2 | 13.6 ms | 12.2 ms |
| NiGHTS | 13.0 ms | 11.4 ms |

### A waiting loop, to the cycle

2026-12-27. The core skips a loop that jumps to itself and writes nothing by giving away the rest of the time slice. Its
table takes `mov.b @(disp,Rm),R0` for a write, so Sega Rally's loop ran in full. The first version of our patch corrected the
table. A slice's length is seldom a whole number of rounds, so with it the second processor stood up to a few cycles away
from where running the loop leaves it. Measured on B, each build played twice: from the position at picture 1,200 on,
one byte of that processor and one of the console's own differed from build 20's core, and after going on from a position 15 of 18
memory sums did. Every picture was the same. The other changes of the list, tried one by one up to the waiting loop, changed nothing.

The patch now counts the rounds that still fit into the slice and what each costs, and ends the slice in the round and on the
cycle where running them ends it. It does so only when a round sets every register before it reads it, and only for work RAM and the
processor's own capture flag, which nobody else changes during its slice. `check-sh2.py` compares it with the same loop that the
translator doesn't know, for 17 lengths of a slice, five kinds of memory and both processors (emulated). The random programs
now contain such loops too. Owed: all games of the list below on B, against build 20's core, and Sega Rally's time.

### Twelve smaller changes

By Codex (branch `codex/saturn-speed`, 78b418e7c), checked again here and measured on B on 2026-12-27 with build 24:

| Where | Changes | What goes away |
| --- | --- | --- |
| The two SH-2s | `decode`, `block-bases`, `high`, `read` | A table filled by trial at each start, four pointers set again each time slice, a call for reads of low RAM and the uncached mirrors |
| Copies and timers | `scu-rest`, `transfer` | Three calls in a slice where nothing runs, and the route of each word through the memory table on its way to the video chips |
| Picture | `scroll`, `map01` | A scroll table only the software renderer reads, and the walk through scrolling cells one by one |
| Sound thread | `slots`, `dsp-run`, `effects`, `musashi-bus` | Five steps for a voice that is silent, empty steps of the effects, and a pointer call for each access of the sound processor |

Processor time of the game's own thread for a picture, two rounds in turn:

| Game | With the six older ones | With all eighteen |
| --- | ---: | ---: |
| NiGHTS | 16.8 ms | 12.1 ms |
| Virtua Fighter 2 | 17.4 ms | 13.9 ms |
| Sega Rally | 24.4 ms | 22.2 ms (38 to 44 pictures drawn a second) |

Four small games of our own and one check for each kind of change: [tools/a53/saturn](../tools/a53/saturn/README.md).
Eleven more of Codex's changes are not taken. Ten of them brought at most 0.2 ms more, and with them NiGHTS lost a thin
yellow line on its name screen. The eleventh brought nothing.

### Before the Saturn changes go on

The changes go on together or not at all. "Old" is the core of build 20.

| # | What has to pass | Games | Time on B | State |
| --- | --- | --- | --- | --- |
| 1 | Played exactly the same way, the console's memory is the same every 60 pictures and a whole position every 600, over 9,000 pictures: old translator against new | NiGHTS, Virtua Fighter 2, Sega Rally, Burning Rangers, Dragon Force, Guardian Heroes, Panzer Dragoon Saga (first disc), Panzer Dragoon Zwei, Radiant Silvergun, Vampire Savior, Virtua Cop | 12 min a game | **passed 12-27**: 165 sums and 150 pictures a game, 0 different |
| 2 | In the same runs, each tile, bitmap and sprite drawn by our code and by the core's: 0 different | the same | with 1 | **passed 12-27**: 70 million drawn both ways, 0 different |
| 3 | Positions at 1,800 and 5,400 pictures, made by either core, go on in both for 900 pictures with the same memory | the same | with 1 | **passed 12-27**: the positions are the same to the byte, 0 different after them |
| 4 | The same between build 20's core and the new one with all changes, so also across the waiting loop | all of 1 | 12 min a game | NiGHTS and Virtua Fighter 2 passed 12-27 with the first waiting loop, Sega Rally did not; all again with the exact one |
| 5 | Out of the game and in again through birdOS, three times each way between the two cores; the picture goes on where it was | the same three | 35 min | queued |
| 6 | The save file in the console's memory is the same to the byte after each run of 1, and opens in the other core | all | with 1 | **the same in all 11** (four of them never wrote to it) |
| 7 | 60,000 pictures (17 min) in one go: no standstill, memory use does not grow | NiGHTS | 20 min | queued |
| 8 | Pictures of old and new side by side, looked at one by one | all | none | not needed: 1 compares every 60th picture to the bit |
| 9 | Speed no lower than the old core in any game of 1, with the driver of the build it goes into | all | 5 min a game | after 1 |
| 10 | Somebody listens: music and effects in three games, two minutes each, and after going on from a position | three | 15 min | needs the owner |

A single difference in 1, 3 or 6 is a fault to find first, not a matter of taste.

**A game first has to repeat itself.** With the emulator as it is, no game does: Virtua Fighter 2 went another way from picture
960 on with the same emulator twice, and in NiGHTS and Sega Rally the saved positions differed. Two causes: memory the emulator never sets
(the picture chip's registers, for one), and the sound chip's own interrupt to the game, which a free running thread delivers a
little sooner or later. So for 1 to 4 both emulators begin with all their memory at zero, and the sound chip runs up to the
moment at each tick of the game's thread. With that, the old emulator played NiGHTS, Virtua Fighter 2 and Sega Rally twice with
0 of 165 sums and 0 of 150 pictures different. 5, 7 and 9 use the ordinary emulators.

## No fixed pauses

2026-12-28. Recorded on B, a game with a kept position stood still for 230 of the 1,020 ms to its first picture, in three
sleeps of the core: 100 ms before it resets the sound chip (whose thread doesn't run yet), 100 ms after it starts that thread,
33 ms before it loads a state. A state costs the 33 ms twice, because RetroArch asks for its size first, and a game that
changes the console's clock pays the 100 ms again. The sleeps were there so that the thread had surely come to rest.

[saturn-start.patch](../tools/system/saturn-start.patch) asks the thread instead. It is at rest when it has done every cycle that
was counted, and the core had a counter for that which nobody read. `check-saturn.py` looks at the chip twice while it should
rest, through a reset and a load, at 60 and at 50 pictures a second: it never moves, and nobody asks for more than 20
microseconds at a time. With the sleeps it did move in a few of 60 looks, so a state could hold a chip in the middle of a step.

On C with build 33, ten openings each by turns, everything in memory, the same kept position (four builds made alike, ms, middle and worst):

| | Today | No pauses | The faster Saturn, off | Both |
| --- | ---: | ---: | ---: | ---: |
| First picture | 1,028, 1,064 | 788, 803 | 747, 756 | 508, 556 |
| First sound | 517 | 422 | 400 | 305 |
| Game gone, its position written | 864 | 811 | 856 | 790 |

The position opens in all four, whichever wrote it. A second game went from 893 to 669, and a start without a position from
5,177 to 4,994. Two minutes of play are the same with and without the pauses.

What still fills the 788: from 575 to 775 the core's thread copies its image of textures between buffers of the GPU, each time a
part no longer fits. `atlas` keeps that image in ordinary memory, so this goes away with `saturn_fast`. Another 35 ms fill a table
of the translator, for which [decode](../tools/system/saturn-decode.patch) has a quicker way, also behind that switch. The rest is mostly the kernel.

## Sound at 50 Hz

2026-12-28. European games show 50 pictures a second, and their sound output takes 882 samples for each. The thread of the sound
chip always stopped after 735, a sixtieth of a second. So each picture ended with 3.3 ms of silence, fifty times a
second, and the music ran at five sixths of its speed. [saturn-pal.patch](../tools/system/saturn-pal.patch) lets the chip run as many
samples as the output takes. That is also a fifth more work for its thread in these games.

Host, a program that plays all the time, 120 pictures at 50 Hz: a hole in all 120 before, in none after, and today's thread and the
batches agree on every sum. At 60 Hz every sum stays the same. `check-saturn.py` now asks for all of that. Positions open both ways.

## Saturn's sound chip in batches

2026-12-22. **In the core, off by default.** [saturn-sound.patch](../tools/system/saturn-sound.patch)
adds the core option `yabasanshiro_sound_thread`: `follow` is today's path, `batch`
the new one. It takes effect when a game starts. Everything here ran on the host with
generated programs. No unit and no commercial game has run it.

**Today.** The main thread runs both SH-2s and the drawing. The sound chip and its
68000 run in a thread of their own, which spins until the main thread has moved on
([why that costs a core](SCHEDULING.md#work-that-spins)). When the SH-2s read a sound
register they get whatever the thread has reached by then, so two runs of one game
never match exactly.

**In batches.** The thread sleeps until 32 samples are due (about 16 wakeups a frame)
or the frame ends. Whatever depends on the chip's state first brings it up to the
current time:

| Who touches the chip | What happens |
| --- | --- |
| An SH-2 or its DMA reads or writes a sound register or sound RAM | The chip runs up to now, in the game's thread or by waiting for the thread that is on it |
| Sound off, sound on, reset, a save or a load | Same |
| The 68000, the chip's timers and its interrupts to the 68000 | Nothing: they live inside the batch and keep their exact sample |
| The end of a frame | The thread finishes the frame's samples and hands them over, as today |
| The game turned on the chip's interrupt to the SH-2s | The thread follows without a pause, as today, for as long as it is on. The interrupt can't be foreseen, so a batch would deliver it late |

The thread also no longer binds itself to CPU 3: waking up there would put it on top
of whatever took that core meanwhile.

**The same sound.** The control is today's code with the SH-2s held until the chip has
caught up, because today's free run doesn't repeat. Samples, sound RAM, registers,
timers and interrupts were compared after every frame.

| Case | Frames | Different |
| --- | --- | --- |
| Eight kinds of generated program, three seeds each | 7200 | 0 |
| 50 Hz, and a reset in mid-game | 500 | 0 |
| The AArch64 core in qemu-user, a shorter run of the same | all | 0 |
| `follow` against the unpatched core | 180 | 0 |
| Save states | Byte for byte the same on both paths, and each continues the other's | 0 |

The thread sanitizer reports no race in batches and 87 in five frames of today's thread.

**Work per frame on the host**, with a game slowed to about 5.5 ms a frame:

| Program | Thread today | In batches | Sleeps a frame, today and in batches |
| --- | --- | --- | --- |
| Quiet, the chip plays by itself | 5.6 to 6.4 ms | 1.5 ms | 1 and 15.6 |
| Streams sound from the SH-2s | same | 0.4 to 0.5 ms | 1 and 12.3 |
| Everything at once | same | 0.5 to 0.6 ms | 1 and 16.4 |
| The interrupt to the SH-2s is on | 5.2 to 5.3 ms | 5.2 to 5.3 ms | It never sleeps, no gain |

The game's own thread took no longer in any of them. A game starts about 0.2 s sooner
and a save state is about 35 ms shorter, because fixed sleeps are gone.

**Rerun.** `python3 tools/system/check-saturn.py source DIR` with the patched source
(21 s). The recipe runs the same check on the objects it just built, so on the Mac's
AArch64 builder it also covers that processor's memory order, which qemu doesn't.

Its save states used to differ from the game that made them. That is fixed in the
[next section](#saturn-save-states).

**Needs a unit.** B18 in HANDHELD_CHECKS.

## Saturn save states

2026-12-22. **Fixed in the core, on for everyone.** [saturn-state.patch](../tools/system/saturn-state.patch).
A resume point on the unpatched core opened, but in a new session the game never went
on as it had been: every frame after it differed. The state left out:

- all registers of the 68000 that plays the music, and how far into the frame the
  sound chip was;
- the CD music already read, up to two seconds;
- the disc drive's timing, its half-read sector and its link to a transfer under way.
  A game saved during a transfer would follow an empty pointer in a new session
  (from the source, not seen in a game);
- interrupts waiting for the SH-2s. The recompiler counted them as zero;
- the SH-2s' watchdog timers and leftover cycles, the interlace field, and smaller
  clocks.

They go in one new chunk at the end. **Older states still load**, and go on as they
did before: what they never held can't come back. The unpatched core loads new states
too, so the state number stays 1. A state grows from 4.85 to 5.22 MB before packing,
nearly all of it the CD music. Music already played is written as zeros.

The recompiler also charged a game for reading ahead when it compiled a block. After a
load every block is compiled anew, so the game lost cycles. Compiling is now free.

**Host.** Eight generated programs, each saved and opened in a new session and in the
middle of a running one: 0 of 480 frames differ in sound, sound chip, memory, registers
and clocks. The AArch64 core with its recompiler gives the same in qemu-user. Also equal:
50 Hz, and states crossing between `follow` and `batch`. The check runs after every
build of the core.

**Not covered.** What the GPU has drawn, so the first picture after a resume can be off
as before. The check doesn't draw. No unit and no commercial game has run it: B18.
