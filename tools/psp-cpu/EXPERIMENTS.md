# Isolated changes for AArch64

All changes are **off**. Each switch in [enable.sh](enable.sh) applies
one patch to an extracted, provider-patched source tree. The birdOS
recipe never calls this script. See [the handheld profile](PROFILE.md)
for priorities and the [README](README.md) for the pinned setup, tests
and remaining device measurements.

## Comparing one switch

Prepare two fresh trees as in the README. Enable the same probes on
both before building. Omit all three measurement switches for an
uninstrumented build. A command with no switches leaves the tree alone.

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

[`--normals`](patches/normals.patch) moves the draw's lighting and UV mode
tests out of the vertex loop. Lighting and environment mapping still get
the normalized world-space normal. Texture matrices still get the source
normal, including reversal. Skip the normal work only when unused.

| Load and build | Software instructions | Software memory | Total instructions | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|
| geometry off | 551,981 / 8,172,435 | 217,185 / 3,214,575 | 4,993,310 / 19,285,560 | 206.71 / 306.86 | 32.82 / 78.41 (#2) |
| geometry normals | 460,990 / 6,809,730 | 179,739 / 2,654,325 | 4,902,319 / 17,923,867 | 255.14 / 287.55 | 39.15 / 134.25 (#3) |
| draws off | 70,347 / 1,125,349 | 35,906 / 574,430 | 5,679,198 / 51,042,329 | 166.90 / 180.88 | 19.53 / 50.77 (#2) |
| draws normals | 67,782 / 1,084,314 | 34,880 / 558,016 | 5,676,633 / 50,995,518 | 274.91 / 358.66 | 31.28 / 101.33 (#12) |

Just skipping the normal calculation in an earlier build left two extra
memory instructions per through draw. That raised the later software
memory count on draws to 590,844. Reusing the flags removed this cost.
The worst measured geometry picture after startup was slower on the host
even though the work count fell. Measure the distribution of actual
lighting and normal use before estimating a device benefit.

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

## Separate depth thread

[`--depth`](DEPTH.md) tries skipping empty prefixes only on the existing
compatibility path. It preserves the sequence of depth additions. See the
six isolated comparisons for both regressions and savings. Any benefit
would primarily affect power and contention with other threads.
