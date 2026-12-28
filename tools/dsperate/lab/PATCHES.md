# Measurements by patch

Use the [lab](README.md) and the [control through state-arrays](RESULTS.md#control).
These are estimates of Cortex-A53 **cycles**, on generated inputs.
The upper and lower screens, raster, geometry and texture cache have
different measurement windows. Their percentages cannot be added.

Each group starts from its stated control so changes to unrelated
threads do not move the code being measured. Read down a table for the
before and after counts. Both columns in a pair use GCC 14.4.0,
`-O3 -mcpu=cortex-a53` and LTO. Plain has no training. Each PGO build
generates **its own** counters on other pictures with [train.sh](train.sh)
and rebuilds with `-fprofile-use -fprofile-partial-training`. The
training hashes agree across versions. No handheld counts enter the
measurements. Δ text is bytes in GNU size including read-only data,
plain / PGO. Stack figures come from separate AArch64 builds with
`-fstack-usage`. Inlining can change them.

## Output checks

Each version marked checked matched these reference outputs in all
[six configurations](compare.py). The reference is a full redraw in
one piece with reuse disabled. The runs cover inline, eight bins in
order, independently restarted bins, the geometry worker, one band
worker and three band workers with concurrent geometry and 2D.
The direct GPU unit calls do not themselves dispatch a raster.
Every run checked the exit status, length and bytes of the output.
These are SHA-256 prefixes for repeating the comparison.

| Program and arguments | Rows | Output |
| --- | ---: | --- |
| `render3d_scenes 1 200` | 1,200 | `4b21f8dfe0f8f394` |
| `again_scenes 1 14` | 1,260 | `7182fa9c60ca18c9` |
| `test_gpu` | 1 | `0d8a3eed44a82e1b` |

Checked the plain and profiled control and the profiled steps through
edge-cache, fixed-sides, span-runs and shade-vertices in the
[initial raster comparison](RESULTS.md#software-raster).

## Geometry replay

Start at state-arrays. Measure `drawing geometry` with the normal
command log, replayed inline. This includes clipping, vertex writes,
depth and ordering. It excludes list submission, worker wakeup and
raster time. Each entry averages pictures 2–4. The training pass
contains the original 94 drawing results. Strip exercises shared
vertices and equal keys, wide adds large W and viewport wrapping.

| Checked PGO through | Plain short | Plain long | PGO short | PGO long | PGO strip | PGO wide | Δ text |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| state-arrays | 3,368,394 | 1,125,514 | 3,109,877 | 1,041,011 | 1,944,055 | 1,994,849 | — |
| gx-order | 3,041,202 | 1,059,092 | 2,811,010 | 975,908 | 1,878,951 | 1,929,472 | +4,944 / +712 |
| gx-direct | 2,553,185 | 894,780 | 2,525,779 | 881,156 | 1,776,454 | 1,832,743 | −5,464 / +1,352 |
| gx-depth | 2,480,165 | 874,437 | 2,440,502 | 855,285 | 1,679,031 | 1,800,395 | −1,044 / +32 |

* [gx-order](../gx-order.patch) (`DS_NO_GX_RADIX`) links polygon
  indices in submission order by the low eight bits, then places them
  by the upper nine. Manual translucent polygons share a key. Fewer
  than 64 entries to sort or a nonstandard restored key use the old
  comparator. The sort uses 9,728 bytes of local arrays (9,792-byte
  helper frame), replacing a temporary allocation of up to 1,024
  pointers. No persistent storage. [order_cases](order_cases.cpp)
  checks the actual pointer order, even on ties. Reversing the low
  bucket with XOR 255 changed 20 of 30 random pictures in
  `render3d_scenes 1 5`, starting at seed 1 picture 0.
* [gx-direct](../gx-direct.patch) (`DS_NO_GX_DIRECT`) handles
  color, texture coordinates and full vertex commands directly in
  replay. Other vertex formats share the same helper. Every command
  still checks for an observation request on the geometry thread.
  No extra persistent storage or replay stack space. Ignoring the
  color operand changed 29 of 30 pictures, the first at seed 1
  picture 0. Expect the gain to depend on the vertex formats used.

  ThreadSanitizer found two reads in the old decoder that are unsafe
  on the worker. Both switch positions keep the corrections. An
  argument-free command no longer reads the next slot while the
  producer can be writing it. Asynchronous `J_cmd` and `J_swap`
  timeline events report line 65535 and the swap serial. Only the
  scheduler reads the emulated line and frame for synchronous events.
  A trace run checked all 18 pairs of events in three seeds.

  The table above records the original replay experiment. A
  [forced pause](README.md#geometry-at-the-end-of-a-picture) then
  exposed an ordering fault in the control as well as a race during
  repeated power writes. The worker can see the request at line 215
  after it has already checked for VBlank. Recheck after acquiring
  the raster request. If another VBlank arrives while the first is
  pending, drain it before publishing another list. Settle an
  outstanding raster before resetting the disabled display. Leave
  the worker's power settings untouched on a same-value write.

  With these guards in both decoder modes and fresh training on the
  same 94 results, the change from gx-order to the guarded gx-direct
  costs +2,936 / +1,672 bytes of text. The counters for static
  data and BSS are unchanged. No new queue, frame or persistent
  state. Counts for the new pair follow.

  | Replay | Plain before | Plain after | PGO before | PGO after |
  | --- | ---: | ---: | ---: | ---: |
  | Short | 3,041,202 | 2,632,844 | 2,811,010 | 2,515,258 |
  | Long | 1,059,092 | 921,732 | 975,908 | 879,092 |
  | Strip | 1,893,353 | 1,763,442 | 1,878,951 | 1,766,724 |
  | Wide | 1,967,631 | 1,853,903 | 1,929,472 | 1,817,592 |

* [gx-depth](../gx-depth.patch) (`DS_NO_GX_DEPTH`) writes Z and W while
  finding the polygon bounds. The highest set bit of the bitwise OR of
  the W values gives the same scaling as the largest individual width.
  A right shift discards bits, so W-buffered depth needs the shifted
  value put back at its original scale before clamping. Four significant
  hex digits need no second pass. There is no persistent storage. The
  polygon finishing function used 48 more stack bytes. Flipping bit 20
  of the first depth result changed 21 of 30 random pictures, starting
  at seed 1 picture 0.

## Two-screen composition

Start at state-arrays with the same 94 training outputs.
`drawing layers 4` renders four pairs of pictures through the two
2D engines, including empty and translucent backgrounds, text and
objects, affine planes, windows and color effects. The 3D inputs are
provided. This counts composition without the cost of the raster.
The 8 and 12 pair tests repeat the sequence inside the timing window.
These are totals for the indicated number of pairs.

| Checked PGO through | Plain 4 | PGO 4 | Plain 8 | PGO 8 | Plain 12 | PGO 12 | Δ text |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| state-arrays | 25,150,556 | 25,524,607 | 50,095,697 | 50,841,970 | 75,108,958 | 76,226,502 | — |
| bg0-3d | 24,426,139 | 25,106,187 | 48,652,502 | 50,030,555 | 72,949,600 | 75,022,387 | +4,120 / −4,420 |
| split-lookup | 21,728,246 | 22,504,476 | 43,254,634 | 44,839,761 | 64,819,619 | 67,221,911 | −824 / −5,480 |

* [bg0-3d](../bg0-3d.patch) (`DS_NO_BG0_3D`) omits the discarded
  text plane on engine A when BG0 carries 3D, including an empty or
  split 3D line. Engine B still draws BG0. No added renderer or stack
  storage. The profiled executable had 32 more BSS bytes. Clearing
  the BG0 bit unconditionally failed 14 GPU checks and changed the
  fourth screen hash in the 4-pair run.
* [split-lookup](../split-lookup.patch) (`DS_NO_SPLIT_LOOKUP`)
  resolves each of the two selected layers separately. If a block
  mixes layers on one plane, the other can still use a single table
  pointer. The lookup sets alpha to 255. Restore the original 3D
  words wherever they are in front so blending sees their true
  alpha. No persistent storage. The measured maximum nested stack
  was 112 + 192 bytes, up from 288. Clearing the restore mask caused
  65,998 differences in the split comparison, 100 failed kernel
  checks and a mismatch at the third screen hash.
  The final version also tests whether the 3D plane has any pixels
  before passing its row to the lookup. With a deferred merge, the
  old pointer can belong to a previous picture. The [protected-row
  test](README.md#protect-an-unfetched-3d-line) catches that read.
  The check uses the existing presence flag in both switch positions.

## Sharing bins

[bin-links](../bin-links.patch) links list indices by their first
row during texture setup. Workers read that list and a pair of byte
bounds. Their private active bits enumerate the surviving and entering
polygons together in increasing list order. Duplicate border work,
eight bin cuts, overlap for edge marking and the per-line completion
test stay in place. `DS_NO_SHARED_BINS` restores the private bucket
sort and local edge lists.

For this first comparison both sides had the same experimental
short-only span staging on top of fixed-sides. There were 110 training
outputs with `TRAIN_POOL=1` (SHA-256 prefix `a69aab159127f7ca`).
Both profiled builds passed the six configurations. These are means over
pictures 2–4 in the [pool test](README.md#count-the-cost-of-handing-a-picture-to-the-workers).
The total adds submission to the three worker replays. A busier caller
on the long PGO picture costs 2,540 cycles, against 402,032 saved in
the workers. With one inline renderer and 94 training outputs the
change **cost** 1.64% / 1.26% plain and saved 5.10% / 2.18% profiled.
This patch targets the three-worker configuration.

| Window | Plain private | Plain shared | PGO private | PGO shared |
| --- | ---: | ---: | ---: | ---: |
| Total short | 15,176,738 | 14,090,306 | 15,335,044 | 14,378,604 |
| Total long | 7,811,736 | 7,453,429 | 7,968,247 | 7,568,755 |
| Workers short | 14,406,665 | 13,332,779 | 14,617,158 | 13,665,118 |
| Workers long | 7,519,196 | 7,161,845 | 7,697,410 | 7,295,378 |
| Submit short | 770,073 | 757,527 | 717,886 | 713,486 |
| Submit long | 292,540 | 291,584 | 270,837 | 273,377 |

A repeat with `table.py pool` also measured the sum of submission
and the busiest worker per picture. It fell from 6,060,974 to
5,758,583 short and from 3,109,319 to 2,984,279 long with PGO.
Check the tail on a real scheduler. Exact wake and claim order can vary.

The AArch64 renderer shrank from 1,483,248 to 1,451,248 bytes.
With three workers, that saves 96,000 bytes across the three renderer
instances, more if another one helps. A two-thread pinned pool reserves
one extra condition variable and thread slot (56 bytes). Linked
`dispatch` text changed +9,620 / +2,476 bytes and BSS −32 / −16.

Both switch positions keep the [publication checks](README.md#count-the-cost-of-handing-a-picture-to-the-workers)
for a schedule's lifetime. Keep the generation across a reset, output
restore or worker count change. Grow the existing pool so a pending
frame reference cannot outlive it. Recheck the requested mask on an
exhausted claim, keep the debug renderer per machine and read worker
timings after synchronization. No extra wait is introduced. Severing
the chain after the first polygon in a row changed 29 of 30 random
pictures and all 90 reuse pictures, starting at seed 1 picture 0.

## Edge segments

[segments](../segments.patch) stores the two endpoint differences,
a signed X step and the Z and perspective coefficients for each side.
A change of vertex rebuilds just that side. The same winding rules
choose both vertices, including after a band restart. Slopes can
cross, and either side can be X-major. A one-row connector
uses the same last X sample as the original. Flat, shadow mask and
out-of-range cases still take the old walk. `DS_NO_SEGMENTS`
returns to the mutable slopes.

This comparison adds segments to the control through span-runs at
`724bc42bc`. The current series has removed the overlapping edge-cache
step. The fallback now uses the original two-sided refresh.
Both profiled executables passed the six configurations. Training
has 94 drawing outputs on each side. The first four rows average
pictures 2–4. The [mixed test](mixed.h) varies
winding, texture and depth mode and averages pictures 2–9.

| Raster | Plain before | Plain after | PGO before | PGO after |
| --- | ---: | ---: | ---: | ---: |
| Short | 12,454,131 | 12,404,814 | 12,173,097 | 11,574,967 |
| Long | 6,300,586 | 6,275,157 | 6,392,440 | 6,187,848 |
| Bins short | 12,754,490 | 12,689,858 | 12,467,754 | 11,850,000 |
| Bins long | 6,377,089 | 6,347,263 | 6,471,913 | 6,259,428 |
| Mixed short | 29,635,952 | 28,286,982 | 29,948,071 | 28,692,382 |
| Mixed long | 10,944,361 | 10,541,041 | 11,261,419 | 10,917,985 |

Each 96-byte record occupies the previous slope's storage.
Placement new starts each new lifetime, including on a return to
the old walk. Edge stayed at 464 bytes and the renderer at 1,483,248
bytes. Linked drawing text changed −1,008 / +2,648 bytes, BSS −16 / 0.
The isolated AArch64 stack measurements were 80 bytes in setup,
64 for fixed sides, 128 for ordinary segments and 352 for fallback,
previously 112 in setup, 128 for fixed sides and 208 for the walk.

For height h the Z step keeps the high ten bits of the absolute
difference. The total displacement before the shift is at most
`h × floor(2^22 / h) × 1023`, which fits in 32 bits. Starting at
that product and subtracting steps preserves the rounding on falling
edges. For equal W and linear interpolation, let n be the signed
channel difference times the row offset. Then
`h × |n| ≤ 255² × 65535 < 2^32`. Taking the high word of
`n × ceil(2^32 / h)` gives the exact floor for nonnegative n.
Complement the input and result for negative n. Height one uses
the endpoint, retaining zero denominator behavior at W = 0 or 1.

A directed comparison checked 1,041,378 rows in 12,500 polygons.
Six independent faults were caught. For example, omitting the negative
X bias changed the first X from 1 to 2 in case 5 row 88. Removing the
one-row depth guard changed left Z from 2,871,796 to 16,351,138 in
case 81 row 157. The other four broke the signed floor, crossed edge
length, falling Z or anti-alias coverage.

Run `node tools/dsperate/lab/edge_math.js` to repeat the independent
arithmetic checks. For heights 2–255 the quotient test visits both
ends of each possible interval, for both signs. Monotonicity covers
the interior. All 66,584,576 comparisons passed. The Z test covers
67,368,960 products across heights 1–255, displacements 0–1023, both
directions and every offset including the last endpoint. It compares
the wrapped 32-bit multiply against the exact integer quotient.
Truncating the reciprocal failed at height 3, omitting the sign mask
at height 2 and reversing the Z step at height 1.

The same script checks the nine-bit perspective factor. For every
height 1–255 and offset 0 through the height, it takes both parities
of the first W on either side of every possible 32-bit numerator
wrap. Six choices of the other W exercise the rounding bit and the
low and high limits. There were 331,328 wrap boundaries, 9,136,092
comparisons and 102,510 zero divisors. Dividing before wrapping
gave 512 instead of 56 at height and offset 9 with W of 2,097,150
and 0. Ignoring the parity correction or changing the result at
a zero divisor failed at height 1. These compare arithmetic formulas.
The compiled row check uses [segment_cases](segment_cases.cpp).

### Edge segments on sloping polygons

A separate rollback in a combined trial shows why the input matters.
Both PGO builds trained on 150 outputs including real submissions,
without the mixed scenes. The numbers are sums over three workers.
The [mixed replay](README.md#replay-sloping-polygons-on-the-three-workers)
uses pictures 2–9. The calibrated one uses 2–4. The trial includes
experimental texture and blend paths that were subsequently dropped.

| List | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Calibrated short | 10,033,117 | 10,025,177 | 0.08% | 9,919,744 | 10,053,495 | −1.35% |
| Calibrated long | 5,385,183 | 5,354,459 | 0.57% | 5,347,210 | 5,342,339 | 0.09% |
| Mixed short | 14,858,478 | 13,751,441 | 7.45% | 15,364,923 | 14,153,313 | 7.89% |
| Mixed long | 6,959,891 | 6,619,126 | 4.90% | 7,378,532 | 6,996,648 | 5.18% |

All eight mixed pictures improved on each list in each compiler
mode. The profiled gains ranged from 6.52% to 9.60% short and
3.96% to 7.15% long. The calibrated short loss also held across
eight extra pictures with profiles. The short calibration overwhelmingly
uses two fixed sides. More of the mixed polygons change edges partway
down the picture. The workers matched the inline hashes and the test
caught skipping bin 0 in all four builds.

## Resolving dots

These rows add one change at a time to the original through span-runs.
They start without shade-vertices or the other threads' changes. Each
training run produced 94 drawing outputs. As in the line comparisons
the window covers one picture, averaged over pictures 2–4. Both the
whole raster and the forward bin walk use a single core. The profiled
builds passed the six output checks above.

| Through | Plain short | Plain long | PGO short | PGO long | Δ text |
| --- | ---: | ---: | ---: | ---: | ---: |
| span-runs | 12,454,131 | 6,300,586 | 12,173,097 | 6,392,440 | — |
| dot-pass | 12,121,034 | 6,235,747 | 12,087,630 | 6,376,485 | −308,024 / −295,784 |

| Through in bins | Plain short | Plain long | PGO short | PGO long |
| --- | ---: | ---: | ---: | ---: |
| span-runs | 12,754,490 | 6,377,089 | 12,467,754 | 6,471,913 |
| dot-pass | 12,417,763 | 6,314,809 | 12,387,604 | 6,454,643 |

* [dot-pass](../dot-pass.patch) (`DS_NO_DOT_PASS`) uses the existing
  hit byte. Each batch draws one polygon, once per output row. Nothing
  in that batch writes the same location twice between the depth
  check and the final write. Both layers have already been checked,
  including the layer selected by the shadow stencil. Shading rejected
  the textured dots below or at the alpha threshold. For an untextured
  polygon the batch still tests its one alpha value. This leaves four
  AArch64 vector routines in place of 32. No new renderer storage or
  work arrays. Linked data fell 448 bytes, BSS changed −32 / 0 bytes.
  Clearing the accepted lower-layer mask failed 4 of 6 pictures in
  `render3d_scenes 1 1`. The second hash changed from
  `33259da40216b7ed` to `2e6f7ee2e15eb139`.

## Rows per visit

[tall-chunks](../tall-chunks.patch) keeps 16 rows in the ring.
Edge marking still reads its two neighbors, leaving 14 rows for
one visit. A polygon flushes its batch at the end of the chunk,
and each row contributes at most one job. Keep 14 job records instead
of 256. The [bin boundaries](RESULTS.md#changing-the-cuts-between-workers)
and the point at which each bin becomes readable stay fixed.
`DS_NO_TALL_CHUNKS` restores the 8-row ring, 6-row chunks and 256
jobs. Both settings reserve three guard bytes for a shadow test
that can load four bytes at the last column. The final-pass self
test covers the entire ring.

The initial pair used the same control as the inline bin experiment
through bin-links. The only difference was ring and queue size. Both
builds used 94 training results for PGO. Both profiled builds passed
the six comparisons. The guard bytes and wider self-test were added
after this pair. Clearing the final row of each full chunk in the
combined trial changed the first random picture from
`5e0edf50c8466137` to `692756a896674113`.

| Inline | Plain 6 | Plain 14 | PGO 6 | PGO 14 |
| --- | ---: | ---: | ---: | ---: |
| Short | 12,599,241 | 12,013,853 | 12,111,796 | 11,437,787 |
| Long | 6,685,657 | 6,552,954 | 6,591,112 | 6,466,330 |
| Short bins | 12,809,362 | 12,237,445 | 12,323,275 | 11,683,544 |
| Long bins | 6,733,706 | 6,601,172 | 6,642,764 | 6,520,797 |

Linked text changed −4,724 / +1,428 bytes. With shared bin lists
the AArch64 renderer grew from 1,451,248 to 1,491,984 bytes including
padding. Allow 40,736 bytes per renderer, 122,208 across three. Each
additional helper allocated for stealing work also has a renderer.

## Depth across the row

[depth-run](../depth-run.patch) uses one depth loop for widths
1 through 256 in the perspective span path. Advance the phase while
testing up to eight candidates. Keep the first and last nonempty
group. A fully hidden row needs no texture coordinates, colors,
texture read or job. Preserve the second depth test at antialiased
edges. [The calculation](RESULTS.md#one-depth-calculation-for-all-line-widths)
keeps the original truncated reciprocal. `DS_NO_DEPTH_RUN` restores
the 1–16 ramps and the separate long kernels.

These are paired measurements from integration, including the
14-row chunks, segment coefficients and the dot and texture trials.
Only depth-run changes between columns. Each profile has its own
150 generated outputs with texture and pool training. The inline
measurements cover pictures 2–4, mixed covers 2–9. Each shape improved
on all 12 further inline seeds with both compiler settings.

| Window | Plain off | Plain on | PGO off | PGO on |
| --- | ---: | ---: | ---: | ---: |
| Short | 9,629,254 | 9,517,592 | 9,442,793 | 9,071,525 |
| Long | 5,146,048 | 5,074,297 | 5,060,943 | 4,927,056 |
| Bins short | 9,855,542 | 9,711,596 | 9,645,423 | 9,273,789 |
| Bins long | 5,191,712 | 5,117,698 | 5,103,952 | 4,972,873 |
| Mixed short | 25,479,108 | 25,356,224 | 23,721,381 | 23,500,747 |
| Mixed long | 9,446,710 | 9,316,330 | 9,244,948 | 9,075,529 |

To check whether the earlier segment work still helped, leave the
new depth loop on and set `DS_NO_SEGMENTS`. The PGO counts rose to
9,223,019 / 4,997,743 inline, and 24,729,848 / 9,432,904 mixed.
Plain counts rose to 9,613,753 / 5,145,898 and 26,820,398 / 9,743,146.
Restoring segments saved work on both shapes across six more seeds
in plain and profiled builds.

The new step table is 1,028 read-only bytes, replacing 2,176.
Linked text including constants changed −9,176 / +3,668 bytes.
Static writable data, BSS and renderer storage were unchanged.
Halving the signed step changed seed 1 picture 3 of the combined
trial from `53af50cafbe70457` to `e4f21b979c5e73fb`.

## Opaque row writes

[opaque-rows](../opaque-rows.patch) separates an opaque row into two fringes
and an interior. Eight top hits can move together. Mixed hits still
select the top or lower layer individually. Save the old top at
antialiased edges and count coverage only on hits. A disabled
`DS_3D_NARROW` or a heavy profiling build keeps the original walk.
The comparison adds this after `dot-pass` in the dot trial.

Independent 94-output profiles, pictures 2–4 in the inline raster test.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short | 12,121,034 | 11,386,289 | 6.06% | 12,087,630 | 11,507,233 | 4.80% |
| Long | 6,235,747 | 5,954,926 | 4.50% | 6,376,485 | 6,125,493 | 3.94% |
| Short bins | 12,417,763 | 11,679,065 | 5.95% | 12,387,604 | 11,805,505 | 4.70% |
| Long bins | 6,314,809 | 6,033,782 | 4.45% | 6,454,643 | 6,202,567 | 3.91% |

Linked `drawing` bytes, plain / PGO, including constants in text
(text +10,080 / −4,420, data unchanged, BSS unchanged).
No renderer or row storage was added. The injected error inverted
the low color bit in a single-dot store.
The planted fault in the combined trial changed
`5e0edf50c8466137` to `e0ffdefb3f892eba`.

## Direct palette reads

[palette-lanes](../palette-lanes.patch) keeps the current wrap, flip and clamp
rules. A width is divisible by eight, so the column alone chooses
the field in the byte. Keep its shift and the byte offset in the
alpha and color planes until the lookup. Load the four- or
sixteen-color table once per batch, shift the eight fetched bytes
and select the colors together. Index zero still uses the original
alpha rule. This path requires a validated direct mapping.
This pair starts with `opaque-rows` in the dot trial.

Independent 94-output profiles, pictures 2–4 in the inline raster test.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short | 11,386,289 | 11,180,621 | 1.81% | 11,507,233 | 10,855,348 | 5.67% |
| Long | 5,954,926 | 5,777,677 | 2.98% | 6,125,493 | 5,673,414 | 7.38% |
| Short bins | 11,679,065 | 11,490,534 | 1.61% | 11,805,505 | 11,152,946 | 5.53% |
| Long bins | 6,033,782 | 5,862,397 | 2.84% | 6,202,567 | 5,752,630 | 7.25% |

Linked `drawing` bytes, plain / PGO, including constants in text
(text −5,724 / +2,164, data unchanged, BSS unchanged).
No new row, palette or renderer allocation. The fault forced all
eight field shifts to zero.
The planted fault in the combined trial changed
`5e0edf50c8466137` to `7f2cbd1693a84797`.

## A single layer over the backdrop

[backdrop-3d](../backdrop-3d.patch) can skip writing priority,
index and alpha planes when only 3D and the backdrop are present.
The row still uses the original translucent test. Even a restored
alpha byte with bits above bit four must select the same operation.
Transparent dots show the backdrop. The 3D blend uses a foreground
weight of (alpha + 1) / 32 when the backdrop is a second target.
Windows, other visible layers, object mosaic, capture tracking, split
rows, effects and heavy profiling keep the full path.
Define `DS_NO_3D_BACKDROP` to switch back.

The pair follows the first two layer changes with separately trained
94-output profiles. The later guard against reading an unfetched
split row is absent on both sides of this comparison.

| Screen pairs | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 21,728,246 | 19,953,345 | 8.17% | 22,504,476 | 20,547,696 | 8.70% |
| 8 | 43,254,634 | 39,723,387 | 8.16% | 44,839,761 | 40,932,038 | 8.71% |
| 12 | 64,819,619 | 59,527,155 | 8.16% | 67,221,911 | 61,351,743 | 8.73% |

Linked text changed −3,140 / +9,080 bytes. No extra layer storage,
writable data or BSS. In `test_gpu`, forced capture tracking gives a
full-path reference for ten rows, including all 32 ordinary alpha
values. Substituting the backdrop for the foreground on every nonzero
alpha in the copy loop failed the byte comparison with that reference.

## One palette per compressed block

[tex5-block](../tex5-block.patch) reads the mode and descriptor
once for all 16 dots. Four consecutive bytes select the colors,
except in the slot where the index is forced to zero. Calculate the
slot **per block**, including wraparound. Keep the existing palette
bounds, cache keys, alpha convention and source comparisons. The
old decoder handles uncommon dimensions and unaligned starts.
`DS_NO_TEX5_BLOCK` restores it everywhere.

This initial texture comparison keeps the same trial eight-dot cached
sampler on both sides. Each build uses its own 134-output profile
including texture scenes. The first picture decodes the maps and
the next three reuse them. Each cell is the mean for that window.
The change is for first use. A cache hit does no decoding. Warm
costs rose by up to 0.60% in this pair, so check the map turnover
before using the four-picture mean for a specific scene.

| Texture use | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short first | 69,343,750 | 38,617,006 | 44.31% | 65,899,303 | 32,250,483 | 51.06% |
| Short next three | 22,918,254 | 22,972,524 | −0.24% | 21,949,692 | 22,080,873 | −0.60% |
| Short all four | 34,524,628 | 26,883,645 | 22.13% | 32,937,095 | 24,623,275 | 25.24% |
| Long first | 57,125,832 | 26,355,838 | 53.86% | 54,326,011 | 20,578,479 | 62.12% |
| Long next three | 10,663,125 | 10,675,090 | −0.11% | 10,293,005 | 10,334,574 | −0.40% |
| Long all four | 22,278,802 | 14,595,277 | 34.49% | 21,301,257 | 12,895,550 | 39.46% |

No persistent storage was added. The decoder uses four local palette
words. In this link its frame grew from 128 to 160 bytes plain and
192 to 272 with profiles, from the AArch64 unwind records. Linked
`texture_cost` text changed −488 / −2,588 bytes, data and BSS were
unchanged. Substituting color 0 for color 1 broke the decoded-word
check in [texture_cases](texture_cases.cpp).

## One selector read per block

[tex5-rows](../tex5-rows.patch) uses the original aligned block address.
The four selector bytes cannot cross a 16 KiB mapping boundary.
Copy them together on a direct mapping. Preserve the OR reads for
multiple banks and the zero selector in the reserved slot.
`DS_NO_TEX5_ROWS` restores the four individual reads.

Same window and training as the block trial above, with the optional
16-bit sampling view enabled in both builds. This measures changing
only the byte fetch. The decoder runs on first use and on a change
to the map. The small differences on reuse include code placement.

| Texture use | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short first | 38,427,367 | 35,524,199 | 7.55% | 32,554,676 | 30,945,577 | 4.94% |
| Short next three | 22,000,073 | 21,788,929 | 0.96% | 21,386,874 | 21,281,975 | 0.49% |
| Short all four | 26,106,896 | 25,222,746 | 3.39% | 24,178,824 | 23,697,876 | 1.99% |
| Long first | 26,806,643 | 23,999,379 | 10.47% | 21,260,039 | 19,749,461 | 7.11% |
| Long next three | 10,250,452 | 10,134,723 | 1.13% | 9,964,356 | 9,953,914 | 0.10% |
| Long all four | 14,389,500 | 13,600,887 | 5.48% | 12,788,277 | 12,402,801 | 3.01% |

No extra persistent memory. Four temporary bytes hold the rows.
The linked decoder frame changed from 144 to 272 bytes plain,
288 to 304 profiled. `texture_cost` text changed −3,148 / +4,084
bytes. Data and BSS were unchanged. Reading each even row twice
failed the decoded-word check in [texture_cases](texture_cases.cpp).

## Equal depth on a back face

[strict-depth](../strict-depth.patch) separates the mode 0 comparison
in the span loop. The old expression could grant a tie only if
`(attributes & 0x00400010) == ~0u`, which is impossible. Use signed
less-than on each layer in this mode. A mode 1 tie still needs a
previous opaque back face. Keep the separate tests for that layer
and any eligible layer underneath. Modes 2 and 3 use another path.

These counts compare `DS_NO_STRICT_DEPTH` against the combined trial.
Both profiles have the same 150 training outputs. Inline and binned
figures cover pictures 2–4. Mixed covers pictures 2–9 and includes
modes outside this loop. The plain mixed short count rose 0.09%.
On twelve more seeds, all twelve inline pairs improved for each
shape and compiler setting. Profiled savings ranged from 2.37% to
2.52% short and 1.51% to 1.80% long.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short | 9,135,006 | 8,940,584 | 2.13% | 8,947,957 | 8,727,997 | 2.46% |
| Long | 4,949,245 | 4,841,998 | 2.17% | 4,870,372 | 4,794,277 | 1.56% |
| Short bins | 9,349,551 | 9,147,368 | 2.16% | 9,151,419 | 8,933,846 | 2.38% |
| Long bins | 4,994,629 | 4,886,380 | 2.17% | 4,914,929 | 4,838,398 | 1.56% |
| Mixed short | 25,239,057 | 25,260,883 | −0.09% | 23,471,463 | 23,461,543 | 0.04% |
| Mixed long | 9,248,697 | 9,248,033 | 0.01% | 9,048,157 | 9,033,878 | 0.16% |

The linked `drawing` text changed +460 / −3,864 bytes. Data, BSS
and renderer storage were unchanged. Admitting ties in mode 0
changed the job count at batch 8 in [span_cases](span_cases.cpp).

## Modulation with a small palette

[modulate-palette](../modulate-palette.patch) combines the sample and color calculation
when both texture and palette have direct mappings. Expand the four
or sixteen colors once per batch. For vertex channel `v` and texel
channel `t`, the DS calculation is `((v+1)*(t+1)-1)>>6`. The eight
lanes compute `(v*t+v+t)>>6` with the same rounding. With this blend
mode, the texture can only preserve the polygon alpha or kill the
dot at index zero. Test the polygon alpha once and remove transparent
dots from the two-layer pass mask. Cached textures, other modes and
runs collecting the emulator's own counters retain the general path.

This comparison uses the dot trial through `palette-lanes` with the
same experimental byte unpacker on both sides. The combined path
does not call that unpacker. Disabling `palette-lanes` also disables
this consumer of its offsets.

Independent 94-output profiles, pictures 2–4 in the inline raster test.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short | 11,161,782 | 10,852,445 | 2.77% | 10,814,844 | 10,456,949 | 3.31% |
| Long | 5,721,867 | 5,490,687 | 4.04% | 5,630,956 | 5,388,513 | 4.31% |
| Short bins | 11,469,480 | 11,150,615 | 2.78% | 11,108,138 | 10,741,910 | 3.30% |
| Long bins | 5,803,034 | 5,570,546 | 4.01% | 5,710,269 | 5,466,391 | 4.27% |

Linked `drawing` bytes, plain / PGO, including constants in text
(text +7,800 / −700, data +144 / +144, BSS unchanged).
The 18 address functions use a 144-byte pointer table. The expanded
colors live in vectors. The batch, cache and renderer do not grow.
Masking the palette index to one bit changed the first picture
of seed 1.
The planted fault in the combined trial changed
`5e0edf50c8466137` to `0a61ef431bc7b3c2`.

## Perspective correction

[span-residual](../span-residual.patch) uses the sign and magnitude of
the integer remainder to correct an estimate that can miss by one in
either direction. Every result in a live lane is the same integer
quotient. The [bounds and independent sweep](RESULTS.md#perspective-with-a-signed-remainder)
cover high and low proposals, including products above the signed
32-bit limit. Like the existing NEON path, this assumes the usual
masked floating-point exceptions. An extrapolated denominator can
be zero in a discarded lane.

Here the control is the combined trial through
[depth-run](#depth-across-the-row). The PGO columns use independent
150-output profiles. Inline and bin runs count pictures 2–4, mixed
runs count 2–9. Each shape and compiler mode also improved in all
twelve additional inline comparisons. The ranges with profiles were
0.58–0.66% short and 1.04–1.13% long.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short | 9,517,592 | 9,462,096 | 0.58% | 9,071,525 | 9,015,491 | 0.62% |
| Long | 5,074,297 | 5,004,534 | 1.37% | 4,927,056 | 4,872,412 | 1.11% |
| Short bins | 9,711,596 | 9,655,192 | 0.58% | 9,273,789 | 9,218,700 | 0.59% |
| Long bins | 5,117,698 | 5,048,454 | 1.35% | 4,972,873 | 4,918,146 | 1.10% |
| Mixed short | 25,356,224 | 25,238,718 | 0.46% | 23,500,747 | 23,443,272 | 0.24% |
| Mixed long | 9,316,330 | 9,255,634 | 0.65% | 9,075,529 | 9,030,163 | 0.50% |

Linked `drawing` text decreased by 64 bytes in both builds. No change
in data, BSS or per-renderer memory. Omitting the downward correction
failed the [compiled check](span_cases.cpp) at a batch boundary.

## Replaying display control

[display-word](../display-word.patch) uses the former address and
padding in a journal entry to hold the bits of DISPCNT that survive
a write. This includes the mask for engine B. The renderer does one
read, mask, OR and store. Replaying a complete snapshot of the guest
register would corrupt later writes to other bytes after a journal
overflow, a VCOUNT jump or a save with unequal guest and render values.
The [196 ordering cases](README.md#cross-the-end-of-deferred-2d-work)
check the guest and render words independently.

A VRAM remap can inspect the render word during replay. In both
switch positions the accessor and replay use relaxed atomic word
operations. No other field is published through that word. The
journal retains the same release and acquire operations. The
`test_gpu` stress case exercises this reader during writes.

These are the 64 batches in [display_cost](display_cost.cpp), 24,576
journaled writes and their replay. Both sides use the same combined
trial with one switch changed. Each PGO build used its own 150-output
training run. The last row measures drawing screens, where writes
take little of the total.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mixed widths | 3,529,472 | 2,807,402 | 20.46% | 3,588,316 | 3,047,161 | 15.08% |
| 8-bit | 3,341,335 | 2,768,774 | 17.14% | 3,561,113 | 2,980,351 | 16.31% |
| 16-bit | 3,503,769 | 2,862,004 | 18.32% | 3,618,570 | 3,061,876 | 15.38% |
| 32-bit | 3,320,365 | 2,779,353 | 16.29% | 3,429,561 | 2,995,997 | 12.64% |
| 12 screen pairs | 56,911,663 | 56,539,909 | 0.65% | 57,322,878 | 57,338,202 | −0.03% |

Journal entries remain 12 bytes. No new allocation, BSS or writable
data. Linked `drawing` text changed −4,200 / +3,936 bytes. Flipping
bit 8 at replay changed the mixed write hash from `ba69e74b60d7f1ad`
to `eeb214573523a9ad`.

## Choosing both layers for effects

[dual-select](../dual-select.patch) orders at most four backgrounds
and four sprite priorities from back to front. Equal priorities
keep BG3 through BG0 followed by OBJ. The NEON kernel holds the
winning colors and table IDs in registers across all layers for
16 pixels at a time. Only a layer that wins the window, priority
and transparency tests pushes the old top into second place. The
second layer starts absent. The top starts at the backdrop. The
existing flat and fade paths still select only the top layer.

The comparison follows [backdrop-3d](#a-single-layer-over-the-backdrop)
in a separate 2D build. The two PGO builds each trained on 94
outputs. Both predate the protection for an unfetched split row.

| Screen pairs | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 19,953,345 | 18,887,170 | 5.34% | 20,547,696 | 19,315,151 | 6.00% |
| 8 | 39,723,387 | 37,591,461 | 5.37% | 40,932,038 | 38,480,713 | 5.99% |
| 12 | 59,527,155 | 56,322,362 | 5.38% | 61,351,743 | 57,668,259 | 6.00% |

No new layer buffers, writable data or BSS. Linked `drawing` text
changed −1,960 / −1,672 bytes. The existing list of eight descriptors
takes 192 bytes on AArch64. In the linked binaries the unwind data
give stack frames of 880 / 688 bytes for `select_in_order` and
320 / 304 for the previous `select_top_only`. These are individual
frames, not peak thread usage.

The kernel test compares both layers and both ID arrays against
repeated scalar selections on 600 random lines of zero to eight
layers, alternating windows on and off. Giving the second layer
the incoming ID instead of the previous top ID failed the pixel
comparison in `test_gpu`.

## Packed reads of compressed maps

[packed5](../packed5.patch) preserves the original 32-bit decoded
words, key, validity checks and eviction budget. AArch64 workers
can also read RGB555 and a one-bit alpha from a second view.
Compressed alpha can only be 0 or 31. Palette bit 15 remains in
the original words. The new sampler takes only the low 15 bits for
color. Each four-row strip is stored by column, so 8 × 4 texels
fit in 64 bytes. Wrap, flip and clamp each axis before forming the
address.

This trial uses the block decoder, row reads and transparency
grid. Each profiled build trained on 150 outputs.
[texture_cost](texture_cost.cpp) uses format 5 here. Compare the
mean of one first use and three reuses. Creating the additional
view can **cost time in the first picture**. With profiles the
savings on one more short picture or two more long pictures cover
that first-use cost for this workload. Check cache turnover before
extrapolating to a game.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First short | 24,268,471 | 23,766,123 | 2.07% | 21,876,259 | 22,014,014 | −0.63% |
| First long | 16,834,207 | 17,071,586 | −1.41% | 15,081,386 | 15,780,290 | −4.63% |
| Reuse short | 16,066,653 | 14,669,907 | 8.69% | 15,294,471 | 14,195,113 | 7.19% |
| Reuse long | 8,490,338 | 7,807,574 | 8.04% | 8,348,743 | 7,788,625 | 6.71% |
| Mean short | 18,117,107 | 16,943,961 | 6.48% | 16,939,918 | 16,149,838 | 4.66% |
| Mean long | 10,576,306 | 10,123,577 | 4.28% | 10,031,904 | 9,786,541 | 2.45% |

Each entry grows from 184 to 192 bytes on AArch64. The cache
object stays at 96. The additional images cost two bytes per
texel, with an independent 1 MiB cap per cache excluding allocator
overhead. Skip maps smaller than 1,024 texels. If the allocation
fails or would exceed the cap, sample the existing words.
Redecoding refreshes the view. The linked packed sampler frame
is 2,176 bytes with and without profiles. The corresponding
`gatherN_impl<5,0,0>` frame was 256 / 320 bytes. These sizes
exclude callees. Linked `texture_cost` text changed +15,469 /
+13,469 bytes. Data grew by 16 bytes in each. BSS was unchanged.

Repeating the third row in place of the fourth failed the color
and alpha comparison in [texture_cases](texture_cases.cpp). The
[existing wrap case](README.md#check-compressed-textures) is why
entries and even apparently redundant keys must survive the
change.

## Transparency while reading selectors

[tex5-holes](../tex5-holes.patch) takes advantage of the selector
encoding. Only selector 3 in modes 0 and 1 makes a transparent
dot. AND the selector word with a copy shifted right by one.
Check the even bits. For power-of-two dimensions of at least 32, a 4 × 4
block belongs to just one cell of the 8 × 8 grid. Set that bit if
needed. On smaller maps or with the block decoder disabled the
existing full scan still sets the grid.

The comparison switches this calculation in a combined trial with
the optional compressed sampling view. Each PGO build trained on
its own 150 outputs. The window includes both decoding and
drawing. The scan runs only when an entry needs decoding. The mean
gives equal weight to the first picture and each of three reuses.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First short | 28,355,078 | 23,766,123 | 16.18% | 23,844,708 | 22,014,014 | 7.68% |
| First long | 21,655,596 | 17,071,586 | 21.17% | 17,560,644 | 15,780,290 | 10.14% |
| Reuse short | 14,675,882 | 14,669,907 | 0.04% | 14,217,449 | 14,195,113 | 0.16% |
| Reuse long | 7,810,194 | 7,807,574 | 0.03% | 7,765,316 | 7,788,625 | −0.30% |
| Mean short | 18,095,681 | 16,943,961 | 6.36% | 16,624,264 | 16,149,838 | 2.85% |
| Mean long | 11,271,545 | 10,123,577 | 10.18% | 10,214,148 | 9,786,541 | 4.19% |

Linked `texture_cost` text changed +4,432 / +8,160 bytes. Data and
BSS were unchanged. The 64-bit grid already lives in each cache
entry. Its running value and two shift counts are local to the
decode. Its stack frame stayed at 272 bytes plain and grew from
304 to 320 with profiles. Flipping bit zero failed the grid check in
[texture_cases](texture_cases.cpp).

## Looking up a full row in registers

[tex5-table](../tex5-table.patch) uses the four colors prepared by
[tex5-block](#one-palette-per-compressed-block). Keep all 16 bytes
in one register. Shift the selector byte to put the four indices
in bits 2–3 of separate groups of lanes. Insert byte numbers 0–3,
then use one NEON table lookup to write a complete row. A block
takes four lookups. All bits, including the unused palette bit,
reach the regular decoder output. The shortcut also requires
`tex5-rows`.

The two builds start from the same trial with the compressed
sampling view and transparency grid enabled. Each profiled build
trained on 150 outputs. These are cycles for drawing one picture
with format 5. The mean weights the first picture once and the
three reuses once each.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First short | 23,766,123 | 22,862,711 | 3.80% | 22,014,014 | 21,314,818 | 3.18% |
| First long | 17,071,586 | 16,194,846 | 5.14% | 15,780,290 | 15,051,911 | 4.62% |
| Reuse short | 14,669,907 | 14,638,389 | 0.21% | 14,195,113 | 14,193,331 | 0.01% |
| Reuse long | 7,807,574 | 7,803,174 | 0.06% | 7,788,625 | 7,763,885 | 0.32% |
| Mean short | 16,943,961 | 16,694,470 | 1.47% | 16,149,838 | 15,973,703 | 1.09% |
| Mean long | 10,123,577 | 9,901,092 | 2.20% | 9,786,541 | 9,585,892 | 2.05% |

Linked `texture_cost` text changed −8,656 / +88 bytes. Data and
BSS were unchanged. No per-entry allocation or new grid. The
decoder frame changed from 272 to 192 bytes plain and 320 to 304
profiled. Forcing every index to color zero must fail the
decoded-word comparison in [texture_cases](texture_cases.cpp).

## Starting vertex reads earlier

[early-rgb](../early-rgb.patch) starts the three or four vertex
color loads in [shade-vertices](../shade-vertices.patch) before
the independent material and texture work. Two empty assembly
statements constrain the order seen by GCC. They issue no
prefetch, barrier or wait. Other vertex counts keep the original
order. The first three or four vertices come from the same
immutable drawing list.

The control and change use the same combined trial, each with its
own 150-output training run for the PGO columns. The main cost is
the sum of the three [worker
replays](README.md#count-the-three-workers), pictures 2–4. The
caller plus the most expensive worker is calculated per picture.
Mixed uses pictures 2–9 inline.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Workers short | 10,025,177 | 9,609,953 | 4.14% | 10,053,495 | 9,630,034 | 4.21% |
| Workers long | 5,354,459 | 5,245,991 | 2.03% | 5,342,339 | 5,236,541 | 1.98% |
| Caller + busiest short | 4,370,873 | 4,216,927 | 3.52% | 4,374,562 | 4,216,668 | 3.61% |
| Caller + busiest long | 2,268,120 | 2,228,178 | 1.76% | 2,251,197 | 2,212,485 | 1.72% |
| Inline short | 8,940,584 | 8,941,931 | −0.02% | 8,727,997 | 8,530,954 | 2.26% |
| Inline long | 4,841,998 | 4,841,025 | 0.02% | 4,794,277 | 4,733,401 | 1.27% |
| Mixed short | 25,260,883 | 25,172,188 | 0.35% | 23,461,543 | 23,307,021 | 0.66% |
| Mixed long | 9,248,033 | 9,256,730 | −0.09% | 9,033,878 | 9,005,428 | 0.31% |

On pictures 5–12 all eight sums fell for both shapes in both
builds. Mean savings were 4.17% and 2.04% plain, 4.30% and 1.94%
with profiles. Inline results depend on the link. Check the
compiler's scheduling again after changing the profile or
toolchain.

Linked `workers` text changed +248 / −4,472 bytes. Data and BSS
were unchanged. Four live vectors take 64 bytes in registers. The
linked `setup_shade` frame grew from 80 to 160 bytes plain and
stayed at 80 with profiles. There is no new buffer. The
[fault](faults.py) supplies the first vertex color to the other
three comparisons too.

## Equal W after a hidden prefix

[level-spans](../level-spans.patch) admits more equal-W rows to
[span-runs](../span-runs.patch). The linear case (low seven bits
of W all zero) keeps its original path. For other equal, positive
values of W, the old numerator and denominator share a factor of
W. The integer step is floor(2²⁴ / width). Multiply the position
by this step **after truncation** and divide by 65,536 in the
existing quotient loop. Each live product is below 2²⁴ and
converts to float exactly. Starting with a nonzero position still
produces the same sequence. The [test](span_cases.cpp) caught a
one-unit step error at width 18 after nine hidden dots.

An [earlier inline
screen](RESULTS.md#where-extending-the-fast-path-cost-more) lost
on the two calibrated shapes. Here the comparison includes the
three worker replays in both linked builds and uses the signed
remainder correction. Each comparison changes only this switch.
Each PGO build trained on 150 outputs. The direct span test in a
separate screen advanced from 218,482 to 254,758 rows out of
342,284, with the same 61,645 hidden rows.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Workers short | 10,025,177 | 9,930,879 | 0.94% | 10,053,495 | 9,938,558 | 1.14% |
| Workers long | 5,354,459 | 5,313,375 | 0.77% | 5,342,339 | 5,308,775 | 0.63% |
| Caller + busiest short | 4,370,873 | 4,334,342 | 0.84% | 4,374,562 | 4,331,998 | 0.97% |
| Caller + busiest long | 2,268,120 | 2,251,895 | 0.72% | 2,251,197 | 2,237,928 | 0.59% |
| Inline short | 8,940,584 | 8,923,015 | 0.20% | 8,727,997 | 8,734,434 | −0.07% |
| Inline long | 4,841,998 | 4,857,175 | −0.31% | 4,794,277 | 4,787,878 | 0.13% |
| Mixed short | 25,260,883 | 25,186,324 | 0.30% | 23,461,543 | 23,365,298 | 0.41% |
| Mixed long | 9,248,033 | 9,226,132 | 0.24% | 9,033,878 | 9,007,185 | 0.30% |

On pictures 5–12 all eight sums fell for both shapes in both
builds. Mean savings were 0.91% and 0.80% plain, 1.14% and 0.62%
with profiles. The inline measurements are mixed, including a
small loss on the short list with profiles. Linked `workers` text
changed +4,304 / −44 bytes. Data and BSS were unchanged. The
linked `render_band` frame stayed at 368 bytes plain and grew from
512 to 528 with profiles. No new renderer storage.

## Triangle and quad fields in two cache lines

[polygon-pairs](../polygon-pairs.patch) puts material, flags,
bounds, ordering key and vertex count before the indices and the
ten Z and W values. The fourth W ends at byte 128. The coordinator
gets material and bounds in its first line. Workers can read the
vertices and all four depths and weights without touching the
third. The prefetch can still request that third line. Keep the
contiguous ranges used by list comparison, including the five
adjacent flags and the range from vtop through sort_key. W
buffering is compared separately. The public version puts both
declarations in their own header and checks all three byte ranges
at compile time. This keeps the existing command log inline
functions at their original source positions for GCC. In a
separate non-LTO check, GPU, geometry and renderer objects matched
the measured layout version byte for byte in both switch
positions.

The [layout screen](RESULTS.md#polygon-and-vertex-alignment) led
to this separate trial with GCC 14.4, LTO and 150 training outputs
per profiled build. The last rows add the independently measured
mean geometry replay, submission and three worker counts. This
estimates processor work, even if some phases run at the same
time. Geometry alone gets slower.

| Window | Plain off | Plain on | Saved | PGO off | PGO on | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Geometry short | 2,474,337 | 2,503,721 | −1.19% | 2,413,433 | 2,424,052 | −0.44% |
| Geometry long | 871,798 | 881,873 | −1.16% | 845,194 | 849,785 | −0.54% |
| Submit short | 686,049 | 552,660 | 19.44% | 679,220 | 544,773 | 19.79% |
| Submit long | 278,080 | 235,261 | 15.40% | 271,829 | 228,189 | 16.05% |
| Workers short | 10,025,177 | 9,633,020 | 3.91% | 10,053,495 | 9,734,652 | 3.17% |
| Workers long | 5,354,459 | 5,235,423 | 2.22% | 5,342,339 | 5,250,776 | 1.71% |
| Caller + busiest short | 4,370,873 | 4,097,880 | 6.25% | 4,374,562 | 4,126,855 | 5.66% |
| Caller + busiest long | 2,268,120 | 2,179,853 | 3.89% | 2,251,197 | 2,174,476 | 3.41% |
| All three phases short | 13,185,563 | 12,689,400 | 3.76% | 13,146,148 | 12,703,477 | 3.37% |
| All three phases long | 6,504,337 | 6,352,557 | 2.33% | 6,459,362 | 6,328,750 | 2.02% |

On pictures 5–12 all eight worker sums fell for both shapes in both
builds. Mean savings were 3.88% and 2.20% plain, 3.16% and 1.69%
with profiles. One polygon now occupies 192 bytes instead of 156.
The four banks of 2,048 slots cost 1,572,864 bytes, up 294,912
bytes (288 KiB) per machine, excluding allocator overhead. The
layout applies only on AArch64. Linked `workers` text changed
+5,782 / +574 bytes. Data changed +16 / +16 bytes. BSS did not
change.

The [saved list test](README.md#compare-saved-geometry) matched
all 4,625,522 bytes from the original control with one and four
host cores. Changing the first W in a restored list failed the
round trip. The separate drawing [fault](faults.py) covers use of
the fields.
