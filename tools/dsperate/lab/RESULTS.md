# DSperate drawing costs

These are Cortex-A53 **estimates** for generated scenes. They measure the
work of drawing a picture. The three threads can overlap with each other,
the game and the 2D engines. Only a handheld can measure the elapsed time,
whether a scanline was late or when a button press reached the screen.

For the other patch groups and their individual rollback switches see
[the patch measurements](PATCHES.md).

## Control

The [lab instructions](README.md) reproduce the tests. The control is
6e87946d with save-writer and the [series](../series) through state-arrays,
including small-polygons. This control used the AArch64 cross compiler from Debian
GCC 14.4.0-6, the same GCC release as the handheld toolchain,
at `-O3 -mcpu=cortex-a53` with LTO. The [cycle
model](../../a53/README.md) ran in QEMU 10.1.0. Only the caller is counted.
The picture before each measurement establishes ordinary texture and
geometry state. The model starts each marked region with cold caches.

These counts come from `drawing raster 2 short` and `drawing raster 2 long`
without PGO, using `--families 16`. Each column covers
one complete raster from texture setup to output. Template variants share
a row. Inlined code belongs to its caller, notably the edge walk in
`render_band`. A compiler can move that work between rows.

| Function | Short cycles | Long cycles |
| --- | ---: | ---: |
| render_band | 3,907,240 | 1,087,703 |
| resolve_batch_vec | 2,952,895 | 1,323,962 |
| stage_line | 2,031,313 | 776,814 |
| span_stage | 1,381,417 | 673,730 |
| span_attrs | 1,106,422 | 598,152 |
| setup_shade | 1,098,288 | 361,908 |
| gatherN_impl | 1,085,841 | 1,015,872 |
| flush_batch | 1,024,499 | 609,524 |
| setup_left_edge + setup_right_edge | 733,817 | 200,462 |
| texture_fields | 343,551 | 125,457 |
| refresh_edge_state | 225,207 | 56,156 |
| **All functions** | **16,861,099** | **7,309,409** |

The band walk and the two line stages account for 43.4% on short spans
and 34.7% on long spans. Texture reads are almost the same absolute cost
on both. They account for 6.4% and 13.9% respectively.

Pictures 2–4 average 8,619.3 lines and 73,408.3 dots short, 2,014
lines and 68,556.7 dots long. The measured means are 8.52 and 34.04
dots per line. Depth rejects the entire line 24.58% and 7.12% of the
time respectively. Subtract picture 1's census from the four-picture
census to get the totals. Fitting the same two terms as the handheld
estimate to the plain control gives **1,362 cycles per line plus
68.8 per dot**. This is only a way to describe the difference between
these workloads. Polygon setup, visibility and fixed frame costs are
folded into both coefficients.

### Full-length census

The same generator also ran for 3,600 pictures on the GCC 14.4 profiled
control. The depth counters measure both layers. A line is fully hidden
only when neither layer has a hit. The counters change the rendering
path, so these runs supply counts and reference hashes only. The cycle
estimates above use the counters off.

| Scene | Polygon lines | Dots | Fully hidden lines | Dots per line | Hidden |
| --- | ---: | ---: | ---: | ---: | ---: |
| Short | 31,022,235 | 262,799,089 | 7,543,827 | 8.47 | 24.32% |
| Long | 7,266,748 | 252,212,069 | 528,914 | 34.71 | 7.28% |

