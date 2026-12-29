# DSperate for Nintendo DS

A review of and plan for [DSperate](https://github.com/beebono/DSperate) v4.6.0
(`6e87946d`, 2026-12-13) as an open replacement for DraStic. The build makes it an
optional part, `dsperate`. No build carries DraStic any more:
[a person adds their own copy](#adding-your-own-drastic).
The first partial numbers on B have it slower than DraStic.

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

## Build notes

- The compiler gets counts of what real games use most
  ([profile.tar.xz](../tools/dsperate/profile.tar.xz)), so it puts that code
  together and lays the rest aside. They hold how often each line of DSperate
  ran and nothing of a game: four games on a handheld, 45 seconds each by itself
  and 75 with a fixed list of presses, counted with all patches down to
  display-word. An earlier set, for the patches down to state-arrays, was measured on B
  against the same source without counts, pictures and sound the same: a picture
  took 7.1% less time in Mario Kart, 4.3% in Black 2 and 4.7% in Dogz, which
  was not counted. The program was 280 KB larger.
- Counts fit one compiler version, one set of flags and one folder. The recipe
  stops when more than 20 functions refuse theirs. A function that changes loses
  only its own, so count again after larger changes: `DSPERATE_COUNT=1` makes
  [the recipe](../tools/system/dsperate.sh) build the counting program. Upstream's
  own counts are for other compilers and are not used.
- Upstream builds for generic AArch64 and measures on a Cortex-A55. The test
  below includes a Cortex-A53 build that reuses upstream's counts.
- The built-in analog stick codes for about 200 games come from a source
  with no license. Our build has none (`no-stick-codes`), and a person can still put
  a file of their own beside the games.

## Measuring drawing without a game

The [drawing lab](../tools/dsperate/lab/README.md) builds the patched core,
generates scenes with many short polygon lines or fewer long ones, and
compares every picture across builds and worker counts. It measures
geometry, software 3D and both 2D engines separately in the Cortex-A53
model. The [measurements and switches](../tools/dsperate/lab/RESULTS.md)
cover each change after state-arrays. Test both plain and profile-guided
builds. Each version collects its own compiler counts from the same lab
scenes, with different seeds for the measurements. These profiles are for
the experiment only.

On B (2026-12-28, 1416 MHz, no screen, 5,400 pictures from power-on, three runs,
each version with its own counts), the 22 patches from fixed-sides to display-word
against the ones before them:

| | Processor time, all threads | | The slowest picture of 100 |
| --- | ---: | ---: | ---: |
| Mario Kart DS | 68.7 to 63.3 s | 7.9% less | 9.4 to 8.8 ms |
| Pokemon Black 2 | 90.7 to 75.8 s | 16.4% less | 18.2 to 14.9 ms |
| Dogz, not counted | 84.5 to 71.2 s | 15.7% less | 10.1 to 8.5 ms |

Pictures and sound were the same, also in Okamiden and Hotel Dusk.

At the game's own speed, with screen and sound (build 35, 2026-12-28), a 3D scene of
Black 2 takes 2,099 ms of processor time a second instead of 2,510, 16.4% less. That
is all threads together, read for 20 seconds from second 62, three runs before and two
after, and the runs of one side lie within 0.3%. The time before that is its opening film,
which has almost no 3D and gains nothing. Dogz took 7.4% less in its first minute. Mario
Kart's runs differ by up to 15% with either version, so they say nothing. The likely
reason is the DS's clock, which follows the handheld's there and can make the game
show something else at each start. Time from a press to its picture hasn't been
measured with these patches.

[check-same.sh](../tools/dsperate/check-same.sh) compares two builds without a game:
random 2D and 3D pictures, six test programs with their sound and timing, and a
position saved by one build and opened by the other. A planted fault in the depth
test was caught. The 22 patches pass it, and the 3D and 2D tests are
clean under ThreadSanitizer with every worker on (emulated and on a computer).

## Our speed patches

The owner asked for this work on 2026-12-25: DraStic is the baseline to beat. The
patches are upstream-licensed (GPL-3.0), and only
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
| [line-layers](../tools/dsperate/line-layers.patch) | One pass over the line for each 2D layer becomes one pass for all (`engine2d.cpp`, kernels), with the color tables read four dots abreast and two lists asked for before they are needed. Also: memory for translated code is fetched a step ahead by a helper (`runtime.cpp`), and the console's square root uses the processor's | 600 random stacks of up to 8 layers with windows, 1.8 million roots, against the old ways |
| [frame-end](../tools/dsperate/frame-end.patch) | Nothing at first: `emu.frame_end = auto` goes back to upstream's end of a picture while a game needs every millisecond | Made-up runs of slow and fast pictures, and the real program held up on purpose |
| [crossed-edges](../tools/dsperate/crossed-edges.patch), by the optimizer thread | A fault of upstream's own (`render3d.cpp`): with edge marking on, a thread that draws two bins in a row walked the lines they share twice, and a crossed or concave polygon could go on from the wrong corner. A picture in a few hundred of our random scenes, differing from run to run. Brings `render3d_scenes`, random 3D scenes with one checksum a picture | 960 pictures the same in one piece, in eight bins by one drawer and in eight by fresh ones. Before, at least 5 differed |
| [spans](../tools/dsperate/spans.patch), by the optimizer thread | The inner loops of 3D drawing (`render3d.cpp`, `kernels_neon.cpp`): perspective, depth test and attributes eight dots at a time, a short way for eight opaque dots, texels asked for ahead, and the lines beside a bin drawn only when edge marking needs them | The same 960 pictures, 575 million perspective factors against exact division; five planted faults were caught |
| [span-setup](../tools/dsperate/span-setup.patch), by the optimizer thread | What is worked out for each line of a polygon before its dots (`render3d.cpp`, `kernels_neon.cpp`): the ends' color, texture place and W in one step instead of twelve, depth without a loop, depth along a line stepped instead of multiplied, and the depth test of a line's last dots in the same loop | The same 960 pictures; three planted faults were caught |
| [geometry-late](../tools/dsperate/geometry-late.patch) | Who waits for the 3D commands (`gpu3d.*`): the end of a picture (VBlank) and the start of the 3D drawing at line 215 waited for the last of them. Now the registers are copied and the game goes on; the geometry thread settles which list is drawn and starts the drawing itself. Needed at line 0 at the latest. Also a fault of upstream's: a crash when a game shows 3D within its very first picture | 160 random 3D scenes with and without it, also with registers written, results read and commands half sent between the VBlank and line 215; four of six planted faults are caught (the other two change nothing the scenes show); no new report under ThreadSanitizer |
| [io-short](../tools/dsperate/io-short.patch) | The way from translated code to a register of the console (`runtime.cpp`, `io.cpp`), about 5,000 times a picture in Mario Kart: the 3D command port first, then one switch, instead of the page table and up to four calls | 480,000 random accesses by both processors against the long way |
| [sound-runs](../tools/dsperate/sound-runs.patch) | Sound mixing (`spu.cpp`) once more, 0.6 to 0.9 ms of every picture on B: a channel's next samples decoded in one go, each written from where it is first heard, all channels added up in one pass. With an echo (the game records its own sound and plays it back) blocks had ended at every eighth sample; they go on when the player is ahead of the recorder | 1,400 random runs against sample by sample, with players started anywhere behind a recorder; five planted faults caught; clean with address checks. The A53 estimate: 1,126 to 529 cycles a sample with an echo, 745 to 440 without. On B (slot8, mean of two or three runs), ms a picture: Pokemon Black 2 4.73 to 4.43, Chrono Trigger 3.51 to 3.45, Mario Kart 6.71 to 6.67, which is within the spread |
| [start-fast](../tools/dsperate/start-fast.patch) | How long a game's empty beginning takes (`main.cpp`, `gpu.*`, `spu.*`): while a game shows one color on both screens and plays nothing, its pictures run as fast as they can, 900 at the most. A picture, a sound or a press ends it. `emu.start_fast = false` turns it off. [start.py](../tools/dsperate/start.py) measures any program from its start to its first pictures on the panel | On B, from the start of the program to the first real picture, three starts each: Mario Kart 0.87 to 0.88 s against 1.83 to 1.85 without it, Chrono Trigger 0.67 to 0.70 against 1.28 |
| [overflow-once](../tools/dsperate/overflow-once.patch) | A fault of our geometry thread: a full polygon or vertex memory could be reported to the game a picture late, or again after the game had cleared it | 180 random 3D scenes with 1,700 reads of that bit, 140 of them after an overflow; five planted faults were caught |
| [first-state](../tools/dsperate/first-state.patch) | When DSperate reads the 256 places of a ROM by which it tells games with one code apart (`rom_print.h`). Upstream reads them through the ROM's mapping on the game's thread, at the first saved position, at the first leaving and at each start of a game with positions: B stood still for 1.4 s. Now a thread reads them four seconds into the game, and a list line names the file, so an unchanged file is not read again | The real program, emulated: same value as upstream's, 0 reads at a second start, a changed game still gets its own positions, upstream reads the list. Not timed on B yet |
| [in-step](../tools/dsperate/in-step.patch) | Three things around a clock that runs at the panel's rate (`display_drm.*`, `main.cpp`, `audio.cpp`). After one stall every later picture waited behind the one before, for good: a clock in step never takes that back. The panel's own pace is now also used with `limiter = 60` and starts without a picture in reserve. Sound starts at its full depth instead of from empty | The model panel with one stall: 34.6 ms from the buttons to the flip before, 17.2 by the clock and 8.2 by the panel after. On B, started by birdOS in Pokemon Black 2: buttons to flip 12.95 ms by the panel (11.75 in the longest part) against 17.24 by the clock, and 28 to 34 in the first start. The three dry spots of that run came from [the queue's size](../tools/dsperate/sound-queue.patch) |
| [bursts](../tools/dsperate/bursts.patch) | A new scene's code (`runtime.cpp`, `interp.cpp`). One picture of Mario Kart DS took 30.2 ms on B, 23.1 of them translating a thousand blocks and more, most of which run a few times. After 96 blocks in a picture a new block is now interpreted for its first four passes, by itself, and the next picture begins again. Takes the place of upstream's rule for a runaway CPU, which began at 2,048. `DS_JIT_BURST=blocks,passes` sets it, 0 blocks is never | 200 random programs in each of four kinds, with interpreted and translated passes mixed at four settings, agree with the exact interpreter; a planted fault is caught; two test cartridges and the six [programs](../tools/dsperate/programs/README.md) give the same pictures and sound with it forced and off. Six settings tried on B, three rounds each: in the first 1,800 pictures of Mario Kart DS 96 and 4 leave 3 late pictures instead of 5 and 26 ms for the worst instead of 29; 16 passes gain less. No picture differs, and later play is as fast as before |
| [translate-less](../tools/dsperate/translate-less.patch) | Translating a block (`a64/translate.cpp`): the cold section is patched in its scratch and copied once, not patched after the copy, and the list of its memory sites keeps its room instead of growing from nothing in every block | Real compiled code, 2,033 blocks: the same bytes come out. 17,860 to 15,900 cycles a block by the A53 estimate. Not measured on a handheld |
| [sound-queue](../tools/dsperate/sound-queue.patch) | Sound's way out through SDL (`audio.cpp`). The device took 2,048 samples at once (42.7 ms, 2.55 pictures) while the automatic target shrank step by step to 26 ms: one late picture was a gap, and every gap made it grow only to shrink again. Now 1,024 at once, a target that stays above that plus one picture, and never again below what has run dry. By [the table of buffers](AUDIO_SESSION.md#every-buffer-on-the-way) a sound should leave about 40 ms sooner | Emulated against a device that takes exactly 48,000 a second, 6,400 pictures each: the least in the queue was 1.18 pictures, 0.34 before. B owes the count over 30 minutes. The sound process wakes 188 times a second instead of 94 |
| [sound-refill](../tools/dsperate/sound-refill.patch) | After a standstill (the skipped start, a position being written) the sound queue stayed nearly empty: playing at most 0.5% slower took ten seconds and more to fill it, and each late picture in them was one more gap (`audio.*`, `main.cpp`). Now an empty queue is filled to its target at once, in the gap that is there anyway, and such a wait no longer makes the target grow | A model of the device that takes 1,024 samples at exact times, two minutes each, three seeds. With a late picture every 400: 23 to 32 pictures with under half a picture of sound left instead of 68 to 221. With a wait of 49 to 84 ms every 15 seconds as well: 9 to 11 empty queues instead of 31 to 51, and a buffer of 46 to 62 ms at the end instead of 114 to 122. B owes its own count |
| [no-lists](../tools/dsperate/no-lists.patch) | Upstream keeps four times of every picture for its report at the end, 28 bytes each time, also when no report was asked for (`main.cpp`, `display_drm.cpp`): 6 MB an hour, copied whole each time the lists doubled. Now only with `DS_FRAME_STATS`, `DS_PROFILE`, `DS_FRAME_SERIES` or `DS_HITCH_PNG` | On B memory grew 3.7 MB in half an hour and 109,000 pictures, with the report on. Emulated without it, 4,700 pictures: 152 KB more memory before, 20 KB after and none of it in the last minute |
| [vram-traps](../tools/dsperate/vram-traps.patch) | To notice that a game changes or reads screen memory, the pages are marked, and unmarked at the first touch, several times a picture (`bus.cpp`, `page_table.cpp`, `gpu.cpp`). For reads it searched all 8,192 pages each time, for writes it marked every page by itself and also every page that had not moved. Now only the places where the bank lies are touched, 64 pages at a time, and when the layout moves only what came or went. In B's counts, searching for reads was 200,000 to 320,000 lines a picture in two of six games, and marking for writes 40% of all counted lines in Chrono Trigger | 400 random layouts compared page by page with a plain reference, five planted faults caught; eight test programs give the same pictures and sound. Estimated for one pair: reads 142,000 to 6,600 cycles, writes 224,000 to 42,000 a picture in the capture program. Measured on B, ms a picture: Chrono Trigger 3.68 to 3.13 (the slowest hundredth 6.28 to 4.90), Pokemon Black 2 4.47 to 4.34, Dogz 6.83 to 6.72, Mario Kart 7.78 to 7.75, same pictures |
| [rest-waiting](../tools/dsperate/rest-waiting.patch) | The game's thread waited for a 2D worker by spinning, 0.55 ms a picture in Mario Kart (`line_worker.h`). Now its core rests until the worker's answer arrives in memory (`wfe`), which costs no time to wake | Eight test programs give the same pictures and sound. On B, too, and the time a picture takes stays the same (Mario Kart 7.75 and 7.72 ms). It should save power; that is not measured |
| [save-shared](../tools/dsperate/save-shared.patch) | What happens to a save that DraStic uses too (`save_mark.h`, `main.cpp`). A position kept on leaving ends with a mark of the save file's content; if the file changed since, the game starts from its save and the position is put aside, one deep. With `emu.keep_first_save = true` the save is copied to `NAME.dsv.first` before DSperate first writes it, once. Also: power lost between the two renames of a write left no save under its name; it is put back at the next start | `test_save_mark`, and the real program with our save cartridge and a made-up DraStic save (emulated): play, go on from the position, a save by "DraStic" in between, a kill right after a save. Not tried with DraStic itself yet |
| [save-players](../tools/dsperate/save-players.patch) | The same save, five repairs. A named saves folder is now the only place looked in: a second player without a save got the first player's, which lies beside the game. The save that is replaced after a position was loaded stays as a copy instead of being moved away, so there is a save under its name at every moment. A new `.dsv` has DeSmuME's footer from the first save on: DeSmuME takes a file without it for an empty chip and writes over it. `NAME.dsv.first` is the other emulator's save, never one that DSperate made. After a failed write the next try comes five seconds later, not at the next picture. The first two were found in a review | `test_save_mark`, `test_save_file`. The real program (emulated): power cut at each of its 17 steps on the card after a loaded position, 120 random turns with cuts and full cards, a second player, and the save cartridges below in turn with DeSmuME 0.9.11. Not tried with DraStic itself yet |
| [no-stick-codes](../tools/dsperate/no-stick-codes.patch) | Leaves out codes that give about 200 games an analog stick (`cheat/`): their author gave no license for them, so we may not pass them on. The recipe removes the file too, and the program is 128 KB smaller | Without a file there are no codes and no message |
| [save-ours](../tools/dsperate/save-ours.patch) | Whether a save on the card is ours was known only from the kept position, which is written on leaving. After a power cut in between, our own save became `NAME.dsv.first`, and as that copy is made once, a later save of DraStic's got none. Now the size and a hash of the last save we wrote stand beside the positions (`KEY.saved`), written right after each save until the copy exists | `test_save_mark`. The real program (emulated), power cut at every step on the card: only a cut within the four steps that write the note itself still gives the copy too early |
| [in-flight](../tools/dsperate/in-flight.patch) | Two of upstream's faults in lines that a worker still draws while the game goes on (`gpu.cpp`). Sprites' extended palettes are smaller than a block of screen memory, so their bank was not counted when a game moved it to write new colors in the blank, and the last lines took the next picture's colors; the same for any bank that is switched off before it is written. And where a game swaps its two screens within a picture, both engines marked their lines in one word without a lock, and a lost mark put a line of the picture before in its place | `test_gpu`: sprite colors written each blank came out wrong in 56 of 58 pictures without it, in none with it. 48,000 pictures with random writes to registers, palettes, sprites and screen memory, drawn by two machines at once, are the same; without it a few lines differed |
| [save-size](../tools/dsperate/save-size.patch) | A save goes back to the card as long as it came (`save_file.*`, `main.cpp`). DraStic keeps the 1 MB chips of about 30 games in a file of 8 MB with zeros behind the chip, and does not keep what it writes to a shorter one. DSperate cut such a file to 1 MB. Now what lies behind the chip and the footer return as they were, and a new `.dsv` of a 1 MB chip gets that length | `test_save_file`, and the save cartridges below, emulated: a file of DraStic's comes back at its length with its footer unchanged. On B with DraStic itself: both 1 MB cartridges pass every turn, whichever of the two plays first |
| [kept-texture](../tools/dsperate/kept-texture.patch) | One of upstream's faults in a 3D picture that is kept because the game sent the same list again (`render3d.cpp`). A texture that is read in screen memory is not looked at while pictures differ, so one that a game changed, drew with and changed back could stay on screen as it was in between. Now the kept picture has to have been drawn with the textures as they stand: either nothing could write to them since, or their marks are the same. `DS_3D_KEEP=0` draws every picture, for tests | `again_scenes`: small scenes shown in turn with random changes, against drawing every picture. 6 of 10,800 pictures were wrong without it, none of 9,000 with it |
| [save-careful](../tools/dsperate/save-careful.patch) | Three rare ways to lose a save (`save_mark.h`, `main.cpp`). After power was lost between the two renames of a write, the new save counted as cut off if it was longer than the one before, which it is once the game's chip has been found out; the footer, written last, now shows that it is whole. A file that is there and cannot be read stops the start, and nothing is moved or removed; it counted as missing, and the game's next save went over it. And no save of a size that fits no chip is played before its copy is on the card, nor is an earlier copy replaced because it could not be looked for | `test_save_mark`: a longer save whole and without its last byte, files that cannot be read or looked for, no room for the copy. The real program (emulated) with and without the change, 47 turns with DraStic's files in between, second player and four sizes of chip: the same saves and the same messages |
| [dma-overlap](../tools/dsperate/dma-overlap.patch) | One of upstream's faults in a copy the console makes by itself (`dma.cpp`). A DMA onto memory just ahead of its own source reads what it has just written, so the first units repeat, which is a way to fill memory. DSperate moved the whole piece at once and the old content arrived instead | `test_dma_overlap`: 20,000 random transfers, 8,829 of them onto their own source, against one unit moved after the other; without the change the first one fails. No game that relies on it is known |
| [card-full](../tools/dsperate/card-full.patch) | A save of a size that fits no chip is copied before the game starts. If the card has no room for the copy, the game does not start, and the screen now says THE CARD IS FULL instead of SAVE CANNOT BE READ (`main.cpp`) | The program (on a computer) with a save of 700 bytes on a full card and on one with room: the right line, the save untouched, the copy whole |
| [menu-first](../tools/dsperate/menu-first.patch) | One of upstream's faults with two buttons at once (`input.cpp`). L or R held in play, then Menu, then the shoulder let go: the hotkey took the release, loaded and saved nothing, but the game went on with L or R held until the next press. Now the game always hears that a button is let go, on a pad and on a keyboard | `test_input`: fails on the old code. The program itself, on a computer with a pretended pad: L1 or R1 held before Menu saves and loads nothing, let go and pressed again it does |
| [fast-forward](../tools/dsperate/fast-forward.patch) | A row FAST FORWARD in birdOS's menu, with ON or OFF (`main.cpp`, `bird_host.c`). Menu + R2 turns it on and off again as in other games ([birdos.ini](../tools/dsperate/birdos.ini)); before, it held only while R2 was down | The same run: on, 289% of full speed there, off, back at 100% with the sound queue as before. The row: `test-dsperate-host.py` |
| [small-polygons](../tools/dsperate/small-polygons.patch) | How the many small polygons of a real game are drawn (`render3d.*`). A line of sixteen dots at most is drawn in one go instead of in three parts, depth and perspective go from line to line by adding, polygons that enter are put in order without asking the whole list for each six lines, and the memory of a polygon's edges is used again. `DS_3D_NARROW=0` draws all in three parts, for tests | Random 3D pictures the same as without it (`render3d_scenes`). B, build 23, 5,400 pictures of a game: every picture and all sound the same; the whole program's processor time 4.2% less in Pokemon Black 2 and 2.8% in Mario Kart DS, the mean picture 8.81 to 8.51 ms and 6.72 to 6.67 |
| [start-once](../tools/dsperate/start-once.patch) | What happens before a game's first picture (`nds.*`, `bus.*`, `timing.*`, `page_table.*`, `cp15.cpp`). The machine was set up twice, tables were filled with what was already in them, fresh memory was filled with zeros, and a test picture for the DSi's cameras was drawn in every DS game. Now all of it happens once, or when first asked for | `test_first_reset`: a machine set up once is the one a second reset makes. Nine test programs: every step, picture, sound and the kept position the same. B, build 23, with state-arrays, medians of 6 starts: the first picture on the panel 457 to 349 ms after the request in Mario Kart DS, 448 to 331 in Chrono Trigger |
| [state-arrays](../tools/dsperate/state-arrays.patch) | How a position is put together before it is written (`state.h`, `nds.cpp`, `cpu.h`): whole arrays into memory asked for once, not value by value. And one of upstream's faults: a number that only its debugging reads was never set at a start, so four bytes of a position were whatever memory held | The same bytes in nine test programs. `test_state_load`, which compares two machines byte by byte |
| [fixed-sides](../tools/dsperate/fixed-sides.patch) | A triangle or quad with two straight, steep sides can start on any row in a bin. Compute X, depth, coverage and attributes from the same two endpoints. Define `DS_NO_FIXED_SIDES` for the ordinary step-by-step walk. | [Line fields and drawing costs](../tools/dsperate/lab/RESULTS.md#software-raster), [coverage on varied polygons](../tools/dsperate/lab/RESULTS.md#how-representative-are-the-shapes) |
| [span-runs](../tools/dsperate/span-runs.patch) | Stage consecutive rows of a polygon. Test depth on both layers before interpolating colors and texture coordinates. Define `DS_NO_SPAN_RUNS` for the single-line path. | [Counts, memory and flat polygons](../tools/dsperate/lab/RESULTS.md#software-raster) |
| [shade-vertices](../tools/dsperate/shade-vertices.patch) | Check three or four vertices for constant color and texture coordinates with independent loads. Define `DS_NO_SHADE_VERTICES` for the general loop. | [Counts and vertex checks](../tools/dsperate/lab/RESULTS.md#software-raster) |
| [gx-order](../tools/dsperate/gx-order.patch) | Order polygon pointers in two stable passes on lists of 64 or more sorted polygons. Define `DS_NO_GX_RADIX` for the comparison sort. | [Replay and order tests](../tools/dsperate/lab/PATCHES.md#geometry-replay) |
| [gx-direct](../tools/dsperate/gx-direct.patch) | Route vertex commands directly during geometry replay. Define `DS_NO_GX_DIRECT` to use the full decoder. Both choices make the worker finish the pending VBlank before drawing and synchronize repeated display power writes. | [Replay cost and worker traces](../tools/dsperate/lab/PATCHES.md#geometry-replay) |
| [bg0-3d](../tools/dsperate/bg0-3d.patch) | Skip the text layer that engine A replaces with 3D. Define `DS_NO_BG0_3D` to draw it first. | [Two-screen counts](../tools/dsperate/lab/PATCHES.md#two-screen-composition) |
| [split-lookup](../tools/dsperate/split-lookup.patch) | Look up the front and second 2D layers independently in NEON. Define `DS_NO_SPLIT_LOOKUP` for the combined lookup. | [Blend and layer checks](../tools/dsperate/lab/PATCHES.md#two-screen-composition) |
| [bin-links](../tools/dsperate/bin-links.patch) | Link each polygon to its first line once and share the resulting list across bins. Define `DS_NO_SHARED_BINS` to schedule locally. | [Worker and caller costs](../tools/dsperate/lab/PATCHES.md#sharing-bins) |
| [gx-depth](../tools/dsperate/gx-depth.patch) | Compute depth while finding each polygon’s bounds. Define `DS_NO_GX_DEPTH` for the separate vertex pass. | [Geometry counts and depth checks](../tools/dsperate/lab/PATCHES.md#geometry-replay) |
| [segments](../tools/dsperate/segments.patch) | Represent each rising edge by coefficients valid until the next vertex. Define `DS_NO_SEGMENTS` for the mutable walk. | [Segment counts and exactness](../tools/dsperate/lab/PATCHES.md#edge-segments) |
| [dot-pass](../tools/dsperate/dot-pass.patch) | Use the two depth tests and the alpha result already in the batch. Define `DS_NO_DOT_PASS` to recheck on the final write. | [Raster checks](../tools/dsperate/lab/PATCHES.md#resolving-dots) |
| [tall-chunks](../tools/dsperate/tall-chunks.patch) | Draw up to fourteen rows per polygon visit, keeping both border rows. Define `DS_NO_TALL_CHUNKS` for six rows. | [Worker storage and counts](../tools/dsperate/lab/PATCHES.md#rows-per-visit) |
| [depth-run](../tools/dsperate/depth-run.patch) | Advance eight depth candidates together across every supported width. Define `DS_NO_DEPTH_RUN` for the short and long kernels. | [Depth work and fault](../tools/dsperate/lab/PATCHES.md#depth-across-the-row) |
| [opaque-rows](../tools/dsperate/opaque-rows.patch) | Write consecutive opaque dots together and advance coverage only on surviving edge dots. Define `DS_NO_OPAQUE_ROWS` to disable it. | [Counts and memory](../tools/dsperate/lab/PATCHES.md#opaque-row-writes) |
| [palette-lanes](../tools/dsperate/palette-lanes.patch) | Form eight direct addresses together for four and sixteen colors. Define `DS_NO_PALETTE_LANES` to disable it. | [Counts and memory](../tools/dsperate/lab/PATCHES.md#direct-palette-reads) |
| [backdrop-3d](../tools/dsperate/backdrop-3d.patch) | Compose a lone 3D layer directly over the backdrop. Define `DS_NO_3D_BACKDROP` for the layer selector. | [Counts and memory](../tools/dsperate/lab/PATCHES.md#a-single-layer-over-the-backdrop) |
| [tex5-block](../tools/dsperate/tex5-block.patch) | Decode a compressed palette and selector group once for each four-by-four block. Define `DS_NO_TEX5_BLOCK` for the per-dot decoder. | [Cold and warm costs](../tools/dsperate/lab/PATCHES.md#one-palette-per-compressed-block) |
| [tex5-rows](../tools/dsperate/tex5-rows.patch) | Read the four selector bytes of a compressed block together. Define `DS_NO_TEX5_ROWS` to restore the row reads. | [Cold and warm costs](../tools/dsperate/lab/PATCHES.md#one-selector-read-per-block) |
| [strict-depth](../tools/dsperate/strict-depth.patch) | Use a signed strict depth comparison for mode 0 in the span loop. Define `DS_NO_STRICT_DEPTH` for the conditional tie rule on every group. | [Counts and ties](../tools/dsperate/lab/PATCHES.md#equal-depth-on-a-back-face) |
| [modulate-palette](../tools/dsperate/modulate-palette.patch) | Combine direct palette reads with color modulation for formats 2 and 3. Define `DS_NO_MODULATE_PALETTE` to disable it. | [Counts and memory](../tools/dsperate/lab/PATCHES.md#modulation-with-a-small-palette) |
| [span-residual](../tools/dsperate/span-residual.patch) | Correct the reciprocal estimate with one signed remainder. Define `DS_NO_SPAN_RESIDUAL` to restore the refinement step. | [Counts and proof](../tools/dsperate/lab/PATCHES.md#perspective-correction) |
| [display-word](../tools/dsperate/display-word.patch) | Prepare the DISPCNT mask on the writing thread. Define `DS_NO_DISPLAY_WORD` to decode at replay. Both paths publish an atomic word. | [Write costs and timing](../tools/dsperate/lab/PATCHES.md#replaying-display-control) |
| [dual-select](../tools/dsperate/dual-select.patch) | Select the two layers needed for effects in one ordered pass. Define `DS_NO_DUAL_SELECT` for one pass per layer. | [Screen pairs and stack](../tools/dsperate/lab/PATCHES.md#choosing-both-layers-for-effects) |
| [packed5](../tools/dsperate/packed5.patch) | Keep a bounded 16-bit sampling copy for large format 5 maps. Define `DS_NO_PACKED5` for 32-bit sampling. | [Storage and reuse costs](../tools/dsperate/lab/PATCHES.md#packed-reads-of-compressed-maps) |
| [tex5-holes](../tools/dsperate/tex5-holes.patch) | Build the format 5 transparency grid while decoding. Define `DS_NO_TEX5_HOLES` for the separate scan. | [Grid costs and tests](../tools/dsperate/lab/PATCHES.md#transparency-while-reading-selectors) |
| [tex5-table](../tools/dsperate/tex5-table.patch) | Decode four format 5 texels per lookup. Define `DS_NO_TEX5_TABLE` for scalar lookups. | [First use and reuse](../tools/dsperate/lab/PATCHES.md#looking-up-a-full-row-in-registers) |
| [early-rgb](../tools/dsperate/early-rgb.patch) | Read vertex colors before preparing the material. Define `DS_NO_EARLY_RGB` to restore their order. | [Worker counts and stack](../tools/dsperate/lab/PATCHES.md#starting-vertex-reads-earlier) |
| [still-pictures](../tools/dsperate/still-pictures.patch) | A picture that is already there is not drawn again (`gpu.cpp`, `render3d.cpp`). A 2D screen stands when its registers, palettes, sprites and the screen memory it can reach are what it was last drawn from, and the panel's buffer still holds that picture. Anything the program draws over a buffer (crosshair, volume bar, a message) makes the next picture there whole. A game with 3D on both screens hands over two small scenes in turn, so a scene is also compared with the one before the last, whose picture is still in memory. `DS_2D_KEEP=0` and `DS_3D_AGAIN=0` turn them off | `test_gpu`: two machines with the same random writes, one drawing every picture; `again_scenes`: scenes shown in turn with random changes. On C without a screen, 3,600 pictures and their sound the same: 42% less processor time in Hotel Dusk, 35% in Okamiden. On A with screen and sound on, seconds 30 to 90 from power-on: 802 to 643 ms a second in Hotel Dusk, 434 to 263 in Okamiden, two runs each. Where every picture changes the check costs at most 0.4% (B, Pokemon Black 2 and Dogz, two runs each) |
| [birdos](../tools/dsperate/birdos.patch) | Nothing of the emulation. `--defaults FILE` and `--default KEY=VALUE` are settings under the player's own file, so an update reaches everything the player left alone. Built with `DSPERATE_BIRDOS`: the volume bar, and birdOS's menu inside the game, whose QUIT GAME ends DSperate at once, with the save and the position written as always | [test-dsperate-host.py](../kernel/rocknix/tests/test-dsperate-host.py) (what is said, rows, picks, power off, no plane), and the bar in the real program's pictures (emulated) |

**Save cartridges.** [chip-test.py](../tools/dsperate/chip-test.py) builds a small DS program for each kind of save
chip, 512 bytes to 1 MB, behind an infrared eye as in Pokemon Black 2, and with codes no list knows (`1mz` is a second kind of 1 MB). It reads the whole
chip at the start, and a press of A writes the next turn over all of it, so a save that got lost, came back old or was
read wrong shows at the next turn. `chip-test.py read SAVE` checks every byte of a save file.

On a handheld the saves of these cartridges went back and forth between DSperate and DraStic for chips of
128 KB to 1 MB, for a second player, and in Chrono Trigger (64 KB) with its own progress. DraStic does not take our
cartridge with a 512-byte or 8 KB chip, and no real game with such a chip has been tried.

Tried and dropped: letting a read of DISP3DCNT go on without waiting for the 3D commands (a7cfe508).
Mario Kart's waiting reads fell from 5,642 to 912, but a picture took 6.73 ms instead of 6.61 in all three
rounds, and Chrono Trigger and Pokemon Black 2 gained nothing (B, slot9). The game then ran into the same wait a little later.

Tried and dropped: letting the sound mixer catch up only where the game could notice (sound-notice). Computer
tests agreed and three games sounded the same on B, but Mario Kart's sound changed both
times, and with the repair it gained nothing (7.78 and 7.75 ms a picture).

Tried and dropped: the line ends of flat polygons with vector instructions (flat-edges). Identical pictures,
but on B Dogz took 6.76 and 6.74 ms a picture, Hotel Dusk 3.31 and 3.34.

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

## Adding your own DraStic

Decided 2026-12-25: DraStic's author did not answer, so no build or image carries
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
card that left the DS part out says the part is missing instead, as before.

Decided 2026-12-26: DSperate becomes an optional part that a person adds. With it, and
without a copy of DraStic, DS games open in DSperate without a question. With both,
DraStic stays the usual one.

**Going back** to an older build works as before: it runs its own DraStic from
its own SYSTEM.

**Another DS emulator** can stand beside this: the folder is DraStic's alone, and
the `ds` part and menu name the console.

**How sharp its 3D is** (decided 2026-12-25; host-tested, on no unit). The DS's own size is the
default. **Settings > Games > DS 3D** has "Sharper", which draws four times the dots; heavy
games may drop pictures. The row is there only with a DraStic on the card. A change of the row
is written to DraStic's settings at the next start of a game, once, and what is picked in
DraStic's own menu after that stays (`start_drastic.sh`). File: `Bird/state/ds-3d`.
