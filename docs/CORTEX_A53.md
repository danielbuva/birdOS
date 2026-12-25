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

## What it changed

| Code | Before | After | State |
| --- | --- | --- | --- |
| [zstd's sequence decoder](#system-unpacks-faster), start-up blocks | 13.5 cycles a byte, 102 MB/s | 10.6, 130 MB/s | measured alone on A. In kernel.sh, off |
| Gambatte, 720 frames of `Frame.gb`: sound resampler vectorized | 1,505 million cycles | 1,133 (25% fewer) | measured alone on A, same output. In [cores.sh](../tools/system/cores.sh) |
| [Short paths in mGBA](#short-paths-in-mgba) | 4,385 | 3,793 (13.5% fewer) | measured alone on A, same output (emulated). In cores.sh, in no installed build |
| [Shorter and ordered code from the Dreamcast translator](#shorter-code-from-the-dreamcast-translator) | | 29 to 69% fewer in eight kinds of work | measured alone on A, same output. On a branch until A has played real games with it |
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

### Shorter code from the Dreamcast translator

In Soulcalibur's fight on A the emulation thread is the limit, and 68% of its busy
time is SH4 code that Flycast translated ([GAMING_STACK](GAMING_STACK.md)). Its
texture loops run on another thread, so they were left alone.
[flycast-short](../tools/system/flycast-short.patch) changes what the translator writes:

| Part of a block | Before | After |
| --- | --- | --- |
| Memory read or write | 4 to 6 instructions, value through `w0` or `w1`, a `nop` | 2, on the program's own register |
| End of the time slice | jumped over in every block | after the block |
| Conditional end | stored, read back, compared, two jumps | tested where it is, one jump when near |

[flycast-order](../tools/system/flycast-order.patch) goes on from there:

- A memory access is **one** instruction. `x29` always holds the start of the game's
  address space.
- A matrix row is read while the sum before it is computed.
- Each straight piece of a block is put in the order this core runs fastest, with the
  delays above: a result is made early and used late, two instructions start together
  where they can. Accesses to the game's memory keep their order, and a new order is
  taken only when the same rules call it faster. This takes about 15 microseconds a
  block when it is translated, once (estimated).

A compiler has done this ordering for C code already, so
[correcting its table brought nothing](#correcting-gccs-rules-does-not-pay). Translated
code had never been ordered at all.

Measured alone on A, a test program of our own with eight kinds of work, million
cycles a picture over five pictures, two rounds that agree within 0.3%. All three
cores end with the same results, sound and size of the saved state:

| Work | Before | Short | Short and ordered | cycles.py had said |
| --- | ---: | ---: | ---: | ---: |
| Copy memory | 305.3 | 167.4 | 95.2 (69% fewer) | 95 |
| Multiply matrices | 124.8 | 107.8 | 67.6 (46%) | 63 |
| Unpack bytes | 83.9 | 65.7 | 48.5 (42%) | 47 |
| Sort | 87.5 | 68.9 | 51.0 (42%) | 48 |
| Transform points | 405.4 | 367.6 | 243.7 (40%) | 229 |
| Walk a list | 80.6 | 56.8 | 48.4 (40%) | 47 |
| Distances between points | 93.1 | 76.6 | 56.5 (39%) | 56 |
| Calls through pointers | 90.8 | 78.0 | 64.1 (29%) | 66 |

Sending display lists was missing from this test, and there the first form was
**slower**: 388 million cycles a picture against 284 (emulated). Games write every point
through the SH4's store queues, eight words each. Those writes are outside the game's
memory, so each one became a call that saved seven registers and then asked where the
address belongs. The call now tests for the store queues first and writes the word
itself: 205 million, 28% fewer than before. The other kinds of work did not change, and
130 of 130 random programs end the same. In Soulcalibur's fight on B that write alone
was 6% of the emulation thread, so without this the game would have lost speed.

**The first form crashed in Soulcalibur** on A, at picture 149 of three tries out of
three. When an interrupt comes at the end of a time slice, the old core finds the
block by the address the call came from. That call now stands behind the block, and
once a block is linked to the next one its recorded size ends before it. The search
found nothing. The call now brings the block's address with it, so nothing is searched.
No test had noticed, because the test programs ran without interrupts. They run with a
timer's interrupts now: the first form stops in 12 of 12 programs, the repaired one
ends the same as the old core in 142 of 142 (emulated).

**The second form went wrong at picture 1,076** and stopped at 2,505, four times out of
four on B. The jump at the end of a block has a fixed size, three instructions, because
the way out for the time slice follows it. The assembler library makes two instructions
of `Cbz` and `Cbnz` when the target is more than 256 KB away, although one reaches 1 MB.
So a link over that distance became four, and the last one overwrote the first
instruction behind it, which loads the block's address. After an interrupt there the game
went on somewhere else. A lab core that compares the address given at each interrupt with
the one in the code named the place. The jump is one instruction now, and the core stops
at once when the size is not three. The test programs had too little code for this. They now
have more than 256 KB: four of six stop with the second form, and 82 of 82 end the
same with the repaired one (emulated).

The order alone, with the same instructions, was never compared on its own: the last
step also removes 6 to 14% of the instructions. The data of these programs mostly fits
the caches. In a game part of the thread is not translated code and part waits for
memory, so it gains less.

Three games in their own opening on B, repaired core against today's, by turns, the same
14,000 pictures of Soulcalibur (three runs each) and 9,000 of the others (two each):

| Milliseconds a picture | Game thread, before | After | Drawing thread | Drawn a second |
| --- | ---: | ---: | --- | --- |
| Soulcalibur | 8.05 | 6.11 (24% less) | 6.11, 5.86 | 55.7, 55.5 |
| Crazy Taxi | 11.22 | 8.39 (25% less) | 8.76, 8.31 | 42.7, 41.4 |
| ChuChu Rocket! | 4.30 | 3.79 (12% less) | 3.04, 3.00 | 55.6, 57.3 |

Speed is 60 in both and late pictures stay at 6 to 7.5%: drawing is the limit in these
scenes, not the game thread. So the gain is a cooler processor and more room in fights and
heavier games, not smoother openings. Crazy Taxi draws 3% fewer pictures, again in two more
runs each (42.8 against 44.3). The likely reason: the core drops a picture that is ready while the last one is still being drawn,
and a faster game thread is ready earlier. With its option to wait instead
(`flycast2021_synchronous_rendering`) they come back, and more. B, two runs each, pictures drawn a second:

| | Dropping | Waiting |
| --- | --- | --- |
| Crazy Taxi, new translator | 41.4, 41.3 | 44.8, 44.9 |
| Crazy Taxi, today's | 42.7, 43.1 | 44.8, 44.9 |
| Soulcalibur, new translator | 56.8, 56.9 | 57.6 |
| ChuChu Rocket!, new translator | 57.0, 57.4 | 57.7, 57.6 |

Speed stays at 59.9 to 60. In Crazy Taxi it costs 0.9 ms more on the game thread and 0.2 on the drawing thread
a picture. Owed before it becomes the default: press to picture, and sound (an older run on A lost some in Soulcalibur).

None of the 18 runs stopped. 24 pictures of Crazy Taxi in a row, twice with each core, show the same streets, cars and sky;
the picture without a sky was the inside of a tunnel.

[check-flycast-translator.py](../tools/cloud/check-flycast-translator.py) plays random
programs in two cores: registers, memory, sound and the saved state are the same bit
for bit in 130 of 130 for each step (emulated). It found a missing rule in the first
version of the order (63 of 120 programs differed) and a fault in the old core: `xtrct`
with a constant took a register that held anything. The patch takes over upstream's
fix. Not checked: games for Windows CE, which use the SH4's memory management.

How much that check sees: each of the 73 rules that keep the order right was taken out
in turn. The programs noticed 61, nearly always the first one. The other 12 change
nothing: the same register is protected by a second rule, or the instruction never
stands in a piece that is ordered.

To see where a real game spends its time, build a separate core with
[flycast-block-map](../tools/system/flycast-block-map.patch) (lab only), take sched.c's samples
and give both to [translated.py](../tools/a53/gaming-trial/translated.py). It shows
the hottest blocks with their SH4 and ARM64 code and the instruction that waited.

## System unpacks faster

`zstd_registers=1` in [kernel.sh](../tools/system/kernel.sh), **off, in no
build**. Every page of SYSTEM goes through `ZSTD_decompressSequences`, the
largest function of a start ([BOOT_AUDIT](BOOT_AUDIT.md)). GCC kept its state
in memory because one helper takes its address.
[zstd-registers.patch](../tools/system/zstd-registers.patch) adds a loop with
the state in registers for all but the last few sequences.

[check-zstd.sh](../tools/system/check-zstd.sh) compares both decoders on 1,500
frames, whole and in pieces, intact, damaged and cut off, with unmapped pages
against both buffers. 480,000 decodes agreed (emulated). It also rejects three
decoders broken on purpose.

Owed before it is switched on: the guest's count to applications ready, memory,
then ten against ten starts on A from memory with the same kernel otherwise.
Part of the unpacking runs beside other work, so only applications ready
decides. Also the time to a first game, which unpacks the most.

## A kernel for this processor only

`only_a53=1` in [kernel.sh](../tools/system/kernel.sh), **off, in no build**.
Our kernel supports features of later processors: signed return addresses,
branch targets, protection keys, shadow stacks, activity monitors, hardware
access flags and others. This A53 has none of them, and 78,500 instructions do
nothing. [bird-only-a53.config](../kernel/rocknix/trim/bird-only-a53.config)
names the thirteen options and [expected/only-a53.tsv](../kernel/rocknix/trim/expected/only-a53.tsv)
every symbol that may change. Stack, read-only data and software PAN
protection stay. On plain 7.0.11 with our configuration the Image is
262,144 bytes smaller and the packed one 25,135 (0.4%).

Owed: the packed size beside the loader's branch filter, the complete guest
with a game and a clean power-off (two options touch page tables), then A.
