# A picture's way to the GPU

2026-12-25. **On main, off, in no build, not timed yet:**
[mesa-upload.patch](../tools/system/mesa-upload.patch), for every program that hands pictures to
OpenGL: the Saturn, Nintendo 64, Dreamcast and PSP cores, and the frontend with software cores.

## What was found

Recorded on B with the three Saturn games, build 18's driver (Mesa 24.0.9), share of the game's own
thread:

| Game | Driver stores pixels | `memcpy` for the copy before it |
| --- | ---: | ---: |
| Virtua Fighter 2 | 13.4% | 10.4% |
| NiGHTS | 14.8% | 8.1% |
| Sega Rally | 10.0% | 3.7% |

In Virtua Fighter 2 the kernel takes another 8%, much of it for handing out the copy's memory page by page.

A picture that a program hands over goes through three steps:

1. `u_default_texture_subdata` copies it into memory of the driver's own.
2. That memory is fresh from the kernel when the picture is large, and faults page by page.
3. `panfrost_store_tiled_image` puts the pixels into the GPU's order, tiles of 16x16, one pixel at a
   time. The GPU's buffer is write-combined memory: 4 bytes on their own cost the bus as much as 16
   in a row, and the tile's order leaves few in a row.

## What the patch does

The pixels are tiled from where the program has them, without the copy. Whole tiles of 8, 16 and 32
bits a pixel are stored in the order they lie in memory: four rows of the picture are a run of 4x4
pixels each, which NEON swaps into place 16 bytes at a time. Edges, other sizes, compressed and linear
pictures, multisampling, depth and reading back keep their old way.

GCC 14 joins two of these swaps into a lookup in a table of two registers, which the Cortex-A53 does
slower. `pan_step` keeps them apart.

## Checks

- [check-mesa-upload.py](../tools/cloud/check-mesa-upload.py) `MESA_ARCHIVE`: 60,000 random parts of
  pictures through the driver's own function, every byte against the documented order, with sources that end
  where readable memory ends. Passed without and with the patch (emulated), and a planted fault is found.
- [mesa-upload-unit.c](../tools/cloud/mesa-upload-unit.c) draws what it uploaded and compares, for a
  handheld. On a computer's software driver: 3,906 uploads, 0 wrong.
- The whole driver builds with the recipe's other patches and loads.

**Owed, on B:** the time of an upload, the unit test, and the three Saturn games with the old and the new
driver. Then Nintendo 64, Dreamcast and PSP games, the 32-bit driver (the store code is for 64 bits
only, the missing copy helps both), and a start: the frontend's own pictures take the same way.

**To switch it on:** [compose.sh](../tools/system/compose.sh) copies it beside the other Mesa patches as
`0103-bird-upload.patch` and names it in the fingerprint.
