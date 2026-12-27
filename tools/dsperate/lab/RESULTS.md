# DSperate drawing costs

These are Cortex-A53 **estimates** for generated scenes. They measure the
work of drawing a picture. The three threads can overlap with each other,
the game and the 2D engines. Only a handheld can measure the elapsed time,
whether a scanline was late or when a button press reached the screen.

## Control

The [lab instructions](README.md) reproduce the tests. The control is
6e87946d with save-writer and the [series](../series) through state-arrays,
including small-polygons. The cross compiler here was AArch64 GCC 14.2.0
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
| render_band | 3,955,488 | 1,098,161 |
| resolve_batch_vec | 2,993,332 | 1,322,305 |
| stage_line | 2,025,024 | 770,877 |
| span_stage | 1,498,987 | 711,178 |
| setup_shade | 1,144,432 | 377,986 |
| span_attrs | 1,093,582 | 598,616 |
| gatherN_impl | 1,085,518 | 1,014,945 |
| flush_batch | 954,867 | 596,425 |
| setup_left_edge + setup_right_edge | 704,491 | 191,569 |
| refresh_edge_state | 222,107 | 56,564 |
| **All functions** | **16,936,074** | **7,317,240** |

The band walk and the two line stages account for 44.2% on short spans
and 35.3% on long spans. Texture reads are almost the same absolute cost
on both. They account for 6.4% and 13.9% respectively.

Pictures 2–4 average 8,619.3 lines and 73,408.3 dots short, 2,014
lines and 68,556.7 dots long. Subtract picture 1's census from the
four-picture census to get the totals. Fitting the same two terms
as the handheld estimate to the plain control gives **1,371 cycles per
line plus 68.7 per dot**. This is only a way to describe the difference
between these workloads. Polygon setup, visibility and fixed frame
costs are folded into both coefficients.

### With a compiler profile

On the same GCC 14.2.0 control, training on other generated pictures
reduced the mean cost by 6.5% short and 2.4% long. The fit became
**1,232 cycles per line plus 70.1 per dot**. The table again shows
picture 2 alone. The linked binary has no separate `setup_shade`
symbol. The share attributed to `flush_batch` grew while that for
`gatherN_impl` fell. Read the two together when pricing texture work.

| Function | Short cycles | Long cycles |
| --- | ---: | ---: |
| render_band | 5,196,593 | 1,524,279 |
| resolve_batch_vec | 2,392,641 | 1,159,103 |
| flush_batch | 1,938,909 | 1,410,271 |
| stage_line | 1,896,435 | 753,692 |
| span_stage | 1,336,021 | 664,564 |
| span_attrs | 964,426 | 557,520 |
| setup_left_edge + setup_right_edge | 924,224 | 247,431 |
| render | 535,054 | 180,322 |
| gatherN_impl | 238,866 | 327,841 |
| final_pass | 174,932 | 201,501 |
| build_edges | 163,905 | 56,077 |
| **All functions** | **15,840,983** | **7,121,127** |

## Changes in series order

Rebuild with the listed C++ definition to disable a change. Compare
like builds. Code sizes are particularly sensitive to inlining and
alignment. The memory notes distinguish storage per renderer or thread
from instructions and read-only data.

### Software raster

Counts below are **mean cycles per picture** for the same three pictures
(2, 3 and 4, measured separately). Fwd draws the same eight bins on a
single renderer. The previous row in each build is the before count.
Use the same virtual address reservation and the same executable name
in QEMU for both sides. Each PGO version trains independently on the
same generated scenes. Both builds have to improve for a change to stay.
Δ text is the change in bytes from GNU size on the linked AArch64
`drawing`, including read-only data. It varies with link order.
Mutable memory is additional to that figure.

| Plain build through | Short | Long | Fwd short | Fwd long | Δ text | Mutable memory |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| state-arrays | 16,859,186 | 7,470,233 | 17,369,171 | 7,578,260 | — | — |
| edge-cache | 16,500,978 | 7,331,527 | 16,992,166 | 7,435,497 | −4,104 | 0 |

| Independently profiled through | Short | Long | Fwd short | Fwd long | Δ text | Mutable memory |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| state-arrays | 15,766,354 | 7,287,353 | 16,231,533 | 7,387,221 | — | — |
| edge-cache | 15,466,566 | 7,174,239 | 15,915,595 | 7,272,672 | −11,424 | 0 |

* `DS_NO_EDGE_CACHE` restores the two-sided refresh every time either
  edge crosses a vertex. Otherwise only the changed edge reloads its
  endpoints. The two tests needing both edges run in the fill decision.
  A flat polygon still initializes both dummy edges together. The
  profiled fit falls to 1,205 cycles per line plus 69.3 per dot. The
  two builds collected 101 profile files apiece. All 94 lines of training
  output matched. See [train.sh](train.sh) for seeds and workloads.

## Fault checks

Each change below was made only to a temporary test build. Compare
`render3d_scenes 1 5` with the original redraw. The first unmodified
picture is `5e0edf50c8466137`.

| Patch | Planted fault | Pictures changed out of 30 | First changed picture |
| --- | --- | ---: | --- |
| edge-cache | Use current Z for the next left endpoint | 25 | 0, `42435c4835502cfb` |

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
