# Where real PSP games spend their processor time

Measured on two RG34XX-SP handhelds on 2026-12-27, 30 s each at 1416 MHz, about 1,000 looks for each second of
a thread's time. The program is PPSSPP 2.0.2 with birdOS's repairs, OpenGL. One run each, so differences of a few
points mean nothing. A warning covered the top of the picture for about half of each run, so the drawing thread's shares are a little too high.
Function names come from the program's symbols. **The numbers for functions are lower bounds:** only the busiest
256-byte pieces of the program were counted, not whole functions. Totals for whole functions follow.

Scenes: **1** a fight with several enemies, **2** a race that stays below full speed when every picture is drawn, **3** a race at full speed.

| Thread, % of one core | 1, all pictures | 2, all | 3, all | 2, automatic skipping |
| --- | ---: | ---: | ---: | ---: |
| Emulation (`EmuThread`) | 88 | 91 | 57 | 92 |
| Drawing (GL queue, Mesa) | 42 | 37 | 31 | 29 |
| `DepthRaster` | - | 38 | - | 30 |
| Emulation thread: translated code / PPSSPP itself / libc, % of the thread | 55 / 33 / 11 | 39 / 56 / 4 | 45 / 51 / 3 | 45 / 51 / 3 |
| Drawing thread: Mesa / kernel / libc / PPSSPP | 43 / 23 / 25 / 7 | 49 / 21 / 16 / 10 | 54 / 22 / 12 / 9 | 47 / 22 / 16 / 11 |
| 64-byte pieces of translated code that hold 90 % of its looks | 4,382 | 2,535 | 2,916 | 2,872 |

## What that says

- **The emulation thread is what limits speed**, and it is flat. No single function decides it. In scene 2 more than half of it is PPSSPP's own code.
- **Translated code is spread over thousands of pieces.** A better translation of one instruction pattern counts only if it is common. A tiny loop says little about it.
- **Of PPSSPP's own code on that thread, at least** (% of the thread, by scene):

| Function | 1 | 2 | 3 |
| --- | ---: | ---: | ---: |
| `ScanBoundingBox` | 0.5 | 5.6 | 1.1 |
| `RunSoftwareTransform` and `ProjectClipAndExpand` | | 5.3 | |
| `SasInstance::MixVoice` | 1.5 | | 4.5 |
| `GPUCommonHW::FastRunLoop` | 2.0 | 3.4 | 2.7 |
| `XXH3` hashing | 0.7 | 2.4 | 1.2 |
| `TextureCacheCommon::LoadClut` | 0.6 | 1.5 | 0.8 |
| Vertex decoding set-up or one of its steps (the 256 bytes hold both) | 2.6 | | |

- **`DepthRaster4Triangles` is the one hot spot:** over 80 % of its thread lies in 512 bytes, the inner loop over four pixels.
  It runs only in the few games that `compat.ini` lists under `SoftwareRasterDepth`, on a thread of its own. So a faster
  loop saves battery and frees a core there, but doesn't by itself make such a game faster.
  Seen in the compiled loop: for each four pixels it crosses from the vector to the integer registers once (`smaxv`, `fmov`, `tbnz`), also over the empty pixels left of the triangle.
- **`ScanBoundingBox` and the drawing thread's calls into Mesa** are the next to look at.

## Order that follows

1. Work that every picture repeats on the emulation thread: bounding boxes, software transform, state hashing, palettes, the command loop.
2. Common patterns in the translated code: what a block costs at its entry, its end and at a call into the emulator.
3. Sound voices. Games mostly use the PSP's compressed voices (VAG), so test those and not only plain samples.
4. The depth loop, as a saving of battery for the listed games.

Each has to give the same pictures, sound and memory to the last bit.
