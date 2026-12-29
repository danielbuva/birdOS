# Isolated changes for AArch64

All changes start **off in the lab control**. The birdOS recipe
uses [the joined patch](../system/psp-speed.patch). [prepare.sh](prepare.sh)
reverses it in a disposable tree. [enable.sh](enable.sh) applies
the selected patches there. See [the handheld profile](PROFILE.md)
for priorities and the [README](README.md) for the pinned setup, tests
and remaining device measurements.

[The cross-check](RESULTS.md) shows each of these twelve switches in
isolation, and all twelve together, on both renderers. The later
experiments address [repeated state work](REPEATED.md), [translated
blocks](BLOCKS.md), [GLES uploads](STREAMS.md), [rectangle
expansion](RECTANGLES.md), [projection after clipping](PROJECTION.md)
and [straight GE copies](COPIES.md#straight-ge-transfers).

## Comparing one switch

Prepare two fresh trees as in the README. Enable the same probes on
both before building. Omit all three measurement switches for an
uninstrumented build. A command with no switches leaves the tree alone.

To check patch selection without building, run
`python3 -B "$lab/check-patches.py" reference` **before** applying
anything to the prepared tree. It checks the full set against
the joined patch byte for byte, then uses temporary copies to compare
the results of applying each pair and the full set in both orders,
with and without probes. Add `--layout` to check the generated linker
script as well, with `CXX` set as in [WINDOWS.md](WINDOWS.md).

```sh
"$lab/enable.sh" reference --probe --egl --work
"$lab/enable.sh" experiment --probe --egl --work --normals
for src in reference experiment; do
    "$lab/configure.sh" "$src" "$src-build" -DCMAKE_TOOLCHAIN_FILE="$lab/cross.cmake"
    python3 -B "$lab/check-build.py" "$src-build"
    ninja -C "$src-build" PPSSPPHeadless PPSSPPUnitTest
    python3 -B "$lab/run.py" --binary "$src-build/PPSSPPHeadless" --plugin count.so \
        --loads loads --control control --out "$src-gl"
    python3 -B "$lab/run.py" --binary "$src-build/PPSSPPHeadless" --plugin count.so \
        --loads loads --graphics software --control software --out "$src-sw"
done
python3 -B "$lab/report.py" reference-gl experiment-gl --threads
python3 -B "$lab/report.py" reference-sw experiment-sw --summary
```

The `--control` directories are the simple controls from the README.
For the work comparisons below, **both** sides include `--work`. It
changes generated host code around the counters. Compare the two rows
of each pair, using the same ELF, renderer and readback setting.

Each pair of instruction counts gives **picture 1 / sum of pictures 2–16**.
The named area excludes nested work. The total covers the emulation
thread alone, excluding the softpipe thread. Memory counts are executed
load/store instructions, including pairs and prefetch. Timings are
**mean / slowest host CPU ms** on the emulation thread from three
separate runs without the counting plugin. These ran under QEMU on a
shared host during other jobs. Large timing swings occur even with
unchanged work. Neither the counts nor those timings measure A53 time.

## Software transform

The GLES geometry load issued 22 software transforms per picture. Flat
depth selected this path 21 times, and through mode once. It is important
to keep the original choice of where to transform and clip.

[`--normals`](patches/normals.patch) selects the fields for this
draw's vertex reader once. Lighting and environment mapping still get
the normalized world-space normal. A texture matrix can require the
source normal, including reversal and optional normalization. Otherwise
this reader ignores the field. The decoded bytes, offsets, stride and
decoder key stay unchanged. The reader uses the format fields directly.
The loop now reads a required normal just before using it.

The first version put another test inside the loop. On the direct
transform test it helped unlit draws but raised the lit total from
62,232,112 to 63,258,160 instructions. The [revised
version](#interaction-between-transform-changes) used 61,906,864
with lighting on. Its function in the AArch64 object occupied 5,376
bytes, compared to 5,392 for the control and 5,512 for the first version.

These **instrumented** runs include the early version to show why the
geometry load alone did not expose the lit case. Each row changes a
single option.

| Load and build | Software instructions | Software memory | Total instructions | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|
| geometry off | 551,981 / 8,172,435 | 217,185 / 3,214,575 | 4,993,310 / 19,285,560 | 206.71 / 306.86 | 32.82 / 78.41 (#2) |
| geometry first version | 460,990 / 6,809,730 | 179,739 / 2,654,325 | 4,902,319 / 17,923,867 | 255.14 / 287.55 | 39.15 / 134.25 (#3) |
| geometry normals | 458,138 / 6,768,390 | 178,329 / 2,633,895 | 4,899,491 / 17,882,089 | 312.10 / 368.08 | 32.97 / 90.84 (#2) |
| geometry colors | 542,930 / 8,038,830 | 217,185 / 3,214,575 | 4,984,211 / 19,151,034 | 314.54 / 396.02 | 46.79 / 137.21 (#2) |
| draws off | 70,347 / 1,125,349 | 35,906 / 574,430 | 5,679,198 / 51,042,329 | 166.90 / 180.88 | 19.53 / 50.77 (#2) |
| draws first version | 67,782 / 1,084,314 | 34,880 / 558,016 | 5,676,633 / 50,995,518 | 274.91 / 358.66 | 31.28 / 101.33 (#12) |
| draws normals | 67,269 / 1,076,107 | 34,367 / 549,809 | 5,676,683 / 50,995,359 | 249.96 / 309.92 | 34.07 / 81.96 (#13) |

Just skipping the normal calculation in an earlier build left two extra
memory instructions per through draw. That raised the later software
memory count on draws to 590,844. Reusing the flags removed this cost.
The revised normal patch saved 1,404,045 instructions in the transform
over pictures 2–16. The whole thread's later peak dropped from 2,355,897
to 2,262,381 instructions. Both peaks occurred on picture 2. The worst
host CPU sample on geometry was slower even though the work count fell.
Measure the distribution of actual lighting and normal use before
estimating a device benefit.

### View and projection

[`--positions`](patches/positions.patch) keeps view coordinates in a
NEON register between the existing view and projection routines. The
original AArch64 path unpacked three floats and formed another vector.
Both routines read lanes 0, 1 and 2 and add their own translation.
The input reads exactly three coordinates. Fog still uses view-space
Z. The new path keeps the same product and addition order.

The [direct test](profile/compare-vertices.sh) used `--count` with
6,144 draws, split evenly between lighting on and off. These are totals
for calls to the uninstrumented transform, including its callees. They
exclude input generation. All 9,060,538 output bytes and all 24 counts
of instructions and memory operations for each build repeated exactly.

| Lighting | Instructions off | With positions | Memory off | With positions |
|---|---:|---:|---:|---:|
| Off | 29,666,387 | 27,706,451 | 9,964,222 | 9,334,462 |
| On | 62,232,112 | 59,866,672 | 23,257,201 | 22,221,937 |
| All | 91,898,499 | 87,573,123 | 33,221,423 | 31,556,399 |

All twelve groups used fewer instructions. Count savings depend on
how often the emulator transforms in software and on the compiler's
register allocation.

### Packing vertex colors

[`--colors`](patches/colors.patch) uses the same multiply by 255,
round-to-nearest-even and two saturating narrows as `Vec4f::ToRGBA`.
It puts both colors in one NEON register for the last narrow. Each
keeps its own output field. GCC emitted `sqxtun`, `sqxtun2` and one
`uqxtn` followed by a 64-bit store. On the same direct transform test
the change saved one instruction per input vertex in all twelve groups.
It does not save a memory instruction. Check the dependency between
the narrows on the A53 before considering it.

| Lighting | Instructions off | With colors | Memory either way |
|---|---:|---:|---:|
| Off | 29,666,387 | 29,565,011 | 9,964,222 |
| On | 62,232,112 | 62,130,736 | 23,257,201 |
| All | 91,898,499 | 91,695,747 | 33,221,423 |

Bypassing the color conversion on unlit byte colors looked attractive
in isolation. Across the full set that prototype used **93,443,459**
instructions and **34,517,551** memory instructions. Moving conversion
earlier still used 92,025,219 and 33,494,063 respectively, even without
the format check. We dropped those variants. All three produced the
same bytes as the control.

### Interaction between transform changes

The direct transform comparisons below used identical inputs. Add each
switch to a fresh `--egl --layout --vertices` build, with no source
probes in the transform. Run `profile/compare-vertices.sh --count` as
in the README. Sum groups 1–3 and 7–9 for unlit draws, 4–6 and 10–12
for lit draws. The first six groups have no input normals. Each triple
varies color source in the order material, RGBA bytes and float.

| Switches | Instructions unlit | Lit | All | Memory unlit | Lit | All |
|---|---:|---:|---:|---:|---:|---:|
| Off | 29,666,387 | 62,232,112 | 91,898,499 | 9,964,222 | 23,257,201 | 33,221,423 |
| normals | 26,291,411 | 61,906,864 | 88,198,275 | 8,698,846 | 22,879,729 | 31,578,575 |
| normals + positions | 24,164,723 | 59,732,656 | 83,897,379 | 8,203,390 | 22,336,753 | 30,540,143 |
| normals + positions + colors | 23,860,595 | 59,428,528 | 83,289,123 | 8,203,390 | 22,336,753 | 30,540,143 |

Every row below the control used fewer instructions and fewer memory
instructions in all twelve groups. The three changes together removed
8,609,376 instructions and 2,681,280 memory instructions. The savings
from individual changes do not add linearly. In the first version the
same combination used 85,066,947 and 31,933,103 respectively. Groups
without input normals then needed extra memory instructions.

One alternative also skipped the world normal calculation when only
the texture matrix needed the original normal. It used 87,739,587
instructions alone, slightly fewer than the retained version. It cost
more on lit draws and reached 84,295,491 instructions and 31,357,967
memory instructions with the other two changes. The retained version
avoids that extra condition in the vertex loop.

With **all twelve** switches on, the GLES geometry run still called
the software transform 22 times per picture. This comparison includes
the other nine changes outside that transform. The CPU samples were
collected while several other QEMU processes were running.

| Build | Transform instructions | Transform memory | Emulation thread instructions | Peak on 2–16 | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|---:|
| Off | 551,981 / 8,172,435 | 217,185 / 3,214,575 | 4,993,310 / 19,285,560 | 2,355,897 (#2) | 206.71 / 306.86 | 32.82 / 78.41 (#2) |
| All | 377,802 / 5,582,070 | 152,427 / 2,251,125 | 4,817,357 / 16,551,782 | 2,173,312 (#2) | 360.62 / 532.65 | 47.08 / 252.10 (#3) |

## Bounding boxes

In the linked AArch64 scan GCC 14.2 hoisted twelve lane broadcasts for
three matrix columns. The loop then loaded spilled vectors from the stack.
[`--bounds`](patches/bounds.patch) uses an empty inline assembly statement
with read/write vector operands to keep the three columns in registers
across the loop. The compiler emits lane forms of FMUL and FMLA. There
is no new machine instruction in the statement itself. It is limited
to GCC on ARM64 NEON. Reinspect the actual scan after a compiler change.

| Build | Bounds instructions | Bounds memory | Total on geometry | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|
| off | 164,975 / 2,476,869 | 28,582 / 430,034 | 4,993,310 / 19,285,560 | 206.71 / 306.86 | 32.82 / 78.41 (#2) |
| bounds | 160,503 / 2,409,857 | 13,572 / 204,740 | 4,988,790 / 19,219,537 | 250.95 / 284.39 | 53.08 / 183.62 (#12) |

The [direct scan check](profile/compare-bounds.sh) measured 132,343,430
instructions before and 129,626,045 after across 50,007 scans. The much
larger change was in memory instructions, from 19,871,306 to 7,489,093.
All 8,001,120 bytes of the ten intermediate vectors per scan matched
before reduction (SHA-256
`c41371f2d8b40e42a2411a00cb4982269f8e3f5de59bdf6711c4b71c23c64051`).
The host timing got worse. Check load stalls and cycles per scanned
vertex on the board.

## Draw setup

[`--flush`](patches/flush.patch) guards the virtual flush in
`GPUCommonHW::FastRunLoop` with the existing `HasQueuedDraws()` test.
This includes engines with `alwaysFlush_`. The command comparison,
dirty flags and order of changes stay the same. In the uninstrumented
GLES executable, the empty path allocated a 432-byte stack frame and
saved six register pairs before it even checked the vertex count.

| Load and build | Empty flushes | Nonempty flushes | Draw instructions | Total instructions | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|---:|
| draws off | 2,949 / 47,209 | 513 / 8,207 | 2,034,891 / 14,220,558 | 5,679,198 / 51,042,329 | 166.90 / 180.88 | 19.53 / 50.77 (#2) |
| draws flush | 1,028 / 16,444 | 513 / 8,207 | 1,996,984 / 13,613,406 | 5,641,339 / 50,434,663 | 220.72 / 235.91 | 28.64 / 68.02 (#2) |
| geometry off | 205 / 3,015 | 44 / 660 | 1,270,915 / 2,137,974 | 4,993,310 / 19,285,560 | 206.71 / 306.86 | 32.82 / 78.41 (#2) |
| geometry flush | 53 / 810 | 44 / 660 | 1,267,929 / 2,094,729 | 4,990,324 / 19,241,905 | 273.95 / 321.92 | 40.91 / 115.56 (#8) |

The draw area excludes the body of nonempty flushes and other nested
scopes. The extra test costs work when the engine has a queued draw.
It also grew the AArch64 command loop from 676 to 712 bytes. Timings
above got worse on the host.

Counting empty calls could itself change the result. On draws, removing
`--work` left 5,674,290 / 50,954,417 instructions off and
5,636,199 / 50,349,683 on. With **all source probes removed** and the
[provider link order](WINDOWS.md), an independent run gave
5,666,710 / 50,839,210 off and 5,629,606 / 50,228,337 on.
The post-startup peaks were 6,142,782 and 6,066,117, both on picture 12.
The corresponding memory instruction counts for that run were
1,885,161 / 19,327,626 and 1,856,478 / 18,865,279.

## Texture range index

The [copy trace](COPIES.md) located repeated shifts of the sorted texture
array on palette uploads. [`--batch`](patches/batch.patch) keeps the
append path for increasing addresses. It defers at most 128 out-of-order
inserts until the next range lookup, removal or full batch. Stable sorting
and merging from the end preserves the previous order of equal addresses.
No texture contents, hashes, invalidation results or CLUTs are cached
differently. The [direct index checks](RANGES.md) also cover sparse cases
where the added checks cost instructions.

| Build | Texture instructions | Texture memory | Total on textures | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|
| off | 9,216,419 / 155,527,787 | 3,680,404 / 64,964,667 | 14,226,413 / 188,271,581 | 170.02 / 174.33 | 63.17 / 178.29 (#16) |
| batch | 9,174,003 / 146,644,380 | 3,658,490 / 58,926,921 | 14,207,382 / 179,394,967 | 342.28 / 358.40 | 86.85 / 190.32 (#2) |

The later instruction peak fell from 13,356,408 (#16) to 12,543,832 (#2).
The slowest host CPU sample got worse. Both builds made 256 texture
applications per picture. The separately counted hash work was unchanged
at 667,904 / 10,018,560 instructions.

### Shorter range scans

[`--extent`](patches/extent.patch) tracks the largest small texture span
inserted since the last clear. An overlap can start at most that far
before the address under test. It keeps the existing half-size estimate,
the overlap predicate and both indexes. A removal can leave the bound
loose. A 64 KiB span makes the search window as wide as before.

On 8,192 scattered queries the count fell from 44,882,313 to 6,649,271
instructions. The corresponding 4,096 inserts grew from 13,708,130 to
13,724,515. See [the direct check](RANGES.md) for the other layouts
and the interaction with `--batch`. The effect on a draw depends on
whether it issues any invalidations.

| Build | Texture instructions | Texture memory | Total on textures | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|
| off | 9,216,419 / 155,527,787 | 3,680,404 / 64,964,667 | 14,226,413 / 188,271,581 | 170.02 / 174.33 | 63.17 / 178.29 (#16) |
| extent | 9,216,932 / 155,451,031 | 3,680,404 / 64,943,657 | 14,227,023 / 188,199,369 | 393.02 / 489.72 | 125.63 / 296.77 (#3) |

On the textures load the thread used 610 more instructions on picture 1
and 72,212 fewer across 2–16. The later peak changed by just 3,335
instructions. This does little of the scanning exercised by the direct test.

## ARM64 branches

The [coverage test](BLOCKS.md) shows why the small integer loop alone is
a poor test of block links. The following comparisons use the software
renderer on the calls load, isolating generated instructions from the
variable amount of software rendering on the emulation thread. They
include all 256 short functions. Each build reached 562 compiler calls
on picture 1 and three on picture 2. No compilation occurred later.

### Nearby direct exits

[`--link`](patches/link.patch) replaces a branch to a checked entry
followed by a test with a TBZ of bit 31 of the same downcount register
at the exit. With time remaining it reaches the normal entry directly.
The other path still takes the original checked entry. Invalidation
already overwrites the normal entry. Keep the previous path when
profiling guest PCs, outside the signed TBZ range, or when fewer
than eight bytes are available for relinking.

| Calls | Off | With link |
|---|---:|---:|
| Block instructions | 238,708 / 3,584,236 | 235,404 / 3,534,301 |
| Block memory instructions | 43,644 / 654,627 | 43,644 / 654,627 |
| Compiler instructions | 12,405,848 / 76,387 | 12,420,899 / 76,478 |
| Direct unconditional branches | 7,298 / 105,424 | 3,994 / 55,482 |
| TBZ W25, #31 | 9,047 / 136,109 | 9,047 / 136,116 |
| Distinct executed bytes | 57,728 / 57,664 | 57,624 / 57,524 |
| 64-byte regions touched | 1,321 / 1,322 | 1,324 / 1,327 |

The compiler did more work than the translated instructions saved
on picture 1. The later difference in block instructions is exactly
the net reduction in branches. A direct link can take four more bytes
of emitted space. The smaller number of distinct executed bytes still
touched more 64-byte regions. Check cycles per exit, mispredictions
and instruction-cache misses on the device. The eight extra branch
tests, including the cache invalidation case, reproduced the original
five passes and three failures.

### Register exits

[`--indirect`](patches/indirect.patch) uses the original mapped
32-bit register for both the PC store and the masked lookup instead
of copying it into W16. The store and downcount test leave the
source intact. The inlined branch per return, the slow dispatcher
and cache miss path are unchanged.

| Calls | Off | With indirect |
|---|---:|---:|
| Block instructions | 238,708 / 3,584,236 | 234,571 / 3,522,181 |
| Block memory instructions | 43,644 / 654,627 | 43,644 / 654,627 |
| Compiler instructions | 12,405,848 / 76,387 | 12,389,415 / 76,337 |
| 32-bit register MOVs | 14,554 / 218,295 | 10,417 / 156,240 |
| Indirect branches | 3,866 / 62,047 | 3,866 / 62,047 |
| Distinct executed bytes | 57,728 / 57,664 | 56,656 / 56,592 |
| 64-byte regions touched | 1,321 / 1,322 | 1,304 / 1,307 |

The 62,055 fewer moves after startup account for the whole reduction
in translated instructions in this pair. A register exit can reach the
dispatcher before executing BR. Host branch prediction still matters.
The extra branch and cache tests, including the unaligned jump case,
matched the baseline transcript.

## Vector dot product

[`--dot`](patches/dot.patch) removes one DUP in the ARM64 helper.
The first UMAXP uses the same input twice. Its four lanes are the two
pair maxima repeated. The next UMAXP takes those four lanes twice and
leaves the same unsigned maximum in every lane. UMOV only reads lane
zero. Broadcasting that lane again cannot change the bits. The special
value handling, product rounding and summation are unchanged.

| Vector with software rendering | Off | With dot |
|---|---:|---:|
| Shared dot helper instructions | 589,824 / 9,437,184 | 581,632 / 9,306,112 |
| Helper memory instructions | 8,192 / 131,072 | 8,192 / 131,072 |
| Whole emulation thread | 5,260,099 / 60,512,860 | 5,252,487 / 63,540,752 |
| Host CPU ms on 1 | 135.25 / 192.17 | 158.21 / 198.03 |
| Host CPU ms on 2–16 | 20.85 / 50.08 (#2) | 27.36 / 96.11 (#12) |

This path took 71 instead of 72 instructions per helper invocation.
The software-rendered total increased after picture 1. Software tiles
can move between this thread and workers even [in identical
runs](WINDOWS.md). The much larger [cost of quad memory operations
on these ELFs](COUNTS.md#separating-interpreter-calls) remains.
See the RAM mismatch in the README for the reason the Media Engine
setting stayed unchanged.

## Generated skinning decoder

[`--bones`](patches/bones.patch) uses the end pointer left by the
post-indexed stores of matrices five to eight. A single SUB rewinds a
copy at each vertex. X9 is private to this generated leaf, while W4 can
be overwritten by packed color conversion. The first four matrices
remain in vector registers. The matrix instructions and order of
operations are unchanged.

The [direct decoder comparison](profile/compare-decode.sh) found all
707,904 bytes identical and caught the bit flip at byte 17. Each cell
below sums **nine generated functions** at the stated weight count.
It includes call overhead and excludes compilation. These rows are
standalone tests, independent of the picture counters.

| Weights | Single vertex off | Single vertex on | 257 vertices off | 257 vertices on | Memory operations for 257, both |
|---|---:|---:|---:|---:|---:|
| 1 | 675 | 675 | 79,011 | 79,011 | 20,961 |
| 2 | 783 | 783 | 88,335 | 88,335 | 20,970 |
| 3 | 891 | 891 | 97,659 | 97,659 | 20,979 |
| 4 | 999 | 999 | 106,983 | 106,983 | 20,988 |
| 5 | 1,158 | 1,149 | 129,414 | 127,101 | 25,632 |
| 6 | 1,311 | 1,302 | 141,087 | 138,774 | 27,963 |
| 7 | 1,425 | 1,416 | 151,953 | 149,640 | 29,523 |
| 8 | 1,542 | 1,533 | 163,590 | 161,277 | 31,854 |

The first attempt copied the pointer before the stores. For five
weights the extra setup instruction crossed a 16-byte alignment boundary
before the loop. The nine singletons cost 1,185 instructions. Reusing
the end pointer removed that regression. The saving of one instruction
per vertex for five to eight weights depends on the address sequence
emitted in this build. The software renderer performs its own skinning.

The separate [`--vertexstep` experiment](STRIDES.md) folds the two
pointer updates into pre-indexed accesses. Its measurements include
the combination with `--bones` and cases that keep the original loop.

## Separate depth thread

[`--depth`](DEPTH.md) tries skipping empty prefixes only on the existing
compatibility path. It preserves the sequence of depth additions. See the
six isolated comparisons for both regressions and savings. Any benefit
would primarily affect power and contention with other threads.
