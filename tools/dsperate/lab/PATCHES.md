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
