# A picture's way to the GPU

2026-12-25. **On for the build after 22 (`mesa_counted`), in no build yet. Measured on B by itself and in three Saturn games:**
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

For a wide picture (1 KB a row or more) the next 256 bytes of each of the four rows are asked for ahead. From RAM the
rows lie too far apart for the Cortex-A53 to see all four coming.

## An upload by itself, measured on B

Into the GPU's real memory at 1416 MHz, median of 25, ms. "Today" is copy and store, "no copy" today's store without
the copy, "tiled" the patch without asking ahead, "ahead" with it:

| Picture | Today | No copy | Tiled | Ahead | A plain copy |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1024x1024, 32 bits | 12.58 | 9.18 | 5.91 | 3.53 | 3.48 |
| 2048x512, 32 bits | 12.54 | 9.16 | 7.66 | 3.60 | 3.47 |
| 1024x512, 32 bits | 6.38 | 4.58 | 2.97 | 1.77 | 1.73 |
| 256x256, 32 bits | 0.531 | 0.432 | 0.109 | 0.111 | 0.080 |
| 64x64, 32 bits | 0.0298 | 0.0264 | 0.0042 | 0.0048 | 0.0039 |
| 512x512, 16 bits | 1.83 | 1.50 | 0.45 | 0.38 | 0.29 |
| 512x512, 8 bits | 1.39 | 1.31 | 0.24 | 0.23 | 0.08 |

A large picture arrives about as fast as a plain copy could bring it. Small ones gain nothing from asking ahead, so
they don't. Whole tiles one after the other, the other order tried, was slower for wide pictures (4.25 for the first).

## Checks

- [check-mesa-upload.py](../tools/cloud/check-mesa-upload.py) `MESA_ARCHIVE`: 60,000 random parts of
  pictures through the driver's own function, every byte against the documented order, with sources that end
  where readable memory ends. Passed without and with the patch (emulated), and a planted fault is found.
- [mesa-upload-unit.c](../tools/cloud/mesa-upload-unit.c) draws what it uploaded and compares, for a
  handheld. On a computer's software driver: 3,906 uploads, 0 wrong.
- The whole driver builds with the recipe's other patches and loads.

In Saturn games, together with the core's own shorter drawing, it saves the game's thread 1.4 to 6 ms for each
picture ([numbers](SATURN.md#saturn-games-at-speed)).

**Owed, on B:** Nintendo 64, Dreamcast and PSP games, the 32-bit driver (the store code is for 64 bits
only, the missing copy helps both), and a start: the frontend's own pictures take the same way.

**To switch it on:** [compose.sh](../tools/system/compose.sh) copies it beside the other Mesa patches as
`0103-bird-upload.patch` and names it in the fingerprint.
