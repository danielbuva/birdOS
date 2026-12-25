# DSperate for Nintendo DS

A review of and plan for [DSperate](https://github.com/beebono/DSperate) v4.6.0
(`6e87946d`, 2026-12-13) as an open replacement for DraStic. **Proposal.**
Nothing here is in a build or on a unit. No build carries DraStic any more:
[a person adds their own copy](#adding-your-own-drastic).
The [first partial numbers on B](#first-numbers-on-b) have it slower than DraStic.

Labels: **source** was read, **emulated** ran under QEMU on a cloud machine
(times there are not device times), **model** is arithmetic.

## What it is

- GPL-3.0, source-built, no BIOS or firmware files needed (it has FreeBIOS and
  makes its own firmware). It can use real dumps.
- ARM to AArch64 recompiler, NEON 2D, software 3D on three workers. An optional
  GPU 3D path needs Vulkan, which birdOS doesn't build, or OpenGL ES 3.1. The
  ES path was tuned on the RG35XX SP's Mali-G31 with the vendor driver.
  Panfrost is untested (source).
- It reads and keeps DraStic's `.dsv` game saves. DraStic save states can't be
  loaded. The state names differ (`game_0.dss`, `KEY.0.dss`), so neither
  overwrites the other's (source).
- Built here with GCC 13.3 against Ubuntu's SDL2: 6.2 MB stripped, 2.9 MB as
  xz. All 44 upstream tests pass (emulated; `input` needs its default LTO
  build to link).

## Where it already fits

| Part | DSperate (source) | birdOS |
| --- | --- | --- |
| Screen | Its own KMS page flips, three buffers, no compositor | Our kernel has the CMA heap it allocates from. The launch owner would treat it like RetroArch, not a kiosk game |
| Threads | One role per core, CPU 0 for sound and drivers, real-time priority 5 | Device interrupts are on CPU 0. PipeWire's 83 and 88 stay above it |
| Saves | Temporary file, fsync, rename, folder fsync | Same contract as [ours](DATA_V1.md#standalone-ds) |
| Frame skip | Off by default | DraStic defaults to skipping |

## What birdOS should change

1. **Save off the game thread.** One second after a game stops writing, the
   save is written and synced between two frames, so the game stands still for
   as long as the card takes. [save-writer.patch](../tools/dsperate/save-writer.patch)
   hands a copy to a thread on CPU 0. Leaving, loading a state and restarting
   still wait for it, and a failed write is reported and tried again. Emulated,
   900 frames, six saves, 60 ms added to each fsync: 582 ms lost before, 17 ms
   after (one start-up frame), same save bytes. The stall on our cards is not
   measured. The test cartridge is [save-test.nds.gz](../tools/dsperate/save-test.nds.gz),
   our own, built from save-test.c.
2. **Match the screen's rate.** A DS runs at 59.8261 Hz and the panel at
   60.0006. At the DS's own rate one picture is shown twice every 5.7 s
   (model). Start with `limiter = 60`: 0.29% fast, in step with today's panel,
   no screen switch, and what [DraStic already does](#the-screens-rate). The
   exact rate waits for a way to change it [without turning the panel
   off](DISPLAY_REFRESH_PROPOSAL.md#switching-with-the-panel-on-h700-retimepatch).
3. **Start each frame from the refresh.** Read the buttons and emulate so the
   picture is ready just before the refresh. A finished picture now waits 0 to
   16.7 ms, about 8 on average (model). The slack has to come from B's worst
   frame time. This works at 60 Hz too, so it doesn't wait for item 2.
4. **Leave behind the menu.** Exit writes the save, then closes. Give the last
   save to the [save queue](RETURN_PATH.md) and return at once.
5. **Build only our device.** Drop the Wayland, fbdev, Vulkan and other-board
   paths. Decide on achievements, network play and DSi. `DSPERATE_LITE` is too
   blunt: it also drops save states.

## Build notes

- Upstream's compiler profiles match exact compilers: GCC 10.5, 12.4, 13.3 and
  15.1. Our SDK is 14.4, so a birdOS build gets **none** until we train one
  with `tools/pgo_refresh.sh`. Configuring with `DSPERATE_PGO=use` stops on the
  mismatch.
- Upstream builds for generic AArch64 and measures on a Cortex-A55. The test
  below includes a Cortex-A53 build that reuses the counts.
- The built-in analog stick codes for about 70 games come from a source
  with no licence. Leave `cheat/analog_db` out.

## The other DS emulators

Read on 2026-12-25. None of them was run here.

| Emulator | On our chip | License and origin | Verdict |
| --- | --- | --- | --- |
| [DSperate](https://github.com/beebono/DSperate) | [Numbers on B](#first-numbers-on-b); upstream measures on the RG35XX SP (same chip) | GPL-3.0, written from a study of DraStic's binary ([origin](#open-risks)) | The one open candidate. v4.6.0 is still its newest commit. spruceOS 4.4.0 ships it for H700 handhelds |
| [melonDS as nuubOS patches it](https://github.com/baf93/nuubOS/blob/7be237d/docs/dev/emulation.md) | RG CubeXX, Mario Kart DS race: 50 to 55 frames a second, 60 with automatic frame skip. A Pokémon Black 2 town: about 48 with frame skip off | GPL-3.0, melonDS 0.9.3 as a RetroArch core with 27 patches | Behind: DraStic and DSperate hold this kind of game without skipping on our numbers |
| melonDS upstream (1.1), WatermelonDS | Not measured. WatermelonDS is Android only | GPL-3.0 | No reason to test before the patched one |
| [SeedlessDS](https://github.com/SapphireRhodonite/SeedlessDS-Core) | Android only | Core "reconstructed from DraStic r2.6.0.4a", no license chosen for it | Cannot use |
| [SuperDrastic](https://github.com/JorreFog/SuperDrastic) | Not single-screen yet | MIT library beside the closed Linux DraStic | Not an emulator. Its ideas (DraStic drawing straight into screen buffers, a steady sound pump) apply if DraStic stays |
| DraStic's own source | | Closed. Exophase said they wanted to release it ([2025 report](https://www.androidpolice.com/drastic-ds-emulator-removed-from-play-store/)); not done | Nothing to build on |

Saves: DSperate keeps DraStic's `.dsv`. melonDS cores write raw `.sav`, which is
a `.dsv` without its 122-byte footer, so a move needs a converter both ways and
save states do not carry. Delay from button to picture, start and exit time and
memory are measured for none of them on birdOS; [Test on B](#test-on-b) is for that.

nuubOS's melonDS gained most from a trained compiler profile (26 to 31 frames a
second with link-time optimization), then from threading and geometry intake.
Ideas to check in DSperate, none taken yet:

- **Fast memory for the DTCM,** where most games keep their stack. melonDS missed it
  and lost about 41,000 slow accesses a frame. Count DSperate's slow accesses in one race.
- **The emulation thread at real-time priority** saved about 1 ms a frame there.
  DSperate asks for it by default (`realtime = rr`); check that it gets it.

## What melonDS would take to hold 60

Read on 2026-12-25 from [nuubOS's notes](https://github.com/baf93/nuubOS/blob/7be237d/docs/dev/emulation.md);
nothing run here. Their numbers are from an RG CubeXX (same chip, 1416 MHz).

| Change | What they measured |
| --- | --- |
| 3D on three workers, one worker per 2D engine (0002, 0012, 0014, 0018) | Mario Kart DS race 36 to 49 frames a second; the largest step |
| Link-time and profile-guided build | 26.0 to 31.4, before any patch |
| Geometry intake and early rejection (0009, 0025 to 0027) | New Super Mario Bros. menu 37.3 to 42.6; a Pokémon Black 2 town 41.5 to 50.2 |
| Automatic frame skip (0001, 0024) | Hides the rest: a steady 60 in the games they list |
| Real-time emulation thread (0019) | 18.5 to 17.4 ms a frame |
| DTCM in fast memory (0008), a real upstream bug | 41,000 slow accesses a frame gone |
| Also worth having | Two crash fixes (0010, 0017) |

With all of it, Mario Kart DS holds 50 to 55 without skipping and the Black 2 town
48 to 50. The limit is one thread that runs both DS CPUs and the geometry: about
18.7 ms of work in the town against 16.7. A steady 60 with no skipped frames needs
that thread 15 to 25% cheaper (our estimate, with margin for worst frames). What is
left there is large work: running the DS's second CPU as a high-level replacement
(about 3 of 20 ms, risks some games), better recompiled code (their block linking
guess is 2%), and our own shorter video output. We would not promise 60 without skip.

- **melonDS 1.1** does not change this. Since 0.9.5 upstream added a compute-shader 3D
  renderer and, after 1.1, an OpenGL 2D renderer, both for desktop graphics. We saw no
  CPU speed work for this class of chip. The patches are against the older libretro
  core, so moving to 1.x would mean porting them.
- **Against DSperate:** DSperate was built with the threaded drawing and fast memory
  that the patches add. Its time per stage on our chip is not measured yet, and the
  two have not run the same scene.
- **Accuracy:** nuubOS's default "fast" mode gives up exact timing. As a reference for
  correct pictures, use upstream melonDS.

## Matching DraStic

At equal settings on B, DSperate needs [about 2.1 times DraStic's time as downloaded, and 1.4 to 1.6 times with our patches](#second-numbers-on-b)
a frame in Mario Kart DS from power-on. Upstream's commits give 10.0 ms median for
that game's attract mode on an RG35XX SP, and 15.6 ms for Guitar Hero: On Tour,
which leaves little of the 16.7. Where a heavy game's time goes on the A53 is not
measured yet: `dsperate-stages` and `DS_PROFILE` answer it.

Estimates, not measurements, in the order to try:

| Change | Guess at the gain | Work |
| --- | --- | --- |
| Compiler profile trained with our SDK on this chip | 5 to 15% of frame time | About a day with `tools/pgo_refresh.sh` and a unit |
| Emulation-thread hot paths (recompiler, memory, geometry) for the A53, after the stage timing | 5 to 15%, uncertain | Weeks |
| Scale both screens with display planes instead of the CPU or GPU | Little on the emulation thread; frees a core's time and may cut delay | Days |
| GPU 3D | Little: upstream saw 10.0 to 9.5 ms with the vendor driver, and worse in display-capture games. Panfrost untested | Skip |
| Start each frame from the refresh | No speed. Up to about 8 ms less delay on average | Days |

Even at their top end, the first two together do not come near halving DSperate's
time. Holding every frame under 16.7 ms is the realistic target; matching DraStic's
average is not to be counted on without much deeper work.

### Our speed patches

dani asked for this work on 2026-12-25: DraStic is the baseline to beat. The
patches are upstream-licensed (GPL-3.0), in no birdOS build, and only
`dsperate-fast` and `dsperate-fast-stages` of [build.sh](../tools/dsperate/build.sh)
have them, applied in this order.

| Patch | What it replaces | Checked (emulated) |
| --- | --- | --- |
| [short-memory](../tools/dsperate/short-memory.patch) | How translated code reads and writes game memory (`translate.cpp`, `fastmem.*`): about 8 instructions become 1 to 3 | 15,000 random programs against the exact interpreter with registers, flags, memory and time compared; three planted faults were caught |
| [calls-and-constants](../tools/dsperate/calls-and-constants.patch) | How translated code leaves a subroutine (stubs, `runtime.cpp`), and loads from the code's own constant pool | 9,400 random call trees between ARM and Thumb code, with shared slots and returns to a changed address, and tests that rewrite a constant; five planted faults were caught |
| [headless-layout](../tools/dsperate/headless-layout.patch) | Nothing: `DS_LAYOUT=1` and `DS_RT=5` give the screenless test program the thread places and priority of the real one | |
| [geometry-thread](../tools/dsperate/geometry-thread.patch) | Who runs the 3D commands (`gpu3d.*`): a thread works ahead while the game goes on | 50 random 3D scenes with and without it, every read, polygon and picture compared; clean under ThreadSanitizer |
| [sound-blocks](../tools/dsperate/sound-blocks.patch) | The sound mixer's order of work (`spu.*`): up to 16 samples of one channel at once | 900 random runs against sample by sample, with echoes through captures; three planted faults were caught |
| [background-rows](../tools/dsperate/background-rows.patch), by the optimizer thread | Turned 2D backgrounds dot by dot (`engine2d.cpp`, kernels) | 1.89 million random rows against the old loop |
| [polygon-lines](../tools/dsperate/polygon-lines.patch), by the optimizer thread | Every bin reading every polygon for its first and last line (`render3d.*`) | Same order by design |
| [press-to-picture](../tools/dsperate/press-to-picture.patch) | Where a picture ends for the program around the core (`nds.*`, `gpu.*`, `main.cpp`): at the VBlank instead of line 0. `emu.frame_end = line0` is upstream's way | A [test cartridge](../tools/dsperate/key-test.c) that turns white on a press, in the core and in the real program: the picture of the press itself instead of the one after. Pictures, sound and saved states are the same |
| [panel-pace](../tools/dsperate/panel-pace.patch) | When a picture is flipped and the next one started (`display_drm.*`, `main.cpp`), with `emu.pacing = panel`: [bird-pace.h](../tools/system/bird-pace.h) from our RetroArch | On a panel made of a thread (its `panel_pace_test.cpp`): no picture lost, none late |
| [line-layers](../tools/dsperate/line-layers.patch) | One pass over the line for each 2D layer becomes one pass for all (`engine2d.cpp`, kernels), with the colour tables read four dots abreast and two lists asked for before they are needed. Also: memory for translated code is fetched a step ahead by a helper (`runtime.cpp`), and the console's square root uses the processor's | 600 random stacks of up to 8 layers with windows, 1.8 million roots, against the old ways |
| [frame-end](../tools/dsperate/frame-end.patch) | Nothing at first: `emu.frame_end = auto` goes back to upstream's end of a picture while a game needs every millisecond | Made-up runs of slow and fast pictures, and the real program held up on purpose |
| [crossed-edges](../tools/dsperate/crossed-edges.patch), by the optimizer thread | A fault of upstream's own (`render3d.cpp`): with edge marking on, a thread that draws two bins in a row walked the lines they share twice, and a crossed or concave polygon could go on from the wrong corner. A picture in a few hundred of our random scenes, differing from run to run. Brings `render3d_scenes`, random 3D scenes with one checksum a picture | 960 pictures the same in one piece, in eight bins by one drawer and in eight by fresh ones. Before, at least 5 differed |
| [spans](../tools/dsperate/spans.patch), by the optimizer thread | The inner loops of 3D drawing (`render3d.cpp`, `kernels_neon.cpp`): perspective, depth test and attributes eight dots at a time, a short way for eight opaque dots, texels asked for ahead, and the lines beside a bin drawn only when edge marking needs them | The same 960 pictures, 575 million perspective factors against exact division; five planted faults were caught |
| [span-setup](../tools/dsperate/span-setup.patch), by the optimizer thread | What is worked out for each line of a polygon before its dots (`render3d.cpp`, `kernels_neon.cpp`): the ends' colour, texture place and W in one step instead of twelve, depth without a loop, depth along a line stepped instead of multiplied, and the depth test of a line's last dots in the same loop | The same 960 pictures; three planted faults were caught |
| [geometry-late](../tools/dsperate/geometry-late.patch) | Who waits for the 3D commands (`gpu3d.*`): the end of a picture (VBlank) and the start of the 3D drawing at line 215 waited for the last of them. Now the registers are copied and the game goes on; the geometry thread settles which list is drawn and starts the drawing itself. Needed at line 0 at the latest. Also a fault of upstream's: a crash when a game shows 3D within its very first picture | 160 random 3D scenes with and without it, also with registers written, results read and commands half sent between the VBlank and line 215; four of six planted faults are caught (the other two change nothing the scenes show); no new report under ThreadSanitizer |
| [io-short](../tools/dsperate/io-short.patch) | The way from translated code to a register of the console (`runtime.cpp`, `io.cpp`), about 5,000 times a picture in Mario Kart: the 3D command port first, then one switch, instead of the page table and up to four calls | 480,000 random accesses by both processors against the long way |
| [sound-runs](../tools/dsperate/sound-runs.patch) | Sound mixing (`spu.cpp`) once more, 0.6 to 0.9 ms of every picture on B: a channel's next samples decoded in one go, each written from where it is first heard, all channels added up in one pass. With an echo (the game records its own sound and plays it back) blocks had ended at every eighth sample; they go on when the player is ahead of the recorder | 1,400 random runs against sample by sample, with players started anywhere behind a recorder; five planted faults caught; clean with address checks. The A53 estimate: 1,126 to 529 cycles a sample with an echo, 745 to 440 without. On B (slot8, mean of two or three runs), ms a picture: Pokemon Black 2 4.73 to 4.43, Chrono Trigger 3.51 to 3.45, Mario Kart 6.71 to 6.67, which is within the spread |
| [start-fast](../tools/dsperate/start-fast.patch) | How long a game's empty beginning takes (`main.cpp`, `gpu.*`, `spu.*`): while a game shows one colour on both screens and plays nothing, its pictures run as fast as they can, 900 at the most. A picture, a sound or a press ends it. `emu.start_fast = false` turns it off. [start.py](../tools/dsperate/start.py) measures any program from its start to its first pictures on the panel | On B, from the start of the program to the first real picture, three starts each: Mario Kart 0.87 to 0.88 s against 1.83 to 1.85 without it, Chrono Trigger 0.67 to 0.70 against 1.28 |
| [overflow-once](../tools/dsperate/overflow-once.patch) | A fault of our geometry thread: a full polygon or vertex memory could be reported to the game a picture late, or again after the game had cleared it | 180 random 3D scenes with 1,700 reads of that bit, 140 of them after an overflow; five planted faults were caught |
| [first-state](../tools/dsperate/first-state.patch) | When DSperate reads the 256 places of a ROM by which it tells games with one code apart (`rom_print.h`). Upstream reads them through the ROM's mapping on the game's thread, at the first saved position, at the first leaving and at each start of a game with positions: B stood still for 1.4 s. Now a thread reads them four seconds into the game, and a list line names the file, so an unchanged file is not read again | The real program, emulated: same value as upstream's, 0 reads at a second start, a changed game still gets its own positions, upstream reads the list. Not timed on B yet |
| [in-step](../tools/dsperate/in-step.patch) | Three things around a clock that runs at the panel's rate (`display_drm.*`, `main.cpp`, `audio.cpp`). After one stall every later picture waited behind the one before, for good: a clock in step never takes that back. The panel's own pace is now also used with `limiter = 60` and starts without a picture in reserve. Sound starts at its full depth instead of from empty | The model panel with one stall: 34.6 ms from the buttons to the flip before, 17.2 by the clock and 8.2 by the panel after. On B, started by birdOS in Pokemon Black 2: buttons to flip 12.95 ms by the panel (11.75 in the longest part) against 17.24 by the clock, and 28 to 34 in the first start. The three dry spots of that run came from [the queue's size](../tools/dsperate/sound-queue.patch) |
| [bursts](../tools/dsperate/bursts.patch) | A new scene's code (`runtime.cpp`, `interp.cpp`). One picture of Mario Kart DS took 30.2 ms on B, 23.1 of them translating a thousand blocks and more, most of which run a few times. After 96 blocks in a picture a new block is now interpreted for its first four passes, by itself, and the next picture begins again. Takes the place of upstream's rule for a runaway CPU, which began at 2,048. `DS_JIT_BURST=blocks,passes` sets it, 0 blocks is never | 200 random programs in each of four kinds, with interpreted and translated passes mixed at four settings, agree with the exact interpreter; a planted fault is caught; two test cartridges and the six [programs](../tools/dsperate/programs/README.md) give the same pictures and sound with it forced and off. The two numbers are a guess until B has tried six settings |
| [translate-less](../tools/dsperate/translate-less.patch) | Translating a block (`a64/translate.cpp`): the cold section is patched in its scratch and copied once, not patched after the copy, and the list of its memory sites keeps its room instead of growing from nothing in every block | Real compiled code, 2,033 blocks: the same bytes come out. 17,860 to 15,900 cycles a block by the A53 estimate. Not measured on a handheld |
| [sound-queue](../tools/dsperate/sound-queue.patch) | Sound's way out through SDL (`audio.cpp`). The device took 2,048 samples at once (42.7 ms, 2.55 pictures) while the automatic target shrank step by step to 26 ms: one late picture was a gap, and every gap made it grow only to shrink again. Now 1,024 at once, a target that stays above that plus one picture, and never again below what has run dry. By [the table of buffers](AUDIO_SESSION.md#every-buffer-on-the-way) a sound should leave about 40 ms sooner | Emulated against a device that takes exactly 48,000 a second, 6,400 pictures each: the least in the queue was 1.18 pictures, 0.34 before. B owes the count over 30 minutes. The sound process wakes 188 times a second instead of 94 |
| [save-shared](../tools/dsperate/save-shared.patch) | What happens to a save that DraStic uses too (`save_mark.h`, `main.cpp`). A position kept on leaving ends with a mark of the save file's content; if the file changed since, the game starts from its save and the position is put aside, one deep. With `emu.keep_first_save = true` the save is copied to `NAME.dsv.first` before DSperate first writes it, once. Also: power lost between the two renames of a write left no save under its name; it is put back at the next start | `test_save_mark`, and the real program with our save cartridge and a made-up DraStic save (emulated): play, go on from the position, a save by "DraStic" in between, a kill right after a save. Not tried with DraStic itself yet |
| [birdos](../tools/dsperate/birdos.patch) | Nothing of the emulation. `--defaults FILE` and `--default KEY=VALUE` are settings under the player's own file, so an update reaches everything the player left alone. Built with `DSPERATE_BIRDOS`: the volume bar, and birdOS's menu inside the game | [test-dsperate-host.py](../kernel/rocknix/tests/test-dsperate-host.py) (what is said, rows, picks, power off, no plane), and the bar in the real program's pictures (emulated) |

Tried and dropped: letting a read of DISP3DCNT go on without waiting for the 3D commands (a7cfe508).
Mario Kart's waiting reads fell from 5,642 to 912, but a picture took 6.73 ms instead of 6.61 in all three
rounds, and Chrono Trigger and Pokemon Black 2 gained nothing (B, slot9). The game then ran into the same wait a little later.

Tried and dropped: keeping decoded textures as finished dots (860a5028). Identical pictures, but
no game got faster on B: Mario Kart 6.70, Chrono Trigger 3.46, Pokemon Black 2 4.50 ms.

Measured on B (2026-12-25, 1416 MHz, pictures 1,800 to 3,600 from power-on, no screen,
threads on fixed cores, mean time a picture; every picture and the sound were
identical over 3,600 pictures in all three games):

| | Upstream | + short-memory | + calls-and-constants |
| --- | --- | --- | --- |
| Mario Kart DS (4 runs) | 10.36 ms | 9.52 | 9.17 (11.5% less) |
| Chrono Trigger (2) | 4.02 | 3.67 | 3.68 (9%) |
| Pokemon Black 2 (2) | 5.37 | 5.08 | 5.00 (7%) |

With everything up to press-to-picture (2 rounds, all pictures and sound identical again):

| | Upstream | All patches | All, ending at the VBlank |
| --- | --- | --- | --- |
| Mario Kart DS | 10.32 ms | 8.01 (22% less) | 9.47 |
| Chrono Trigger | 4.05 | 3.66 (10%) | 3.92 |
| Pokemon Black 2 | 5.38 | 5.11 (5%) | 5.50 |

Mario Kart's slowest twentieth goes from 13.6 to 10.2 ms. Ending at the VBlank costs time
because the drawing threads finish while the game's thread has nothing to do; it is paid
for with a picture less of delay. 3D spans are now 46% of all work, 2D backgrounds a third
of what they were.

With everything up to io-short (2 or 3 rounds, all pictures and sound identical again):

| | Up to polygon-lines | Up to io-short | The same, ending at the VBlank |
| --- | --- | --- | --- |
| Mario Kart DS | 7.91 ms | 6.71 (35% less than upstream) | 8.16 |
| Chrono Trigger | 3.57 | 3.52 | 3.74 |
| Pokemon Black 2 | 4.98 | 4.73 | 4.87 |

geometry-late gives 0.87 ms of that in Mario Kart. What then holds a picture up is the game's
own thread, no longer the 3D drawing: 59% of it is DSperate's code, 37% the translated game.

Press to picture on B's own screen, from the pad's A to the buffer the panel shows, with the
[test cartridge](../tools/dsperate/key-test.c), 60 presses each. All pictures reached the
panel. DraStic is still to be measured the same way.

| | Mean | Slowest tenth |
| --- | --- | --- |
| Upstream | 50.0 ms | 57.8 |
| The flip as soon as a picture is ready | 37.8 | 46.0 |
| Pictures ending at the VBlank as well | 23.3 | 30.9 |
| The same, paced by the panel | 29.2 | 35.1 |

For DraStic's side see the measured baseline below: its own benchmark numbers cover other
pictures than ours, and 5.1 to 5.75 ms is the fair figure for these. The geometry thread takes
pictures 0 to 3,600 from 9.22 to 8.29 ms. Fixed cores alone, against threads left to the
system, took upstream from 12.1 to 10.6 ms. Compiled with `-O2` instead of `-O3` most of the
gain is lost. Memory in 64 KB pieces changes nothing here.

The first version crashed on B: a list of fault places had room for 4 and a transfer of
9 to 15 registers wrote 8. Emulated runs had not shown it, so
[check-translator.sh](../tools/dsperate/check-translator.sh) now runs the same random
programs with bounds checks inside the translator.

How short-memory works: the address space reserved for the game is four times
as large, so one rotate finds both an unaligned address and one outside memory by a
page fault. A block keeps the real addresses of up to three base registers, so
loads near them need one instruction. A block's time is added up while
translating and paid at its exits; only the slow path settles it on the spot.
Exact timing, SWP and the user-bank forms of LDM and STM keep upstream's code.

How calls work: a guest call notes the host address after it in a slot named by the
guest's stack pointer (64 slots a processor) and calls the target with `bl`. A return with the
same stack pointer to the same address goes back with `ret`, which the Cortex-A53
predicts. Before, every return searched a 512 KB table and ended in a jump the
processor could hardly predict. The address is compared, so a slot another call took
costs the old search, never a wrong jump. A constant is built in only from a page the block
is in already, the block watches it like its own code, and a block that keeps being
written to stops doing it.

**From a press to the picture.** Upstream reads the buttons at line 0, runs 263 lines
and shows the picture. Games read them in the VBlank handler, at line 192, when that
picture is already drawn, so a press shows in the picture after it. With our change the
program stops at line 192, shows the picture, waits, reads the buttons, and goes on into the
handler. That is one picture (16.7 ms) sooner for nothing but doing the same work in
another order. A second fault cost up to one more refresh: a finished picture was put
behind a flip that had long happened. On the model panel, from reading the buttons to
the flip:

| Work a picture | Upstream | Finished pictures go out at once | Paced by the panel |
| --- | --- | --- | --- |
| 4 ms | 22.3 ms | 12.3 | 6.7 |
| 9 ms | 25.0 | 16.9 | 11.6 |
| 6 ms, 13 every 40th | 24.9 | 19.9 | 14.8 |
| 15 ms | 25.0 | 23.8 | 18.1 |

Upstream's column needs the 16.7 ms on top. B's real screen is still to be timed.

How the geometry thread works: DSperate already logs the 3D commands and runs them when
the picture ends or the game asks. Now a thread runs them from the same log as
they come in. When the game needs the result, the main thread takes over what is
left, so it waits for one command at most and never for a sleeping thread. Reading
the status register no longer runs the log: its stack positions are counted from the
commands. An earlier upstream thread was removed because it made the slowest pictures
slower: it waited for the other thread and took a core from the drawing.

These are our own design, from DSperate's source and measurements. Two of upstream's
technique documents, which describe a decompiled DraStic, were read before that was
clear; nothing here is taken from them, and none of them is read any more.

## Open risks

- **Origin.** The author calls it clean-room. It is not in the usual sense:
  the [method notes](https://github.com/beebono/DSperate/blob/main/docs/techniques/00-method-and-measurements.md)
  describe decompiling DraStic with Ghidra, and the same person wrote the code,
  with commits that say a kernel "takes DraStic's shape". No copied code or data
  was found ([check](#the-copy-check)). The "approval" the notes cite is, in the
  license file DraStic's package carries, a 2017 forum reply by Exophase letting
  RetroPie keep installing the Raspberry Pi beta. It says nothing about taking
  the program apart. birdOS's own shipping of DraStic cites that same thread.
  dani should know both before either ships. This is not legal advice.
- **Author.** Nearly all commits are one person's, written largely with AI
  tools, several releases a month. Pin a commit and rerun our checks per update.
- **Accuracy.** Its default CPU timing is `fast`, not `exact`.

### The copy check

Run on 2026-12-25: the pinned AArch64 DraStic (unstripped, 274,840 instructions)
against the `a53-noprofile` DSperate build, comparing instructions with register
numbers and constants removed.

- No sequence of 16 instructions is shared. At 10, there are 39, all in CRC-32 code.
  Against a small SDL build there are 6, against libc and libstdc++ none.
- Identical data blocks of 64 bytes or more: the standard CRC-32 and ADPCM tables only.

It would see copied assembly or copied tables. It cannot see C written after reading
decompiled code, which is the way the notes describe, so it narrows the question and
does not settle it.

## Adding your own DraStic

dani, 2026-12-25: DraStic's author did not answer, so no build or image carries
any file of it. A person can add their own. On main for the build after 20, on
no unit, host-tested.

**Where.** The folder `DraStic` on BIRD-DATA, next to `ROMS`. An update never
touches it, and nothing of it is ever written.

**What it must hold,** as the program's own package has it: `drastic`,
`system/drastic_bios_arm7.bin`, `system/drastic_bios_arm9.bin`,
`drastic_logo_0.raw`, `drastic_logo_1.raw`, `game_database.xml`. `usrcheat.dat`
is taken if it is there.

**Which version.** 2.5.2.2 for 64-bit ARM Linux, stripped or not, known by its
GNU build ID ([bird-drastic.h](../tools/system/bird-drastic.h)). A copy cut off is
caught by the program's own section table, so no size is fixed. Our save
hook was made for this program, so another one is refused. It is the only one
tried; others that copies in the wild may hold are unknown.

**At a start.** Seven stats and the first 4 KB of the program, before anything
else. A missing or wrong copy gets two plain lines on the screen
([below](#without-a-copy)) and nothing starts. [start_drastic.sh](../tools/system/start_drastic.sh) runs the program from
the card and copies the files it reads beside its settings into the profile, once.
Ours stay in SYSTEM: settings, touch library and save hook, controller map and the
microphone sound.

**Speed.** Not measured on a handheld. The program is now read from the card
uncompressed (1.4 MB stripped, 1.6 MB as it came) instead of from SYSTEM. It is on
the list read before a first DS game, and
[bird-ready](../tools/system/bird-ready.c) reads a file there in full. Time one DS
start against build 20 before calling it equal.

**Guard.** [check-no-drastic.py](../tools/system/check-no-drastic.py) fails a
build that holds a file of DraStic, and the image check refuses such an image.

### Without a copy

What this change does today, host-tested: opening a DS game shows "DS NEEDS
DRASTIC", "ADD YOUR OWN COPY TO THE CARD." and "PUT IT IN THE FOLDER DRASTIC, NEXT
TO ROMS." (Spanish and Portuguese too). A or B goes back to the menu. Nothing
starts in its place: no DSperate, no RetroArch core. The same when the game would
go on after a switch-off, since that goes the same way. The games stay listed. A
card that left the DS part out says the part is missing instead, as before. Whether
DSperate should open for such a person is dani's decision, not made.

### Units A, B and C

They play DS with DraStic today and go on doing so. Before the first build after 20
goes on a unit, each needs the folder on its own card, made from that unit's own
installed build. Nothing comes from the internet. **It is a step of that install, done
by whoever installs, on that unit, over SSH, while the old build still runs:**

```sh
own=/storage/bird-data/DraStic
files="drastic game_database.xml usrcheat.dat drastic_logo_0.raw drastic_logo_1.raw
    system/drastic_bios_arm7.bin system/drastic_bios_arm9.bin"
[ -e $own ] && echo "STOP: $own is already there" || {
    mkdir -p $own/system && cd /usr/config/drastic &&
    for f in $files; do cp $f $own/$f; done &&
    for f in $files; do cmp $f $own/$f || echo "BAD $f"; done
    sync; sha256sum $own/drastic; }
```

**Check before the update:** no `BAD` line, and the sum is
`d54980a36c5e0b5cc46868bf25acd5d33b4c5337334fd0c417255a36942feb95`, the program our
builds have carried. Do not install on that unit otherwise. The new build's check
takes these bytes (run on a computer on a copy made the same way).

**What stays.** Saves are in `ROMS/nds`, positions (save states) in
`ROMS/savestates/nds`, settings and controls in STORAGE `.config/drastic` and
`.config/bird-players`. The update and the folder touch none of them, and it is the
same program, so old positions load.

**Check after the update, on each unit:** open a DS game that has a save. It loads
it, a position made before the update loads, and a setting changed earlier is still
set. Then save in the game, leave, and open it again.


**Going back** to an older build works as before: it runs its own DraStic from
its own SYSTEM.

**Another DS emulator** can stand beside this: the folder is DraStic's alone, and
the `ds` part and menu name the console.

## A second choice for DS in build 22

Asked for on 2026-12-25: DSperate beside DraStic, DraStic staying the default where an owner
added it, nothing beyond that. "Upstream" means DSperate has it and nobody tried it on our
handheld. Nothing below is in a build.

| What | State | What is missing |
| --- | --- | --- |
| Launch, screen, volume bar | Written: [bird-dsperate.h](../tools/system/bird-dsperate.h), [birdos.patch](../tools/dsperate/birdos.patch) and [bird_host.c](../tools/dsperate/bird_host.c). Without `/usr/bin/dsperate` in a build nothing changes. Straight to the panel, no compositor. On B (Pokemon Black 2, birdOS starting it): the program runs 0.1 s after the launch and shows its own picture after 0.35 s, 5.4 ms a picture, 3 of 2,108 late | Half an hour, and a second game |
| The choice itself | Written: DraStic when its folder is on the card, DSperate when `play-choices` names it for the game or for DS, or when there is no DraStic | Seen on a handheld. The menu's [Start page](MENU.md#emulator-and-power) offers both when DraStic's folder is on the card and DSperate in the build, else it says there is only one |
| Build with our SDK (GCC 14.4) | Written: `build.sh fetch-dsperate` and `dsperate` ([dsperate.sh](../tools/system/dsperate.sh)), which end with a test cartridge played twice. Tried outside the builder, also with GCC 14.4 and counts made by it. All times here are from Ubuntu's GCC 13.3. `dsperate=0` in `console.sh` keeps it out of SYSTEM | A run in the builder, the trained profile (`tools/dsperate/profile.tar.xz`, counted on B by a GCC 14.4 build of the same source, or the recipe stops), sound through PipeWire. To switch it on: its own step in `release.sh` and `changed-steps.py`, its two paths in the `ds` part, its source among the release's reviewed locks |
| Saves both ways | Written: reads and keeps DraStic's `.dsv`, same folder | `save_file = dsv` as a fixed setting; a round trip DSperate, DraStic, DSperate on B with a real game, also for a game's first save (DSperate's has no footer) |
| A copy before the first use | Written ([save-shared](../tools/dsperate/save-shared.patch)) | The same round trip on B; a way for a person to put it back, by hand for now |
| Position kept when leaving | Written: `autosave` and `autoload`, with the rule that a save made since then counts more ([save-shared](../tools/dsperate/save-shared.patch)). DraStic keeps no position | On B program and session were gone 0.3 s after Select + Start, with the position written to memory. The card needs 0.4 to 0.5 s for its 6 MB, once 1.4 s, and that comes on top. RetroArch hands that to [a writer behind the menu](RETURN_PATH.md) |
| After sleep | Open | Standby freezes the game and a long one ends it like leaving. Try both on B: sound, clock, position |
| Layouts, touch by stick | Written: [birdos.ini](../tools/dsperate/birdos.ini) with DraStic's side by side screens, R3 to touch, L2 and R2 for the layout, L3 for its own menu, as in ROCKNIX's settings for this handheld | Pen speed compared by hand |
| 3D sharpness | A pair of pictures from B, same place on a track: DraStic's edges are smoother, the difference is small on this screen. dani picks | DraStic can draw 3D at four times the dots, [on birdOS only when switched on](#drastics-3d-settings). DSperate does that only on the GPU with Vulkan, which we lack |
| In-game menu | Written: DSperate is the third host of [our menu](GAME_MENU.md), with save, load, restart and all settings (its own menu). A locked handheld gets no menu of DSperate's | Seen on B: opens in 22 to 50 ms, closes in 80, save and load work. The first save stood still for 1.4 s; with [first-state](../tools/dsperate/first-state.patch) save and game again take 80 ms, load 100. DraStic can't save from our menu, DSperate can |
| Sound for 30 minutes | Open. Three dry spots in a minute of the second start, cause found and repaired ([sound-queue](../tools/dsperate/sound-queue.patch)) | Count of dry queues over 30 minutes in two games, and in both modes |
| Memory | DSperate on B: 56 to 62 MB, and PipeWire 13 | DraStic with the same game |
| Battery | Open | An unplugged run of each, and of ending pictures at the VBlank, same game and brightness |
| Press to picture | Measured on B, 60 presses each: straight to the panel, as this launch does it, 22 to 23 ms; under birdOS's compositor 26; DraStic, started by birdOS, 42.5. In the first real start it was a good refresh more, because of a stall at the beginning. With [in-step](../tools/dsperate/in-step.patch) that is gone: 12.95 ms from the buttons to the flip instead of 28 to 34 | |
| Start of a game | Measured on B: 0.67 s (Chrono Trigger) and 0.87 s (Mario Kart) to the first real picture, half of what it was ([start-fast](../tools/dsperate/start-fast.patch)) | DraStic's, which only runs through birdOS's own start |
| Speed | Measured on B, pictures 1,800 to 3,600 of Mario Kart, ms a picture: 6.6 to 6.7, 6.32 with a compiler profile. DraStic at the DS's own 3D size 5.7 to 6.4 with its 3D thread and 7.4 to 8.1 without; at four times the dots 8.4 to 9.7 and 10.8 to 11.7. Without its copy to the made-up screen about 0.6 less. Up to build 21 birdOS starts it at the DS's own size and without that thread ([DraStic's 3D settings](#drastics-3d-settings)). The profile also gives 7% in a 2D game that was not counted, and nothing in a 3D game that was not | The last count with GCC 14.4 and more 3D games. DraStic's Chrono Trigger and Pokemon Black 2 for the same pictures |
| Late pictures | Measured on B with the screen: Chrono Trigger none of 2,700, Pokemon Black 2 8 of 3,867. Mario Kart 6 of 2,700, all in one change of scene near picture 1,400, the worst 30 to 42 ms. The cause is translating the new scene's code: 23.1 of 30.2 ms in the worst. [bursts](../tools/dsperate/bursts.patch) spreads it | B with six settings of it |

## Plan to replace DraStic

This is the one plan for DS (Duet's was folded in on 2026-12-22). Nothing
below changes a default until B's numbers exist and dani has seen them.

### Order

| Step | What | Waits for |
| --- | --- | --- |
| 1 | [Test on B](#test-on-b), DSperate started by hand | A slot on B |
| 2 | dani picks DSperate or DraStic from the comparison | Step 1, and an answer on [origin](#open-risks) |
| 3 | Build recipe with our SDK and a trained profile, output in the `ds` part | Step 2 |
| 4 | Launch change, in the same commit as the part's new contents | Step 3, Dot's task 44 |
| 5 | Remove DraStic's shim, starter, checks and `providers.sources` row | Step 4 proven on B, then C |
| Done in source | Remove DeSmuME, gpSP, the 32-bit PCSX and 32-bit RetroArch | In the build after 12 |

Build 22 is to carry [DSperate as a second choice](#a-second-choice-for-ds-in-build-22) first. After step 5 there is no build with both and no switch. Going back
means reverting step 4: `.dsv` saves work in both.

### DeSmuME: removed, not moved to 64-bit

No menu entry started it, and it is not a fallback for DSperate: DraStic is,
until step 5. It went with gpSP, the 32-bit PCSX and `retroarch32`, which
nothing started either. All 1,553 PortMaster port archives' scripts and all
96 runtimes were searched on 2026-12-22 and none names `retroarch32`.
`usr/lib32` stays for Box86 and 32-bit ports.

The `|-DESMUME SAVE-|` checks in `drastic-save.c` stay: that is the footer of
the `.dsv` format DraStic and DSperate use. `.dsv` stays in `relocate.py`,
which refuses to lose a save someone made by hand. The `DeSmuME` row in
`bird-pair.h` and its stand-in in `compose.sh` also stay, so a `.dsv` a core
loaded by hand writes is still kept in step with its states.

### Configurator: one DS option whose contents change

The page should keep **one** Nintendo DS option. Two would ask people to pick an engine,
and the losing one would have to be withdrawn later.

- **Done on main (2026-12-22):** the part is named `ds`, not `drastic`, in
  [alpha-parts.py](../tools/system/alpha-parts.py), `options.json` and the generated catalogue.
  The part name is written into each card's `Bird/choices.txt`, so swapping the emulator is an
  ordinary update with no rename rule. The option's text still says "DraStic, by Exophase".
- **At step 4:** the `ds` part holds `usr/bin/dsperate` and `usr/share/dsperate` instead of
  `usr/config/drastic` and `usr/lib/libdrastouch.so`. Change the option's text, licence row
  and size. About 2.9 MB (xz, test build) against 8,069,120 bytes (LZ4 pack). LZ4 will be larger.
- It stays a part although it is under the 5 MB line, so cards keep one name and it can
  still be left out.
- `.config/drastic` on a card is the player's. Leave it.

"Release a small birdOS alpha" owns these files.

### Launch: DSperate drives the screen itself

Written on 2026-12-25, off, on no handheld. DSperate flips its own pages, so it takes RetroArch's place on the
panel, not a kiosk game's. It skips the compositor's start, its 3 ms commit lead and its memory.

`kiosk(g)` in [bird-dsperate.h](../tools/system/bird-dsperate.h) splits the two meanings that `g->app` had in
[bird-run.h](../tools/system/bird-run.h), "not RetroArch" and "needs the kiosk". The rest of that file: when
DSperate plays, which save folder, language and player, and the command:

```text
dsperate --defaults /usr/share/dsperate/birdos.ini --default ui.language=fr --default user.language=2
         --saves <where DraStic keeps this save> --states ROMS/savestates/nds/dsperate <game>
```

- `SDL_VIDEODRIVER` is replaced with `kmsdrm` and `WAYLAND_DISPLAY` left out. Appending doesn't work, since `getenv`
  returns the first match.
- It listens where the kiosk does (`@bird-kiosk-osd`, free when no kiosk runs), so the button service knows nothing new.
- Its states have a folder of their own: both programs name theirs `.dss`, and neither reads the other's.
- When the owner declines a launch (a second screen owner, settings a person added to the profile),
  `run-content.sh` starts DraStic, or says it is missing. It doesn't know DSperate.

- **Saves.** [start_drastic.sh](../tools/system/start_drastic.sh) refuses to start when two save
  folders hold different saves for one game. A card whose `backup` is a real folder, not a link,
  keeps its saves outside `ROMS/nds`. DSperate then uses that same folder and refuses the same pair, so
  nothing is copied and there is one save.
- **Leaving.** The exit chord ends the scope with SIGTERM. DSperate handles that and writes the
  save before it closes.
- **Missing part.** DSperate belongs to the part `ds`, as DraStic's starter does.
- **Tests.** [test-open-everything.py](../kernel/rocknix/tests/test-open-everything.py) starts it with every choice, language, save folder and
  player. `check-run.py` still needs a stand-in in the guest: SIGTERM ends it, and no kiosk starts.

### The screen's rate

**Don't pass the DS's rate to the kiosk for DraStic.** It would make DraStic worse.
The pinned DraStic, run on the test cartridge with a shim that records its SDL calls
(emulated, 20 s each, frame skip off unless stated):

| Simulated screen | DraStic's speed, DS frames/s | Pictures handed over/s |
| --- | ---: | ---: |
| Never waits | 60.00 | 60.00 |
| Never waits, reports 50 Hz | 60.00 | 60.00 |
| Waits at 75 Hz | 60.00 | 60.00 |
| Waits at 59.826 Hz, frame skip as shipped | 59.98 | 58.08 |
| Waits at 59.826 Hz | 59.83 | 59.83 |

- DraStic holds **60.00 by its own clock**, not the DS's 59.83, and ignores the rate the screen
  reports. It asks SDL for no vertical sync, and SDL 2.30.12 then doesn't wait under Wayland
  (source). So on birdOS it is the "never waits" row.
- Today that is nearly in step with the 60.0006 Hz panel. On a 59.83 Hz panel it would make one
  picture too many about every 5.7 s, and that one would be dropped (model).
- The line would do nothing today anyway: the shipped panel description has no such mode.
  With `panel_rates=1` it is a full switch, so the panel turns off and on at launch and
  return.
- DSperate doesn't use the kiosk, so it never needs the line. When a switch that keeps the panel
  on exists, DSperate or SDL picks the mode, and `limiter` goes back to `auto`.

## Test on B

Use disposable copies of games and saves. DSperate pins threads to cores.

Add `dsperate-stages` to the cost run for the time of each stage; it is run once
per game and not compared.

Build the binaries with [build.sh](../tools/dsperate/build.sh) (Docker, Ubuntu
24.04, GCC 13.3). It pins the source commit and refuses another compiler.
Every build has new checksums, even on one host, so use SHA256SUMS to check
copies of one build, not to compare two builds.

1. **Cost.** [ds-bench.sh](../tools/dsperate/ds-bench.sh) `GAME.nds BINARY...`
   runs three builds and DraStic's own benchmark, alternating, with no screen or
   sound, in a temporary directory. The first try on B gave no numbers: the
   system's SDL has no screenless driver. build.sh now also makes a small SDL
   that has only that, used for these runs alone. Use Mario Kart DS, a 2D game
   and a heavy 3D game. Both emulators count the same stretch from power-on, give
   or take some start-up frames. Pass: DSperate's p99 "frame ms" under 12 of the
   DS's 16.7.
2. **Screen.** Launch each under the kiosk, then DSperate on KMS, sound on:
   late frames, press to picture (40 presses, two launches), PSS, CPU use,
   temperature and clock over 60 s, frame skip off in both.
3. **Leaving.** Launch to first picture, exit to menu, and a save made ten
   seconds before leaving read back in the other emulator.
4. **Heat and battery.** Thirty minutes each, then battery voltage unplugged.

### First numbers on B

Incomplete, 2026-12-22, build v0.1.0-alpha.1-i4e5879b at 1416 MHz. Mario Kart DS,
1,800 frames counted, one run each. B stopped answering over USB during the second
round and the rest was lost. It did not crash: it ran 27 more minutes on battery and
shut down cleanly, so the cable most likely came loose.

| Emulator | Average ms a frame | p99 | Worst |
| --- | ---: | ---: | ---: |
| DraStic | 8.06 | not reported | not reported |
| DSperate a53-noprofile | 10.53 | 13.66 | 17.02 |
| DSperate a53 | 12.44 | 16.19 | 19.91 |
| DSperate generic | 12.89 | 18.22 | 22.89 |

- All three builds miss the 12 ms p99 limit above. a53-noprofile stays inside the DS's
  16.7 ms at p99, generic doesn't.
- With scaling to the made-up screen, a53-noprofile averaged 15.15 ms and 396 of 1,800
  frames (22%) went over 16.7. That is SDL's software path, not the page flips
  DSperate would use on the panel, so only the screen test can say what scaling costs.
- DraStic ran its shipped settings: 3D at four times the pixels, frame skip allowed. The
  first makes its number worse, the second could make it better. ds-bench.sh now draws
  every frame and runs both 3D sizes, so these rows can't be compared with later ones.
- Upstream's profile looks like a loss on our CPU. One run each doesn't prove it.

### Second numbers on B

2026-12-25, Mario Kart DS from power-on with no buttons, 1416 MHz, no screen, mean ms
a frame.

| Emulator | Frames 1,800 to 3,600 | Frames 0 to 3,600 |
| --- | --- | --- |
| DraStic, 3D at the DS's size, with its copy to the made-up screen | 5.75 | |
| DraStic, the same without that copy | about 5.1 | 4.76 |
| DSperate as downloaded | 12.1 | |
| DSperate, upstream's code, threads placed | 10.32 | 9.22 |
| DSperate with [our patches](#our-speed-patches) up to polygon-lines | 8.01 | |

In processor work over all cores, DraStic needs 15.3 million cycles a frame in the
later stretch, upstream's DSperate 37.8 million.

**Correction.** Until 2026-12-25 this page gave DraStic 4.95 ms for frames 1,800 to
3,600. That number was real but belonged to other frames. `--benchmark N` does not
run N frames: it runs seven phases of N frames on end, each with something else switched
off (warm-up, complete, no 2D, no 3D, no geometry, no screen update, no sound), and
"complete less screen update" subtracts one stretch of the game from another. To time
frames N to 2N take the "complete" phase alone; its copy to the screen, about 0.65 ms,
is in it. Frames 1,800 to 3,600 come out the same as the difference of two warm-ups
(10,328 ms) and as the complete phase (10,345 ms).

### DraStic's 3D settings

2026-12-25 on B, Mario Kart, pictures 1,800 to 3,600, 1416 MHz, no screen, two runs each, ms a picture:

| | 3D on a thread of its own (`threaded_3d = 1`) | Without (0) |
| --- | --- | --- |
| 3D at the DS's size (`hires_3d = 0`) | 5.71 and 6.35 | 7.43 and 8.06 |
| Four times the dots (1) | 8.41 and 9.71 | 10.84 and 11.68 |

The thread costs a press about one picture. On B's panel, started by birdOS, 60 presses a run,
three runs each, with a cartridge that shows the press in 3D only
([key3d-test.c](../tools/dsperate/key3d-test.c)), mean ms from the press to the picture:

| | Mean of three | Each run |
| --- | ---: | --- |
| DraStic, no 3D thread | 69.3 | 68.4, 72.9, 66.5 |
| DraStic, 3D thread | 82.5 | 85.5, 83.2, 78.7 |
| DSperate, same compositor, one run | 41.4 | 41.4 |

In 2D the thread makes no difference. So birdOS keeps both settings at 0.

DraStic's own file has both on. Up to build 21 our starter wrote both as 0 at every start, because it took
a line missing in `system.cfg` as "off", and so undid what a person chose in DraStic's menu. From build 22 the
starter writes both as 0 once for each profile, and an empty file `own-3d-settings` in the profile says that
this was done. After that DraStic's menu decides (seen on B: changed there, still so after the next start),
unless `system.cfg` has a line such as `nds.hires_3d=1`. Going back to 20 or 21 writes the zeros again.

"Save for this game" in DraStic's menu writes `config/<game>.cfg`, which our starter never touches.

DSperate varies by up to 30% between identical starts of the SDL program (13.1, 8.9,
9.7 and 9.4 ms), DraStic within 1%. The cause is not known. The Cortex-A53 build is
no faster than the generic one.

Reject it if it loses frames where DraStic with frame skip off does not, if
press to picture is longer, or if any save differs.
