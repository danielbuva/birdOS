# Long 3D picture witness — BF1

An original offscreen OpenGL ES 2 diagnostic, not a game or a production
renderer benchmark. There are 32 × 23 eight-pixel cells in a 256 × 192 RGBA8
pbuffer, with a reserved eight-pixel status strip. In each cell, four
overlapping perspective-projected planes at different eye-space depths
produce eight triangles. The coordinate transform genuinely uses perspective
division; the projected boundaries deliberately land on pixel edges so the
nearest-plane result can be computed without a second graphics engine.
The draw order, tile orientation and RGB complement vary by position.
The depth test must select the closest covering plane irrespective of
submission order. There is no multisampling, blending or dither.

After all 5,888 triangles of a frame are drawn, the program reads the
raster and computes its CRC-32. It draws the current frame position and that
checksum in two eight-digit hexadecimal fields using original 3×5 glyphs,
then reads the complete raster. It reports both CRCs and position each frame.
At checkpoints it writes the exact RGBA raster (lower row first) and a
top-down RGB PPM for visual inspection. Files are created exclusively in
a caller-supplied directory and the number of checkpoints is bounded.

The external Python checker does not import the renderer. It computes the
nearest covering plane independently at every pixel, derives the color,
and independently overlays the literal glyph shapes. Every consecutive
position and both CRCs must match, and every checkpoint is compared byte
for byte in both formats. CRC equality alone is not the checkpoint oracle.

From the repo root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-long-3d.py
python3 -B kernel/rocknix/tests/test-conformance-long-3d.py --frames 4096 --checkpoint 513
```

The workload can also run directly in a newly created disposable directory,
printing each position and leaving visible checkpoint images:

```sh
out=$(mktemp -d)
python3 -B kernel/rocknix/tests/conformance/long-3d/workload.py --frames 480 --checkpoint 60 --output "$out"
```

Requirements: Python 3, EGL and GLES shared libraries, and a software Mesa
backend (llvmpipe, softpipe or swrast). No compiler, downloads, or real game
assets. An absent usable software renderer returns 77; a rendering or
oracle error is a failure. The shader cache is disabled to avoid writes
outside the temporary fixture. Checkpoint output is never committed.

Primary API reference: [Khronos OpenGL ES 2.0.25](https://registry.khronos.org/OpenGL/specs/es/2.0/es_full_spec_2.0.pdf),
particularly coordinate transforms, rasterization, per-fragment depth test,
framebuffer clears and pixel readback. No specification text, shaders or
images from third parties are copied into this diagnostic.

Host-only witness: software ES on Mesa llvmpipe, not a physical GPU,
Mali-G31/PanVK conformance, display scanout, performance, thermal, power,
driver-specific behavior or an emulator's rendering correctness. A separate
matched handheld backend would be required to establish those properties.

Cloud replay (2027-01-02): the default 120-frame check and the 4,096-frame
check with checkpoint interval 513 both passed on the software renderer.
The latter drew 24,117,248 triangles and checked eight complete checkpoint
pictures spanning all eight scene phases. Final position 4096 has scene CRC
`E97A657D` and complete drawn-status image CRC `1E508416`. These are
replay evidence, not substitutes for the independent pixel oracle.
