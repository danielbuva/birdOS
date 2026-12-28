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
