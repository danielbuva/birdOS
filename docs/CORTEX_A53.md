# How the H700's Cortex-A53 behaves

What our processor does with real instructions, so that a change to code starts
from a rule and not from a guess. Every number says how it is known:
**measured** on a handheld, **emulated** (counts, not speed) or **estimated**.
The tools never change a build. A change goes into the source or the recipe,
where it can be read and rebuilt without them.

Measured on A, core 3, 1416 MHz, 2026-12-23, best of five, with
[core_model.py](../tools/a53/README.md#what-the-core-does-with-short-sequences).
A Cortex-A53 r0p4 (`410fd034`), four cores, 32 KB instruction and data caches.

## Rules for code

Two instructions start in a cycle if they need different units.

| Rule | Measured |
| --- | --- |
| **Start a loop or a jump target on an 8-byte address.** After a taken branch the core fetches one aligned pair. A target in the second half of a pair wastes one start. 16, 32 or 64 bytes bring nothing more | One cycle each time round for a loop with an even number of instructions, at every length from 4 to 16. This explains the old finding that a shift of four bytes changed a copy loop by 20%: it was one cycle in five |
| **A taken branch forward costs 2 cycles**, 3 to a target off the grid. The branch back to a loop's start is free, also when the body takes branches forward. A call and its return cost 2 each | A loop with one to three taken branches inside: always 2 for each, none for the loop |
| A jump through a register costs 3, guessed right | `br` and `blr` in a loop |
| A wrong guess costs about 9 cycles more | estimated from a random branch |
| One load or store a cycle. **`ldr x` starts beside any other instruction.** GCC 14's own table says it can't | 1.0 cycle for `ldr` and `add` |
| **`ldp x, x` takes the port for two cycles and leaves one start unused.** Two `ldr` cost the same and leave both free. `stp x, x` takes one cycle and pairs | `ldp` and `add` 2.0, `ldp` twice 4.0, `stp` and `add` 1.0 |
| `ldr q` costs what `ldp x, x` costs. `str q` takes one cycle | 2.0 and 1.0 |
| One multiply or shift by a register a cycle. A 64-bit multiply takes two. `stp` and a store with an index register can't start beside them: all of these read three registers | 2.0 for each such pair |
| 128-bit vector arithmetic: one a cycle, beside an integer instruction or a load to an integer register. **It has to come first of the two.** 64-bit vector and scalar float: two a cycle, in any order | 2.0 and 1.0 for two. A vector pair and two `add` in the wrong order 3.0 instead of 2.0 |
| **128-bit vector arithmetic can't start beside a load or store of a vector register**, nor while a two-cycle load still holds the port | `ldr d` and `add v.4s` 2.0, `ldr q` and `add v.4s` 3.0 |
| An access that crosses 8 bytes costs one cycle more for a load. For a store it is 16 bytes | 2.0 against 1.0 |
| A load of what was just stored waits one cycle, from two narrower stores two | |

How many cycles after its maker a reader can start:

| Result of | plain ALU, compare, `csel` | shift, bit field, extended or shifted operand, multiply | address |
| --- | --- | --- | --- |
| `add`, `and`, `mov`, shift by register | 1 | 1 | 2 |
| bit field | 1 | 2 | 3 |
| `csel`, shifted operand | 1 | 2 | 4 |
| 64-bit load | 2 | 3 | 3 |
| **byte, half or 32-bit load** | 2 | 3 | **4** |
| multiply, vector to integer | 2 | 3 | 5 |
| second register of `ldp` | 3 | 4 | 4 |
| base register after `[x], #8` | | | 2 |

So **a lookup with an index that was just loaded waits 3 cycles**. One lookup at
a time, as pixel loops are usually written, spends most of its time there. Load
eight indices with one instruction and let eight lookups overlap.

Data to be stored is needed last: a store can follow any of these makers in the
next cycle. Integer vector add to add 2, shift or permute 1 to 2, integer
multiply 3 to 4, float add or multiply 4, multiply-add 8 and to its next sum 4.

## Memory

| Where the data is | Cycles for a load that waits for the last one |
| --- | --- |
| First-level cache, to 32 KB | 3 |
| Second-level cache, **to 1 MB** | 13 to 16 |
| RAM | 284 (200 ns) |

Measured with a random ring of 64-byte lines. **The second-level cache holds
1 MB.** The device tree and so Linux say 256 KB. Code larger than 32 KB run in
order costs 60% more. An indirect branch whose targets repeat in order is
guessed right even with one shared branch: splitting an interpreter's dispatch
saves 3 cycles for each step, not a wrong guess.

**Lines in a row**, measured on B with [line-cost.c](../tools/a53/line-cost.c) on 2026-12-26, 16 MB in blocks of 512 bytes
visited at random, three rounds within 7%. Cycles that each further line of a block costs:

| Line of the row | 1 | 2 | 3 | 4 | 5 to 8 |
| --- | --- | --- | --- | --- | --- |
| Data, each load waits for the last | 291 | 290 | 290 | 40 to 50 | 66 to 69 |
| Code, run in order | 292 to 307 | 293 | 6 to 31 | 299 | 14, then 310, 2, 302 |

- **Data is fetched ahead only from the fourth line.** A structure of two or three lines pays the whole wait for each, upward
  or downward. Ask for the next lines with `prfm` when the address is known early, or keep what is read together in one line.
- **Code is fetched ahead one line, and only from the second.** So a function that isn't in the cache costs about 145 cycles a line
  if it is run in order, not a few. Short code beats well-ordered code: putting functions that call each other side by side saves
  at most every second wait.

## Its known faults

Two faults of the r0p4 design make compilers insert extra code: 835769 (a 64-bit multiply-accumulate right after a
memory access) and 843419 (`adrp` at the end of a page). **Ours has both repaired, so no recipe needs
`-mfix-cortex-a53-835769` or `--fix-cortex-a53-843419`.** Arm's
[errata notice](https://documentation-service.arm.com/static/5fa29fddb209f547eebd361d) (section 2.2.5) says that bit 7 and
bit 8 of `REVIDR_EL1` mark a chip with the repair. B and C read `0x380` on all four cores, so both bits are set (measured
2026-12-24). Linux agrees: it looks for 843419 and reports only 845719. TF-A tests the same bits.

- Read it again on a unit from another batch: `/sys/devices/system/cpu/cpu0/regs/identification/revidr_el1`. Without bit 7 or 8
  that unit needs other programs: RetroArch alone has 1,494 multiply-accumulates right after a memory access and
  331 `adrp` at a page's end, and nothing in our programs avoids them.
- 845719 (a 32-bit program's load after a 64-bit one) is not repaired. Linux works around it, and `ARM64_ERRATUM_845719` must stay
  on as long as 32-bit programs run. 855873 (cache cleaning) is handled by BL31 at every start.
- `ARM64_ERRATUM_843419` in the kernel costs one detour and can stay.

## What it changed

| Code | Before | After | State |
| --- | --- | --- | --- |
| [zstd's sequence decoder](#system-unpacks-faster), start-up blocks | 13.5 cycles a byte, 102 MB/s | 10.6, 130 MB/s | measured alone on A. In kernel.sh, off |
| Gambatte, 720 frames of `Frame.gb`: sound resampler vectorized | 1,505 million cycles | 1,133 (25% fewer) | measured alone on A, same output. In [cores.sh](../tools/system/cores.sh) |
| [Short paths in mGBA](#short-paths-in-mgba) | 4,385 | 3,793 (13.5% fewer) | measured alone on A, same output (emulated). In cores.sh, in no installed build |
| [Five cores laid out for what runs](#cores-laid-out-for-what-runs) | | 5 to 12% fewer | measured alone on A, same output (emulated). In cores.sh, in no installed build |
| The seven core runs and zstd with GCC's A53 rules corrected | | -1.2% to +0.8%, zstd 1% faster | measured alone on A. **Not worth it**: [below](#correcting-gccs-rules-does-not-pay) |
| [Pixel loops](#pixel-loops-that-wait-for-their-own-index) of the Genesis, PC Engine, SNES and NES cores | | 2 to 19% fewer | measured alone on A, same output (emulated). In cores.sh, in no installed build |
| Genesis Plus GX linked with LLD | 3,338 | 3,264 (2.2% fewer) | measured alone on A, same output. Not in a recipe |

### Why the cores wait

Measured with [`why`](../tools/a53/README.md#why-a-program-takes-its-cycles),
share of all user cycles. "Interlock" is an instruction that waits for another
one's result.

| Core | interlock | address | load | queue empty | instruction cache | starts something |
| --- | --- | --- | --- | --- | --- | --- |
| Gambatte | 15.7% | 1.6% | 0.8% | 8.7% | 0.4% | 72.5% |
| Genesis Plus GX, Mega Drive | 13.0% | 12.1% | 4.0% | 1.7% | 0.6% | 68.3% |
| Genesis Plus GX, Master System | 15.4% | 10.8% | 2.7% | 1.2% | 0.2% | 68.6% |
| Nestopia | 13.0% | 7.6% | 2.5% | 2.4% | 0.7% | 73.5% |
| Beetle PCE Fast | 14.6% | 8.6% | 1.3% | 2.8% | 0.2% | 72.5% |

So caches cost these cores little. Waiting for results costs 17 to 26%.

### Correcting GCC's rules does not pay

GCC 14 has the A53 wrong in places: `ldr x` as an instruction that starts alone,
`ldp x, x` ready after 6 cycles, most vector results after 4, no early or late
readers for addresses. We corrected the table with the numbers above, rebuilt GCC and
then four cores and the zstd decoder, and ran them on A. Against the normal
compiler: Game Boy -0.1 and +0.1%, PC Engine -1.2%, NES -0.5%, Master System +0.1%,
Mega Drive +0.8%, zstd -0.9%. Aligning every jump target to 8 bytes moved them
by -0.3 to +2.5%, and leaving out `ldp` by -1.3 to +0.5%. Our compiler stays as it is.

The waits are chains in the source, and no order shortens a chain. A different
loop does.

### Pixel loops that wait for their own index

[cycles.py](../tools/a53/README.md#where-a-program-would-lose-cycles) named the
lines. In the Mega Drive run two one-line loops took an estimated 35% of all
cycles: layers merged through a table, 11 cycles a pixel, and colors looked up,
7 cycles a pixel. In the PC Engine run a quarter went to a branch per pixel,
background or sprite, that is often guessed wrong.

Measured alone on A, whole runs of small test programs, million cycles, two
rounds that agree within 0.15 points:

| Patch | Now | Old | New |
| --- | --- | ---: | ---: |
| [genesis-pixels](../tools/system/genesis-pixels.patch) | Eight lookups overlap, one store writes eight pixels | Mega Drive 3,323, Master System 1,489 | 2,689 (19.1% fewer), 1,335 (10.3%) |
| [pce-pixels](../tools/system/pce-pixels.patch) | 16 pixels chosen with vector instructions, colors four at a time | 2,367 | 1,937 (18.2% fewer) |
| [snes9x-pixels](../tools/system/snes9x-pixels.patch) | Rows of eight pixels without color math drawn at once | 5,107 | 4,284 (16.1% fewer) |
| [nestopia-pixels](../tools/system/nestopia-pixels.patch) | Eight lookups overlap | 4,678 | 4,579 (2.1% fewer) |

The output is the same for 300 frames of each test program
(emulated), and `test-core-pixels.py` compares the loops with the old ones. The
test programs keep the emulated processors less busy than a game does, so
expect a smaller percentage in a game. No game has been measured.

The new SNES core waits more for instructions: 93.5 instead of 59.2 million
cycles, 2.2% of its run. It may be where the code landed; not looked into.

### Cores laid out for what runs

`train` in [cores.sh](../tools/system/cores.sh) builds five cores twice. The first
build counts what runs while it plays the
[frame tools' cartridges](../tools/a53/frame_roms.py), the second is laid out from
the counts: likely paths fall through, hot code sits together, hot loops are
vectorized. No play data and no profile is kept in the repository. The build stops
unless both play the cartridges alike, and two builds are byte for byte the same.

Measured alone on A against the cores without it, one round, median of three runs,
million cycles. The output is the same (emulated):

| Program | In the training | Before | After |
| --- | --- | ---: | ---: |
| Super Nintendo `Frame.sfc` | yes | 2,766 | 2,435 (12.0% fewer) |
| Master System `Frame.sms` | yes | 860 | 780 (9.3%) |
| Mega Drive `Frame.md` | yes | 1,703 | 1,550 (9.0%) |
| Game Boy `Frame.gb` | yes | 737 | 678 (8.0%) |
| PC Engine `Frame.pce` | yes | 1,257 | 1,194 (5.0%) |
| NES `Frame.nes` | yes | 3,010 | 2,868 (4.7%) |
| Master System, held notes | no | 1,280 | 1,135 (11.3%) |
| Game Boy Color | no | 738 | 680 (7.8%) |
| Game Boy, register instructions | no | 782 | 729 (6.8%) |
| NES, turbo check | no | 3,180 | 3,012 (5.3%) |

The Super Nintendo core now waits 11 instead of 52 million cycles for the
instruction cache. cycles.py had put these gains between 4.5 and 13.9%, each within
2 points of A except the Game Boy register test (2.2). No real game is measured yet.

Thirteen Game Boy test programs outside the training all gained, 3.7 to 12.1%
(estimated).
Counterexample: the Genesis core trained on the Mega Drive alone ran the Master
System 1.8% slower, so it trains on both.

### Short paths in mGBA

Its cost a picture is the highest of the cores looked at: 9.6 million cycles for
the test cartridge, whose loop never rests. [mgba-fast](../tools/system/mgba-fast.patch)
changes three things:

- Tiles that need no blending or object window are drawn whole. The colors overlap
  and the choice of pixel has no branch.
- A jump inside its memory region, nearly every one, no longer goes through the
  function that can also search for idle loops and change region.
- Reads and writes of work memory, and reads of the cartridge, answer without a
  stack frame. Everything else takes the old switch, unchanged.

Measured alone on A: 4,385 to 3,793 million cycles for 460 frames, 13.5% fewer, and
3,313 to 3,195 (3.6%) in a test of the sound channels. Same
pictures and sound in eight test cartridges and 120 random ones that read and
write everywhere with the clock running (emulated). `test-mgba-fast.py` compares
the new paths with the switch.

Two things that did not pay there (estimated): training it like the five cores
gives 4% fewer cycles, or 6% more without guessed indirect calls. And Buildroot's
default `-fstack-protector-strong` costs mGBA about 6%, because its instructions
pass the address of a counter. In the other five cores it is 1% or less. It stays on.

## System unpacks faster

`zstd_registers=1` in [kernel.sh](../tools/system/kernel.sh), **on for the build
after 20, in none yet**. Every page of SYSTEM goes through `ZSTD_decompressSequences`, the
largest function of a start ([BOOT_AUDIT](BOOT_AUDIT.md)). GCC kept its state
in memory because one helper takes its address.
[zstd-registers.patch](../tools/system/zstd-registers.patch) adds a loop with
the state in registers for all but the last few sequences, loads what a round
needs in the round before it, and copies matches from less than 16 bytes back
without leaving the loop. The literals' four streams go side by side.

| SYSTEM's start-up blocks | Cycles a byte | |
| --- | ---: | --- |
| Linux's own | 13.5 | measured on A and B |
| Sequences in registers, by hand | 10.6 | measured on A and B |
| The best of 135 forms of the sequences | 6.7% less than that | measured on B |
| The best of 138 forms of the literals | 4.3% less than that | measured on B |
| **The committed patch against Linux's own**, 12 rounds | **32% fewer**, 31% for the blocks of a game's start | measured on B |
| The best of 47 forms of the decoding tables | about 1.6% less | measured on B |

A [split kernel](KERNEL_SPLIT.md) also gets [zstd-ahead.patch](../tools/system/zstd-ahead.patch). Its late code is packed
against up to 2.5 MB of other code, so nearly every match waits for memory. A loop that reads 16 sequences ahead takes 1.54 ms
for a block of 128 KB instead of 2.34 (measured on B, alone). SYSTEM's blocks stand alone and never get there.

[check-zstd.sh](../tools/system/check-zstd.sh) compares both decoders on 1,900
frames, whole and in pieces, intact, damaged and cut off, with unmapped pages
against both buffers. 60,000 decodes of the present patch agreed (emulated).

**No gain at the start (2026-12-25).** On A from memory, `zstd_registers` and `copy_ahead` together against the same kernel without them, ten clean starts each, alternated,
medians (ranges) in ms. No squashfs, zstd or card error, same devices:

| | Menu | Storage | Applications ready | Shell takes over |
| --- | ---: | ---: | ---: | ---: |
| Without | 92 (90–94) | 241 (239–295) | 300 (290–350) | 500 (480–530) |
| With both | 94 (92–98) | 242 (241–249) | 300 (300–310) | 500 (480–520) |

The start waits for the card, and unpacking hides behind it. A first game unpacks more. From A to the sound device starting, caches emptied before, same two kernels:

| First start of | Without | With both | Starts each |
| --- | ---: | ---: | ---: |
| F-Zero X (Nintendo 64) | 2,237 (2,229–2,247) | **2,159** (2,157–2,163) | 4 |
| Kirby's Dream Land (Game Boy) | 311 (303–317) | 314 (313–322) | 3 |

So both are on since 2026-12-25: 78 ms for a large game, nothing for a small one. The menu's 2 ms are inside the spread of most earlier comparisons, but
look again in the next one. Not measured: the first picture.

## Discs read faster

An emulator of a disc system reads a compressed image (CHD) in blocks of eight
sectors. For each it unpacks the block, rebuilds the error correction bytes that
chdman leaves out, and checks the CRC of all 19,584 bytes. Eight cores carry their
own copy of the reader. [disc-fast.py](../tools/system/disc/disc-fast.py) changes
every copy when a core's sources are prepared, or the build ends:

| Step | Before | After | Cycles |
| --- | --- | --- | --- |
| LZMA | C, one bit after another | 7-Zip's own ARM64 assembly in an order for this processor | 29% fewer cycles |
| Error correction | a table entry for each byte, 9,000 a sector | all columns together, 16 bytes at a time | 22 times fewer |
| CRC | a table entry for each byte | folded 16 bytes at a time | 16 times fewer |
| The whole block | 2.3 million cycles | 0.8 million | 63% fewer |

All measured on B, 12 rounds, spread under 0.2% for the whole block. The estimate had said 64%.
The game gets the same bytes, and a damaged block is still refused.
[check-disc.py](../tools/system/disc/check-disc.py) makes three images with good and
damaged blocks, works their error correction out the slow way and reads them through
each core's own objects at the end of its build.

On main, in no build yet. Owed on a handheld: the time to load a Dreamcast and a PlayStation game with both cores.

## Dreamcast: sound channels and display lists

Two functions run in every Dreamcast game on its busiest thread. In a fight of Soulcalibur
sound took 5.9% of that thread and display lists 4.3% (measured on A, with what belongs to them).
The loop above built 121 forms of the first and 38 of the second:

| | Before | After (estimates) | The whole test program, measured on B, 12 rounds |
| --- | ---: | ---: | ---: |
| One sample of the sound chip, about 12 of 64 channels playing | 2,795 cycles | 1,560 | 36% fewer cycles, 34% in the committed form |
| 32 bytes of a display list | 47 cycles | 31 | 19% fewer |

The test program's own work is in the last column. For the same whole runs the estimates were 37 and 21%.

What pays in [the channels](../tools/system/flycast-voices.patch): a word with one bit for each
playing channel instead of a look at all 64, volumes kept until the envelope moves, an envelope as one
addition with an end, and no call when nothing changes. In
[the lists](../tools/system/flycast-lists.patch): one comparison for three rare cases, the whole
function in the place that translated code calls, and variables reached without the library's table of
addresses.

[check-flycast-fast.py](../tools/cloud/check-flycast-fast.py) runs old and new side by side with random
registers, lists and saved states. A Dreamcast program that plays random notes and sends random
lists gave the same sound and the same saved state in the whole core, apart from the pointers in it that
move at every start (all emulated). In no build yet. Owed: Soulcalibur's fight.

## Copies that ask early

By itself the Cortex-A53 has too few lines on their way from memory, so a long copy mostly waits. Linux's and glibc's
copies were tuned for processors that fetch far ahead alone. A request for each line 512 bytes early keeps more of them
coming. A page of 4 KB does best when the whole page is asked for first and then copied, because RAM is faster when it
isn't read and written by turns. Out of 100 forms on B, the finished functions, cycles for a 64-byte line:

| | Nothing in the caches | The copy is then read whole | Both in L2 |
| --- | ---: | ---: | ---: |
| Linux copies a page (`copy_page`) | 111.8, now **63.1** | 137.8, now 127.2 | 18.0, now 25.9 |
| 4 KB to a program (a `read`) | 78.1, now 70.6 | 143.5, now 132.8 | 21.2, now 22.3 |
| 64 KB to a program | 90.2, now 75.4 | 150.3, now 135.4 | 22.6, now 23.3 |
| 4 KB from a program (a `write`) | 77.0, now 71.7 | 146.3, now 135.0 | 19.8, now 20.3 |
| glibc's `memcpy`, 4 KB | 81.1, now 76.1 | 146.2, now 141.1 | 19.5, now 20.2 |
| glibc's `memcpy`, 64 KB | 90.0, now 76.9 | 150.1, now 136.7 | 20.4, now 21.1 |
| Linux clears a page | 28.0, now 27.9 | 93.3, now 93.5 | 23.2, now 17.8 |

Clearing gains where a program uses a quarter of the page: 71.5, now 48.3. Copies under about 1,150 bytes are as before.
A Nintendo 64 start spends about 70 of its 411 ms in these functions, and we expect 7 to 10 ms less (estimated).

- Whole blocks of 4 KB help `memcpy` when the copy is read at once (105 instead of 146) and cost 30% when it isn't, so
  it keeps the plain form.
- `stnp`, `dc zva` before a copy, requests for the destination and requests into L2 only were all slower.

[check-copy.sh](../tools/system/check-copy.sh) runs old and new side by side: 200,000 copies of any length and
alignment gave the same bytes and, with a page of the program missing, the same count of bytes left. A second round with
every request turned into a real read never touched memory outside the copy (emulated).

`copy_ahead=1` in [kernel.sh](../tools/system/kernel.sh) is **on for the build after 20** ([measured on A](#system-unpacks-faster)).
`libc_copy_ahead=1` in [compose.sh](../tools/system/compose.sh) is **off, in no build**: it needs a fresh base volume and its own measurement.

## Programs find their libraries sooner

Every program here binds all its symbols before `main`. For each one the loader asks the libraries one after the other,
in the order the program lists them. RetroArch asks 3,476 times, half of the answers are in the C library, and that
stands 20th of 28. [library-order.py](../tools/system/library-order.py) puts the most asked ones first. It
changes the order of the list in the finished file and no other byte.

| `--version`, user cycles, middle of 25 on B | Libraries looked at | Before | After |
| --- | ---: | ---: | ---: |
| RetroArch of build 18 | 59,044, now 21,039 | 10.77 million | 8.51 (1.6 ms less) |
| PPSSPP of build 18 | 101,450, now 45,607 | 25.51 million | 21.77 (2.6 ms less) |

A core and Mesa's driver, opened later, also ask in this order: 2,471 looks become about 900 and 5,324 about 1,400.
Real loader, emulated: of 3,356 and 5,262 answers only `frexp`, `modf` and their like now come from libc instead of libm,
where glibc has the same functions. The script refuses any other change. Libraries still start after those they need;
libstdc++ now starts last of all, as nothing else there needs it.

`library_order=1` in [console.sh](../tools/system/console.sh), **off, in no build**. On B all 40 programs whose list
changes link to the same symbols as before and answer `--version` the same way. **No game starts sooner that one could measure** (first picture, 8 starts each in turn, middle):

| | As it is | Ordered |
| --- | ---: | ---: |
| Game Boy | 283 (279–300) | 280 (269–287) |
| SNES | 1,777 (1,772–1,781) | 1,778 (1,765–1,780) |
| Nintendo 64 | 2,126 (2,110–2,136) | 2,123 (2,110–2,136) |

The 1.6 ms are there, but smaller than one picture of the screen. It is safe to switch on and not worth a trial of its own.

## Memory in larger pieces

Linux gives a program its memory in pages of 4 KB: a fault, a page to clear and an entry in the address tables for each.
Ours can also give 64 KB at once, and the Cortex-A53 then needs one entry instead of sixteen. It is a setting of Linux,
off by default. Six games started on B with files already in memory, by turns with and without, 6 starts each way (PSP 18):

| Milliseconds after the press | Sound, before | After | Picture, before | After |
| --- | ---: | ---: | ---: | ---: |
| Nintendo 64 | 390 | 360 | 2,123 | 2,053 |
| Dreamcast | 436 | 422 | 1,261 | 1,240 |
| PSP, the game's first own drawing | 345 | 343 | 854 | 807 |
| PlayStation | 312 | 308 | 454 | 442 |
| Super Nintendo | 342 | 334 | 1,776 | 1,773 |
| Game Boy | 229 | 231 | 275 | 274 |

While playing, address misses halve and the processor does the same work in 0 to 2% fewer cycles. The emulators hold
1 to 6 MB more, and Linux reports the same free memory. A Patapon start shows its title so dimly that our picture test
sees it in some runs and only the next screen, 2.7 s later, in others, so its row takes the first drawing.

`large_pieces=1` in [console.sh](../tools/system/console.sh), **off, in no build**: [bird-ready](../tools/system/bird-ready.c)
writes the setting right after applications are ready, never before, because the start's many small programs would clear
more than they use. When its scripts take over, that start keeps small pieces.

A long game neither gains nor loses. Soulcalibur, ten minutes, two runs each way on B: 59.7 of 60 with both, 7.5 against
7.4% late pictures, 15.3 against 15.2 ms of processor time a picture, no stall and nothing stopped for memory. Memory was
held down to about 150 MB, but in three of the four runs the holder let go after 3.5 to 5.5 minutes, as it is built to, so
full memory is not proven. Owed: that, and whole starts on A.

## A kernel for this processor only

`only_a53=1` in [kernel.sh](../tools/system/kernel.sh), **on for build 23, on no unit yet**.
Our kernel supports features of later processors: signed return addresses,
branch targets, protection keys, shadow stacks, activity monitors, hardware
access flags and others. This A53 has none of them, and 78,500 instructions do
nothing. [bird-only-a53.config](../kernel/rocknix/trim/bird-only-a53.config)
names the thirteen options and [expected/only-a53.tsv](../kernel/rocknix/trim/expected/only-a53.tsv)
every symbol that may change. Stack, read-only data and software PAN
protection stay. On plain 7.0.11 with our configuration the Image is
262,144 bytes smaller and the packed one 25,135 (0.4%).

**No repair for this chip's own faults is lost** (r0p4, compared in the finished kernels, 2026-12-26). Of the kernel's list of faults only 2457168 goes, which is
another processor's. 819472, 824069, 826319, 827319, 843419 and 845719 stay. For 843419 both kernels are linked with the linker's repair, which
put 3 detours in each. A search of both files for that fault's instructions finds none left. For 845719 both write the register at the
same places. `a53_plain` drops one more choice made at the start, `DEVICE_LOAD_ACQUIRE`, which is for a fault of the Cortex-A57.

A complete start to applications ready passed in the emulator. Owed: a game and a clean power-off
(two options touch page tables), then A.