Use the [profiled control](README.md#repeat-with-a-fresh-compiler-profile)
and compare all 3,600 picture rows per shape with the
[new build](README.md#build-two-versions). The SHA-256 prefixes are
`a00188835161dcc4` (short) and `60025713db90f362` (long).
Exclude the census line at the end of each control file.

```sh
(
    set -e
    unset DS_DEBUG_R3D_BINS DS_LAB_SEED DS_R3D_BANDS DS_PROFILE
    export DS_HOST_CORES=1 DS_GX_THREAD=0
    for shape in short long; do
        DS_PROFILE=2 qemu-aarch64 "$out/state-arrays-pgo/build/tests/drawing" raster 3600 "$shape" >"$out/census"
        test "$(wc -l <"$out/census")" = 3601
        tail -n 1 "$out/census"
        head -n 3600 "$out/census" >"$out/$shape.control"
        qemu-aarch64 "$out/new/build/tests/drawing" raster 3600 "$shape" >"$out/$shape.new"
        cmp "$out/$shape.control" "$out/$shape.new"
        sha256sum "$out/$shape.control"
    done
)
```

### With a compiler profile

On the same GCC 14.4.0 control, training on other generated pictures
reduced mean cycles by 5.7% short and 2.2% long. The fit became
**1,241 cycles per line plus 70.0 per dot**. The table again shows
picture 2 alone. The linked binary has no separate `setup_shade`
symbol. The share attributed to `flush_batch` grew while that for
`gatherN_impl` fell. Read the two together when pricing texture work.

| Function | Short cycles | Long cycles |
| --- | ---: | ---: |
| render_band | 5,239,063 | 1,530,585 |
| resolve_batch_vec | 2,391,788 | 1,158,378 |
| flush_batch | 1,936,809 | 1,408,667 |
| stage_line | 1,893,296 | 754,402 |
| span_stage | 1,340,738 | 663,560 |
| span_attrs | 972,616 | 559,640 |
| setup_left_edge + setup_right_edge | 938,613 | 250,839 |
| render | 535,038 | 180,306 |
| gatherN_impl | 240,596 | 329,641 |
| final_pass | 176,103 | 201,440 |
| build_edges | 163,710 | 55,779 |
| **All functions** | **15,907,496** | **7,132,233** |

### Sensitivity to the training pictures

Added 12 pictures with asynchronous geometry and two-screen workers
to the 150-output training run. Used new GCC 14.4 counters for each
of four builds. In the two longer runs the extra input was
`render3d_scenes 21503 2` after the dispatch driver, with four host
cores, three bands, `DS_GX_THREAD=1 DS_GX_LATE=2 DS_2D_BWORKER=1`
and atomic compiler counters. The extra output agreed with a full
redraw and three threaded replays. Each matched pair used identical
GPU sources. The seeds for counting cycles stayed the same.

| Cycles per picture | Control 150 | Control 162 | Trial 150 | Trial 162 |
| --- | ---: | ---: | ---: | ---: |
| Three workers, short | 18,434,556 | 18,573,546 | 10,053,495 | 9,940,549 |
| Three workers, long | 8,385,549 | 8,438,490 | 5,342,339 | 5,327,121 |
| Inline, short | 16,077,305 | 16,408,213 | 8,727,997 | 8,834,050 |
| Inline, long | 7,408,699 | 7,498,740 | 4,794,277 | 4,830,401 |
| Mixed, short | 29,446,849 | 29,034,694 | 23,461,543 | 23,051,341 |
| Mixed, long | 11,108,458 | 10,973,725 | 9,033,878 | 8,848,316 |
| Warm format 5, short | 21,977,454 | 22,253,519 | 14,195,113 | 14,727,095 |
| Warm format 5, long | 10,427,907 | 10,451,283 | 7,788,625 | 7,943,392 |

Control is through `state-arrays`. Trial is the combined 29-change
experiment, which still included the [byte unpacker](#unpacking-rgb555-in-bytes)
and the [tail copy](#copying-the-last-visible-dots) that were later
dropped. Use this comparison to judge sensitivity. The profiled
worker saving moved from 45.46% / 36.29% to 46.48% / 36.87%.
With the same trial sources, the extra training reduced the short
worker count by 1.12% and raised the warm short format 5 count by
3.75%. Keep one training recipe fixed across each pair and recheck
small savings on the target. The extra pictures stay out of the
standard recipe.

## Changes in series order

Rebuild with the listed C++ definition to disable a change. Compare
like builds. Code sizes are particularly sensitive to inlining and
alignment. The memory notes distinguish storage per renderer or thread
from instructions and read-only data.

### Software raster

These first four steps are historical. Use the series at `724bc42bc`
to reproduce them. The current series starts the new raster work at
fixed-sides. It drops edge-cache. The later [segments patch](PATCHES.md#edge-segments)
already changes only the side that meets a vertex, and takes over
every such visit on the two calibrated pictures. The separate patch
would count the same saving twice and complicate the fallback. The
remaining walk now refreshes both sides exactly as in state-arrays.

Counts below are **mean cycles per picture** for the same three pictures
(2, 3 and 4, measured separately). Fwd draws the same eight bins on a
single renderer. The previous row in each build is the before count.
Use the same virtual address reservation and the same executable name
in QEMU for both sides. Each PGO version trains independently on the
same generated scenes. Both builds have to improve for a change to stay.
Δ text is the change in bytes from GNU size on the linked AArch64
`drawing`, including read-only data. It varies with link order.
Mutable memory is additional to that figure.

Both tables use GCC 14.4, AArch64, LTO and the same drawing driver.
Each profiled build has 101 counter files of its own. All 94 lines of
training output match across these builds (SHA-256 prefix
`271c59f134ef76cc`). The [binary records](../../a53/profiles.json)
identify the linked controls. The early GCC 14.2 runs are recorded
separately below.

| GCC 14.4 plain through | Short | Long | Fwd short | Fwd long | Δ text | Mutable memory |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| state-arrays | 16,789,688 | 7,459,645 | 17,280,249 | 7,563,222 | — | — |
| edge-cache | 16,489,081 | 7,355,215 | 16,964,183 | 7,454,455 | +4,536 | 0 |
| fixed-sides | 14,270,543 | 6,882,608 | 14,574,532 | 6,958,595 | +11,072 | 0 |
| span-runs | 12,454,131 | 6,300,586 | 12,754,490 | 6,377,089 | +628 | 0 |
| shade-vertices | 11,929,866 | 6,155,899 | 12,226,509 | 6,230,206 | −3,928 | 0 |

| GCC 14.4 profiled through | Short | Long | Fwd short | Fwd long | Δ text | Mutable memory |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| state-arrays | 15,834,599 | 7,297,856 | 16,297,097 | 7,397,627 | — | — |
| edge-cache | 15,409,968 | 7,164,285 | 15,859,341 | 7,261,574 | −7,752 | 0 |
| fixed-sides | 13,796,284 | 6,885,735 | 14,095,738 | 6,960,887 | +3,232 | 0 |
| span-runs | 12,173,097 | 6,392,440 | 12,467,754 | 6,471,913 | +5,336 | 0 |
| shade-vertices | 11,344,134 | 6,141,092 | 11,635,761 | 6,217,121 | −1,216 | 0 |

* `DS_NO_EDGE_CACHE` restores the two-sided refresh every time either
  edge crosses a vertex. Otherwise only the changed edge reloads its
  endpoints. The two tests needing both edges run in the fill decision.
  A flat polygon still initializes both dummy edges together. The
  profiled fit falls to 1,197 cycles per line plus 69.3 per dot.
  See [train.sh](train.sh) for seeds and workloads.
* [fixed-sides](../fixed-sides.patch) (`DS_NO_FIXED_SIDES`) evaluates
  two immutable edges at the requested row. This replaces stepping,
  re-entering and rewinding cursors for triangles and quads with
  Y-major sides, a level bottom and at most one row in the top connector.
  It uses the original truncated reciprocal for X, ten significant
  bits for edge Z and nine fractional bits for the projected weight.
  Crossing, clipping, W buffering, linear sides and inconsistent loaded
  bounds stay on the walker. The current patch subtracts the signed
  coordinates in 64 bits during that test, before relying on screen
  bounds. This also avoids taking the absolute value of INT_MIN.
  The AArch64 address sanitizer build repeated the 185,880-line check
  below with this guard. The flag fits existing padding. Edge size
  remains 464 bytes and the renderer 1,483,248 bytes on AArch64. The
  profiled line fit fell from 1,197 to 994 cycles. Check the [mixed
  shapes](#how-representative-are-the-shapes) before extrapolating.

  The [field test](fixed_cases.cpp) matched all 185,880 spans across
  4,280 polygons, including re-entry and a slot changing from fixed to
  flat. The AArch64 run included 360 directly evaluated triangles and
  480 one-row connectors. Perturbing connector coverage failed in
  case 7. A separate loaded-list experiment caught an early version
  that accepted a bottom index at the top of the polygon. Keep the
  index guard even if normal geometry always computes a consistent one.

  Together the two changes lowered the profiled line term from 1,241
  to 994 cycles. The dot term rose from 70.0 to 71.2. The plain line
  term went from 1,362 to 1,068. A second compiler build also showed
  a gain. With GCC 14.2 and independent profiles, fixed-sides on top of
  edge-cache took 13,724,773 / 6,869,800 against 15,466,566 /
  7,174,239 with edge-cache alone.

* [span-runs](../span-runs.patch) (`DS_NO_SPAN_RUNS`) stages a run of
  distinct rows of the same polygon. For widths up to 16, two eight-dot
  tests find the surviving interval on either layer. Each width has
  precomputed reciprocal products in both directions (2,176 read-only
  bytes included in text). Wider rows reuse the depth kernels. The
  first exceptional row and the rest of that visit use the old path.
  Fully hidden rows consume no interpolation or batch space. Color
  and texture interpolation stop after the last hit. A short row can
  still interpolate a gap before the first hit.

  The profiled fit changed from 994 + 71.2 per dot to 825 + 69.0.
  The profiled short and long means fell 11.77% and 7.16%. Flat
  pictures with constant W cannot use this path. Their average rose
  from 20,307,990 to 20,383,797 profiled (+0.37%) and 20,848,852 to
  21,402,465 plain (+2.66%). The old batch storage is initialized
  once per renderer so vector reads of discarded lanes have a defined
  value. No renderer or per-thread allocation grew. Plain data shrank
  16 bytes and BSS grew 16. See [factor rounding](#integer-perspective-factors)
  and the [fault results](#checking-the-wider-path).

* [shade-vertices](../shade-vertices.patch) (`DS_NO_SHADE_VERTICES`)
  compares the three or four vertices in parallel once per polygon.
  The vector load includes the vertex's Y coordinate. The equality
  check discards that word and uses all bits of the three color
  channels. A pair of signed texture coordinates takes a separate
  32-bit comparison. Larger polygons keep the old loop. There is no
  expanded vertex list and no new storage. The profiled fit falls
  to 738 cycles per line plus 67.9 per dot. On the flat pictures the
  profiled mean falls to 19,594,120 and the plain mean to 20,629,728.

### Can the fixed sides cross?

The direct code omits the walker's exchange of left and right X.
An independent arithmetic check of that omission covered 17,747,841
pairs of sides and 2,523,400,288 rows. There were 24,127,346 ties and
no reversals. This checks the X formula. The field test above exercises
the compiled renderer as well.

Run `node tools/dsperate/lab/edge_math.js` for the optional
[standalone sweep](edge_math.js). It first compares stepping against
the direct X and coverage on 9,473,984 side rows and checks all 254
connector lengths. It also verifies three planted faults. Dividing
the slope directly gives 8 instead of 7 at the top of a left edge
with height 6 and displacement −3. Wrapping coverage gives 4 instead
of 31 on the next row of a left edge with height 4 and displacement
−3. The third fault is the crossing in step 4 below.

For the ordering check, put the top of the left side at (0, 0) and the
right at (g, c). Translate the polygon into the screen after checking
its width. Let h be the height to the common base, a and b the signed
horizontal changes of the two sides. Use integer ranges including
both endpoints.

1. Take c in {0, 1}, h in [c + 1, 192], |a| < h and |b| < h − c.
2. For c = 0 use g = max(0, a − b), increased to 1 if a = b. For
   c = 1 use g = max(2, max(0, a) − min(0, b)). Reject
   g + max(0, b) − min(0, a) > 255. Only the smallest allowed g
   matters. Increasing g moves each right X by exactly that increase.
3. For y from c through h − 1 evaluate each side with (d, k, H)
   equal to (a, y, h) or (b, y − c, h − c). The displacement is
   sign(d) × floor(k × |d| × floor(262144 / H) / 262144).
   Subtract one for a negative slope and for a vertical right side.
   Add the top X and compare the two sides. The one-row connector
   itself ends at g − 1 and has g ≥ 2.
4. Remove the negative bias on the left. The first failure is a
   triangle with h = 2, c = g = b = 0 and a = −1. Translating by one
   puts its first row at left X = 1 and right X = 0. Keeping the bias
   gives the required tie.

## Separating the line costs

A first experiment limited direct edges to four vertices with both
edges filled. A second processed textured perspective spans up to
16 dots wide in a single pass over a polygon's lines. It left longer
lines to the old staging functions. These were GCC 14.2 development versions.
They tell us how much of the original cost was in walking and
interpolating the sides, and how much in staging a short line.

Each row below includes the previous row's changes, with GCC 14.2,
LTO, pictures 2–4, and a fresh set of generated counts per PGO build.

| Experiment | Plain short | Plain long | PGO short | PGO long | PGO cycles per line | PGO cycles per dot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 16,859,186 | 7,470,233 | 15,766,354 | 7,287,353 | 1,232 | 70.1 |
| Cache changed endpoints | 16,500,978 | 7,331,527 | 15,466,566 | 7,174,239 | 1,205 | 69.3 |
| Evaluate the two sides directly | 14,318,202 | 6,907,177 | 13,439,304 | 6,767,699 | 958 | 70.6 |
| Stage short lines together | 12,288,172 | 6,600,142 | 11,606,561 | 6,442,413 | 729 | 72.6 |

The two-term fit includes the cost of an entire picture. For example,
the shorter path helps small polygons disproportionately. Attributing
that difference to line setup lowers the fitted line cost while
raising the fitted dot cost. The two total costs both fell. Taken
alone on top of edge-cache, staging short lines cost 13,679,534 and
6,897,932 cycles with PGO. Combining the two changes preserved most
of their separate gains.

The short scene strongly favours these paths. Of the 11,666,798 cycles
of the profiled fourth row on picture 2, 4,647,777 went to
`render_chunk` including the inlined staging, 2,305,415 to
`resolve_batch_vec`, 1,879,831 to `flush_batch` and 1,110,904 to
the direct edges. On the long scene the three general staging functions
still took 1,300,867 of 6,280,586 cycles. This motivated testing a wider
version. The direct edges needed further checks on loaded depths and
bottom vertices before use.

### Wider lines with GCC 14.4

The next experiment walked contiguous rows of a polygon until the
first exceptional row. The depth test still checked both layers. It
dropped fully hidden rows and trimmed the right end after the last
hit. It kept gaps between hits. It used precomputed ramps up to 16
dots and the original depth kernels above 16. An unequal-W line could
use this path even at the full screen width. Four-vertex color and
texture constancy checks used vector loads. This experiment still
used the original six-row chunks, worker assignment, texture reads and
resolve code.

| Through this step | Plain short | Plain long | Profiled short | Profiled long | Profiled cycles per line | Per dot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 16,789,688 | 7,459,645 | 15,834,599 | 7,297,856 | 1,241 | 70.0 |
| Direct sides including triangles | 14,270,543 | 6,882,608 | 13,796,284 | 6,885,735 | 994 | 71.2 |
| Wide staging and vertex checks | 11,929,866 | 6,155,899 | 11,344,134 | 6,141,092 | 738 | 67.9 |

All profiled versions produced the same 94 training outputs
from separate counters. The two new steps together took 17.8% off
short and 10.8% off long versus direct sides alone. Here is where
the remaining cycles went on picture 2 of that last build. GCC
inlined much of the staging in `render_band`. The resolve and texture
functions still took 39.5% short and 48.0% long, counting `resolve_batch_vec`,
`flush_batch` and `gatherN_impl` together.

| Function | Short | Long |
| --- | ---: | ---: |
| render_band | 3,619,574 | 1,424,328 |
| resolve_batch_vec | 2,405,840 | 1,162,096 |
| flush_batch | 1,884,706 | 1,394,186 |
| gatherN_impl | 214,586 | 325,988 |
| fixed_lines | 1,222,566 | 283,847 |
| setup_shade | 665,742 | 228,681 |
| depth_candidates | 45,929 | 371,438 |
| **All functions** | **11,411,648** | **6,009,840** |

### Integer perspective factors

The wider experiment uses the reciprocal only to propose an integer
quotient on an **unequal-W** span. At offset x in a span of n dots,
let L and R be the two W values. The exact numerator N is 256xL
and the denominator D is xL + (n − x)R. For a live lane, n ≤ 256,
0 ≤ x < n and 1 ≤ L,R ≤ 65,535. D fits in 24 bits. N fits in 32
bits and its low eight bits are zero. Both convert exactly to float.
The quotient is less than 256.

Let the reciprocal estimate be (1 + e) / D. For positive normal D
the estimate has |e| < 1/256. The Newton step uses 2 − 2⁻¹⁴ in
place of 2. Before rounding, the result is N/D multiplied by

    1 − e² − (1 + e) × 2⁻¹⁴

The three single-precision roundings together change this multiplier
by less than 2⁻²⁰. The proposal stays below the true quotient by
less than 0.020, or equals zero when N is zero. Its integer part q is
exact or one too low. The unsigned product qD cannot exceed N. Add
one if N − qD ≥ D. Omitting this last comparison gives 63 instead of
64 for n = 2, x = 1, L = 1 and R = 3.

An independent arithmetic sweep covered every D from 1 to 16,776,960.
It tried N/256 equal to D − 1, floor(D/2), ceil(255D/256) and
floor((D − 1)/3), skipping values ≥ D. This tests a superset of the
reachable denominators. With the reciprocal estimate and single
precision rounding simulated in JavaScript, 25,157,427 of 67,107,585
proposals needed correction. All corrected values equalled floor(N/D).
For the compiled AArch64 path use [span_cases](README.md#check-depth-and-interpolation).
Equal W still needs the original truncated step.

## Depth and quotient checks

### One depth calculation for all line widths

The width `n` lies between 1 and 256. Let `d` be the absolute
difference between the two 24-bit depths, shifted right nine. Let
`r = floor(2²² / n)`. A rising line samples `k = x` and a falling line
samples `k = n − x`. The contribution at offset `x` is

```
floor((k × r) × d / 2¹³)
```

Test a vector form by setting the initial phase to `k × r × 16`.
Advance groups of four dots by signed multiples of `4 × r × 16`.
On live dots the largest phase is 2²⁶. Multiply by `d × 2¹⁴`, which
is less than 2²⁹. The high 32 bits of twice the signed product
(`SQDMULH`) are the expression above. Saturation cannot occur. The
identity only needs to hold in live lanes. Extra lanes must be masked
before finding the first and last depth hit. [span_math.js](span_math.js) checked all **1,086,324,736**
combinations of width, offset including the right endpoint, and
shifted depth difference. Advancing one extra position changed the
first result from 0 to 512 at width 1, k = 0 and d = 1.

### Perspective with a signed remainder

The original [factor](RESULTS.md#integer-perspective-factors) is
`floor(N/D)`. Every live numerator is a 24-bit product shifted left
eight and every denominator is a positive integer below 2²⁴. Both
convert to single precision exactly. For the ARM reciprocal estimate,
the relative error at the endpoints of the 256 buckets lies between
−0.002854 and +0.002808. Including a full unit in the last place for
the multiply, the absolute error below 256 is less than 0.731. The
integer proposal `q` can miss by at most one in either direction.

Compute `R = N − q × D` in 32 bits. The true remainder against the
proposal lies between −D and 2D, so reading the low word as signed
gives the exact result. Decrement for a negative remainder, increment
for a remainder at least D. This removes a floating-point refinement
without changing the quotient. Equal W still takes the original path.

[span_math.js](span_math.js) also tried **117,438,465** quotients over
all positive denominators through 16,776,960. It needed 22,672,383
downward and 13,219,549 upward corrections. Both steps matter.

In two additional directed tests the widths are both 2 and x = 1.
Omitting the decrement gave 254 instead of 253 at N = 30,720, D = 121.
Omitting the increment gave 63 instead of 64 at N = 256, D = 4.
Both cases have unequal W. The [compiled test](span_cases.cpp) checks
the resulting texture coordinate with either calculation.

## How representative are the shapes?

A [coverage run](README.md#count-how-often-a-path-applies) of 24 pictures
on the wider prototype gives the following counts. It used six rows
per visit, included triangles and non-AA fills in the fixed-side path,
and excluded all equal-W spans from the block path. One line can qualify
for both. The mixed pictures are absent from the compiler profile.

| List | All lines | Fixed sides | Staged in blocks | W buffered |
| --- | ---: | ---: | ---: | ---: |
| Short | 206,854 | 206,430 (99.80%) | 206,854 | 0 |
| Long | 48,584 | 44,235 (91.05%) | 48,583 | 0 |
| Mixed short | 190,904 | 32,385 (16.96%) | 135,520 (70.99%) | 15,816 |
| Mixed long | 52,073 | 6,766 (12.99%) | 34,240 (65.75%) | 4,343 |

The measured handheld line lengths tell us little about the angles of
the sides. A small change in the projected heights of the four corners
can disqualify the whole polygon. Check the incidence of both paths on
the handheld before extrapolating any percentage. Restarting a block at
each eligible line could recover only 1,161 of the mixed short lines
and 108 of the mixed long lines. The first exceptional row therefore
hands the rest of the visit to the general path.

### Mixed geometry

Each number below is a mean of **eight** independently measured
pictures, 2–9 from `varied_cost`. Each includes the work of drawing
the entire raster in one piece on the caller. Both GCC 14.4 PGO
builds trained on the standard 94 outputs. The compiler saw no
mixed pictures during training. Every measured output matched.

| Build through | Plain short | Plain long | Profiled short | Profiled long |
| --- | ---: | ---: | ---: | ---: |
| state-arrays | 30,914,287 | 11,269,340 | 31,598,480 | 11,693,556 |
| fixed-sides | 30,625,737 | 11,224,187 | 31,013,402 | 11,561,495 |

The two edge changes together save 1.85% and 1.13% with PGO here,
compared with 12.87% and 5.65% on the calibrated pictures. The PGO
control itself costs more than the plain control on these scenes.
Use the same profile recipe on both sides of a change.

### Which edge change to measure first

Ranked by cycles saved on the short pictures with compiler training.
The individual steps use the GCC 14.4 profiled table above, each
relative to the preceding build. Use [independent
profiles](README.md#check-a-rollback-in-the-complete-series) when
testing either switch in the full build.

| Priority | Change | Short / long saving | Main risk | First device check |
| ---: | --- | ---: | --- | --- |
| 1 | fixed-sides | 10.47% / 3.89% | Few qualifying sides on slanted or clipped lists. Endpoint rounding affects a whole side. | Three workers, short and mixed short, then compare with inline. Check every picture, CPU sum and elapsed p99. |
| 2 | edge-cache | 2.68% / 1.83% | Little work left on directly evaluated sides. A stale endpoint can affect another bin. | Disable only this change. Repeat mixed short and mixed long with frequent side transitions. |

To put the combined **GCC 14.4** result on the handheld's scale,
multiply cycles per picture by 60 and divide by 1,416,000. The result
is milliseconds of one core per second at 1,416 MHz, assuming 60 new
rasters. The single-caller model goes from 671.0 to 584.6 short and
309.2 to 291.8 long. The corresponding savings on mixed pictures held out
of training are 24.8 and 5.6 ms/s. These estimates omit pool coordination
and use generated geometry. They cannot be subtracted from the measured
713 and 365 ms/s for three live threads. Use the
[device test](README.md#measure-on-the-handheld) for the actual CPU sum
and the [input test](README.md#button-to-picture) for response timing.

## Fault checks

Each change below was made only to a temporary test build. Compare
`render3d_scenes 1 5` with the original redraw. The first unmodified
picture is `5e0edf50c8466137`.

| Patch | Planted fault | Pictures changed out of 30 | First changed picture |
| --- | --- | ---: | --- |
| edge-cache | Use current Z for the next left endpoint | 25 | 0, `42435c4835502cfb` |
| fixed-sides | Set left Z to zero in the direct row loop | 7 | 3, `94241c3965100d81` |

The fixed-side fault also changed 81 of 90 `again_scenes 1 1` pictures
and all four short pictures. The unmodified random picture 3 ends in
`53af50cafbe70457`.

### Checking the wider path

The [span test](README.md#check-depth-and-interpolation) compared
181,185 lines with the original single-line path in the six-row build.
It reached the new code on 118,192 lines. Across the test there were
31,876 fully hidden lines and 2,958,029 hits, including 468,252 on the
lower layer. Flipping bit 4 of S on a lower-layer hit was detected at
batch 257, job 2, x = 91.

A separate change to the first depth pass byte altered 6 of the 30
random pictures. Picture 3 changed to `a075f9b9d1421d64`. It also
changed 47 of 90 reuse pictures and all four short pictures. Forcing
the constant-color path on triangles and quads changed 28 of 30 random
pictures, starting with `33ee67d7d6d4a7a8`. It changed **none** of
the 90 reuse pictures or four calibrated short pictures. A clean reuse test
alone would have missed that fault.

For comparison, these are the first 16 hex digits of SHA-256 over
standard output from the unmodified, full-redraw AArch64 control.
The [comparison tool](compare.py) runs the control and compares all
the results directly.

| Command | Output lines | SHA-256 prefix |
| --- | ---: | --- |
| `render3d_scenes 1 200` | 1,200 | `4b21f8dfe0f8f394` |
| `again_scenes 1 14` | 1,260 | `7182fa9c60ca18c9` |
| `test_gpu` | 1 | `0d8a3eed44a82e1b` |

## Tried and dropped

* Deferring all AArch64 perspective factors until after the depth test
  seemed to help a non-LTO build. By itself on top of edge-cache with
  LTO in the standalone `raster_cost` it increased the three-picture means
  from 16,304,185 to 16,419,752 short and 7,307,180 to 7,324,548 long.
  The extra branch and separate call for visible attributes remained.
* Extracting the first and last depth hits from eight result bytes at a
  time on top of deferred factors reduced linked code by 2,988 bytes.
  It still raised costs to 16,472,595 short and 7,352,102 long. Both
  binned means also rose for each of these two changes.
* Two bytes per polygon for the top and distance from the bottom let
  workers test eight intervals at a time. In a preliminary non-LTO run
  this visited every interval every six lines, even for the shortest
  polygons. The whole-frame counts went from 17.45M to 17.66M short.
  Combining adjacent six-line masks to accommodate arbitrary bins also
  put the short picture above 17.65M. Repeating a test this way would
  need to save more than a scan and a sort.
* Fusing the direct edge evaluator into short-line staging saved
  roughly two thousand instructions on a short picture. In a separate
  non-LTO screen it raised cycles from 12,449,367 to 12,592,715 short
  and 6,442,870 to 6,579,054 long. Instruction cache misses went from
  16,516 to 46,356 short. Keep the two passes separate.
* On the wider block path we tried moving the **edge** color, W and
  texture interpolation after both depth tests. Even a whole hidden
  line still needs its true X and Z at both ends. This removed 101,419
  instructions from short picture 2, but its instruction cache misses
  rose from 20,452 to 32,523. The table below uses a split non-LTO
  build with the same gather and resolve objects. Every hash matched.
  No fused version improved both shapes.

  | Edge and depth experiment | Short | Long |
  | --- | ---: | ---: |
  | Two passes | 12,395,057 | 6,218,450 |
  | Interpolate only after a hit | 12,392,972 | 6,233,990 |
  | Leave runs with upper connectors on the old path | 12,635,200 | 6,335,984 |
  | Interpolate before testing, still in one pass | 12,395,315 | 6,189,791 |
  | Force the deferred loop out of line | 12,393,629 | 6,234,547 |

* Skipping all vertex constancy checks made setup shorter but delayed
  vertex loads until the edge walk. The non-LTO short cost rose from
  16,617,616 to 17,144,509. A separate array of 32-byte vertex records
  saved load stalls, but copying them took the total to 16,675,650
  and required up to 192 KiB per picture buffer. Caching just the
  coordinator's texture lookup in a direct map cost 16,991,293.
  Reading the polygon list in fours with a mask of live polygons
  reduced load stalls again but raised instruction cache misses from
  41,274 to 81,656 and cost 188,451 extra cycles.
* Extending the one-line upper edge to arbitrary heights handled more
  slanted polygons. It raised non-LTO costs from 14,686,426 to
  15,781,658 short and 6,857,371 to 7,060,761 long and grew the edge
  evaluator's stack from 128 to 528 bytes. On deliberately slanted
  short quads it helped (16,905,107 to 16,002,345) while short triangles
  got worse (16,327,992 to 16,942,563).
* Do not substitute a direct quotient on an equal-W line. The first
  wider version passed both calibrated hashes and failed a differential
  test on batch 22. The [six-dot case](span_cases.cpp) reproduced S =
  256 instead of 254. Even when both W values are positive and the
  quotient is exactly representable, the existing step can truncate.
* Replacing the exact first and last depth hits with a wider job and
  relying on its pass mask for all clipping cost 12,591,416 versus
  12,357,367 short and 6,411,253 versus 6,422,161 long in the isolated
  non-LTO staging test. Keeping the bounds avoids resolve work on dead
  fringes.
* Direct edges changed where a vertex is first needed. Repeating the
  vertex experiment with direct edges and block staging still ruled out
  dropping all constancy checks. Comparing just the live endpoints took
  12,470,927 / 6,256,107 instead of 12,365,204 / 6,207,222 short / long.
  Comparing four vertices with independent vector loads in the same
  isolated setup test took 11,789,772 / 6,030,238. The split build
  exchanged only the shader setup function.
* Treating an empty decoded-texture pointer as proof that the coordinator
  had already checked both contiguous VRAM ranges saved 30,314 instructions
  on short picture 2. The cost went up from 12,365,204 to 12,376,033
  short and down from 6,207,222 to 6,203,798 long. With vector vertex
  loads the extra saving was only 13,799 / 32,028 cycles. Keep each
  worker's range checks independent of that assumption.
* Replacing just the two X and Z products by scalar increments in the
  direct edge loop took 12,420,781 / 6,218,220 against 12,395,057 /
  6,218,450. Pairing only the two sets of texture coordinates in one
  vector cost 12,418,060 / 6,220,020. These screens use the split
  non-LTO build with unchanged gather and resolve functions.

### Coefficients at a vertex

These tests replaced mutable slopes by two 96-byte coefficient records
in the same storage. A record was valid up to the next vertex in the
original winding. The test reused the same edge for successive polygons,
including changes back to ordinary slopes. Picture 2 in a split non-LTO
build gave these results. The control already had direct sides, one-sided
refresh and the wider staging experiment.

| Scene | Original edge work | Coefficients | Original picture | With coefficients |
| --- | ---: | ---: | ---: | ---: |
| Short | 1,601,837 | 1,476,004 | 12,396,668 | 12,327,333 |
| Long | 486,338 | 446,592 | 6,219,860 | 6,160,462 |
| Mixed short | 3,355,784 | 2,252,286 | 34,903,882 | 33,646,199 |
| Mixed long | 966,774 | 643,314 | 12,214,452 | 11,829,787 |

The important difference is how many interior vertices the sides have.
The new records took over **all** remaining one-sided refresh work on
both calibrated pictures. Adding the standalone edge-cache saving to
this one would double count. The mixed tests gave much more weight to
the ordinary walker.

* Filling both records at setup for the fixed case cost 525,254 cycles
  in short setup against 351,724 without that work.
* Adding reciprocal and connector tables and restricting pointer aliasing
  took the totals to 12,454,496 short and 6,257,605 long. A 3 KiB table
  for short-slope coverage also lost.
* Test the signed rounding of a falling edge separately from the
  projection. Reversing endpoints changes the final result when the
  displacement is truncated. A one-row edge with W = 1 can have a
  zero denominator. The reference returns the first Z there. Faults
  in this case, signed floor, negative origin, crossed edge length,
  falling Z and antialiasing were all detected by the row comparison.

### Texture and fringe work

These are GCC 14.2 non-LTO screens of picture 2. The change in each
row was confined to the resolve function. All three used the same
short-line staging and gather kernels. The second variant saved
instructions by processing two overlapping groups of four. Neither
reduced cycles on long lines.

| Fully visible groups | Short | Long |
| --- | ---: | ---: |
| Ordinary resolve | 13,215,035 | 6,131,990 |
| Copy a four-dot tail | 13,319,020 | 6,171,106 |
| Overlap two copies on spans of 4–8 dots | 13,171,680 | 6,170,315 |

Another test linked both the gather and the shading functions afresh.
Using the existing `gather4` pointer to produce addresses for a combined
palette and modulation loop saved 684 bytes of code and 144 bytes of
pointers against a dedicated address table. It cost 13,050,883 /
5,948,824 cycles against 12,934,624 / 5,925,540. The version with the extra branch in
the general gather retired 11,648 / 4,025 fewer instructions.

Two other changes to the temporary texel storage also lost on the
calibrated pictures. These GCC 14.2 non-LTO comparisons used the
same four dot changes and measured picture 2.

| Intermediate storage | Short | Long |
| --- | ---: | ---: |
| Separate color and alpha | 15,734,350 | 6,750,803 |
| Palette indices, expand channels once per batch | 15,804,272 | 6,705,759 |
| Whole decoded words, extract alpha when shading | 15,785,597 | 6,778,570 |

The last version removed a 2,176-byte temporary array and 8,216 text
bytes. On a compressed-only variant it reduced 16,482,074 to 16,439,727
short and 7,580,946 to 7,572,155 long. Sharing the new shader with
direct textures cost more than that saving.

### Compressed texture layout

All numbers here are from split AArch64 experiments without LTO or
compiler training. Use the [compressed-texture scenes](README.md#check-compressed-textures)
for the final decision.

* Keep distinct format-5 keys for the two alpha0 values. Merging them
  saved 1 MiB of decoded words on an alternating-key test and reduced
  warm cycles from 19,440,047 / 9,641,945 to 18,982,385 / 9,421,655.
  It also **changed a pixel**. At base `0x5fff8`, changing the wrapped
  control at `0x30000` and switching alpha0 returned `0x1f1b12` in
  place of `0x1fcd34` at pixel 32. Even merging only non-crossing keys
  could change eviction of an unrelated crossing texture.
* Replacing the decoded words with interleaved halfwords brought the
  warm totals from 19,445,644 / 9,643,591 to 18,498,701 / 9,183,202.
  Other consumers still read the original words, including the scalar
  renderer and texture dumps. A second view can preserve them but costs
  memory and rebuild time. Against block decoding alone, a 32-view
  cold long picture went from 24,225,482 to 24,787,721 cycles.
* Specializing a packed reader for nine wrapping combinations moved the
  warm totals from 18,417,274 / 9,113,886 to 18,760,150 / 9,222,457.
  L1 instruction misses went from 21,045 / 11,734 to 57,466 / 21,610.
  The specializations added 5,180 text bytes and a 72-byte table.
  Sharing only the final load loop still took 18,796,405 / 9,258,444.
* Building the transparency grid while packing a second view cost
  20,414,835 / 9,230,373 on **32 / 2 views of the cold long scene**.
  Using selectors alone took 20,336,996 / 9,213,689 and avoided
  depending on a successful allocation. Grouping the row reads
  brought those figures to 18,608,064 / 9,104,487.

### Geometry replay

These tests used the GCC 14.2 non-LTO geometry window. Each count
covers a single replay, including the sort.

* Collecting a polygon's unclipped vertices into one run enabled a
  single commit, with color resolved during projection. This cut 48
  bytes from the stack frame and 1,020 bytes of object code. A million
  differential cases matched, including 21,160 zero-dot drops and
  16,207 overflows. It lost on both long and strip pictures. The
  instruction trace showed an extra wait on a viewport division.

  | Replay with direct dispatch and two-pass ordering | Short | Long | Strip | Wide |
  | --- | ---: | ---: | ---: | ---: |
  | Write each vertex | 2,462,368 | 866,974 | 1,748,899 | 1,831,206 |
  | Commit the run | 2,451,437 | 873,432 | 1,776,777 | 1,816,219 |

* Reusing a projection quotient requires checking for wrapped products.
  Testing the product and origin to halve the number of divisions on
  the common path passed 15 million cases. Instruction counts fell,
  but the wrapped cases got slower and the saving changed with link
  layout. Combining the quotient test with a packed radix sort cost
  3,019,787 / 1,042,491 versus 2,961,131 / 1,029,030 for the two-pass
  sort alone.

### Screened out with and without compiler training

These are GCC 14.4 comparisons with LTO. Each PGO side trained
separately on the same generated inputs as its partner. The paired
results below are cycles, short / long. Running faster in one compiler
mode was insufficient.

| Trial | Plain before | Plain after | PGO before | PGO after |
| --- | ---: | ---: | ---: | ---: |
| Share the frame after a bin claim | 14,090,306 / 7,453,429 | 14,132,945 / 7,480,743 | 14,378,604 / 7,568,755 | 14,450,881 / 7,578,594 |
| Eight cached texels per group | 22,787,405 / 10,760,358 | 22,918,254 / 10,663,125 | 22,112,805 / 10,435,106 | 21,949,692 / 10,293,005 |
| Test a clean matrix earlier | 2,480,165 / 874,437 | 2,498,981 / 878,632 | 2,440,502 / 855,285 | 2,401,054 / 840,695 |
| Use different coefficient schemes for fixed and moving sides | 12,096,037 / 6,221,644 | 12,310,086 / 6,253,632 | 12,090,993 / 6,369,966 | 11,487,757 / 6,192,627 |

* With [shared bin lists](PATCHES.md#sharing-bins), replacing two
  snapshots with pointers to the owner's immutable inputs helped
  submission alone (PGO 713,486 / 273,377 to 710,352 / 270,173).
  Charging the workers too ruled it out.
* Sending even tiny batches through a pair of four-texel loads helped
  the long warm format-5 case. It also cost between 1.05% and 2.66%
  in the plain format-2, 3 and 4 pictures. These builds used 134
  training results, including the compressed textures.
* Avoiding a vertex spill across a clean clip-matrix update helped
  the profiled replay. It lost on both plain geometry inputs after
  radix ordering, vertex dispatch and combined bounds and depth.
* Starting both fixed sides at the first row of a bin and stepping
  their numerators and denominators together saved 2.88% / 1.25%
  plain and 0.67% / 0.35% profiled over span-runs. Combining that
  implementation with separate coefficients for the other slopes
  lost in the plain calibration shown above. The mixed inputs favored
  the combination (3.95% / 2.84% plain and 3.67% / 2.59% profiled).

### Where extending the fast path cost more

These were AArch64 GCC 14.4 screening runs. The common renderer
already used fixed sides and segment coefficients, block depth
tests, shared first-row lists, 14-row chunks, vector vertex checks,
the combined palette shader and the opaque and blended row loops.
The one-sided refresh was absent. The tests used `-O3 -mcpu=cortex-a53`
without LTO or a compiler profile. Each row changes just the named
operation. These are reasons to discard prototypes, separate from
the plain and profiled comparisons for the series.

Short and long are whole-picture means for pictures 2–4. Flat averages
pictures 2 and 4 of the equal-depth scene. Each of the twelve trials
matched all 20 reference outputs, including the binned cases.

| Trial | Short | Long | Flat |
| --- | ---: | ---: | ---: |
| Common renderer | 9,501,671 | 5,132,836 | 17,276,871 |
| High multiply only for the existing 1–16 dot ramps | 9,473,585 | 5,138,310 | 17,300,730 |
| Step Z across every width with a single loop | 9,622,476 | 5,099,014 | 17,273,916 |
| Subtract one from inclusive depth before a strict compare | 9,552,574 | 5,151,397 | 17,300,462 |
| Halfword RGB products, check deltas by sign extension | 9,631,722 | 5,118,040 | 17,284,045 |
| Same, check the largest biased delta | 9,588,630 | 5,107,975 | 17,284,045 |
| Admit equal W using the existing two attribute kernels | 9,515,045 | 5,147,406 | 15,517,492 |
| Admit only the non-linear equal-W case | 9,526,349 | 5,134,406 | 15,485,274 |
| Generate exact equal-W steps in the span loop | 9,529,073 | 5,163,435 | 15,452,166 |
| Write up to one dot on each fringe separately | 9,470,923 | 5,138,096 | 17,256,827 |
| Require exactly one dot on both fringes | 9,513,461 | 5,151,959 | 17,446,768 |
| Check for a single dot inside each fringe loop | 9,498,082 | 5,149,056 | 17,437,151 |
| Reuse both border slots when edge marking is off | 9,522,851 | 5,166,436 | 17,212,194 |

The equal-W step retained the original truncated 16.16 increment.
[Span checks](span_cases.cpp) found 294,607 of 342,284 lines going
through the block path, up from 218,482. Even with the larger coverage
and a 10.56% saving on flat geometry, neither calibrated shape improved.
Expanding to 16 rows without edge marking required another 288 bytes
per renderer for the additional two line and job records.

### Single-visit polygons and active sets

These screens used the same compiler settings as the preceding table.
The first five variants detect polygons that finish within the current
chunk before reserving an edge record. They remove the need to
remember its position or return it to the free list. A 464-byte
scratch record can serve many polygons. The price is a new choice
on every visit. The best short run gained 0.11%. All five
made the long picture more expensive. The next two variants walk the active mask in
small groups, with room to prefetch polygon and vertex data.

| Variant | Short | Long | Flat |
| --- | ---: | ---: | ---: |
| Common renderer | 9,501,671 | 5,132,836 | 17,276,871 |
| Borrow a free slot | 9,495,396 | 5,149,784 | 17,289,912 |
| Choose a slot and initialize in place | 9,491,077 | 5,140,009 | 17,357,233 |
| Use a stack record aligned to 64 bytes | 9,494,955 | 5,134,900 | 17,312,485 |
| Borrow a slot, read bottom from the bin list | 9,503,243 | 5,137,109 | 17,336,715 |
| Use the stack, read bottom from the bin list | 9,493,856 | 5,136,146 | 17,261,466 |
| Expand eight polygon indices at a time | 9,514,766 | 5,143,490 | 17,307,277 |
| Expand 16 polygon indices at a time | 9,512,672 | 5,144,420 | 17,377,406 |

Each matched all 20 reference outputs, including the bin walks.
The stack record used 464 bytes per invocation, plus any alignment
padding. Neither it nor the short groups reduced both calibrated costs.

### Reading palette entries together

A separate non-LTO screen kept the texture mapping and compressed
block order. The first two palette entries are always required. Reading
them together saves an address lookup. The other pair needs a
separate mapping check, even when both are used. The component
experiments calculate red and blue in one word, or spread all three
channels into one word with gaps large enough for the products.

The cold count covers picture 1 including decoding. The warm count
averages pictures 2–4. These counts include the rest of the raster.
The picture hashes and the output of [texture_cases](texture_cases.cpp)
agreed for all eight versions. None of the seven changes reduced both
cold counts.

| Variant | Cold short | Cold long | Warm short | Warm long |
| --- | ---: | ---: | ---: | ---: |
| Common renderer | 24,599,508 | 17,622,244 | 15,323,097 | 8,189,051 |
| Read entries 0 and 1 together | 24,722,765 | 17,755,956 | 15,316,227 | 8,189,008 |
| Read each pair together | 24,662,285 | 17,711,451 | 15,318,198 | 8,210,640 |
| Two pairs as little-endian words | 24,656,745 | 17,687,543 | 15,317,763 | 8,191,641 |
| Red and blue together | 24,594,044 | 17,632,069 | 15,316,619 | 8,201,467 |
| Spread three components | 24,611,738 | 17,640,423 | 15,323,681 | 8,198,405 |
| Two pairs and spread | 24,665,266 | 17,708,672 | 15,321,812 | 8,210,180 |
| Little-endian pairs and spread | 24,650,110 | 17,682,663 | 15,324,366 | 8,199,562 |

### Rejecting a run of hidden rows

We tested the start of each pair of fixed sides and stopped at the
first row that might write a dot or is wider than 16. If the closest
possible Z is already behind every stored depth, including eligible
underlayers, skip the row and advance the mask state. The next
rows can start at any Y because the side coefficients are immutable.
This avoids the cost of probing every row, but the very first hit
ends the saving. The best calibrated short result was 0.22% cheaper.
Every long result got worse.

These and the opaque row experiments below are preliminary plain
screens using the same compiler and common renderer as the single-visit
trials. Each matched all 20 reference outputs.

| Variant | Short | Long | Flat |
| --- | ---: | ---: | ---: |
| Common renderer | 9,501,671 | 5,132,836 | 17,276,871 |
| Check the first dot, then mask groups of eight | 9,488,897 | 5,198,669 | 17,105,402 |
| Also reject ties in the strict depth mode | 9,490,171 | 5,201,504 | 17,106,314 |
| Compare two overlapping groups of four | 9,480,771 | 5,206,153 | 17,158,226 |
| Skip the first-dot test | 9,544,141 | 5,237,915 | 17,391,112 |
| Test both layers regardless of the edge flags | 9,746,354 | 5,222,110 | 17,576,791 |

We also took the best short result above to GCC 14.4 with LTO on a
combined trial, including the 14-row ring. This version requires a
span of 4–16 dots. It first tests the leftmost dot, compares groups of
four stored depths against the smaller endpoint Z, checks eligible
lower dots and stops at the first uncertain row. Mode 0 may reject
a tie. Each PGO build made its own profile on the same 150 outputs.

| Frame window | Plain before | After | PGO before | After |
| --- | ---: | ---: | ---: | ---: |
| Short | 9,629,254 | 9,667,743 | 9,442,793 | 9,307,430 |
| Long | 5,146,048 | 5,226,390 | 5,060,943 | 5,088,651 |
| Bins short | 9,855,542 | 9,921,533 | 9,645,423 | 9,531,828 |
| Bins long | 5,191,712 | 5,275,532 | 5,103,952 | 5,134,888 |
| Mixed short | 25,479,108 | 25,552,294 | 23,721,381 | 23,838,552 |
| Mixed long | 9,446,710 | 9,473,681 | 9,244,948 | 9,259,061 |

On twelve additional seeds the short PGO trial won twelve times
(1.32% on the means). The plain short and both long trials won
zero times. All four mixed means rose. Linked `drawing` text
changed −6,840 / +22,116 bytes without changing renderer storage.
Keep the regular depth test. The extra test before line setup
helped only the profiled short list.

### Probing inside a fixed side

A second design evaluates X and Z for **each** ordinary row of a
fixed pair before the two perspective projections. For a row to
disappear, the nearer endpoint must fail against every candidate
layer. A zero-width marker in the line array lets the next stage
skip interpolation while clearing the previous shadow mask flag.
The connector and every inconclusive row still take their usual path.

The first version tests the leftmost depth, then masks groups of
eight. The versions using overlapping groups test 4–16 dots, except
the last which caps the width at eight. Ignoring edge flags here
means conservatively checking both layers whenever AA is active.
All eight raised both calibrated costs even though they avoid both
divisions and all attribute stores on rejected rows. Each matched the
same 20 outputs as the preceding early depth screens.

| Variant | Short | Long | Flat |
| --- | ---: | ---: | ---: |
| Common renderer | 9,501,671 | 5,132,836 | 17,276,871 |
| Left probe, masked groups | 9,756,557 | 5,216,737 | 17,481,570 |
| Left probe, overlapping groups | 9,836,123 | 5,253,474 | 17,610,560 |
| Overlapping groups alone | 9,841,664 | 5,212,140 | 17,464,074 |
| Middle probe, masked groups | 9,790,241 | 5,218,778 | 17,499,849 |
| Middle probe, overlapping groups | 9,820,114 | 5,228,384 | 17,410,512 |
| Left probe, ignore edge flags | 9,944,349 | 5,229,541 | 17,592,399 |
| Probe both ends, overlapping groups | 9,779,445 | 5,220,336 | 17,378,018 |
| Left probe, only 4–8 dots | 9,703,268 | 5,196,510 | 17,611,382 |

### Writing both ends and the middle together

Calling out a second path for short opaque rows costs a branch even
when the row has varying edge coverage or is too long. The scalar
versions either inspected each dot or cleared one bit per hit. The
group copies need full top hits, both fill flags and at most a single
edge dot on each side. With anti-aliasing they must save any displaced
dots before overwriting the top. The last variant requires both edge
dots to be present.

| Variant | Short | Long | Flat |
| --- | ---: | ---: | ---: |
| Common renderer | 9,501,671 | 5,132,836 | 17,276,871 |
| One pass over up to eight dots | 9,577,092 | 5,168,791 | 17,415,330 |
| Require both fill flags before the pass | 9,633,476 | 5,184,361 | 17,542,093 |
| Walk the hit mask | 9,493,971 | 5,145,594 | 17,338,169 |
| Overlapping copies for 4–8 dots | 9,477,018 | 5,166,797 | 17,290,853 |
| Include 2–3 dots | 9,506,481 | 5,152,069 | 17,430,048 |
| Extend to 4–16 dots | 9,493,416 | 5,152,601 | 17,271,356 |
| 4–8 dots, no middle dot to save | 9,558,692 | 5,175,754 | 17,383,888 |
| Include 2–3 dots, no middle dot to save | 9,594,045 | 5,190,954 | 17,472,706 |
| Require both edges on 2–8 dots | 9,411,900 | 5,119,426 | 17,204,116 |

The last case saved 0.94% and 0.26% on the calibrated pair but
cost 0.23% on the town list. In the same screen, leaving the edges
alone and grouping only the last 4–7 interior dots came to 9,317,328
and 5,103,622 cycles. We took that smaller change to the compiler
profile trials, with an explicit mask to exclude the shadow flag.
These screens alone do not qualify a patch.

### Computing more than one projection at a time

The two sides use the same sequence of rows. The first two trials
below calculated their 9-bit perspective factors in groups, with a
reciprocal estimate, refinement and integer remainder, then read the
results from 128 bytes of local arrays. The other trials kept the
scalar divides. Each used the same GCC 14.4 screen without LTO, on
pictures 2–4. Each matched the field tests on 185,880 edge rows and
342,284 spans. None saved cycles on the long lines, so these stopped
before profile training.

| Fixed sides | Short | Long | Flat |
| --- | ---: | ---: | ---: |
| Common renderer | 9,501,671 | 5,132,836 | 17,276,871 |
| Four projection factors on each side together | 9,551,962 | 5,133,486 | 17,279,698 |
| Project both sides of two rows together | 9,591,745 | 5,172,830 | 17,442,945 |
| Shift texture coordinates and colors before the multiply | 9,496,179 | 5,140,439 | 17,299,546 |
| Use the two halves of a vector for the two pairs of coordinates | 9,495,934 | 5,140,555 | 17,299,498 |
| Compute the signs and coverage offsets once per visit | 9,486,624 | 5,138,662 | 17,264,487 |
| Unroll the side loop twice | 9,633,042 | 5,160,137 | 17,252,487 |
| Unroll the side loop four times | 9,710,573 | 5,184,022 | 17,323,642 |

### Changing the cuts between workers

The first check used the three-worker replay in a GCC 14.4 build
without LTO. After actual submission the replay changed only the
cuts. It compared the whole output with the original pixels. The
columns give the sum of three workers and the longest of the three
on each picture, averaged over pictures 2–4. A second comparison
below charges the cost of waiting for a particular row.

| Rule | Short sum | Short longest | Long sum | Long longest |
| --- | ---: | ---: | ---: | ---: |
| Eight bins | 10,685,245 | 3,928,798 | 5,688,997 | 2,107,755 |
| Move up to three lines to cut fewer edges | 10,652,275 | 4,044,454 | 5,692,705 | 2,102,233 |
| Six bins with the original weighting | 10,409,841 | 3,848,675 | 5,657,186 | 2,108,395 |
| Six, keep the first bin | 10,429,564 | 3,913,367 | 5,658,291 | 2,234,586 |
| Six, keep the first three bins | 10,421,793 | 3,684,229 | 5,629,061 | 2,019,905 |
| Six, compensate for the first three jobs | 10,409,978 | 3,538,640 | 5,651,900 | 2,064,108 |
| Nine, keep the first bin | 10,728,904 | 3,758,750 | 5,726,566 | 2,092,861 |

For the two promising six-bin cases, leave the first three jobs
unchanged. Estimate row weight as one plus the number of polygons
present. Split the remaining weight evenly or give each of the
three workers the balance of its one-third share in the second
round. On short picture 4 the latter cut at 43, 57, 74, 105 and
132. Total work fell but several rows became available much later.

To check this, count each bin separately. Include preparation in
the first three and assign the next bin to the first free worker.
Treat rows as ready at the end of their bin. Dispatch at line 215
leaves 48 lines to the next picture. For each picture take the
largest of `cycles until row y is ready / (48 + y)`. This estimates
the work that must fit before a row is needed. It leaves out wakeup
and memory contention.

The even split raised that maximum by 9.94–16.70% on the three
short pictures and 23.05–33.87% on the long ones. Compensating
raised it by 23.52–32.07% and 31.74–44.80%. All 24 comparisons
including mixed geometry went in the wrong direction. Keep the
eight original cuts. Faster completion of the last job alone cannot
establish unchanged input response.

### When to create the optional texture view

A preliminary GCC 14.4 run without profiles or LTO used the block
decoder, row fetches and transparency grid in every column. Each row
either kept just the original 32-bit words or also allowed up to
1 MiB of 16-bit views per cache. The reuse bit fit in padding.
Waiting means the next picture first has to validate this entry
unchanged. The last version also freed the view at every re-decode.
Each passed the texture tests and matched all four generated pictures.

| Create a view | Short first | Next three mean | All four mean | Long first | Next three mean | All four mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Never | 24,663,965 | 16,358,781 | 18,435,077 | 17,208,942 | 8,778,999 | 10,886,484 |
| First use | 24,595,209 | 15,319,429 | 17,638,374 | 17,619,767 | 8,187,706 | 10,545,721 |
| After reuse | 24,670,857 | 16,001,966 | 18,169,188 | 17,204,043 | 8,840,938 | 10,931,714 |
| After reuse, free on change | 24,702,104 | 15,980,415 | 18,160,838 | 17,256,625 | 8,841,303 | 10,945,134 |

Waiting shifted the cost to picture 2, where the long test lost
even to the original words. Neither delay improved the four-picture
mean of immediate construction. Keep the cost of first use visible
in any further comparison.

### Rolling the active list

A worker normally expands the active bits into an ordered list before
drawing the chunk. This lets it request the next unbuilt polygon four
places ahead and its vertices two places ahead. A 64-bit register can
hold the next four indices while consuming the bits, or two with a
shorter lead. The one-ahead tests just looked for another set bit in
the same word. A separate trial packed eight entry tests into one byte
when seeding the list at a bin boundary.

These are preliminary A53 counts per picture for GCC 14.4 without LTO
or profiles, pictures 2–4. The 20 raster outputs agreed in every row.
Bins here means a single worker visiting successive ranges.

| Trial | Short | Long | Short bins | Long bins |
| --- | ---: | ---: | ---: | ---: |
| Ordered list | 9,501,671 | 5,132,836 | 9,709,950 | 5,176,241 |
| Four indices, both hints | 9,518,595 | 5,151,316 | 9,725,455 | 5,195,185 |
| Two indices, both hints | 9,546,691 | 5,153,330 | 9,750,064 | 5,196,620 |
| Four indices, polygon hint only | 9,421,198 | 5,117,757 | 9,623,245 | 5,160,514 |
| Next polygon in this word | 9,464,438 | 5,128,329 | 9,664,462 | 5,170,728 |
| Next polygon and its vertices in this word | 9,475,513 | 5,127,045 | 9,689,834 | 5,169,938 |
| Ordered list without either hint | 9,387,500 | 5,113,681 | 9,583,948 | 5,155,496 |
| Fill the initial bit set eight polygons at a time | 9,509,489 | 5,143,988 | 9,719,276 | 5,187,380 |

The rolling list with both hints lost on both workloads. Removing
requests looks cheaper, but the [model](../../a53/cycles.c) charges
the instructions for PRFM and does not fetch the cache lines. It
cannot show the cost of losing those requests. Keep the original
lookahead and leave this comparison for hardware.

### Fixed sides using ordinary slopes

The segment calculation also handles the fixed pair. To see if
specializing both sides was still useful, we restored the earlier
fixed-side loop using the slope members of the same union. All other
edges kept their segments. This test used the combined 14-row trial,
GCC 14.4 with LTO, and a separate 150-output training run on each
side for the PGO columns.

| Window | Plain segments | Slopes | PGO segments | Slopes |
| --- | ---: | ---: | ---: | ---: |
| Short | 8,940,584 | 9,217,464 | 8,727,997 | 8,785,225 |
| Long | 4,841,998 | 4,912,462 | 4,794,277 | 4,807,389 |
| Short bins | 9,147,368 | 9,440,728 | 8,933,846 | 9,007,805 |
| Long bins | 4,886,380 | 4,958,199 | 4,838,398 | 4,852,286 |
| Mixed short | 25,260,883 | 25,331,979 | 23,461,543 | 23,488,954 |
| Mixed long | 9,248,033 | 9,275,917 | 9,033,878 | 9,040,693 |

The old loop lost all eight additional inline seeds on both shapes
with and without profiles. It changed linked text by +4,480 / −3,380
bytes. The edge stayed at 464 bytes and the renderer at 1,491,984 bytes.

We also measured the sum of all three workers with the same test
inputs and cores as above. Here the second row uses the old
fixed-side loop but still uses segment coefficients where internal
vertices are possible. The last row disables both uses of the new
coefficients.

| Segment coefficients | Plain short | Plain long | Profiled short | Profiled long |
| --- | ---: | ---: | ---: | ---: |
| Both walks | 10,025,177 | 5,354,459 | 10,053,495 | 5,342,339 |
| Ordinary walk only | 10,030,176 | 5,335,560 | 10,138,791 | 5,372,550 |
| Neither | 10,033,117 | 5,385,183 | 9,919,744 | 5,347,210 |

Taking coefficients away only from the fixed sides lowered work
by 0.35% on the plain long list. It raised work on the other three
comparisons against both walks. On the profiled short list the
lowest cost came from using neither. The [mixed worker
test](PATCHES.md#edge-segments-on-sloping-polygons) shows why
slope frequency matters.

### Joining fixed sides to the depth test

We repeated the fusion test with the 14-row ring, shorter depth loop,
strict depth test, signed perspective correction and short opaque
tail. The two loops normally pass a record of each row between them.
With one loop, a fixed pair can calculate X and Z, test depth on
the actual dots, and only then calculate W, color and texture
coordinates. Other edges keep the original two loops. Rows outside
the span kernel's range return to the general path.

These are GCC 14.4 screens without LTO or profiles. Each matched
20 scene outputs. The [span check](span_cases.cpp) also passed on
342,284 lines. It exercises the common stage on prepared lines, so
only the scenes check the combined edge and depth path.

| Variant | Short | Long | Short bins | Long bins |
| --- | ---: | ---: | ---: | ---: |
| Separate loops | 8,771,842 | 4,792,976 | 8,978,121 | 4,836,227 |
| One loop, compute both projections up front | 9,049,154 | 4,880,165 | 9,265,460 | 4,924,312 |
| Project only rows with a hit | 8,927,404 | 4,865,580 | 9,142,669 | 4,909,392 |
| Use a condition inside the general loop | 8,889,562 | 4,850,401 | 9,107,708 | 4,893,483 |
| Load the edge endpoints on demand | 9,011,380 | 4,881,897 | 9,221,816 | 4,924,928 |
| Exclude visits that start with a connector | 8,823,302 | 4,793,136 | 9,037,367 | 4,836,926 |

The last rule keeps the two passes for an entire visit if the right
side starts a row late. This came closest to breaking even, with
160 extra cycles on long lines, but still cost 51,460 more per short
picture. None advanced to the profile tests.

### Packing four rows

We compared several ways of choosing a color from a four-entry
palette. Four two-bit selectors fit in one byte. Repeating that byte
and shifting each copy differently gives four groups of four byte
indices. A single NEON table lookup can then copy all four colors.
The row with 4 KiB of constants instead stores all 256 index vectors.

The first five rows keep the conversion to the optional 16-bit view
after the final decoded block. The rest test the placement of that
conversion. A block contains 4 × 4 texels. A stripe contains every
block in four successive rows. Both versions have the same cap on
optional storage. These are preliminary comparisons on GCC 14.4
without LTO or profiles, format 5 only. Columns show picture 1, mean
of pictures 2–4, and mean of all four. All eleven runs passed the
texture checks and matched the four pictures in each shape.

| Method | Short first | Next three | Four | Long first | Next three | Four |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pack after the decode | 24,599,508 | 15,323,097 | 17,642,200 | 17,622,244 | 8,189,051 | 10,547,349 |
| Expand one row in registers, then pack after the decode | 24,133,021 | 15,315,444 | 17,519,838 | 17,178,465 | 8,207,228 | 10,450,037 |
| Fetch indices from 4 KiB of constants | 24,091,896 | 15,319,903 | 17,512,901 | 17,144,910 | 8,213,483 | 10,446,340 |
| Expand four rows, permute columns | 24,698,041 | 15,317,370 | 17,662,538 | 17,742,432 | 8,208,880 | 10,592,268 |
| Extract all selectors, permute bytes | 24,446,784 | 15,318,220 | 17,600,361 | 17,484,278 | 8,198,328 | 10,519,815 |
| Separate packing control | 24,595,209 | 15,319,429 | 17,638,374 | 17,619,767 | 8,187,706 | 10,545,721 |
| Pack after four rows | 24,526,106 | 15,336,909 | 17,634,208 | 17,568,962 | 8,206,091 | 10,546,809 |
| Four rows with a separate helper | 24,524,424 | 15,337,433 | 17,634,181 | 17,566,998 | 8,206,091 | 10,546,318 |
| Pack each block | 24,618,838 | 15,336,872 | 17,657,363 | 17,683,159 | 8,228,571 | 10,592,218 |
| Expand one row in registers, pack after four rows | 23,885,847 | 15,335,117 | 17,472,800 | 16,974,739 | 8,250,158 | 10,431,303 |
| Expand one row in registers, pack each block | 24,180,787 | 15,337,357 | 17,548,214 | 17,254,313 | 8,238,952 | 10,492,792 |

Moving the pack into the decoder raised the warm long cost each
time. The four-row variant with row expansion saved a little on the
four-picture mean. Even though the pack itself does not run on a hit,
code placement can move the warm counts. Keep the decoder separate
from the optional view. The independent profile
trial uses one register expansion per row. This needs no 4 KiB table.

### Unpacking RGB555 in bytes

We tried unzipping the low halfwords of sixteen colors, selecting
bytes for red and blue, and keeping the shift for green. The small
palette modulation path already bypasses most of that work. This
trial includes that path, the fourteen-row ring, opaque tails and
the indexed texture lookup changes on both sides. Plain and PGO
are GCC 14.4 with LTO. Each PGO build trained independently on the
same 150 outputs. Count pictures 2–4, or 2–9 for the mixed test.

| Window | Plain original | Unzip | PGO original | Unzip |
| --- | ---: | ---: | ---: | ---: |
| Three workers, short | 9,944,453 | 10,025,177 | 10,065,001 | 10,053,495 |
| Three workers, long | 5,336,972 | 5,354,459 | 5,366,438 | 5,342,339 |
| With submission, short | 10,630,513 | 10,711,226 | 10,743,992 | 10,732,715 |
| With submission, long | 5,615,055 | 5,632,539 | 5,637,942 | 5,614,168 |
| Inline, short | 8,946,619 | 8,940,584 | 8,742,964 | 8,727,997 |
| Inline, long | 4,859,974 | 4,841,998 | 4,810,244 | 4,794,277 |
| Mixed, short | 25,269,922 | 25,260,883 | 23,473,971 | 23,461,543 |
| Mixed, long | 9,272,716 | 9,248,033 | 9,044,942 | 9,033,878 |
| Format 3, short | 12,663,667 | 12,713,154 | 12,336,651 | 12,342,047 |
| Format 3, long | 6,481,994 | 6,495,262 | 6,492,128 | 6,508,736 |
| Format 4, short | 13,834,693 | 13,784,140 | 13,417,685 | 13,341,779 |
| Format 4, long | 7,273,435 | 7,233,493 | 7,167,586 | 7,126,709 |

Reading only the inline results would have given the wrong answer.
The three workers together took more cycles on **all six** unprofiled
pictures, by 0.81% short and 0.33% long on the means. The profiled
workers saved 0.11% and 0.45%. Even format 3 alone lost in both builds.
Drop the change. It saved 440 / 296 bytes of linked `drawing` text
with no change in data, BSS or renderer size.

### Copying the last visible dots

Revisited the [four-dot copy](#texture-and-fringe-work) after changing
the earlier depth and resolve loops. Mask out the unused end of the
last eight pass bytes and strip the shadow bits. If four through seven
dots all hit the top layer, copy the first and last four together.
Save both old groups before pushing either into the lower layer.
Otherwise visit only set bits in the mask. The
[last-row test](span_boundaries.cpp) covers 88,392 combinations of
flags, positions and masks. Copying three colors instead of four
changed picture zero of seed 1 in `render3d_scenes`.

These counts use the combined trial with a single switch. GCC 14.4,
LTO, two independent profiles of 150 outputs. Costs are the mean over
pictures 2–4, except 2–9 for mixed. Linked `drawing` text shrank
5,600 bytes plain and 36 with PGO. No change to stored data.

| Window | Plain off | Plain on | PGO off | PGO on |
| --- | ---: | ---: | ---: | ---: |
| Short, three workers | 10,253,700 | 10,025,177 | 9,887,536 | 10,053,495 |
| Long, three workers | 5,402,800 | 5,354,459 | 5,275,216 | 5,342,339 |
| Short, inline | 9,189,552 | 8,940,584 | 8,727,579 | 8,727,997 |
| Long, inline | 4,870,115 | 4,841,998 | 4,777,440 | 4,794,277 |
| Short, mixed | 25,426,427 | 25,260,883 | 23,446,356 | 23,461,543 |
| Long, mixed | 9,295,562 | 9,248,033 | 9,020,489 | 9,033,878 |

Dropped. With PGO the workers took 1.68% and 1.27% more cycles.
Adding submission still cost 1.57% and 1.21% more. The busiest
worker plus submission also took 1.33% and 1.19% more.

### Blending a short translucent batch in one pass

The trial covered at most 96 dots in a vector batch with translucent
polygon alpha, both fringes filled and no shadow. Modulation cannot
raise that alpha and decal leaves it alone. The resolver could skip
opaque writes, process each layer's polygon ID separately and combine
the red and blue products in the same word. A repeated ID on top
could still require blending underneath at an edge. Dropping the
one added to source alpha changed the second picture of seed 1 in
`render3d_scenes`.

Fresh profiles used 150 outputs per side with GCC 14.4 and LTO.
Inline and three-worker counts below use pictures 2–4. Mixed uses
2–9 and changes angles, clipping and textures together.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Inline short | 9,083,432 | 8,940,584 | 1.57% | 8,844,697 | 8,727,997 | 1.32% |
| Inline long | 4,863,441 | 4,841,998 | 0.44% | 4,823,466 | 4,794,277 | 0.61% |
| Workers short | 10,218,641 | 10,025,177 | 1.89% | 10,106,140 | 10,053,495 | 0.52% |
| Workers long | 5,368,363 | 5,354,459 | 0.26% | 5,324,743 | 5,342,339 | −0.33% |
| Mixed short | 25,429,462 | 25,260,883 | 0.66% | 23,591,682 | 23,461,543 | 0.55% |
| Mixed long | 9,254,247 | 9,248,033 | 0.07% | 9,019,728 | 9,033,878 | −0.16% |

Inline improved in both builds. With profiles, the three-worker sum
and the caller plus the busiest worker both got worse on long rows.
So did mixed long. The trial added no buffers. Linked `drawing`
text changed −6,912 / +9,004 bytes with no change to data or BSS.
Keep the general resolver for these batches.

### A pointer to the line

The 96-byte line already has the coverage, fill rules and endpoints.
Keeping a pointer and deriving the three limits at resolve time cut
the job from 48 bytes to 24. With 14 rows per chunk this saved 336
bytes per renderer. The jobs never outlive a polygon's lines.

This comparison used GCC 14.4 with LTO. Both sides of the PGO
comparison trained separately on 150 outputs. Inline and the
forward bin walk use pictures 2–4. Mixed uses pictures 2–9.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Inline short | 8,940,584 | 8,923,705 | 0.19% | 8,727,997 | 8,922,025 | −2.22% |
| Inline long | 4,841,998 | 4,820,441 | 0.45% | 4,794,277 | 4,869,294 | −1.56% |
| Bins short | 9,147,368 | 9,123,192 | 0.26% | 8,933,846 | 9,140,929 | −2.32% |
| Bins long | 4,886,380 | 4,863,469 | 0.47% | 4,838,398 | 4,915,434 | −1.59% |
| Mixed short | 25,260,883 | 25,136,947 | 0.49% | 23,461,543 | 23,295,779 | 0.71% |
| Mixed long | 9,248,033 | 9,234,730 | 0.14% | 9,033,878 | 8,990,972 | 0.47% |

On eight additional seeds the plain inline counts fell every time
(0.27% short and 0.55% long on the means). The profiled inline
counts rose every time (2.34% and 1.49%). On profiled short pictures
2–4, preparation and staging fell from 5,202,867 to 5,117,910 cycles,
but shading and writing rose from 2,706,184 to 2,985,388. Linked
`drawing` text changed +14,624 / −1,948 bytes. Data and BSS were
unchanged. Keep the limits in the job.

### Polygon and vertex alignment

We changed the records shared by geometry and the raster workers.
These are GCC 14.4 screens without LTO or profiles, using the same
14-row renderer and geometry replay on pictures 2–4. Each layout
passed `test_gpu` and matched 20 raster and 12 geometry results.
The last two columns count raster L1 data misses.

| Fields | Raster short | Long | Geometry short | Long | Misses short | Long |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 9,500,151 | 5,132,032 | 2,540,932 | 887,070 | 92,145 | 58,674 |
| Original V | 9,502,918 | 5,151,548 | 2,526,868 | 884,430 | 92,510 | 58,709 |
| Prefix | 9,522,156 | 5,159,237 | 2,548,161 | 889,426 | 91,620 | 58,464 |
| Prefix V | 9,518,572 | 5,154,344 | 2,509,822 | 877,383 | 92,647 | 58,510 |
| Y first | 9,510,490 | 5,140,181 | 2,570,359 | 901,370 | 90,559 | 58,161 |
| Y first V | 9,537,179 | 5,152,894 | 2,540,071 | 883,914 | 90,692 | 58,033 |
| X last | 9,542,369 | 5,160,499 | 2,541,102 | 887,025 | 91,100 | 58,208 |
| X last V | 9,535,819 | 5,142,905 | 2,513,940 | 879,513 | 90,617 | 57,964 |
| Two lines | 9,347,280 | 5,092,016 | 2,527,584 | 882,012 | 89,917 | 57,952 |
| Two lines V | 9,356,526 | 5,095,485 | 2,511,976 | 878,549 | 89,708 | 57,732 |

* **Prefix** moves the Z and W arrays to the end. The texture
  parameters, degeneracy and vertical bounds fit together in an
  aligned 32-byte half line.
* **Y first** starts with the material, flags and bounds. **X last**
  moves the two X bounds behind Z and W. All three layouts make
  the 156-byte polygon 160 bytes, adding 32 KiB over four banks.
* **Two lines** aligns the whole record to 64 bytes. Both triangles
  and quads fit all fields used by the renderer into the first 128
  bytes. The record is 192 bytes, adding 288 KiB over four banks.
  Wider polygons can still use the last line.
* **V** also aligns the 64-byte vertex to 64. It keeps the stride
  unchanged and increases `sizeof(NDS)` by 128 bytes on AArch64.

All three 32-byte arrangements reduced short raster misses and
raised short raster cycles. Aligning the vertex too reduced geometry
costs on the two-line layout, at a small cost on both raster shapes.
We took the two-line layout with ordinary vertices to the profiled
worker and submission tests.

### Delaying attributes until a batch is full

The active renderer interpolates the two edges, tests depth,
then projects color and texture across each surviving row. We
tried moving that last step into one loop over visible jobs at the
end of the batch. The idea was to separate the depth and perspective
work, and to avoid the two vertical projections on fully hidden
rows. A batch ends at the existing size threshold or the end of
this polygon visit. The order of polygons and writes is unchanged.

These are plain GCC 14.4 screens without LTO or profiles. The
control has 14-row visits, the compressed sampling view, early
vertex color reads and the equal-W span loop. Worker costs sum
all three replays. Each cycle count averages pictures 2–4. Text
includes constants in the inline test executable.

| Work deferred | Workers short | Long | Inline short | Long | Text B |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current visit | 10,174,898 | 5,307,481 | 9,221,919 | 4,847,156 | 5,138,858 |
| Late attributes | 10,497,789 | 5,524,967 | 9,661,345 | 5,083,416 | 5,139,906 |
| Allow inlining | 10,402,424 | 5,398,672 | 9,453,521 | 4,941,801 | 5,127,322 |
| X and Z first | 10,748,764 | 5,590,044 | 9,780,702 | 5,124,853 | 5,133,706 |
| X and Z, allow inlining | 10,747,307 | 5,588,587 | 9,780,702 | 5,124,853 | 5,133,706 |
| X and Z, after connector | 10,667,476 | 5,578,676 | 9,744,794 | 5,128,973 | 5,133,778 |

* **Late attributes** walks the existing job array a second time
  using the edge endpoints already on hand.
* **X and Z first** also defers the W, color and texture calculations
  on fixed sides. It reconstructs them from the edge coefficients
  only for surviving jobs. If a W value then requires the general
  path, restart at the first unshaded job in this batch.
* **After connector** only defers the edge work for visits entirely
  past the short upper connector. The inlining trials remove the
  separate-call requirement for the deferred loop.

All six executables matched the 20 inline results, including bin
changes, and passed 342,284 directed span checks. The three workers
also matched all original picture hashes and bin cuts. Each version
cost more worker cycles on both lists. We stopped before training.

### Sharing one pointer across a row of tiles

The text background renderer needs up to 33 tiles per row. When
the base address is 16 KiB aligned, the block bits of the tile
numbers tell us if all the pixels come from one VRAM block. We
tried checking those bits across the row, then fetching through
a single pointer if the mapping was unique. Extended palettes
and ambiguous mappings kept the individual lookups.

| Text layer | 4 pairs | 8 pairs | 12 pairs | Text B |
| --- | ---: | ---: | ---: | ---: |
| Individual block lookups | 19,128,268 | 38,084,635 | 57,057,761 | 5,132,330 |
| One shared pointer | 19,382,379 | 38,588,040 | 57,810,741 | 5,141,130 |

These GCC 14.4 screens used the same 2D code through
[dual-select](../dual-select.patch) without LTO or profiles.
The windows count cycles for drawing both screens four, eight or
twelve times. Text includes read-only data in the drawing program.
All outputs matched and the NEON kernel checks passed. The extra
scan cost more than the lookups it removed in each window.
