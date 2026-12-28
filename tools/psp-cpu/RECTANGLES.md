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
