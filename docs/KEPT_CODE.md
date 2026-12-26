# Kept code: can a game's translated code be made well once and kept on the card?

**State, 2026-12-25: a stopped experiment. Made, proven and checked on a computer with test
programs of our own, then timed and counted on handheld B. In no build, installed on no
unit, never run with a game.** On B kept code saved 27% of the cycles of the test's
pictures, a little more than the cycle model had said. In the openings of three games this
version could replace 48 to 63% of the translated code's work. The line set beforehand was
half, so by its own rule it stopped, and the owner decided the same day to leave it there: it
stays on `main`, switched off. It comes back if the check of 15 Dreamcast games finds one
that its game thread holds back.
Tools and how to run them: [tools/a53/kept](../tools/a53/kept/README.md). The lab core:
[flycast-kept.patch](../tools/system/flycast-kept.patch), selected by no build.

The question (2026-12-24, through the coordinator): N64, Saturn and Dreamcast emulators
translate the console's code quickly and roughly while the game runs. Can birdOS do the slow,
clever translation once, keep it on the card, use it again at the next start, and prove that it
behaves exactly like the original?

## The answer in short

| System | Is translated code the limit? | What kept code could give |
| --- | --- | --- |
| Dreamcast | **It is the largest part**: 75% of the thread that holds Soulcalibur's fight back (samples on A, today's translator). With the optimizer's shorter translation no scene is known yet where that thread is still the limit: in three openings on B it was drawing | At best about 9% of that thread's work beyond the optimizer's shorter translation: 27% where it covers the code (B), and 48% of Soulcalibur's work within its reach (B) |
| Saturn | No. 6 to 19% of the game's thread. The calls around it cost as much again | 1.5 to 5% of the thread. An ordinary, better translator comes first |
| N64 | No sample exists. The slow games are slow for their graphics | Nothing known |
| PSP | No. The two races measured run at 100% with PPSSPP 2.0.2 | Nothing |

On Dreamcast the answer to all four parts of the question is yes, **for test programs**:

1. **It is faster.** Hot paths translated again across the borders between blocks need 14 to 43%
   fewer cycles in translated code than the optimizer's shorter translation, 25% over the eight
   kinds of its test disc (cycle model). The line set before the experiment was 20%. On
   handheld B the same files saved 9 to 45% of a picture's cycles, 27% over the eight kinds.
2. **It can be kept.** A file made in one run is found again in a new process at other
   addresses. A changed game, a changed translator or a damaged file drops the piece concerned.
3. **It is proven.** Every piece is proven equal to the quick translations it replaces, one
   block at a time. The quick translation is the specification.
4. **A wrong piece is noticed.** Of 300 pieces damaged on purpose the prover refused 269, and
   the 31 it accepted behave the same in the real core.

