# Emulators

What birdOS changes in each emulator, why, and what it gave. How all of them share screen, sound, clocks and
settings is in the [gaming stack](GAMING_STACK.md).

| System | Here | More |
| --- | --- | --- |
| Every RetroArch system | [What a start leaves out](#what-a-retroarch-start-leaves-out) | [RETROARCH_LATENCY](RETROARCH_LATENCY.md) |
| Game Boy Advance | [Version](#mgba-version), [starting while the file comes in](#starting-while-the-file-comes-in), [a start without a white flash](#a-start-without-a-white-flash), [tilt and turn games](TILT.md) | |
| Arcade | [Names, files and graphics](#arcade-games-names-files-and-graphics) | |
| PlayStation | [Two faults of the translator](#playstation-two-faults-of-the-translator), repaired. [The version of December 2026](#pcsx-rearmed-version) since build 27 | |
| Nintendo 64 | [Pictures read back by the graphics chip](#why-soulcalibur-and-f-zero-x-show-few-pictures) | [ParaLLEl N64](../tools/a53/gaming-trial/PARALLEL.md) |
| Dreamcast | [Soulcalibur's pictures and sound](#soulcalibur) | [KEPT_CODE](KEPT_CODE.md) |
| PSP | [PPSSPP 2.0.2](#wipeout-on-psp) | [PPSSPP_HANG](PPSSPP_HANG.md) |
| Nintendo DS | [A start on black](#ds-games-start-on-black) | [DSPERATE](DSPERATE.md) |
| Saturn | | [SATURN](SATURN.md) |

## What a RetroArch start leaves out

In every build since 20. On A at 1416 MHz a Game Boy game shows its first picture
241 ms after the press when everything is in memory. About half of that was work no game asked for.
[bird-lean.patch](../tools/system/bird-lean.patch) takes it out for every RetroArch system:

| Before, at every start | Now |
| --- | --- |
| All 35 core descriptions read and parsed, twice | One. The rest when a menu page asks about another core |
| The core opened, asked its name, closed, opened again | Opened once |
| Five searches for pads, keys and mice by libudev, about 1,500 opened files | `bird-dev`'s records, about 30 ([bird-udev.h](../tools/system/bird-udev.h)) |
| Keyboard layouts compiled, 31 files, on the panel | Only with a keyboard that has letters or digits |
| 256 letters drawn for each of four fonts, and the 2 MB font file read four times | Letters when a text needs them, the file mapped once |
| 14 icons read, unpacked and uploaded, 3.6 MB | When the first message, indicator or volume bar is about to show |
| A second connection to PipeWire for a microphone | When a core opens a microphone |

A full start on the x86 host, against a headless screen: 387 opened files before, 304 now (this host has no input
devices, so the search isn't in there), and 45 million instructions in FreeType became 7. The menu, a message, a saved
state, pause, fast-forward and the volume bar look the same to the pixel in both builds.
[check-input.py](../tools/system/check-input.py) played 340 scripts with pads, a keyboard and a mouse that come and
go, and both builds read the same in every frame. A pad's place as player one follows libudev's order
([test](../kernel/rocknix/tests/test-bird-udev.py)).

**Left in, with a reason:** Mesa's own search for the display device (ten walks through `/sys/dev/char`, about 30 ms of the
trace, in libdrm), 27 shared libraries (about 24 ms), PipeWire's ten client modules.

**Written, off, no handheld yet.** `later_libs=1` in [apps.sh](../tools/system/apps.sh) takes five of those libraries out of
the start: xz, Fontconfig, xkbcommon and two of Wayland's. Most games never call them. [later-libs.py](../tools/system/later-libs.py)
writes stand-ins that load a library at the first call. Built from the same files, RetroArch then opens 23 libraries instead
of 28 and the loader resolves 9% fewer names (counted on a computer). Xdelta patches, letter keyboards and fonts work as
before. With the switch on, take the five out of [first-game.txt](../tools/system/first-game.txt) too.
[libdrm-once.patch](../tools/system/libdrm-once.patch) is for the search: it reads each device's entry once for each
program. No recipe uses it yet.

## mGBA version

The version is 0756cfb (libretro/mgba, 8 Dec 2026) since build 14. The numbers here are from a computer.

| Version | What it is |
| --- | --- |
| affc86e (Jul 2025) | The July 2025 rebase. muOS 2508.4 rolled back to it on the RG34XX SP. |
| c758314 (Oct 2025) | The previous pin. One commit on affc86e: GBA sound is resampled inside the core with mGBA's sinc to the rate RetroArch reports (48 kHz in managed sessions). |
| 0756cfb (Dec 2026) | Current. Sound leaves the core at a fixed 65536 Hz through exact power-of-two steps (517e518c), and RetroArch resamples once. ROCKNIX moved to e31759b, four commits earlier. |

**Speed.** x86 host, all three built with birdOS's two save patches, a
generated test ROM ([mgba-test-rom.py](../tools/system/mgba-test-rom.py)),
3600 frames, median of three, RetroArch at 48 kHz. Core time per frame, ms:

| Game's sound rate (SOUNDBIAS) | affc86e | c758314 | 0756cfb |
| --- | --- | --- | --- |
| 32768 Hz | 0.89 | 0.77 | **0.46** |
| 65536 Hz | 0.46 | 0.78 | 0.47 |
| 131072 Hz | 0.91 | 0.80 | **0.48** |
| 262144 Hz | 0.94 | 0.83 | **0.51** |

Under callgrind, c758314 spends 29% of its instructions in
`mAudioResamplerProcess` (16 double-precision taps per output sample, each a
function call into the ring buffer); emulation itself is the same in both.
RetroArch's own sinc resampler (quality 2, as birdOS sets it) costs about
0.14 ms more per second of sound at 65536 Hz input, which is small against
0.3 ms per frame. This also explains muOS's report: c758314 resamples the
many games that use 65536 Hz, which affc86e passed straight through.
Host instruction and time counts are not device latency.

**Sound.** 0756cfb's output correlates 0.984 (32768 Hz) and 0.997
(131072 Hz) with affc86e's sinc output at the same rate, arrives 14 and 5
samples earlier, and no frame came without sound. Its 2:1 and 4:1 steps
average samples, a weak filter; c758314's sinc never narrows for those
rates, so neither version filters them properly.

**Other changes since c758314.** The prefetch stall fix (26b1d85a), which
slowed games such as Advance Wars in emulated time (libretro/mgba #307),
DMA latching and address fixes, FIFO DMA source width (31223bd5), and BIOS
and ROM files opened through RetroArch's VFS. Saves still go through
RetroArch's memory, unchanged.

**Recipe.** Upstream deleted Makefile.libretro. [cores.sh](../tools/system/cores.sh)
builds the CMake libretro target with the old goadvance flags on the A53
plus `-ffast-math`, since the target appends `-O3`. The goadvance
`USE_RENDER_THREAD` was never read by the source, so nothing is lost. The
settle patch only moves to `src/core/serialize.c`, and
[check-mgba.c](../tools/system/check-mgba.c) gives the battery code a board,
which now owns the clock. Both save checks pass on the host for all three
versions.

**Rerun.** `python3 -B tools/system/mgba-test-rom.py DIR`, then build
[mgba-bench.c](../tools/system/mgba-bench.c) with RetroArch's
`libretro-common/include`, `audio/resampler/drivers/sinc_resampler.c` and
`memmap/memalign.c`, and run `mgba-bench CORE.so DIR/test0.gba 3600 48000`.
It builds and runs on the unit too.


### Starting while the file comes in

In every build since 20. A GBA game waited until RetroArch had read all of
its file (16 MB: 0.7 s from the card, [23.8 MB a second](SD_CARD.md)), unzipped it and summed it, and mGBA had
copied it and summed it again. Now two patches and one header let it start at once:

- [bird-arrive.h](../tools/system/bird-arrive.h) in RetroArch gives the core an address and fills it on a
  thread, from a plain file or a zip. A part that isn't there yet can't be touched: whoever reads it waits for
  exactly that part. The kernel is built without `userfaultfd`, so a signal handler does the waiting. A damaged zip or
  an unreadable card ends RetroArch before the game can save anything.
- It is used only for a core that says it keeps the data in place, and with no patch file beside the game.
  [mgba-arrive.patch](../tools/system/mgba-arrive.patch) says so, and takes the sum from the zip or makes it on
  a thread. Games with a clock or rumble also lose a second copy of the cartridge.

[check-arrive.py](../tools/cloud/check-arrive.py), x86 host, files arriving at the card's speed. The machine after 1
and 90 pictures is the same byte for byte with the old and the new core in every row:

| 16 MB cartridge of our own | First picture before | Now, plain file | Now, zip |
| --- | --- | --- | --- |
| reads its first megabyte | 763 ms | 8 | 7 |
| reads far parts at once | 758 | 68 | 73 |
| Pokémon Ruby's header and sum, with clock | 765 | 729 | 7 |
| The same header, another sum (a hack) | 765 | 715 | 7 |

Without a zip, those Pokémon headers wait for the sum that tells a hack from the game. So does a file
whose size is no power of two (mGBA copies it), and one pirate cartridge starts again when its sum shows
what it is. The patched RetroArch itself, built for x86, shows one picture and closes after 60 ms
instead of 752.

### A start without a white flash

Two patches. The first, in build 33: a Game Boy Advance is white while its display is off, and a game that has
just started hasn't switched it on yet. On the console its maker's logo is there before that. mGBA leaves the logo out,
so the white came right after the menu. C with build 24, its screen read at every refresh: 33 ms in one game, 450 ms in another,
and 33 ms for a game that goes on from its position. [mgba-first.patch](../tools/system/mgba-first.patch) draws black until the game
shows its first line, after a restart too. A display that a game switches off later is white as before.

x86 host, five test cartridges of our own, 600 pictures each, the old core against the new one: only the white pictures
at the beginning differ (7 in one, 1 in each of the others), and sound and the saved position are the same byte for byte
after every picture. [check-mgba.c](../tools/system/check-mgba.c) checks start, restart, a loaded position and a
display that comes on in the middle of a picture.

On a handheld with build 24 (2026-12-27), the panel watched in 19 starts of two games: white for 283 and 33 ms when a game began anew and for 33 to 47 ms from
a position; none in ten starts of the new core. The game's own first picture comes when it did: 585 to 617 ms after the press instead of 586 to 605, from a
position 173 to 190 instead of 200 to 202. In the second game it is 816 to 853 instead of 814.

The second is in no build yet. Many games light the display and show plain white themselves, to go on from the white
of the console's logo: Metroid: Zero Mission for 2 pictures and a fade of 3, Mario Kart Super Circuit for 28, Kirby's
Dream Land for 27 and Rayman (Game Boy Color) for 20. After birdOS's black that is a flash. Now a start on plain white
or gray is shown as black, in mGBA and in Gambatte, by one rule ([bird-white.h](../tools/system/bird-white.h)): it
ends for good at the first picture that is neither black nor one plain white or gray, at a loaded position, or after
150 pictures (2.5 s), so a game that stays white is not left black. Running ahead, which loads a position at every
picture, does not end it. A Game Boy emulator's first picture is the logo the console's start left, on white, for one
picture: it is black too. A colored palette's light color is not white and is shown.

On a computer (2026-12-28), 12 games, the emulators of build 33 against the new ones, 600 pictures each, also with a
restart and with running ahead: only plain white or gray pictures and Kirby's logo differ, each now black, sound is the
same byte for byte, and a position loaded on a white picture shows white as before. The new emulators were built with
other compiler settings than a release, and no handheld has run them.

### DS games start on black

In no build yet. DraStic shows a screen that the game has not switched on as white: 784 ms of it
at the start of one game on C, from 572 ms after the press. The library beside DraStic now leaves both screens black until one of them shows
anything but white ([drastic-first.h](../tools/system/drastic-first.h)). It sees only the pictures DraStic hands to SDL. From the first
one on it no longer looks at them.

On a handheld with build 24 (2026-12-27): black until 0.80 to 0.85 s after the press instead of 0.50 to 0.54, and the game's first picture at the same
moment as before, 1.26 to 1.32 s. In between that game is white for 0.46 s by itself, on both screens, before its logo fades in.

### DS games that stayed black

In no build yet. Now and then a DS game opens with its sound started and both screens black for good.
Select + Start leaves it, and the next opening is fine. The library beside DraStic now changes the order of its start, to avoid it
([drastic-start.c](../tools/system/drastic-start.c)). One game on two handhelds with builds 33 and 35, up to 2026-12-29:

| Black openings | As installed | With the change |
| --- | --- | --- |
| As a person opens a game | 3 of 622 | 0 of 100 |
| A display program already waits, a trial that is in no build and brings the fault out | 11 of 291 | 0 of 200 |

100 ordinary openings are too few to show it by themselves, the second row does. The first picture comes as before: 802 ms after the press
with the change and 803 without, the slowest 853 and 842. Sound, the way back to the menu, a save slot and an in-game save
are as before too. Not tried: headphones.

## Positions across core updates

Between December 25 and 28, 2026, four cores moved to a newer upstream version. For each, save states made by the old
and by the new version were found to open in both:

| Core | Versions | Where it was checked |
| --- | --- | --- |
| Genesis Plus GX | e48a3717 to 5d0164bc | Computer and handheld (bf5d21ced) |
| PicoDrive | c4332d60 to dbdec263 | Handheld (ed011bc78) |
| Beetle VB | 8f837eb to 3d8052c | Handheld (1bac3a386) |
| PCSX-ReARMed | 228c14e to e18c574 | [Its own section](#pcsx-rearmed-version) |

The results are for those builds, not for every later patch. Several cores that kept their upstream version gained
patches of ours in the same days. Unless a patch's own section says so, states from before and after were not
compared. A format number in `state-formats.tsv` that didn't change is no proof either.

## Cartridge behavior and sound

The source recipes apply the following corrections before compiling the cores.
The [isolated checks](../tools/cloud/core-accuracy/README.md#checks-for-individual-fixes)
use the pinned inputs, including the functions that the ARM builds use.

| Core | Behavior | Regression check |
| --- | --- | --- |
| A5200 | The quadratic stick setting takes effect. RGB565 uses all six green bits in the palette, ghosting and on-screen keys. | Switch linear to quadratic and back. Pure green packs to 07e0, white to ffff. |
| FreeIntv | Method 4 maps 8-bit RAM at D000–D3FF. Loading a different map clears that choice. Voice states leave process addresses blank in the existing fields. | Write all 1,024 addresses, check adjacent memory, restore the previous representation into a different buffer. |
| ProSystem | An A78 header with bit 4 and optional POKEY and bank switching selects the fixed ROM bank. Unrecognized combinations retain their existing mapping. | All 256 low flag bytes must select cartridge RAM in exactly the same cases. The state reader depends on that choice. |
| O2EM | The quad character pointer already includes the vertical offset. Apply it once. | Compare every pixel for 64 combinations of row and height. |
| Nestopia | N163 expansion audio uses the console clock for PAL and Dendy as well as NTSC. | Compare three rates in each region. |
| Gearsystem | Disabling FM leaves PSG output at full gain. Both state readers reapply the current setting and cartridge support after loading the chip. | Check both readers and the mixer with every combination of enable, support, force, PSG and saved FM state. |
| mGBA | Release logging filters suppressed messages before formatting them. | For 20,000 requests, 10,000 formatting calls instead of 20,000, with the same 10,000 messages. Debug output is unchanged. |

For two sets of compiled cores, use `tools/system/check-player.py` with
`--cores CURRENT --previous-cores PREVIOUS` and the usual RetroArch, compiler
and runner arguments. The counting cartridges cross between current bird-play
and RetroArch using the old core. This covers automatic resume and battery
saves in both directions, with and without the separate writer. Use numbered
slot and real-content tests too when assessing an update.

## Arcade games: names, files and graphics

In every build since 20. From loading FBNeo to its first picture, before and now,
on a cloud machine (its processors are several times faster than the handheld's; made-up games with the real sizes):

| Game | Before | Now | Memory |
| --- | --- | --- | --- |
| Pac-Man | 24 ms | 10 | 71 to 37 MB |
| Street Fighter II | 50 | 18 | 81 to 46 |
| Metal Slug | 127 | 47 | 100 to 70 |
| Street Fighter Alpha 3 | 262 | 90 | 120 to 94 |
| Garou: Mark of the Wolves | 600 | about 225 | 164 to 156 |

[fbneo-start.patch](../tools/system/fbneo-start.patch) and [fbneo-names.py](../tools/system/fbneo-names.py):

- **Names.** Every start copied the names of all 24,858 games into memory, 35 MB. The project stopped that later. We
  take its fix.
- **Finding the game.** It was compared with every name, which reads 5 MB of the core from the card. Now a list of
  numbers, 100 KB, answers that.
- **Files.** The driver asks for one file after the other and waited for each to be unpacked. Three threads now unpack
  them ahead of it, 32 MB at most.
- **Graphics.** CPS2's unscrambling and Neo Geo's sprites run on four cores.

[check-fbneo-start.py](../tools/cloud/check-fbneo-start.py) starts the old and the new core with made-up games that
have the right names, sizes and checksums, and compares every large block of memory, the pictures and the sound.
400 random sets of up to 40 MB, 150 of them split from their parent, and eighteen chosen ones: none differs.

## PlayStation: two faults of the translator

Mortal Kombat Trilogy stopped for good after its title in 5 of 15 starts on C. With both repairs none of 40 starts did, by turns with the old emulator.
Tobal 2, Wild Arms and Castlevania Chronicles draw and sound exactly the same with both repairs as before when the second thread is off, and take the same time for a picture with it on.

**A call left its return address out.** This is what stopped the game. The translator keeps constants in registers. When the register for the return address held a
constant right before a call, the call took that for its own address and didn't write it, and the function came back to a wrong place (here address 1). It depends on where a block of
code begins. The emulator translates on a second thread and an interpreter goes on with the game meanwhile, so blocks begin at more places than without the thread.
The project repaired it on December 19, 2026 (215c4a7, one line): [pcsx-fixes.patch](../tools/system/pcsx-fixes.patch).

**Old code came back.** When a game wrote new code to the place that was being translated (loading its next part, for example), the old translation could be kept as the right one.
The translation read the game's memory, and at the end took a copy of that memory to recognize the code later. With new code written
in between, the two didn't belong together. The emulator marked the translation as outdated, then found the copy equal to the memory, and used it again. Now the thread takes the
code once, and translates and keeps that. A second, much shorter gap was in the order of two questions, "is it being translated" and "is
it translated already": a translation that was done between them was missed. [pcsx-thread.patch](../tools/system/pcsx-thread.patch).
No game is known yet that this one helps. On C a small program that changes its own code 3,000 times ran the old code after almost every change before, and never after.
The project's own test program shows it too: 42 of 100 runs of our version failed, 0 of 200 with the repair. The project had not repaired it by December 26, 2026.

**Without the second thread** (`pcsx_rearmed_drc_thread` off) neither fault shows in this game. The thread stays on, because the game then waits while its new code is
translated. The average over 5,400 pictures from the start is the same, but on C at 1416 MHz the longest picture takes 196 ms instead of 35 in Soul Blade, 87 instead of 23 in Tobal 2, 37 instead of 23 in
Mortal Kombat Trilogy, 33 instead of 11 in Wild Arms, 33 instead of 8 in Castlevania Chronicles and 23 instead of 18 in Vagrant Story. A refresh is 16.7 ms.

**To find such a fault:** a freeze that comes in one of four starts can be made to repeat. A lab version of the emulator waited for the thread for a number of blocks drawn from a seed instead of for as long as
the thread needed. One seed froze every time, and one run for each candidate was enough
([lab patch](../tools/a53/gaming-trial/psx/README.md)). [playstation-random.py](../tools/cloud/core-tests/playstation-random.py) makes up programs and compares the translator with the interpreter.
Build 22's version goes wrong in 23 of 100, the repaired one in 20, December's in none of 240. Run it on every new version before a handheld gets it.

## PCSX-ReARMed version

Since build 27 the PlayStation emulator is e18c574 (libretro/pcsx_rearmed, 14 Dec 2026), 304 commits after 228c14e (Aug 2025), which
builds up to 26 have ("the pin" below). Everything here but the parts "On C" ran in qemu-user on generated or freely licensed programs.

**A mistake in builds up to 26.** The AArch64 core draws everything on the
emulation thread. Our recipe sets the "threaded rendering" option to `sync`, but
the H700 platform block never defines `THREAD_RENDERING`, so the option is not
compiled in. The newer core has a new graphics thread that any plugin can use,
and turns it on by itself with two or more cores.

**Work per frame.** Millions of AArch64 instructions, recompiler thread off so
that runs repeat, 300 frames, our own checksums left out. The emulation thread is
what a frame waits for, plus whatever drawing is still unfinished at the end.

| Program | All threads, pin | Newer | Emulation thread, pin | Newer |
| --- | --- | --- | --- | --- |
| Generated scene: 60 lit textured cubes, sprites, 24 voices, reverb | 5.02 | 4.30 | 5.02 | **2.33** (-54%) |
| PSn00bSDK balls | 3.64 | 3.70 | 3.64 | **1.77** (-51%) |
| PSn00bSDK tilesasm | 1.87 | 1.92 | 1.87 | **1.11** (-40%) |
| ps1-tests spu/playback, sound only | 2.32 | 1.42 | 2.32 | **1.42** (-39%) |
| PSn00bSDK render2tex | 1.37 | 1.32 | 1.37 | **0.97** (-29%) |
| n00bdemo, 640 x 480 | 2.85 | 2.83 | 2.85 | **2.10** (-26%) |
| PSn00bSDK billboard | 1.18 | 1.15 | 1.18 | **0.95** (-19%) |
| PSn00bSDK fpscam | 1.31 | 1.34 | 1.31 | **1.14** (-13%) |
| ps1-tests mdec/movie | 1.39 | 1.34 | 1.39 | 1.34 (-4%) |

In the generated scene sound costs 44% less and drawing 9% less. Total work is
between 39% lower and 3% higher here (7% higher while reading a disc, where the
newer core read 12% more in the same time), so battery should hardly change, but a
second core wakes each frame. None of this is time: cache misses and waits are not
counted. The stripped core grows from 1719 to 1727 kB and its zeroed memory
shrinks by 1.4 MB.

**Correctness.**

- **3D maths:** ps1-tests' recorded console results, changed only to go on after
  a failure. The pin passes 561 of 1150, the newer core 1138 with its recompiler
  and 1150 with its interpreter. Many of these use operand bits few games use.
- **Drawing:** the converted arm64 assembly gave the same pixels as the C version
  in 200 random runs of 300 batches each, 120 of them at enhanced resolution. In
  40 ps1-tests programs the two cores end with the same video memory, apart from
  the mask bit of see-through untextured shapes (now cleared, as documented for the
  console) and a few pixels in two tests of undefined overlaps and texture reads.
  Two console checks that the pin failed now pass, and none got worse.
- **Pictures:** once started, the generated scene is identical, picture for
  picture, on both, also through a real boot with the free OpenBIOS (1200 of
  1200). The graphics thread changed no picture and added no frame of delay.
- **Repeatability:** with default options five runs of the pin gave three different
  picture sequences, because recompiling on another thread changes its timing.
  In three of the five the scene stayed silent: its sound upload was lost. Nine
  runs of the newer core gave one picture sequence, always with sound. A few
  samples can still differ between runs.
- **Sound:** envelopes were rewritten to the current console documentation, so
  output is not sample-equal. Loudness per 50 ms mostly stays within 5%.
- **Disc:** reads from CUE and CHD gave the same bytes, and a disc's audio track
  plays the same.

**Saves.** States are the same size, and each core takes the other's. In six
programs, and during a disc read, 199 of 199 pictures after the resume (198 in
balls, on either core) match an uninterrupted run, in both directions. Sound returns
at once, with 0.8 to 1.05 times the usual loudness in the first 50 ms. So `state-formats.tsv` can keep number 1. The first
memory card is still the 128 KB that RetroArch holds, byte for byte.

**What changes with the pin.** Three small patches of ours and the disc code:

| Change | Why |
| --- | --- |
| Four default options | One memory card: the second one would lie in the save folder, outside the saves birdOS looks after. Both helper threads on, because four cores are a fact here. No message such as the BIOS name over the game |
| The picture after a load | A position loaded while the game stands still, at a pause or a question, left the old picture on the screen, or black, until the game drew again. The pinned core shows it at once, the newer one didn't |
| BIOS files of other regions | A start read each region's file in full to learn its region, although it had just read that. With three files on the card that is 1 MB less |
| [disc-fast.py](../tools/system/disc/disc-fast.py) | The core brings its own fast unpacker for CHD, and ours takes its place. Its checksum has a new name |

A check runs in the recipe: a program that paints the
screen and stops, saved and loaded into a new session.

The core looks at every file of the BIOS folder at each start. How long that takes has to be
measured on the card.

With these changes, 15 free programs show the same 700 pictures on both cores (the generated scene
one picture later), and positions go from each core to the other. Nothing is left in the save folder.

**Rerun.** Build [ps-bench.c](../tools/system/ps-bench.c) with libretro-common's
`libretro.h`, and the [scene](../tools/system/ps-test-scene.c) and
[disc](../tools/system/ps-test-disc.c) programs with PSn00bSDK.
`ps-bench -n 600 -H hashes CORE.so scene.exe` prints one line of checksums per
frame, `-s 400:FILE` and `-l FILE` save and load a state, and
[ps-count.py](../tools/system/ps-count.py) gives the table above. ps-bench also
runs on a unit. PSn00bSDK builds with Debian's `gcc-mipsel-linux-gnu`
(`-DPSN00BSDK_TARGET=mipsel-linux-gnu`) once `-Wl,--build-id=none` is added and
`elf2x` skips segments below 0x80010000.

**On C, 2026-12-26.** Four minutes a run from the menu, old, new, new, old, the clock free to change:

| Game | Speed by the sound | Emulation thread, share of a core | New drawing thread | Memory, MB |
| --- | --- | --- | --- | --- |
| Tobal 2 | 100.1 to 100.2 % in all | 55 % old, 27 % new | 23 % | 67.3 old, 66.6 new |
| Wild Arms, film | 100.1 % in all | 20 %, 14 % | 5 % | 62.5, 62.3 |
| Castlevania Chronicles | 100.3 % in all | 26 %, 14 % | 11 % | 65.0, 62.8 |

At a fixed clock a picture takes 6 to 8 % less time (Tobal 2 at 1008 MHz: 12.93 ms old, 12.05 new). From a press to the next picture on the panel it is the same: 40 ms half the time, 50 at worst, 40 presses in play and
40 after a pause for each. The new version stopped in none of 22 starts of Mortal Kombat Trilogy.

**Fifteen games on C, 2026-12-27.** Build 23's emulator against the new one, two rounds, the second in reverse order, 85 s a run at 1416 MHz: 60 runs without a failure.

- Full speed in both everywhere, no break in the sound, no wrong picture side by side.
- Processor time 2.7% less in the middle, from 10% less to 2.6% more by game. Loading and leaving take as long as before.
- Positions open both ways in all fifteen, and each game's memory card stays whole.
- Deep in four games, from a position, 240 s each: 3 to 5% less work, no break in the sound.
- A memory card saved in a game by the old one, saved over by the new one and read by the old one again: the same card each time.

**Openings a moment later.** From switching on, one game shows a picture of its opening 74 refreshes later than with the old version and another 11, then
both are within 4 refreshes again. The emulator isn't slower: the games read the memory cards, and that takes the time it takes on a console. Two changes, found on C with one
build for each step from March to December 2026, on a card without BIOS files, so with the emulator's own BIOS:

- The emulator's own BIOS reads and writes a card one sector after the other now. Before, all was there at once (886a15b6, April 25, 2026). With `psxbios.c` of the
  week before, every picture comes when it did with the old version.
- The old version always had a second card in the console, full of zeros, although the setting said none. Now the second slot is empty (034a72c9, May 2, 2026).

Owed: the [short queue test](GAMING_STACK.md#retroarch-frame-queue-on-b) again. PCSX kept the long queue only because it fell to 58.7 pictures a second, and it now has less to do before the flip.

## Why Soulcalibur and F-Zero X show few pictures

B, 1416 MHz, balanced, 2026-12-22, with the old Nintendo 64 core, Mupen64Plus-Next. Builds up to 19 have it. In 20
[ParaLLEl N64](../tools/a53/gaming-trial/PARALLEL.md) took its place, with every game's numbers. What stays from this
work is in the graphics driver and in RetroArch, and every core has it:

- **[mesa-readpixels.patch](../tools/system/mesa-readpixels.patch): a picture is read back by the graphics chip.** The CPU
  read it through uncached memory, 15 ms a picture in F-Zero X, now 0.4. Three traps in Mesa 24.0.9, each silent. A texel
  buffer holds 65,536 pixels on Panfrost and 320 x 224 has 71,680, so Mesa fell back to the CPU (read in bands of rows).
  Panfrost gave the shader the whole buffer's size in a 16-bit field, which wrapped (use the bound range). Mesa's shader
  never named the type it stores, so the Mali compiler took 16-bit floats and wrote green pixels (name it). It runs only
  for 8-bit RGBA into a buffer. 2,250 pictures read back in three games equalled the old path's.
- **`glCopyImageSubData` is a copy by the CPU on Panfrost**, 43 ms a picture there with the wait for the graphics chip.
  ROCKNIX hides it from every program ([pull request 3363](https://github.com/ROCKNIX/distribution/pull/3363)). A blit does the same.
- **The same picture is not drawn twice.** Super Mario 64 makes a picture for every second refresh. The one between was
  drawn again, took a place in the queue and rounded two refreshes up to three. A core now says "same picture"
  ([parallel-repeat.patch](../tools/system/parallel-repeat.patch) for the N64), and `bird-repeat.patch` with the gate in
  `bird-pace.h` draws and queues nothing, holding the next flip back so that each picture keeps its refreshes. A menu,
  message, shader, pause or fast forward draws as before. All 1,251 pictures of Super Mario 64 then stayed for exactly two refreshes.
- Holding the graphics chip at full clock gained nothing: it was at 600 MHz and 99 % busy both ways.

Together they brought Super Mario 64 from half to full speed (A, 60 s of play: 1,409 breaks of sound a minute became none) and
Mario Kart 64 from 56 to 99 %. F-Zero X stayed at 56 % until ParaLLEl N64 (97 %).

### Dreamcast instruction translation

The ARM64 translator implements SH4 XTRCT with a single EXTR after loading any
constant sources. A constant can have no host register at all. If both inputs
refer to the same register, shifting one in place destroys the other half.
[The translator check](../tools/cloud/check-flycast-translator.py) exercises
both cases against known answers. For two cores built before and after a change,
use the same generated discs with `--exchange` to check both readers against both
writers. Use `--no-xtrct` only for comparisons to an older core lacking the fix.
The check compares registers, interrupts, audio and state, excluding five process
address ranges from comparison. Readers receive the original bytes. The graphics
callbacks are stubs, so a game still needs a separate rendering check.

### Soulcalibur

**Pictures.** Flycast starts a new picture before the drawing thread is done and drops the old
one. Mesa scans every index list through slow memory, which makes that thread late.
[flycast-range.patch](../tools/system/flycast-range.patch) gives each draw its lowest and highest index.

### Soulcalibur's sound

**Cause.** The owner heard it choppy from power-on. Flycast unpacked each compressed disc read at once,
on the thread that also makes the sound. In 11 stalls of 57 to 225 ms that thread was running 93 to
99% of the time, never waiting for the card, a core or the graphics thread. The option
behind it is `gdrom_fast_loading`, "inaccurate" and on by default.

**Fix.** [flycast-ahead.patch](../tools/system/flycast-ahead.patch) unpacks on another thread and
delivers a sector in 0.4 ms, two and a half times as fast as a real disc. DuckStation reads its
discs beside the game for the same reason. The option is off now, under a new name, so a card that saved the old
one gets the fix, and a saved position no longer brings the old setting back.

**Both go in together**, since 2026-12-23 on `main`. The fight reads from the disc all the time, so the first pays for the
second: alone, the range patch keeps the emulation thread busy 97% of the time and breaks the sound.

A, build 15, 1416 MHz, two runs or more each, same day. The build measured is the recipe's own (`fd2e2429`):

| | Before | Now |
| --- | ---: | ---: |
| Soulcalibur, fight, pictures a second | 37.4, 37.7 | **55.5, 55.5** |
| the same with the range patch alone | | 54.6, but 36 breaks of sound a minute |
| Soulcalibur, fight, breaks of sound a minute after 20 s | 2, 0 | 2, 0 |
| Soulcalibur, intro, breaks | 7, 7, 7 | 2, 1, 1. One is the game's own |
| Same moment of the intro | | 1.3 s sooner |
| Emulation thread busy in the fight | 91% | 93% |
| Power Stone, fight, pictures a second | 41.0, 37.7 | **51.1, 49.5** |
| Crazy Taxi, pictures a second | 34.1, 34.2 | 35.9, 35.7 |
| ChuChu Rocket, music from the disc, pictures a second | 59.9, 55.1 | 60.0, 54.4 |

- **Nothing loads later:** title and play in the last three games came at the same moment or up to
  0.9 s sooner (pictures every half second). Game speed was 100% and the sound had no break in 20 s of play.
- **Pictures:** 18 pairs by eye, no fault. **States** load both ways between the core before and this one.
- **Not tried:** changing discs, sound while loading in the three games, WinCE games (they keep the old way).
- [How it was measured, and what the thread does](../tools/a53/gaming-trial/README.md#soulcaliburs-intro-where-the-sound-stops).

**What is left**

- After a position is loaded every version breaks 9 to 15 times a minute for 20 s. The emulation
  thread is translating the game's code again. Keeping that code across a load is an idea, not tried:
  [it depends on how many blocks a game translates again](../tools/cloud/flycast-translation-budget/README.md), not counted yet.
- 68% of that thread is the game's own translated code. Only a better translator would make real room.
- Threaded rendering off is the usual advice ([Flycast issue 1062](https://github.com/flyinghead/flycast/issues/1062)).
  It is much worse here (255 breaks a minute). Keeping the game off CPU 0 is worse too.
- `flycast-wait.patch` waits for a picture instead of dropping it. It adds nothing once the range patch is in
  (57.6 against 57.5 pictures) and cost sound. No build uses it.
- 48 ms of sound would break up more here ([left out](AUDIO_SESSION.md#review-of-the-smaller-buffers)).

### A Dreamcast position that stood still

**Cause.** RetroArch asks a core how large a position will be, makes room and saves it. Flycast has its own thread,
which plays on in between. When the game had no list of polygons open at the question and one at the save, the position came
out 8 bytes longer than its place, or more. Our own block follows it in the file and was written over those 8 bytes: the time
at which a disc read ends. The game then waited 87 minutes for its disc. Plain RetroArch writes a small number there, a
time long past, so the fault stays hidden. It is rare: none in 20 closings on A, but a position saved in ordinary play has it.

**Fix.** [flycast-state-size.patch](../tools/system/flycast-state-size.patch). The size holds the list of now and 512 KB more
(it grew by 54 KB at most between the two calls). If that isn't enough, the position is saved with an empty list, which costs a part of one
picture. The core never writes past its place. The list itself is saved whole: before, it was as old as the last change of lists.

**Older positions.** One that lacks up to 8 bytes loads, and the disc read ends at once. So does one saved by a game that was already waiting. One
that lacks more is refused: it moves to a state slot, and the game starts fresh. That is told before the machine is touched, unless other
controllers, rumble or memory cards are plugged in than when it was saved (they change the size too), or on an arcade board: then right
after loading. Both cores load each other's positions, so the state format keeps its number.

A, build 27 with this core: the damaged file plays on and is whole after the next save, 10 of 10 closings 3 s after opening
went on, and leaving takes 119 to 124 ms as before. [check-flycast-state-size.py](../tools/cloud/check-flycast-state-size.py) makes the worst moment
with a disc of its own: 8 bytes too many before, none now.

### A Dreamcast game behind the menu

Flycast's machine runs in a thread of its own. When the in-game menu opens, RetroArch no longer calls the core, and the machine
stopped only with its next picture. In play that is at once: 289 of 290 moments. While a game loads there is no picture, and it ran on,
often over 2 s of its own time in 0.4 s. [flycast-pause.patch](../tools/system/flycast-pause.patch) makes it wait at a vertical blank
once seven have passed without a call, about 0.1 s. It counts the machine's own time, so a slow picture or a slow game never stops it. 400 pauses
on a computer, with a save, a load, a reset or nothing in between, all went on.
On A, build 27, Soul Calibur loading and the menu open for 10 s, twice each: before, the machine worked all the time and the game was far
ahead afterward; now it worked for none and went on from the same picture. The sound after the menu has no repeat and no more gaps than before.

The same patch ends a lost stop: closing right after a save hung 23 of 25 times on a computer, never seen on a handheld. Now 80 of 80 close, and 20 of 20 on A.

## WipEout on PSP

**PPSSPP 2.0.2 replaced 1.20.2** in build 20. A at 1416 MHz, the same race with
the accelerator held, 2026-12-23 and 24. Speed is the race clock against real time.

| Race | Version and skip | Speed | Pictures a second | Sound breaks a minute | Press, median and slowest tenth |
| --- | --- | ---: | ---: | ---: | ---: |
| Pure | 1.20.2, 1 | 69% | not measured | 2,148 | not measured |
| Pure | **2.0.2, 1** | **99 to 100%** | 30.0 | 11, each 2 to 8 ms | 80, 121 ms |
| Pure | 2.0.2, automatic up to 3 | 100% | 25 to 29.6 | 20 to 39 | not measured |
| Pulse | 1.20.2, 3 | 84 to 97% | 13 to 15 | 4 to 5 | 134 to 142, 168 ms |
| Pulse | 1.20.2, 0 | 25% | 16 | not measured | 125, 153 ms |
| Pulse | **2.0.2, automatic up to 3** | **100%** | 29.5 | 0 | 82, 101 ms |

- **What held 1.20.2 back** was its emulation thread, 83 to 93% busy, and not the GPU: fragments kept it
  busy 25 to 34% of the time. With skip 0, 31% of that thread searched the list of textures at each write to memory,
  and Mesa read every index of a draw that came without a range. 2.0.2 has both fixes (nuubOS's
  patches gave the older version 100% at skip 3), a faster translator, and keeps its translated code when a position loads.
- **Skipping can flash.** The owner filmed WipEout Pure's Load window flashing (2026-12-23). The game swaps its buffers
  between its own picture and the PSP's dialog, and PPSSPP decides about skipping at the swap. `ppsspp.patch` now
  draws every picture while a dialog is up. On A the old version flashed in about 30 of 120 looks, 2.0.2 in none.
  [The check](../tools/cloud/check-psp-dialog.py) fails without the change.
- **A game that flips twice stood at 60%** because of PPSSPP's own speed limiter. An action game hands over each picture twice, the second time with no
  time in between. The limiter then forgot how late the game was, and waited a full step for the next picture. It now keeps that, and skips
  only when more than one refresh late. Its fight on A, trial programs (2026-12-26, OpenGL, not installed): without skipping 61 to 97%
  speed, with automatic skipping 13 to 30 pictures a second at full speed. Button to picture went from 99 to 67 ms. It costs half more processor time
  there. WipEout and Burnout Legends keep their speed. More short holes in the sound came with it, 14 to 21 before and 87 to 109 after in 50 s. The
  sound server's threads at real-time priority close them to 0 or 1, so the two belong together. [The check](../tools/cloud/check-psp-limiter.py) fails without the change.
- **Short presses were lost with OpenGL.** One thread draws and takes the buttons, and it did so only once for each picture. With pictures
  100 ms apart, a press could be over before the game looked: 34 to 46 of 140 presses of 60 ms in one action game on A, and 7 of 140 of 100 ms. It now looks every
  2 ms while there is nothing to draw, and none were lost (trial programs, 2026-12-26, not installed). That costs about 1 processor second in 50. Together with
  the change above, press to picture there went from 113 to 120 ms to 70 (middle) and from 155 to 95 (95th), up to the display system, not the panel.
- **Start and exit on A:** first picture 1.56 to 0.93 s in Pure and 1.35 to 0.98 s in Pulse, leaving 0.64 to 0.38 s
  and 0.85 to 0.38 s, memory 127 to 140 MB against 134 to 136.
  A start no longer makes tables, fonts and menu icons that nothing shows yet, and
  [psp-boot.patch](../tools/system/psp-boot.patch) lets the game run as soon as it is loaded.
- **Positions:** 2.0.2 goes on from one that 1.20.2 saved, in both races. A damaged one says so and the game starts normally.
- **15 games**, 2026-12-24 (A for the first nine, C for the rest, muted, 1416 MHz, 105 s each from power-on): full speed and no crash
  in all of them with both versions. 1.20.2 shows 7 to 15 pictures a second of the 30 or 60 a game wants, since it runs with skip 3.
  2.0.2 with automatic skip shows **all** of them in every game, with a fixed skip of 1 half of them in seven. Leaving is faster in
  every game, by 30 to 410 ms. A start takes about 45 ms longer (1,300 against 1,345). Nine of the 15 were still in a menu or at a question.
- **Less work at the start, on C** (Ridge Racer, ten starts each by turns, everything in memory, build 20's PPSSPP against 19's): the first
  visible picture after **0.79 s instead of 1.34**, the sound card 35 ms sooner, the menu back after 0.26 s instead of 0.33.
- **Holes in the sound of a heavy game** come from the way to the speaker, not from PPSSPP: [sound under load](SCHEDULING.md#sound-under-load), repaired for build 24.
- **Tried and taken out: keeping just as much sound ready as the game needs.** PPSSPP 2 has two mixers and birdOS uses the newer one (`GranularMixer`), so our first version, in
  the older one, did nothing in builds up to 23. Moved to the newer one it was 8 to 29 ms sooner in a model. On A it was not (December 26, 2026, two runs of 50 s each): one action game held 66 to 72 ms instead of
  46 to 51, Burnout 62 in place of 48 and 63 with peaks of 175 ms. The mixer runs dry 0 or 1 time in 40 s with or without it.
- [psp-speed.patch](../tools/system/psp-speed.patch) joins the 27 changes in the
  [offline PPSSPP checks](../tools/psp-cpu/README.md). The checks reproduce the joined patch byte for byte.
  Translated code takes fewer jumps. Eligible vertices go straight into a mapped driver buffer.
  A failed map uses a local buffer. Limiter, sound, buttons and saves are untouched. Timed on C as a trial program (2026-12-28, not installed), processor
  time for each picture drawn, emulation and drawing thread: a race 8.8 and 13.5% less, a fight 6.1 and 16.4%, a car race 2.9 and 8.0%. With birdOS's
  own settings one race went from 35 to 41 pictures a second, and gaps over 50 ms from about 240 to 80. Positions open both ways.
  On a computer in emulation, with today's build and the patched one side by side: of PPSSPP's 584 PSP test programs the same 421 pass on both, the rest print the same,
  and the pictures of 164 tests and about 100 demos are identical, apart from three demos that show the time or random lines and differ between two runs of one build too.
- **Settings:** automatic skip, at most three, and the newer sound mixer (`AudioSyncMode = 0`), which doesn't change the sound's speed.
  `DepthRasterMode` 1 gained nothing. birdOS writes both at every start; what a person sets for one game stays.
- Saving, closing, resuming and achievements: `tools/cloud/check-psp-resume.py`.
- **A game's own save** is several files. PPSSPP wrote over them one by one, so a power cut in between could damage a save. Now all
  are written beside the old ones, then take their places, `PARAM.SFO` last. Before the first one moves, a note in `SAVEDATA` holds the whole
  save. What was cut off is written again from it, before the next save and the next start of any PSP game. While the card doesn't
  let that happen, the game can't read this one save, and no save is written. If the card can't give back the note itself,
  no save is read or written for a minute. Then the note is set aside, or no game could ever save again. The note of an older build is finished too. As people share
  save folders, a note may only name files in one folder of `SAVEDATA`, or nothing of it is done (`BirdSaveFiles` in
  [bird-psp.h](../tools/system/bird-psp.h), [check-psp-files.cpp](../tools/system/check-psp-files.cpp)). It happens on PPSSPP's own save thread, so the game doesn't
  wait. Homebrew that writes files by itself is not covered.
