# Software expansion into the GLES vertex buffer

The [upload comparison](STREAMS.md#how-much-reached-the-mapping-across-all-inputs)
found that the small draws and texture tests used mappings, yet
**zero** vertex bytes came directly from the decoder. These inputs
ask the PSP to draw rectangles. PPSSPP decodes two corners, runs
the software transform and expands them into four vertices and
six indices. On GLES the final `DrawEngineGLES::Flush` copies the
expanded vertices into the push buffer. A change to the ARM64
skinning loop cannot remove that copy.

## Exercise both index paths and buffer growth

The [optional input](loads/sprites.h) alternates indexed and sequential
batches of 1,024 textured rectangles. Each batch includes all four
directions of the diagonal, half-pixel positions and a different color
on the two corners. The filter and scissor change between draws. It
uses the [usual 16 pictures](loads/load.c) with a clear before each
set of draws. Keep the default ten inputs unchanged.

Use the [pinned SDK](README.md#inputs) and the
[prepared control](README.md#build-the-control) with `--egl --layout
--vertices --probe --work --bytes`. Run once per renderer beside
`count.so`. Keep this ELF and both output directories separate.

```sh
"$lab/loads/build.sh" sprites --sprites
python3 -B "$lab/run.py" --loads sprites --only sprites --graphics gles \
    --binary control-build/PPSSPPHeadless --plugin count.so --out sprites-gl
python3 -B "$lab/run.py" --loads sprites --only sprites --graphics software \
    --binary control-build/PPSSPPHeadless --plugin count.so --out sprites-sw
```

The GLES counters recorded the expected 152 through-mode submissions
including 16 clears and 136 calls to `ProjectClipAndExpand`. The
[reader](run.py) checks each picture. Moving the larger batch count
to picture 1 with the same overall count failed the host test.

| Pictures | Batches per picture | Expanded vertices per picture | Vertex bytes per picture | Index bytes per picture |
|---|---:|---:|---:|---:|
| 1 | 8 | 32,768 | 1,310,720 | 98,304 |
| 2–11, 13–16 | 8 | 32,768 | 1,310,720 | 98,304 |
| 12 | 16 | 65,536 | 2,621,440 | 196,608 |

Picture 12 exceeds the original 2 MiB vertex buffer. Each draw fits
on its own. This tests changing the destination during the picture.
The PSP input used SHA-256
`1b6b18fcd83c27c6b03311d5c033d2496ba1fb470a262feec17a6b20fb9aa131`.

## Control counts

The table gives emulation-thread instructions and host times in
milliseconds, **mean / slowest (picture)** over three timing runs.
Other jobs ran on the same host. CPU excludes the softpipe thread.
Wall time includes waiting for rendering and scheduling, which
dominated the GLES intervals. The slowest wall interval and highest
work count can belong to different pictures.

| Renderer | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| GLES | 1 | 5,758,135 | 5,758,135 (#1) | 118.52 / 129.80 (#1) | 167.37 / 178.89 (#1) |
| GLES | 2–16 | 3,244,165 | 5,862,189 (#12) | 17.05 / 60.81 (#12) | 8,778.36 / 19,082.21 (#4) |
| Software | 1 | 14,421,800 | 14,421,800 (#1) | 133.14 / 178.02 (#1) | 326.91 / 414.27 (#1) |
| Software | 2–16 | 26,653,674 | 57,153,207 (#12) | 113.84 / 222.45 (#5) | 234.85 / 504.56 (#12) |

The [independent reader](WINDOWS.md#checking-the-timing-builds)
matched 160 fields on each renderer and caught ten changes on
each. The 16 pictures and associated state cover 1,116,025,728
bytes per renderer. Check each against its own capture digest.

| Renderer | SHA-256 of captures |
|---|---|
| GLES | `2c21017d8ade21fff7d789229f945078ff40b69a451864cb012c920acb7cb9f6` |
| Software | `80301cd78bd6e058aa2cfd1e42ef025f0c061137c31bc8e4f49e8b5408045d34` |

## Check the expanded corners

Add `--vertices` to both test builds and leave out `--probe` and
`--work`. Run beside `count.so`.

```sh
"$lab/profile/compare-rectangles.sh" control-build candidate-build
```

The [native test](profile/rectangles.h) calls PPSSPP's actual
`RunSoftwareTransform`. It varies screen-space and projected input,
the axes of the diagonal, reversed pair order, UV and color presence,
filtering, border adjustments, snapping to a half pixel and palette
sampling. It also varies the initial contents of the two buffers
by filling them with different byte patterns. This makes copying
an unused attribute observable. Compare the output before drawing,
including vertices that the texture or scissor would hide.

There are 4,096 combinations, each with 2, 14 and 15 input corners.
An odd last corner must be ignored. Three more calls use 32,768
inputs. One produces all 65,536 vertices. Removing one vertex of
capacity or one index of capacity must reject the draw. Counters
cover the transform calls. The GLES push and the driver are outside
these counters.

* Groups 1–3 are screen-space draws in order of input size.
  Groups 4–6 use projection. There are 2,048 calls in each group.
  Group 7 contains all three capacity tests.
* The control produced 12,289 draws and two rejections, 294,912
  expanded vertices and 442,368 indices. The test counted 128
  snapped single rectangles in the selected orientation, 128 draws
  classified as pixel mapped and 352 with a locked palette byte.
* The 13,074,528 bytes of metadata, vertices and indices matched
  with and without the upload probes. SHA-256 was
  `0b202096d9806a379c06ec5ac55d63bbe4a1e3e1f73cbc669827ccfeb79cc433`.
  The [comparison](profile/compare-rectangles.sh) detected changes
  to the palette byte selection, one U coordinate and the first index.

The first attempt at writing the final corners used a local
`TransformedVertex` for each and assigned the whole structure.
All bytes matched, including on the [triangle test](README.md#exactness).
But on seven screen-space rectangles per draw the transform alone
went from 4,231,688 to 4,406,856 instructions and from 1,754,048
to 1,935,296 memory operations. The compiled loop stored the
temporary fields on the stack and loaded them back. That extra
work would absorb some of the gain from removing a push-buffer copy.

## Measure the expansion buffer

Use the [access probe](STREAMS.md#count-producer-reads-and-writes)
with `--expanded` on the [reader](streams.py). Keep `--access`,
`--streams` and `--routes` on both builds. This mode selects
`transformedExpanded_` as the second range tracked by the plugin,
leaving the push-buffer measurements intact. Without `--expanded`
the second range remains `decoded_`. The JSON field `scratch`
names the alternate range when used.

Run this comparison on `draws`, `textures` and `sprites` with a
control that copies and a candidate that emits the four final
vertices into the push buffer. Add `--mapped` to the reader when
the candidate also maps those buffers. The decoder still produces
two input corners in ordinary RAM. The `direct_mapped` figure
describes only decoder writes, so it stays zero for these rectangles.

The reader checks the marker from the GL producer, a complete
vertex payload, and no reads of mapped memory. For each chunk,
the control must store and read at least the submitted byte count
in expansion scratch. The candidate must do neither. Shortening
the control's scratch read or store count by one byte failed.
Injecting one extra load or store into an otherwise empty candidate
trace failed too.

On the first prototype, `draws` gave these producer access sizes.
The sum covers expansion scratch and push stores, excluding any
temporaries on the stack.

| Pictures | Push bytes used | Scratch read off → on | Scratch stored off → on | Push stored off → on | Sum off → on |
|---|---:|---:|---:|---:|---:|
| 1 | 81,920 | 110,592 → 0 | 114,688 → 0 | 106,496 → 81,920 | 331,776 → 81,920 |
| 2–16 | 1,310,720 | 1,769,472 → 0 | 1,835,008 → 0 | 1,703,936 → 1,310,720 | 5,308,416 → 1,310,720 |

Normal, forced failure and alternating map failures wrote 1,392,640,
zero and 655,360 bytes through mappings. All four trials including
the control matched the same 16 vertex and 16 index chunks and
the ten fields per picture. The [stack cost](#check-the-expanded-corners)
explains why removing scratch accesses alone cannot establish a
reduction in total processor work.

## Write the final corners once

The [`--rects` patch](patches/rects.patch) is off. Its two changes
work together because the destination can be write-only.

1. In GLES, reserve the output range before `RunSoftwareTransform`
   only for screen-space rectangles outside clear mode with a
   positive, even number `n` of corners. Require room for `2n`
   vertices and `4n` indices including the input. There is no
   projection or clipping to shrink the result on this path.
   Retain the returned buffer and offset for `DrawIndexed`. Use
   the usual index push. Other draws retain the usual staging
   decision. In particular, clear detection can turn a rectangle
   into a clear, and projection can discard pairs. The gate sees
   the count **after** index generation. Both indexed and sequential
   draws can arrive with an odd guest count. `IndexGenerator` drops
   that last corner, so the remaining pairs can go direct.
2. In the common expansion code compute both adjusted endpoints
   before emitting anything. Keep the sequence of border, nudge,
   half-pixel and rotation operations. Select the UVs of the two
   other corners from the adjusted endpoints. Carry over W and
   the bytes from the last texture coordinate through both colors
   from the second vertex. There is no read-modify-write of the
   destination. This also changes how staged rectangles are
   expanded, so the projected and odd-count cases matter.

Alone, the switch writes to PPSSPP's local push buffer. With
[`--mapped`](STREAMS.md#write-to-a-mapped-vertex-buffer) a successful
map lets the producer write to GL memory. New or failed mappings
retain the local buffer. Both switches leave the two input corners
in CPU memory. `--decode` is independent of this expansion.

The control and `--rects` matched all 13,074,528 bytes with the
[rectangle test](#check-the-expanded-corners), including both
capacity rejections, and detected all three faults. They also
matched all 9,060,538 bytes on 6,144 triangle draws. Counts from
the seven transform groups exclude buffer allocation, copying and
drawing. The memory column counts instructions that access memory.

| Group | Mode and input count | Instructions | Memory operations |
|---|---|---:|---:|
| 1 | Screen, 2 | 1,213,313 → 1,150,529 | 478,349 → 416,845 |
| 2 | Screen, 14 | 4,231,688 → 3,714,056 | 1,754,048 → 1,333,184 |
| 3 | Screen, 15 | 4,283,912 → 3,766,280 | 1,776,576 → 1,355,712 |
| 4 | Projected, 2 | 2,012,416 → 1,950,208 | 859,648 → 795,648 |
| 5 | Projected, 14 | 7,415,808 → 6,969,344 | 3,008,000 → 2,624,000 |
| 6 | Projected, 15 | 7,710,720 → 7,264,256 | 3,115,520 → 2,731,520 |
| 7 | Capacity | 8,264,126 → 7,465,413 | 2,973,959 → 2,388,229 |

The 12 selected native tests passed both with `--rects` alone and
with `--mapped` added. Each build matched the 13 RGBA images,
caught each planted alpha change and reproduced the existing
60/74 upstream result including the text of all 14 failures.

## What left the emulation thread

The [entry trace](COPIES.md#counting-calls-at-the-loaded-libc-entry)
measured `memcpy` calls for the expanded vertices of GLES draws
returning to `DrawEngineGLES::Flush`. Rebuild the candidate with
`--rects`. Count the vertex and index return sites separately.
All the vertex calls in the first three inputs disappeared.

| Input | Pictures | Calls off → on | Vertex bytes copied off → on | Instructions in libc off → on |
|---|---|---:|---:|---:|
| Draws | 1 | 512 → 0 | 81,920 → 0 | 15,360 → 0 |
| Draws | 2–16 | 8,192 → 0 | 1,310,720 → 0 | 245,760 → 0 |
| Textures | 1 | 256 → 0 | 40,960 → 0 | 7,680 → 0 |
| Textures | 2–16 | 3,840 → 0 | 614,400 → 0 | 115,200 → 0 |
| Sprites | 1 | 8 → 0 | 1,310,720 → 0 | 163,888 → 0 |
| Sprites | 2–16 | 128 → 0 | 20,971,520 → 0 | 2,622,208 → 0 |
| Geometry | 1 | 21 → 21 | 120,960 → 120,960 | 15,246 → 15,246 |
| Geometry | 2–16 | 315 → 315 | 1,785,600 → 1,785,600 | 225,170 → 225,170 |

The 136 index copies for sprites (1,671,168 bytes) remained.
The other 23 copies (906,752 bytes) from a different site on
`draws` stayed as well. Geometry uses triangles and exercises
a path that should keep its original vertex copy.

### Where the bytes went

For `--rects --mapped`, the three rectangle inputs wrote
**22,364,160 of 24,330,240 vertex bytes** into GL mappings. Each
output byte was written once. No push-buffer reads or writes past
the payload were observed. These are sizes of accesses in the
two tracked buffers. They exclude the input corners and stack.
The drivers can still have their own costs.

| Input | Pictures | Push bytes used | Mapped on | Scratch read off → on | Scratch stored off → on | Push stored off → on | Sum off → on |
|---|---|---:|---:|---:|---:|---:|---:|
| Draws | 1 | 81,920 | 81,920 | 110,592 → 0 | 114,688 → 0 | 106,496 → 81,920 | 331,776 → 81,920 |
| Draws | 2–16 | 1,310,720 | 1,310,720 | 1,769,472 → 0 | 1,835,008 → 0 | 1,703,936 → 1,310,720 | 5,308,416 → 1,310,720 |
| Textures | 1 | 40,960 | 40,960 | 55,296 → 0 | 57,344 → 0 | 53,248 → 40,960 | 165,888 → 40,960 |
| Textures | 2–16 | 614,400 | 614,400 | 829,440 → 0 | 860,160 → 0 | 798,720 → 614,400 | 2,488,320 → 614,400 |
| Sprites | 1 | 1,310,720 | 1,310,720 | 1,441,920 → 0 | 1,900,544 → 0 | 1,310,848 → 1,310,720 | 4,653,312 → 1,310,720 |
| Sprites | 2–16 | 20,971,520 | 19,005,440 | 23,070,720 → 0 | 30,408,704 → 0 | 20,973,568 → 20,971,520 | 74,452,992 → 20,971,520 |

On picture 12 of sprites the first 1,966,080 bytes went straight
to mapped memory and the next 655,360 went to local storage. The
larger replacement also used local storage for its first 1,310,720
bytes. With every second map failing, 10,485,760 of the 22,282,240
sprite bytes still used mappings. With all maps failing, all output
went into local storage, still without a copy from expansion scratch.

The three inputs plus geometry ran with mapping off, on, always
failing and alternating. For geometry, use the ordinary decoder
access trace without `--expanded`. On all 16 trials the 260 vertex
chunks, 256 index chunks and ten fields per picture matched.
The reader caught all 114 faults in payloads, routing, coverage,
mapping reads and expansion accesses. These include 18 new
rejections. On nine trials with direct expansion, adding one
push-buffer read or an extra four-byte store to the trace failed,
even when final bytes and coverage were unchanged. This also
checks local storage after a failed map.

## Mixing the direct and staged paths

Build the [boundary input](loads/limits.h) in its own directory.
Its SHA-256 was
`7656582d42589210ef3fa8368b64c8f98744f3c6b31d2a2ab4cf15907fac4c2c`
on two independent builds. Use the same control and checks as
for sprites, with `--only limits` and `--loads limits`.

```sh
"$lab/loads/build.sh" limits --limits
python3 -B "$lab/streams.py" --only limits --loads limits --control limits-gl \
    --binaries trace-off/PPSSPPHeadless trace-on/PPSSPPHeadless \
    --mapped --routes --access access.so --expanded --out limits-check
```

Each picture includes eight visible rectangles in fixed draws.
Two of them require projection. A third projected pair is outside
the visible range. A variable draw adds eight visible rectangles
on an ordinary picture and up to 16,385 on the four pictures below.
The counts include the fixed draws. Partial pairs are ignored.
The last two draws with 32,770 inputs exceed 65,536 **output**
vertices and must split. Each still fits in one PSP command.

| Picture | Variable corners | Input order | Vertex bytes | Mapped | Local |
|---|---:|---|---:|---:|---:|
| 1 | 16 | Sequential | 2,560 | 2,560 | 0 |
| 2–3, 5, 7, 9–10, 14–16 | 16 or 17 | Both | 2,560 | 2,560 | 0 |
| 4 | 32,768 | Indexed | 2,622,720 | 1,120 | 2,621,600 |
| 6, 13 | 16 or 17 | Both | 2,560 | 0 | 2,560 |
| 8 | 32,769 | Indexed | 2,622,720 | 2,622,720 | 0 |
| 11 | 32,770 | Sequential | 2,622,880 | 1,120 | 2,621,760 |
| 12 | 32,770 | Indexed | 2,622,880 | 2,622,880 | 0 |

On pictures 4 and 11 the slot grew from a 2 MiB allocation to
two allocations of 2 and 4 MiB. Pictures 8 and 12 used a single
6 MiB allocation. The first use of each replacement, on 6 and
13, needed local storage. [Driver replay](STREAMS.md#replay-growth-of-the-vertex-buffer)
accounts for this growth. The staged path expands **before**
allocating push space, so the scratch accesses can appear in the
previous chunk of the same picture. Compare per picture, including
the matching repeated expansion on either side of a rollover.

| Pictures | Vertex bytes | Mapped on | Scratch read off → on | Scratch stored off → on | Push stored off → on |
|---|---:|---:|---:|---:|---:|
| 1 | 2,560 | 2,560 | 2,848 → 336 | 3,600 → 320 | 2,704 → 2,576 |
| 2–16 | 10,519,360 | 5,270,880 | 11,047,824 → 5,040 | 14,727,344 → 4,800 | 10,521,616 → 10,519,600 |

The direct path left just 320 bytes in expansion scratch per
picture, for the two projected rectangles. Their copy read 336
bytes including overlap. There were no push-buffer reads. All
four mapping trials matched 72 vertex and 64 index chunks,
789,144 index bytes per run and the ten picture fields. The
checks caught 34 faults. Moving scratch bytes between pictures
could pass the minimum-length check alone. The reader now also
checks repeated expansions with the same output length. Shifting
one byte of scratch reads, scratch writes or output, or one
rectangle's indices, between pictures 11 and 12 failed even
when the totals were unchanged.

## Cost of the single switch

The [paired measurements](PAIRED.md#expanding-rectangles)
repeat the comparison without source probes, including the
cost of adding mapping after direct expansion.

Build both versions with `--egl --layout --vertices --probe --work
--bytes`. Add only `--rects` to the second. Use `run.py` with
the corresponding input directory and `--only` selector. Verify
with `compare.py` and [audit the builds without
probes](WINDOWS.md#checking-the-timing-builds). For these five
GLES and two software-rendered cases, [proof.py](proof.py) with
`--expect 5 7` confirmed all **7,812,176,512 bytes on 112 pictures**
and 140 independent one-bit rejections. This includes the full
memory, 58,490,880 bytes of pictures and 680,960 bytes of stereo
mix. The two renderers each have their own control.

Arrows are off → on. Project counts are sums for
`ProjectClipAndExpand`. Mean and peak counts cover the entire
emulation thread, including the work around that scope. CPU
columns are host milliseconds, mean / worst (picture), over
three runs per build without the instruction plugin. Other tests
ran concurrently. The softpipe thread is excluded.

### GLES

| Input | Pictures | Project instructions | Project memory ops | Mean emulation instructions | Peak emulation instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|---:|---:|
| Draws | 1 | 135,168 → 119,808 | 58,368 → 47,104 | 5,680,618 → 5,658,064 | 5,680,618 (#1) → 5,658,064 (#1) | 139.75 / 186.88 (#1) | 121.44 / 156.59 (#1) |
| Draws | 2–16 | 2,162,688 → 1,916,928 | 933,888 → 753,664 | 3,403,499 → 3,379,486 | 6,168,529 (#12) → 6,123,253 (#12) | 17.54 / 83.22 (#12) | 15.74 / 33.13 (#9) |
| Textures | 1 | 67,584 → 59,904 | 29,184 → 23,552 | 14,227,510 → 14,216,468 | 14,227,510 (#1) → 14,216,468 (#1) | 100.18 / 117.12 (#1) | 165.10 / 215.13 (#1) |
| Textures | 2–16 | 1,013,760 → 898,560 | 437,760 → 353,280 | 12,552,090 → 12,541,564 | 13,358,286 (#16) → 13,350,765 (#16) | 30.81 / 57.86 (#2) | 51.18 / 122.80 (#8) |
| Geometry | 1 | 71,727 → 71,727 | 19,368 → 19,368 | 4,994,571 → 4,994,844 | 4,994,571 (#1) → 4,994,844 (#1) | 84.92 / 98.94 (#1) | 129.06 / 136.68 (#1) |
| Geometry | 2–16 | 1,069,689 → 1,069,689 | 288,600 → 288,600 | 1,285,577 → 1,285,824 | 2,356,025 (#2) → 2,356,048 (#2) | 18.23 / 42.61 (#2) | 25.20 / 73.52 (#6) |
| Sprites | 1 | 1,004,672 → 750,720 | 541,072 → 328,096 | 5,758,135 → 5,340,398 | 5,758,135 (#1) → 5,340,398 (#1) | 118.52 / 129.80 (#1) | 120.96 / 152.71 (#1) |
| Sprites | 2–16 | 16,074,752 → 12,011,520 | 8,657,152 → 5,249,536 | 3,244,165 → 2,798,592 | 5,862,189 (#12) → 5,026,450 (#12) | 17.05 / 60.81 (#12) | 14.26 / 69.37 (#2) |
| Limits | 1 | 2,828 → 2,338 | 1,328 → 942 | 3,226,990 → 3,226,235 | 3,226,990 (#1) → 3,226,235 (#1) | 123.51 / 128.72 (#1) | 118.37 / 121.30 (#1) |
| Limits | 2–16 | 7,903,428 → 5,930,898 | 4,212,404 → 2,634,474 | 1,538,969 → 1,319,841 | 5,208,195 (#4) → 4,388,580 (#4) | 14.87 / 90.89 (#4) | 9.57 / 62.93 (#4) |

On the larger sprite batches the average count fell **13.7%**
after picture 1. The total saving there was 6,683,601 instructions,
including 4,063,232 from projection and expansion. The peak count
on #12 fell by 835,739. The slowest CPU sample still increased.
Texture draws saved only 157,901 instructions in total after
picture 1, and their CPU times increased. The triangle control
added 3,698 instructions with identical projection counts.

### Software renderer

| Input | Pictures | Project instructions | Project memory ops | Mean emulation instructions | Peak emulation instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|---:|---:|
| Sprites | 1 | 0 → 0 | 0 → 0 | 14,421,800 → 38,983,412 | 14,421,800 (#1) → 38,983,412 (#1) | 133.14 / 178.02 (#1) | 124.45 / 157.98 (#1) |
| Sprites | 2–16 | 0 → 0 | 0 → 0 | 26,653,674 → 21,497,803 | 57,153,207 (#12) → 33,271,095 (#12) | 113.84 / 222.45 (#5) | 94.24 / 183.45 (#12) |
| Limits | 1 | 0 → 0 | 0 → 0 | 2,041,644 → 3,381,410 | 2,041,644 (#1) → 3,381,410 (#1) | 61.99 / 72.75 (#1) | 66.24 / 87.10 (#1) |
| Limits | 2–16 | 0 → 0 | 0 → 0 | 4,550,073 → 4,601,757 | 15,689,906 (#11) → 15,653,457 (#4) | 17.54 / 94.29 (#4) | 27.88 / 241.75 (#11) |

There were no calls to the modified functions on this renderer.
Both first pictures had higher emulation-thread counts. See
[how tiles move between threads](COUNTS.md#why-the-software-renderer-varies-between-runs)
before attributing any change here to the switch.

### Remaining checks on hardware

Count eligible screen-space rectangles and their output bytes,
separately from weighted strips and projected triangles. Measure
the map, flush, unmap and any wait for a new buffer. A late shader
failure can leave a reserved but undrawn range. Check rollover
frequency and the cost of writing mapped memory. Null and bad
alignment before writing have a local fallback. As with
[the original mapping experiment](STREAMS.md#write-to-a-mapped-vertex-buffer),
loss of the store at unmap cannot recover that submission. Keep
both switches off pending a device comparison.

## Adding mapping to direct expansion

With `--rects --mapped`, all five GLES inputs above matched
the control. The [coverage check](README.md#recheck-the-coverage-totals)
confirmed 5,580,127,104 bytes over 80 pictures and 100 independent
fault rejections. The `ProjectClipAndExpand` instruction and
memory counts were identical to `--rects` alone.

| Input | Pictures | Mean instructions, rects | Mean instructions, both | Peak instructions, both | CPU both |
|---|---|---:|---:|---:|---:|
| Draws | 1 | 5,658,064 | 5,661,010 | 5,661,010 (#1) | 138.16 / 168.74 (#1) |
| Draws | 2–16 | 3,379,486 | 3,382,622 | 6,129,504 (#12) | 21.77 / 109.84 (#16) |
| Textures | 1 | 14,216,468 | 14,217,878 | 14,217,878 (#1) | 135.15 / 168.68 (#1) |
| Textures | 2–16 | 12,541,564 | 12,542,099 | 13,350,142 (#16) | 44.94 / 217.53 (#12) |
| Geometry | 1 | 4,994,844 | 4,994,949 | 4,994,949 (#1) | 153.59 / 191.89 (#1) |
| Geometry | 2–16 | 1,285,824 | 1,286,048 | 2,356,191 (#2) | 24.17 / 61.67 (#7) |
| Sprites | 1 | 5,340,398 | 5,340,336 | 5,340,336 (#1) | 110.79 / 116.62 (#1) |
| Sprites | 2–16 | 2,798,592 | 2,798,598 | 5,026,600 (#12) | 14.24 / 42.41 (#2) |
| Limits | 1 | 3,226,235 | 3,226,221 | 3,226,221 (#1) | 133.94 / 185.38 (#1) |
| Limits | 2–16 | 1,319,841 | 1,319,793 | 4,388,149 (#4) | 11.72 / 52.35 (#4) |

As above, CPU is the mean / slowest host sample in ms across
three passes. On sprites, adding mapping changed the mean on
2–16 by six instructions per picture. On small draws it added
3,136. The [22,364,160 bytes sent via mappings](#where-the-bytes-went)
on the three rectangle inputs address the later upload on the
**drawing** thread. The emulation-thread total cannot establish
how much time this saves in the driver.

## Coverage of the single switch

With `--rects` alone the [coverage check](README.md#recheck-the-coverage-totals)
verified 16 ELFs on both renderers (`--expect 16 32`). All
**35,712,828,416 bytes on 512 pictures** matched, including
267,386,880 picture bytes and 3,134,464 sound bytes. The checks
caught all 640 external and 20 in-process faults. This total
includes the 112 pictures above. The [26-switch
test](INTEGRATION.md#with-direct-rectangle-expansion) also uses
four larger call layouts, which explains its higher picture count.

The tables add the other 25 cases using the [same
columns](#cost-of-the-single-switch). The fixed and translated block
instruction counts were unchanged in both intervals in every case.
The three weighted strip inputs and SDK skin never entered
`ProjectClipAndExpand`. The small changes in their whole-thread
counts include work around the drawing paths. The spread on
picture 1 of `transfer` is consistent with [variable memory
tracking](COPIES.md#why-picture-1-varies-on-the-transfer-input).
On the software renderer there were zero calls to the projection
scope in both builds. Tile scheduling can shift work onto the
emulation thread, so a difference there cannot be credited to
direct GLES writes.

<details>
<summary>GLES, 11 inputs</summary>

| Input | Pictures | Project instructions | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|---:|
| integer | 1 | 2,112 → 1,872 | 3,951,805 → 3,951,468 | 3,951,805 (#1) → 3,951,468 (#1) | 57.37 / 75.97 (#1) | 137.76 / 182.10 (#1) |
| integer | 2–16 | 31,680 → 28,080 | 1,394,848 → 1,394,485 | 2,473,184 (#2) → 2,472,847 (#2) | 5.06 / 22.69 (#12) | 4.92 / 20.17 (#2) |
| vector | 1 | 2,112 → 1,872 | 6,440,730 → 6,440,332 | 6,440,730 (#1) → 6,440,332 (#1) | 123.41 / 182.65 (#1) | 131.77 / 165.58 (#1) |
| vector | 2–16 | 31,680 → 28,080 | 3,560,020 → 3,559,764 | 6,378,881 (#12) → 6,378,869 (#12) | 20.27 / 96.17 (#2) | 14.79 / 46.02 (#12) |
| SDK skin | 1 | 0 → 0 | 6,466,329 → 6,466,386 | 6,466,329 (#1) → 6,466,386 (#1) | 86.49 / 100.87 (#1) | 209.62 / 279.85 (#1) |
| SDK skin | 2–16 | 0 → 0 | 1,667,972 → 1,667,975 | 2,715,961 (#2) → 2,715,950 (#2) | 25.51 / 83.30 (#7) | 33.10 / 71.50 (#11) |
| sas | 1 | 2,112 → 1,872 | 4,613,507 → 4,613,060 | 4,613,507 (#1) → 4,613,060 (#1) | 86.47 / 109.89 (#1) | 140.68 / 182.89 (#1) |
| sas | 2–16 | 31,680 → 28,080 | 2,147,636 → 2,147,356 | 3,252,634 (#2) → 3,252,297 (#2) | 5.60 / 31.96 (#2) | 7.09 / 38.27 (#2) |
| calls | 1 | 2,112 → 1,872 | 14,382,994 → 14,382,705 | 14,382,994 (#1) → 14,382,705 (#1) | 166.07 / 226.83 (#1) | 393.39 / 465.85 (#1) |
| calls | 2–16 | 31,680 → 28,080 | 665,217 → 664,954 | 1,797,225 (#2) → 1,796,909 (#2) | 5.18 / 25.24 (#6) | 12.06 / 43.40 (#15) |
| vag | 1 | 2,112 → 1,872 | 4,878,262 → 4,877,887 | 4,878,262 (#1) → 4,877,887 (#1) | 74.68 / 88.27 (#1) | 97.90 / 105.43 (#1) |
| vag | 2–16 | 31,680 → 28,080 | 2,440,913 → 2,440,678 | 3,527,015 (#2) → 3,526,758 (#2) | 5.83 / 21.55 (#10) | 6.86 / 18.79 (#2) |
| atrac | 1 | 2,112 → 1,872 | 3,451,878 → 3,451,118 | 3,451,878 (#1) → 3,451,118 (#1) | 102.05 / 134.55 (#1) | 108.08 / 137.45 (#1) |
| atrac | 2–16 | 31,680 → 28,080 | 672,106 → 671,855 | 1,782,506 (#2) → 1,782,230 (#2) | 5.69 / 18.25 (#2) | 5.42 / 41.34 (#2) |
| transfer | 1 | 2,112 → 1,872 | 9,719,714 → 10,288,114 | 9,719,714 (#1) → 10,288,114 (#1) | 98.25 / 118.36 (#1) | 152.10 / 259.02 (#1) |
| transfer | 2–16 | 31,680 → 28,080 | 304,699 → 304,381 | 1,601,990 (#2) → 1,601,605 (#2) | 2.66 / 17.28 (#2) | 4.03 / 21.06 (#2) |
| Direct | 1 | 0 → 0 | 5,445,859 → 5,445,726 | 5,445,859 (#1) → 5,445,726 (#1) | 77.56 / 79.12 (#1) | 189.40 / 208.24 (#1) |
| Direct | 2–16 | 0 → 0 | 2,041,539 → 2,041,463 | 3,036,219 (#2) → 3,036,126 (#2) | 50.31 / 145.63 (#12) | 65.13 / 263.75 (#14) |
| Queued | 1 | 0 → 0 | 5,598,179 → 5,599,659 | 5,598,179 (#1) → 5,599,659 (#1) | 120.78 / 138.49 (#1) | 136.13 / 157.31 (#1) |
| Queued | 2–16 | 0 → 0 | 2,035,002 → 2,035,011 | 3,031,137 (#2) → 3,031,184 (#2) | 32.05 / 67.79 (#12) | 56.16 / 246.04 (#9) |
| Packed | 1 | 0 → 0 | 7,823,126 → 7,823,133 | 7,823,126 (#1) → 7,823,133 (#1) | 206.80 / 208.47 (#1) | 278.50 / 342.79 (#1) |
| Packed | 2–16 | 0 → 0 | 3,859,746 → 3,859,808 | 5,738,489 (#12) → 5,738,238 (#12) | 95.23 / 152.74 (#2) | 96.46 / 170.81 (#12) |

</details>

<details>
<summary>Software renderer, 14 inputs</summary>

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,115,950 → 2,824,429 | 3,115,950 (#1) → 2,824,429 (#1) | 44.20 / 71.27 (#1) | 72.57 / 96.30 (#1) |
| integer | 2–16 | 1,884,558 → 2,200,927 | 2,878,153 (#12) → 3,772,074 (#12) | 1.94 / 7.14 (#2) | 4.30 / 14.32 (#13) |
| vector | 1 | 5,260,157 → 5,436,083 | 5,260,157 (#1) → 5,436,083 (#1) | 49.29 / 65.82 (#1) | 60.00 / 61.45 (#1) |
| vector | 2–16 | 4,079,960 → 3,787,033 | 7,143,157 (#12) → 6,517,345 (#12) | 7.84 / 15.50 (#12) | 12.92 / 39.33 (#9) |
| SDK skin | 1 | 39,159,724 → 49,180,370 | 39,159,724 (#1) → 49,180,370 (#1) | 250.97 / 388.64 (#1) | 524.52 / 558.32 (#1) |
| SDK skin | 2–16 | 36,075,344 → 40,764,178 | 36,956,956 (#16) → 46,054,757 (#6) | 137.32 / 203.12 (#2) | 280.27 / 472.92 (#4) |
| draws | 1 | 5,331,108 → 4,659,640 | 5,331,108 (#1) → 4,659,640 (#1) | 44.99 / 56.60 (#1) | 43.93 / 50.59 (#1) |
| draws | 2–16 | 3,464,687 → 6,217,509 | 6,127,640 (#12) → 11,884,990 (#12) | 8.98 / 19.20 (#12) | 15.68 / 36.80 (#12) |
| textures | 1 | 18,027,956 → 5,202,395 | 18,027,956 (#1) → 5,202,395 (#1) | 77.05 / 89.08 (#1) | 64.67 / 69.39 (#1) |
| textures | 2–16 | 8,945,196 → 8,388,457 | 15,343,434 (#2) → 14,934,090 (#8) | 29.15 / 51.36 (#2) | 43.05 / 111.40 (#12) |
| sas | 1 | 3,425,962 → 3,830,776 | 3,425,962 (#1) → 3,830,776 (#1) | 48.15 / 52.95 (#1) | 85.10 / 157.21 (#1) |
| sas | 2–16 | 2,566,763 → 2,324,815 | 3,341,886 (#8) → 3,343,083 (#15) | 4.38 / 10.33 (#2) | 3.85 / 10.90 (#2) |
| calls | 1 | 13,195,080 → 13,195,873 | 13,195,080 (#1) → 13,195,873 (#1) | 189.08 / 197.17 (#1) | 247.61 / 287.73 (#1) |
| calls | 2–16 | 1,132,067 → 950,035 | 1,304,051 (#2) → 2,010,271 (#8) | 4.27 / 12.08 (#13) | 4.70 / 15.27 (#2) |
| geometry | 1 | 10,475,959 → 17,405,275 | 10,475,959 (#1) → 17,405,275 (#1) | 67.52 / 88.52 (#1) | 108.76 / 141.34 (#1) |
| geometry | 2–16 | 7,789,052 → 14,145,022 | 7,949,281 (#7) → 15,320,793 (#14) | 19.51 / 31.37 (#7) | 45.46 / 142.03 (#3) |
| vag | 1 | 3,510,336 → 3,539,379 | 3,510,336 (#1) → 3,539,379 (#1) | 45.13 / 58.06 (#1) | 48.40 / 54.49 (#1) |
| vag | 2–16 | 2,486,773 → 2,352,885 | 3,619,420 (#5) → 2,379,467 (#2) | 4.22 / 11.81 (#4) | 4.52 / 15.87 (#2) |
| atrac | 1 | 2,508,450 → 2,535,676 | 2,508,450 (#1) → 2,535,676 (#1) | 45.38 / 48.38 (#1) | 46.41 / 48.03 (#1) |
| atrac | 2–16 | 1,240,939 → 1,003,275 | 2,130,754 (#2) → 1,595,144 (#12) | 4.59 / 11.79 (#2) | 4.80 / 31.93 (#15) |
| transfer | 1 | 9,525,894 → 8,719,613 | 9,525,894 (#1) → 8,719,613 (#1) | 44.45 / 60.12 (#1) | 79.26 / 105.32 (#1) |
| transfer | 2–16 | 1,260,272 → 747,140 | 1,508,102 (#2) → 1,636,511 (#9) | 2.07 / 8.00 (#2) | 4.17 / 67.14 (#2) |
| Direct | 1 | 109,436,849 → 110,197,171 | 109,436,849 (#1) → 110,197,171 (#1) | 970.82 / 1139.05 (#1) | 634.80 / 717.42 (#1) |
| Direct | 2–16 | 110,822,642 → 118,135,639 | 170,788,394 (#12) → 178,917,625 (#12) | 697.35 / 1652.33 (#12) | 546.86 / 924.05 (#12) |
| Queued | 1 | 109,490,564 → 114,945,386 | 109,490,564 (#1) → 114,945,386 (#1) | 499.36 / 527.82 (#1) | 664.30 / 748.75 (#1) |
| Queued | 2–16 | 110,156,862 → 115,147,890 | 170,800,347 (#12) → 172,643,925 (#12) | 466.01 / 867.86 (#12) | 556.65 / 850.15 (#12) |
| Packed | 1 | 149,157,097 → 148,822,353 | 149,157,097 (#1) → 148,822,353 (#1) | 701.21 / 853.39 (#1) | 935.35 / 1013.62 (#1) |
| Packed | 2–16 | 184,630,736 → 151,492,144 | 252,356,136 (#12) → 217,670,440 (#12) | 700.60 / 1064.81 (#12) | 802.35 / 1200.85 (#12) |

</details>
