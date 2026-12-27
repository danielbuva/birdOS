# The graphics driver, built from counts of real drawing

2026-12-26. **On for build 24, in no build yet.** `mesa_counted=1` in [compose.sh](../tools/system/compose.sh)
builds Mesa's OpenGL ES driver from counts of what it really runs. Every program that draws through
OpenGL uses it: the Nintendo 64, Dreamcast, PSP and Saturn emulators, the frontend and the compositor.
It needs a fresh base volume. The library does what it did, only its machine code is laid out and
chosen for the paths that games take.

## What it gains

Processor time for a picture of 800 draws, [mesa-draws.c](../tools/cloud/mesa-draws.c), **measured on B**
(build 20's Mesa, 1416 MHz, no other program open, three rounds in changing order). "Counts" is
the first step alone, "whole" is all that the switch does. The upload is in all three:

| How a program draws | Like | Before | Counts | Whole | |
| --- | --- | ---: | ---: | ---: | ---: |
| Vertices from its own memory | Nintendo 64 | 10.54 ms | 9.36 ms | 8.88 ms | −16% |
| One buffer a picture, small draws | Dreamcast | 7.55 ms | 6.57 ms | 6.40 ms | −15% |
| A mapped buffer, small draws | PSP | 7.46 ms | 6.56 ms | 6.33 ms | −15% |
| Without saying which vertices a draw uses | ports | 15.57 ms | 9.48 ms | 9.08 ms | −42% |

In the last row the driver has to look through the indices of every draw, in memory that the
processor doesn't cache: each load is a trip to RAM, about 0.25 µs. [gpu_reads.py](../tools/a53/README.md#where-a-driver-reads-back-from-graphics-memory)
counts 36 such loads a draw today and 8 with counts, because the compiler then reads 16 bytes at a time.
The index patch below makes it 6. Measured on B in a later run, three rounds: today 15.71 ms, whole without that patch
8.89, whole with it 8.04 (−49%). The other three ways stay as they are, within 1%.

**The driver of the build after 22 itself**, the file from its base, measured on B on 2026-12-26 against build 20's (four rounds, a draw):

| | Build 20 | The build after 22 | |
| --- | ---: | ---: | ---: |
| Own memory | 13.37 µs | 12.06 µs | −10% |
| One buffer a picture | 9.52 µs | 8.66 µs | −9% |
| Mapped buffer | 9.41 µs | 8.59 µs | −9% |
| Without a range | 19.52 µs | 11.01 µs | −44% |
| Constants in a buffer | 18.02 µs | 13.06 µs | −28% |

No picture is wrong in the eight tests of [MESA_REPAIRS](MESA_REPAIRS.md), also with kept programs. It gains less than the tables here, because
the compiler dropped a part of the counts: they came from a build with other flags in a folder of another name. A lab build whose counts all fit took
10.87, 7.82, 7.69, 9.93 and 12.26 µs beside it.

**Counted in the cloud** with the base's own compiler (GCC 14.4.0), its exact patches and settings, today's
driver against the switch's:

| | Today | Switch | |
| --- | ---: | ---: | ---: |
| Instructions a draw, own memory | 6,968 | 5,805 | −17% |
| One buffer, mapped buffer | 4,048 | 3,235 | −20% |
| Without a range | 5,299 | 4,195 | −21% |
| A start to the second picture | 76.2 M | 64.0 M | −16% |
| Pieces of 128 KB that such a start reads | 39 | 31 | |
| The file, and as xz packs it | 13.3 / 2.75 MB | 14.0 / 3.03 MB | +0.28 MB |

These are drawing loops, not games. A game spends a fifth to a third of its drawing thread in the driver,
so expect a few percent of a game's time. That measurement on B is owed.

## What the switch does

1. **Counts.** [mesa-counts.tar.xz](../tools/system/mesa-counts.tar.xz) holds how often each branch
   was taken in those four ways of drawing, with the shaders compiled on the way. GCC puts the common way first, keeps rare
   code apart and brings much-used small functions into their callers. What was never counted is
   still built for speed (`-fprofile-partial-training`).
2. **One program.** Link-time optimization, so that this also works across Mesa's files.
3. **Half floats** by the processor's own instruction ([mesa-half.patch](../tools/system/mesa-half.patch)).
   Checked against the old code for every half and at every place where a float's result changes, 5.7
   million values, none differs.
4. **Atomic counters inline.** The Cortex-A53 has only one kind, so the call that asks the
   processor which kind it has goes away.
5. **Indices** ([mesa-index.patch](../tools/system/mesa-index.patch)). The lowest and highest index are
   looked for with wide loads that don't depend on what the compiler makes of a loop. And a fault is
   repaired: the driver remembers the range of a draw, but forgot it by comparing indices with bytes. A
   program that replaced a part of a buffer of 16 or 32 bit indices, and drew the same place again, could get the
   old range, so vertices outside it were undefined. Later Mesa compares bytes too. Neither forgets a range when
   the graphics chip itself writes the indices (from a shader's buffer or image, or transform feedback), so for
   such a buffer the patch keeps none; [our models](../tools/model-marks.py) pointed at it. [check-mesa-index.py](../tools/cloud/check-mesa-index.py)
   runs Mesa's own functions: before the patch half of the random draws from a buffer that the processor changes got a
   wrong range, and nearly all when the graphics chip changes it. After it none. Which games it touches is not known.
6. **[The shorter upload](MESA_UPLOAD.md)**, because the counts were taken with it.

The driver stays [laid out by use](SD_CARD.md#programs-laid-out-by-use). GCC gives much-used functions
sections of their own name, which the list for the start did not know. compose.sh teaches it those names.

## New counts

A change of Mesa, its compiler or its flags needs new counts. GCC never fails over counts that don't fit, it compiles the function as
usual. Three ways to lose them, the last two met in the build after 22. Its driver got two thirds to nine tenths of the gain:

- **Another version of the compiler**: all are ignored. The base's is GCC 14.4.0.
- **Other flags**: `_FORTIFY_SOURCE` changes every function that copies memory. GCC says so ("control flow of function"), 490 functions.
- **Another folder**: a function that is private to its file has its counts filed under the file's path. Counted as `../srcr/src/…` and built as
  `../src/…`, 9,207 names were not found, and `-Wno-missing-profile` kept GCC silent about it.

Now the warning is on, and [mesa-counts-check.sh](../tools/system/mesa-counts-check.sh) reads the build's log and stops the base when more than
a few functions are refused or not found. The file (sha256 `7dd6092acd5b6e82`) was counted in the base's folder layout with its full flags, the stack
protector included: none refused, none lost (host). Instructions of the driver a draw, counted:

| | Build 20 | The build after 22 | With these counts |
| --- | ---: | ---: | ---: |
| Own memory | 7,305 | 6,469 | 6,136 |
| Mapped buffer | 4,267 | 3,758 | 3,495 |
| Without a range | 5,579 | 4,774 | 4,513 |
| Constants in a buffer | 6,631 | 4,216 | 3,936 |

The stack protector costs about 240 of them, 4%. It stays on.

[mesa-counts.sh](../tools/cloud/mesa-counts.sh)
makes them in half a minute from a counting build, without a GPU: Mesa's own stand-in for the
graphics chip takes the draws and does nothing with them.

The present ones were taken with [mesa_repairs](MESA_REPAIRS.md), [mesa_few and mesa_ready](MESA_FIRST.md) in the source, because the four
are meant to go on together, and with a fifth way of drawing and the making of programs for the chip.

## Before it goes on

- The base builds with it in the real builder, and the log names no more than a few functions whose
  counts were refused.
- On B, six Nintendo 64 games and three Saturn games with both drivers: same pictures, processor time
  a picture.
- A PSP and a Dreamcast game, films, the menu and a port for ten minutes each.
- A game's start from a cold card, not slower.
