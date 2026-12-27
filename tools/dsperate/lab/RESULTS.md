# DSperate drawing costs

These are Cortex-A53 **estimates** for generated scenes. They measure the
work of drawing a picture. The three threads can overlap with each other,
the game and the 2D engines. Only a handheld can measure the elapsed time,
whether a scanline was late or when a button press reached the screen.

## Control

The [lab instructions](README.md) reproduce the tests. The control is
6e87946d with save-writer and the [series](../series) through state-arrays,
including small-polygons. The cross compiler here was AArch64 GCC 14.2.0
at `-O3 -mcpu=cortex-a53`, without a profile. The [cycle
model](../../a53/README.md) ran in QEMU 10.1.0. Only the caller is counted.
The picture before each measurement establishes ordinary texture and
geometry state. The model starts each marked region with cold caches.

These counts come from `raster_cost 2 short` and `raster_cost 2 long`
with link-time optimization, using `--families 16`. Each column covers
one complete raster from texture setup to output. Template variants share
a row. Inlined code belongs to its caller, notably the edge walk in
`render_band`. A compiler can move that work between rows.

| Function | Short cycles | Long cycles |
| --- | ---: | ---: |
| render_band | 3,908,391 | 1,076,386 |
| resolve_batch_vec | 2,943,064 | 1,302,104 |
| stage_line | 2,068,383 | 803,968 |
| span_stage | 1,364,417 | 670,683 |
| setup_shade | 1,095,530 | 366,906 |
| gatherN_impl | 1,087,938 | 1,020,044 |
| span_attrs | 1,014,402 | 568,382 |
| flush_batch | 968,208 | 602,540 |
| setup_left_edge + setup_right_edge | 700,646 | 195,744 |
| refresh_edge_state | 236,712 | 62,231 |
| **All functions** | **16,627,087** | **7,247,852** |

The band walk and the two line stages account for 44.2% on short spans
and 35.2% on long spans. Texture reads are almost the same absolute cost
on both. They account for 6.5% and 14.1% respectively.

## Changes in series order

Rebuild with the listed C++ definition to disable a change. Compare
like builds. Code sizes are particularly sensitive to inlining and
alignment. The memory notes distinguish storage per renderer or thread
from instructions and read-only data.

### Software raster

Counts below are **mean cycles per picture** for the same three pictures
(2, 3 and 4, measured separately). Fwd draws the same eight bins on a
single renderer. The previous row is the before count for each change.
Δ text is the change in bytes from GNU size on the linked AArch64
`raster_cost`, including read-only data. It varies with link order.
Mutable memory is additional to that figure.

| Through | Short | Long | Fwd short | Fwd long | Δ text | Mutable memory |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| state-arrays | 16,503,298 | 7,380,741 | 17,025,583 | 7,458,742 | — | — |
| edge-cache | 16,289,167 | 7,288,195 | 16,769,366 | 7,403,154 | +2,280 | 0 |

* `DS_NO_EDGE_CACHE` restores the two-sided refresh every time either
  edge crosses a vertex. Otherwise only the changed edge reloads its
  endpoints. The two tests needing both edges run in the fill decision.
  A flat polygon still initializes both dummy edges together.

## Tried and dropped

* Deferring all AArch64 perspective factors until after the depth test
  seemed to help a non-LTO build. By itself on top of edge-cache with
  LTO it increased the three-picture means from 16,289,167 to 16,434,474
  short and from 7,288,195 to 7,335,094 long. Both binned means rose too.
  These exploratory runs used ordinary QEMU placement. The extra branch
  and the separate call for visible attributes were still there.
* Two bytes per polygon for the top and distance from the bottom let
  workers test eight intervals at a time. In a preliminary non-LTO run
  this visited every interval every six lines, even for the shortest
  polygons. The whole-frame counts went from 17.45M to 17.66M short.
  Combining adjacent six-line masks to accommodate arbitrary bins also
  put the short picture above 17.65M. Repeating a test this way would
  need to save more than a scan and a sort.