What the first version does **not** do: it does not shorten the start of a game or end the
stutter after loading a position, because the quick translation still happens every time.
The first answer in the thread promised that, and it was wrong. See [what is not kept](#what-is-not-kept-the-quick-translation-itself).
And it reaches only about half of a real game: 48% of the translated code's work in
Soulcalibur's opening, 49% in ChuChu Rocket's, 63% in Crazy Taxi's
([counted on B](#in-three-games-on-b)).

## Where the time goes, system by system

**Dreamcast.** Soulcalibur's fight on A with today's translator: 75% of the emulation thread
is inside translated code, and that thread is busy 93% of the time
([translation budget](../tools/cloud/flycast-translation-budget/README.md)). 90% of the
translated time lies in 1,651 blocks, 52 KB of the console's code and 458 KB of ours. The
optimizer's shorter translation takes 24% off the game thread's work in Soulcalibur, 25% in
Crazy Taxi and 12% in ChuChu Rocket (B, 14 runs). In those openings the speed was 60 already
and drawing was the limit, so **a gain in translated code shows as pictures only where the game
thread is the limit**.

The calculation for kept code: if the optimizer's 24% came out of translated code, that code is
now about two thirds of the game thread, (75 - 24) / (100 - 24). Where kept code covers the
code it saves 25% of the translated cycles in the model and 27% of a whole picture's cycles
on B ([below](#on-handheld-b)). How much of a real game it covers was the unknown. Before the
count the guess was 60%: 0.67 x 0.6 x 0.25 = 10% of the thread, with a range of 3 to 27%.
B's count says this version can reach 48% of the work in Soulcalibur's opening and 63% in
Crazy Taxi's ([below](#in-three-games-on-b)). That makes 0.67 x 0.48 x 0.27 = **9% of the
thread in Soulcalibur** and 11% in Crazy Taxi, and only if every block within reach lands in
a piece that gains as much as on the test disc. That is about the most this version can give.
Together with the optimizer's translation it would be just under a third less work a
picture than today.

**Saturn** (the optimizer's samples on B, share of the game thread's busy time):

| | Virtua Fighter 2 | Sega Rally | NiGHTS |
| --- | ---: | ---: | ---: |
| Translated SH-2 code | 18.6% | 17.4% | 5.7% |
| Memory functions it calls | 11% | 27% | 5% |
| Running blocks and finding the next | 7.2% | 8.3% | 5.6% |
| Graphics driver | 13.4% | 10.1% | 14.9% |
| Speed of 60 today, with nuubOS's patches | 30.9 | 41.3 | 56.4 |

Perfect translated code alone gains under a fifth. The larger part is what the translator
leaves to calls: every access to memory and every step from one block to the next (part of
Sega Rally's is one waiting loop that main already skips). Memory access inside the
translated code and blocks that jump to each other directly are ordinary translator work and
come first. If they took four fifths of those two rows and better code
took 30% of the first, Sega Rally and NiGHTS would reach 60 and Virtua Fighter 2 about 39, as
long as the game thread is the only limit. The first answer said Virtua Fighter 2 would come
close to full speed. By these numbers it would not.

**N64.** Nobody has sampled how much of the emulation thread is translated code. The games
that are slow on C are slow for their graphics: pictures read back, drawing
([36 games](../tools/a53/gaming-trial/PARALLEL.md)). **PSP:** WipEout Pure and Pulse run at
100% with PPSSPP 2.0.2. What held the version before back was a search through textures and
the graphics library, not translated code ([gaming stack](GAMING_STACK.md#wipeout-on-psp)).

## The idea

The quick translator works one block at a time, a few of the console's instructions that end
in a jump. At the start of every block it reads the console's registers from memory, and at
the end it writes them back. On the eight kinds of test work **38% of the instructions the
shorter translation runs do only that**.

A piece of kept code replaces a group of hot blocks that jump to each other. Inside it the
console's registers that the group uses most stay in processor registers from one block to the
next ("homes"). Whenever control leaves the piece the homes are written back first, so
everything outside sees the memory it would have seen: another block, the end of a time slice
with its interrupts, a block that is thrown away. A jump whose target is computed tests up to
three usual targets and stays inside for those. Nothing else changes: every access to the
game's memory and every floating point instruction stays, in its order.

**The quick translation is the specification.** Kept code is never compared with the console,
only with what this core's own translator makes of the same bytes. Three things follow:

- A proof is small. It is about one block at a time, and both sides are a few dozen
  instructions.
- Kept code repeats the quick translator's faults faithfully. It can be no more right.
- The handheld makes the specification itself at every start, from the game on its own card.
  **So a kept file never has to be trusted, and nothing of a game ever has to leave the card.**

## What was built

| Part | Where |
| --- | --- |
| The core records its blocks, puts kept code in place, takes it out, counts | [flycast-kept.patch](../tools/system/flycast-kept.patch): `kept.h` and seven small hooks |
| Making kept code from a recorded run | `region.py` |
| Proving it | `prove.py`, on the instruction meanings of `a64.py` |
| Checks of the checks | `mutate.py`, `selftest.py`, `check.py`, `check_decode.py` |
| Host test | `kernel/rocknix/tests/test-a53-kept.py` |

**How a piece gets in.** The core translates blocks as always. When every block of a piece
has just been translated from the same console bytes to exactly the bytes the piece was made
against (two 64-bit sums per block), the piece is copied into the code area and the first
instruction of each of its blocks becomes a jump into it. Kept code holds no address of its
own. Its only fixed points are two jumps into the main loop, set when it is put in place.

**How it gets out.** When one of its blocks goes (the game wrote over its code, the code area
was emptied, a position was loaded), the first instructions are put back and every border
inside the piece is turned into a way out that writes the homes back. Whatever is still
running inside leaves at the next border.

**The address nobody met.** The shorter translation reads the game's memory with one
instruction. If the address turns out to be a hardware register, the processor faults and the
core rewrites that instruction into a call. Kept code is made only from accesses that never
faulted in the recorded run. If one faults later anyway, the core does that single access the
slow way from inside the fault, takes the piece out for the session, and the block's own code
takes over at the next border.

## Results

### In the cycle model

These numbers are from the cycle model in QEMU, on the optimizer's test disc `BIRDTEST`, an
original diagnostic with no game or BIOS code. Kept code was made from a run of the same
kind of work, which is the best case. The patched core without kept code needs the same
cycles as the optimizer's (within 0.05% on every kind). The table is from the patch as it
is on main.

| Kind of work | Translated code, million cycles | With kept code | Instructions | Whole program | Covered |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 Transform points | 1,824.9 | 1,571.3 (-13.9%) | -29.2% | -13.3% | 99.2% |
| 2 Multiply matrices | 502.8 | 333.3 (-33.7%) | -34.8% | -28.1% | 86.1% |
| 3 Walk a list | 372.5 | 258.1 (-30.7%) | -39.2% | -26.0% | 99.9% |
| 4 Sort | 378.8 | 226.5 (-40.2%) | -48.8% | -34.1% | 99.9% |
| 5 Unpack bytes | 366.1 | 208.1 (-43.2%) | -41.4% | -36.3% | 99.9% |
| 6 Copy memory | 753.6 | 541.8 (-28.1%) | -18.7% | -25.7% | 99.8% |
| 7 Calls through pointers | 523.1 | 418.1 (-20.1%) | -17.0% | -13.9% | 96.3% |
| 8 Distances between points | 441.4 | 309.7 (-29.8%) | -41.1% | -25.9% | 99.9% |
| All | 5,163.1 | 3,867.0 (**-25.1%**) | | | |

Every kind ends with the same rounds, result, sound and saved state as without kept code.
The base is the optimizer's shorter translation, which itself needs 33 to 69% fewer cycles
than today's on this disc. The eight files hold 25 pieces made of 95 blocks. Nine pieces are
a single block and carry 1% of the expected gain. **The gain is in paths of three and more
blocks.**

### On handheld B

The same eight kept files, made and proven on a computer, run by B's owner with the timing kit
(2026-12-25): alone on core 3 at the fixed highest clock, three rounds, the middle run of each.
The test program counts the processor's own cycles for a picture, over five pictures, after
three that are not counted. The blocks are translated and the pieces put in place during
those three. Both cores in the kit were built in this laboratory, not by the device recipe.

| Kind of work | Optimizer's translator, million cycles a picture | The patch, no kept code | With kept code | Instructions | The model had said for translated code: cycles, instructions |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 Transform points | 243.7 | 0.0% | **-20.0%** | -29.1% | -13.9%, -29.2% |
| 2 Multiply matrices | 68.0 | +0.2% | **-32.3%** | -33.2% | -33.7%, -34.8% |
| 3 Walk a list | 48.4 | -0.1% | **-31.1%** | -37.9% | -30.7%, -39.2% |
| 4 Sort | 51.0 | 0.0% | **-43.1%** | -47.9% | -40.2%, -48.8% |
| 5 Unpack bytes | 48.7 | -0.3% | **-45.3%** | -41.0% | -43.2%, -41.4% |
| 6 Copy memory | 99.3 | -4.2% | **-30.4%** | -18.6% | -28.1%, -18.7% |
| 7 Calls through pointers | 64.6 | -0.1% | **-9.4%** | -12.2% | -20.1%, -17.0% |
| 8 Distances between points | 56.5 | 0.0% | **-30.5%** | -40.8% | -29.8%, -41.1% |
| All | 680.2 | -0.6% | **-27.0%** | | -25.1% |

Every kind gave the same rounds, result, sound and saved state with all three cores. Every
piece went in and none came out. The patch costs nothing while it is off: the -4.2% in
copying is noise, those runs differ by 4.7% among themselves.

What it says about the model. B's figures are for a whole picture, which also holds the core's
own work, so they should lie a little under the model's for translated code alone. The
instructions do, by 0.1 to 1.6 points in seven kinds. The cycles lie above the model's in six
kinds. **Kept code is worth a little more on the real processor than the model says**, most
in the floating-point kind (transform points: 20% against 14%). An instruction that kept
code removes saves 0.7 to 1.0 cycles on B in every kind.

One kind goes the other way: calls through pointers save 9% where the model said 20%. That
test calls one of four functions chosen by its data, and a piece tests up to three guessed
targets one after another before it gives up and looks the target up. Two things add up:

- B ran 12% fewer instructions there, the model's run 17%. No cost model explains a count.
  The spans differ, B counts five pictures after three and the model the whole run, and
  that is the likely reason. It is not checked.
- The model charges the quick code's own jump through a register too much. B's owner, whose
  model it is: the A53 predicts such a jump well while its target repeats, a test that is
  guessed wrong costs about nine cycles, and one that is passed over costs one. So a row of
  guesses can cost more than the jump it replaces.

What follows for the maker, not tried: guess one target only, and only where one target takes
more than about four fifths of the calls. Everything else goes the old way.

The first stop line, under 10% over the eight kinds, is passed with 27%.

### In three games on B

How much of a real game could this version replace? B's owner ran the counting kit on B
(2026-12-25): each game's own opening for four minutes with no key pressed, twice, with a
core from the device recipe that only counts. No kept code ran. The files hold numbers only,
and the sums that compare two sessions never left the handheld. "Work" is the translated
code's work in this processor's instructions: how often a time slice ended in a block, times
the block's instructions for one of the console's cycles. Counting slice ends alone would
mislead: 56 to 80% of them fall in blocks with a constant beside the code that are only 12
to 20% of the work, most likely loops that wait.

| | Soulcalibur | Crazy Taxi | ChuChu Rocket |
| --- | ---: | ---: | ---: |
| Blocks translated in four minutes | 21,890 | 16,276 | 8,178 |
| **Work in blocks this version could replace** | **47.8%** | **62.8%** | **48.6%** |
| Of that work, loads and stores of the console's registers | 42.8% | 42.6% | 41.3% |
| First thing in the way: a branch inside the block | 31.2% in 177 blocks | 17.9% in 140 | 19.2% in 87 |
| A constant beside the code | 12.8% | 12.0% | 20.1% |
| An instruction the checker does not know | 6.0% | 2.9% | 0 |
| A call to a helper | 0.9% | 0.5% | 6.1% |
| An access that faulted | 0.5% | 2.8% | 2.4% |
| Not plain code in memory | 0.8% | 1.0% | 3.6% |
| Work in blocks that came back the same in the second session | 98.5% | 97.9% | 96.2% |
| The same, of the work that could be replaced | 99.4% | 98.3% | 99.7% |
| Blocks that hold half, 80% and 90% of the work | 22, 153, 423 | 42, 236, 531 | 11, 60, 231 |

What it says:

- **The second stop line is missed in two games of three.** It was: under half of the work
  within reach. Soulcalibur, the game that needs the speed, is at 48%.
- What kept code removes is as large in games as on the test disc: 41 to 43% of the work
  within reach only carries the console's registers to and from memory (test disc: 38%).
- **Keeping works.** 96.2 to 98.5% of the work comes back in blocks that are byte for byte
  the same at the next start, and 98.3 to 99.7% of the work within reach. A file made in
  one session fits the next.
- The work is in few blocks: 423 hold 90% of Soulcalibur's opening. A file for them would
  be about 0.2 MB. The estimate [below](#size), from samples of the fight on A, is 0.8 MB
  for 1,651 blocks.
- **One thing holds most of the rest: a branch inside a block**, in under 200 blocks a
  game. The quick translator makes one in exactly two cases
  (`rec_arm64.cpp` of the pinned source, which the optimizer's patches leave as it is): a
  shift by an amount that a register holds, and the test before a display list is sent
  through the store queues, which then calls into the core. The count names only the first
  thing in the way of a block, so it cannot say which of the two it is, or what else is in
  the same block.

If every branch inside were handled and nothing else stood in those blocks, the reach would
be 79% in Soulcalibur, 81% in Crazy Taxi and 68% in ChuChu Rocket. With the constants too it
would be 88 to 93%. Those are upper ends, not results.

What the count does not cover: these are openings that play by themselves. A fight or a race
with someone playing was not counted and may differ. And work here is counted in
instructions, not in time.

### Checks

| Check | Result |
| --- | --- |
| Proof of the eight files | 25 of 25 pieces proven: 17,696 claims settled by rewriting, 170 by the solver, 178 accesses to the game's memory |
| Wrong on purpose (kind 1) | 300 changed pieces: 269 refused. The 31 accepted give the same result in the real core |
| Random programs, kept code for every block | 24 of 24 the same: 1,001 pieces of 6,276 blocks, put in place 101,409 times and taken out 100,412 times, 4,938 times the code area was emptied |
| The same, made to meet hardware registers | 24 of 24 the same on QEMU's Cortex-A53 and again, with the last build of the patch, on its default processor with the longer vector registers: 773 pieces of 6,948 blocks, 131 accesses done the slow way |
| The same, with a saved position loaded back three times in the middle of a run | 8 of 8 the same: 240 pieces of 2,226 blocks, put in place 135,845 times, 28 accesses done the slow way |
| A new process | The file is found again at other addresses. A changed program drops the piece with the change |
| Does the processor do what the prover believes? | 1,804 of 1,804 different instructions in the eight kinds' blocks and kept code, four starts each, on QEMU's Cortex-A53. Three wrong beliefs put in on purpose are noticed |

The random programs are the optimizer's translator check: loops, calls, floating point, every
kind of memory, a timer's interrupts and code that is written over while it runs.

## What can be kept between runs

| Case | What happens | Tried |
| --- | --- | --- |
| Code that changes itself | A block whose bytes changed is translated anew and its sums no longer fit: the piece stays out. A block in memory the core cannot watch is never part of a piece | Yes, in the random programs |
| The code area is elsewhere, or fills in another order | A piece holds no address. It finds its blocks by the console's address and the two sums | Yes |
| A saved position is loaded | The core empties the code area. Every piece goes out and comes back as its blocks are translated again | Yes: a position loaded back three times in the middle of each of 8 random programs |
| A saved position is written | Positions are written between time slices, where the homes are in memory. The state is the same byte for byte, apart from the core's own pointers | Yes, compared in every random program |
| Another version or region of the game | Other bytes at an address give other sums: nothing fits, nothing is used | Yes, with a changed program |
| Another version of the core, other core options | The quick translation differs, the sums do not fit. No version number is needed for safety | By construction |
| A damaged file | A sum over each piece. A damaged piece and all behind it are left out | Yes: one wrong bit at 57 places in every part of a file, the game's result is the same every time |

## What is not kept: the quick translation itself

This version does not keep quick code, so a start and a loaded position translate as much as
today. That costs at least 50 microseconds a block by the clock alone
([translation budget](../tools/cloud/flycast-translation-budget/README.md)), and Soulcalibur
translates 7,100 blocks in its first ten seconds on A (the optimizer's map of blocks).

Keeping quick code is what FEX, Box64 and Ryujinx do (below). It is a different job from this
one and has a different weak point:

- It needs a record of every address inside a block, because the core is loaded elsewhere
  every time. Kept pieces avoid that by leaving such blocks alone.
- **It cannot be checked without doing the work it saves.** A kept piece is checked against
  the quick translation the handheld has just made. For kept quick code the only thing to
  compare with would be the translation itself. So the file would have to be trusted, and it
  lies on a card that anyone can write from a computer. That is machine code from a file,
  and it belongs in front of [SECURITY](SECURITY.md) before it is built.

For a loaded position there is a cheaper cure than a file: keep the blocks whose console code
did not change across the load, in the same process, as PPSSPP 2.0 does. Nothing has to be
trusted then. [The state-load probe](FLYCAST_STATE_LOAD_PROBE.md) studies it and stopped for
want of one number, how many blocks a game translates after a load.

The counting mode below reports how many blocks a session translates by which time, how often
the code area was emptied and how many blocks come back identical. Those are the first numbers
both ideas need, and B has them for three openings ([the count](#in-three-games-on-b)):

| | Soulcalibur | Crazy Taxi | ChuChu Rocket |
| --- | ---: | ---: | ---: |
| Blocks translated in the first 9 seconds of game time | 7,748 | 6,031 | 5,399 |
| In four minutes | 21,904 | 16,338 | 8,188 |
| Blocks of the second session that are the same as in the first | 21,136 of 21,859 | 15,537 of 16,276 | 7,543 of 8,178 |

The code area was emptied five times in every session, all in the first 9 seconds. So 92 to
97% of a session's quick translations could be reused as they are at the next start. Why
the others differ was not looked at, and no position was loaded in these sessions.

## Where the time to make it comes from

Never while playing and never at the menu's cost. Measured on a computer only: making the
eight files takes 0.6 s and proving them 2.9 s, 37 ms a block, in Python with a general
solver. Soulcalibur's 1,651 hottest blocks would take about a minute there.

- **Finding the hot blocks** costs nearly nothing during play: the core already stops at the
  end of every time slice, and counting every fourth one by block is one table lookup. That
  is built, as the counting mode. Which block follows which is known from the translation
  for fixed jumps. For computed jumps it has to be sampled, and that is not built.
- **Making and proving** belongs after the game has closed, at the lowest priority, only on
  external power, and stopped by the first button. On battery it would cost charge for a
  gain the player may never use.
- **At the next start** the file must not be read before the first picture. The lab core
  reads it when the first block is translated, which a product must not do.
- A development build has Python on the handheld but no solver. The solver's library for this
  processor is 24 MB.
  99% of all claims are settled by rewriting alone, and of the 170 that needed the solver,
  166 are about where to go next, 3 are the low bits of an addition and 1 is a computed
  address. **A checker in C of a few hundred lines looks possible and is the next piece of
  work**, if the handheld's numbers justify going on.

## Size

On the test disc a block is 14 bytes of the console's code, 74 bytes of quick translation and
**283 bytes of kept code**, 363 in the file with its sums and tables. Kept code is larger than
what it replaces because every way in and out of a piece carries its own loads and stores of
the homes, ten on average. They run rarely, but they take room.

A game's blocks are longer than the test's: 277 bytes of today's quick translation each in
Soulcalibur's hot set, less with the shorter one. With the same 210 bytes of loads and stores
around a block and 80 of tables, that is about 500 bytes a block: 0.8 MB for its 1,651 hottest
blocks, 1.7 MB for all 3,374 seen in samples (an estimate, no game was translated). The same
amount is taken from the core's code area of 15 MB while the game runs, so it is 1 to 2 MB of
memory during a Dreamcast game. One shared routine per piece for the loads and stores would
cut most of it and is not built.

## How a piece is proven equal

For every block of a piece, `prove.py` runs the kept code that replaces it next to the block's
own code on a machine made of unknowns, and has to show:

- the same reads and writes of the game's memory, in the same order, with the same values;
- the same state of the console in memory wherever control can leave the piece;
- the same decision where to go next, and the same count of cycles;
- between two blocks of a piece: every home holds what the quick code would have in memory.

Floating point is not computed at all. The same instruction on the same inputs is the same
unknown, so no proof rests on what a floating point result is.

**Trusted:** the prover, the meaning of each instruction in `a64.py`, the solver, and the code
in the core that puts a piece in place. **Not trusted:** the tool that made the piece. Its
notes only say where the parts are, and each note is checked or has to survive the proof.

Each trusted part has a check of its own. `selftest.py` runs every instruction alone on a
processor and compares all registers, flags and memory with what `a64.py` says. `mutate.py`
asks whether the prover notices lies. `check.py` runs the whole thing beside the core without
kept code. Running both side by side is the weaker proof, because it shows only the paths a
run takes, but it is the one that also covers the core's own part.

## How a wrong piece is noticed and dropped

| What is wrong | What notices it |
| --- | --- |
| The file is damaged | The sum over the piece, when the file is read |
| The piece is for other code or another translator | The two sums per block, at every translation |
| A block changes during play | The core's own watch on code pages takes the piece out |
| The tool made a wrong piece | The prover refuses it |
| An access meets an address it never met | The fault: done the slow way once, the piece goes out |
| The prover believes something wrong about an instruction | `selftest.py`, on the instructions that occur |
| **The prover accepts a wrong piece for a reason nobody thought of** | **Nothing, during play.** The game misbehaves |

The last row is the remaining risk. A product needs a switch per game and should drop a
game's file by itself after a crash, with the [crash log](CRASH_LOG.md) as the trigger.

**The lab core trusts the file** once its sums fit, because the prover ran on the computer.
A product must not. The sums are no protection against a file written on purpose. Either every
piece is checked on the handheld against the session's own quick translation before it is put
in place, or it is checked when it is made and then sealed with something only the unit knows.
The first is the reason for the design, and the second needs a decision.

## What it rests on

- **The slow way to memory does not look at the console's registers.** Inside a piece a
  register can be in the processor while memory holds an older value. That is the quick
  translator's own rule, which keeps registers in the processor across such calls. In the
  Flycast source nothing outside the processor's own code reads them. The handler for the
  cache control register reads the stored program counter, to decide about emptying the code
  area at one fixed address. That value can differ inside kept code.
- **Blocks that call into the core are left alone**, so nothing that can raise an exception
  in the middle of a block is ever inside a piece. While a game has the console's memory
  management unit on, the core puts no kept code in place at all.
- **Interrupts arrive only at the end of a time slice**, as in the quick code, and the homes
  are in memory there.

## What a handheld has to show

Two kits answered this on B, through the thread that owns the unit. Their scripts are in
[tools/a53/kept/kit](../tools/a53/kept/kit). The packed kits were removed when the
experiment stopped. Their guide and B's raw numbers are still in the project's shared files
under `kept-code/`.

| Kit | What it answers | Needs | Stop if | State |
| --- | --- | --- | --- | --- |
| `a53kept` | Is the model right? The eight kinds with the optimizer's core, the patched core, and kept code, three rounds, cycles from the processor's own counter | 15 minutes, 60 MB in memory, no game | Kept code saves under 10% of the whole run, where the model says 13 to 36% | **Passed on B: 27%** ([above](#on-handheld-b)) |
| `keptcount` | How much of a real game's translated work lies in blocks this version can replace, what is in the way for the rest, and how many blocks come back identical in a second session | A core built by the device recipe with the patch, two sessions of four minutes a game | Under half of the work can be replaced in the games that need speed | **Missed on B in two games of three: 48%, 63%, 49%** ([above](#in-three-games-on-b)) |

`keptcount` writes numbers only. Its second file, one sum per block for comparing two
sessions, is deleted on the handheld. The timing kit's first try on B failed at once, because
the handhelds have no `taskset`, and its reader called the empty table "same result". B's
owner pinned the runs another way. The script now uses Python for that, tries one run first,
and an empty or partial table is a failure.

**By these lines the first version stops here.** It is faster where it covers the code, and
it covers about half of a game. What it would give a real game, 9% of Soulcalibur's game
thread at best, shows as pictures only where that thread is the limit, and with the
optimizer's translator no game is known yet where it is.

**The owner decided on 2026-12-25 to stop here and keep it switched off.** It comes back if the
gaming thread's check of 15 Dreamcast games, old core against new on C, finds a game that
its game thread holds back with the optimizer's translator: speed under full while that
thread is the busy one.

If it comes back, the order is:

1. One more count on B, an hour: every thing in the way of a block, not only the first, and
   which of the two branches it is.
2. Teach the maker and the prover a branch inside a block, then a call to the slow way, then
   a constant beside the code. Each is checked as before: proof, random programs, timing.
3. Guess one target of a call through a pointer, and only above four fifths
   ([above](#on-handheld-b)).
4. The profile, the maker and the checker on the handheld, so that nothing of a game leaves
   the card. Only then a real game with kept code, in a scene where the game thread is the
   limit.

## Limits of this version

- A block stays out if it calls into the core, loads a constant that lies beside its code,
  branches inside, or has an access that faulted. In three games' openings that is 37 to 52%
  of the work ([counted on B](#in-three-games-on-b)). Display lists go through the store queues,
  which are no plain memory: those accesses fault once and become calls, so such loops get
  nothing yet. That one write was 6% of Soulcalibur's emulation thread on B. Letting a call to
  the slow way into a piece is the first thing to add. To the prover every access is already
  an event with an address, a width and a value, whatever lies behind the address, and such a
  call would be one more form of it.
- The profile came from the same work that was then measured. A game's second session takes
  other paths.
- Kept code is four times as large as the quick code it replaces. B's test cannot show what
  that costs, because its kept code is 27 KB in all. A game's would be one to two megabytes,
  and what that does to the processor's caches is not measured.
- Calls whose target the data chooses gain little on the real processor (9% on B).
- Up to 12 homes for whole numbers and 16 for floating point, chosen for the whole piece.
- The prover and the maker run on a computer.

## What it costs, if it is ever built in

Nothing is in a build, so nothing is paid today. A product would pay, and the owner decides before
any of it is switched on:

| Priority | Price |
| --- | --- |
| Latency | None at the start of a game if the file is read after the first picture. Reading it earlier costs about 40 ms a megabyte from the card |
| Memory | 1 to 2 MB during a Dreamcast game |
| Battery | Making and proving, minutes of one core per game: only on external power. Counting during play: one lookup every fourth time slice, not yet measured |
| Storage | 1 to 2 MB a game, plus the checker |

## Earlier work, and what it says about this

| Work | What it does | What it means here |
| --- | --- | --- |
| [FEX](https://fex-emu.com/FEX-2609/) (disk cache, 2609) | Keeps the quick translation on disk and looks there before translating. Warns that a changed file may not be noticed | Same goal as keeping quick code. It trusts the file |
| [Box64 DynaCache](https://box86.org/2025/10/new-box64-v0-3-8-released/) (0.3.8) | The same, one file for each program and set of options. Factorio starts in 29 s instead of 39 | Shows what keeping quick code is worth at a start |
| Ryujinx's kept translation cache | Keeps translated code with its address fix-ups and a profile, under the translator's version | The profile decides what is translated well. Version numbers instead of sums |
| [N64Recomp](https://github.com/N64Recomp/N64Recomp) | Turns a whole game into C on a developer's computer, with the game's symbols | The translated game is a copy of the game, and each game is work. Neither fits an emulator on the owner's card |
| Rosetta 2 | Translates a program ahead of its first run and keeps the result where only the system can write | Its file is protected by the system. Ours lies on a card anyone can write, which is why it is checked instead of trusted |
| Superoptimizers (Bansal and Aiken) | Find short replacement sequences and prove each with a solver | The proof method, used here on whole blocks instead of a few instructions |
| HQEMU | Translates hot paths again with a full compiler on spare cores while the program runs | The same split into quick and good code. "Never while playing" rules its timing out here |

## Run it again

See [tools/a53/kept](../tools/a53/kept/README.md). The host test needs no emulator and no
Flycast source: `./run-host-tests.sh kept`.
