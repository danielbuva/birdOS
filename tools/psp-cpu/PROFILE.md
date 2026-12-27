# Where real PSP games spend their processor time

Measured on two RG34XX-SP handhelds on 2026-12-27, 30 s each at 1416 MHz, about 1,000 looks for each second of
a thread's time. The program is PPSSPP 2.0.2 with birdOS's repairs, OpenGL. One run each, so differences of a few
points mean nothing. A warning covered the top of the picture for about half of each run, so the drawing thread's shares are a little too high.
Function names come from the program's symbols. The looks came at a rate the kernel adjusts by itself. That is fine for
threads that work all the time, and wrong for ones that wake briefly, so PPSSPP's own sound threads are left out here.

Scenes 1 and 2 were measured again later the same day with a fixed sampling period and exact cycle counts. Every line of the
table of work came out within half a point. PPSSPP's sound threads together took 9 to 11 % of a core. In scene 1 with automatic
skipping, sound voices take 5.3 % and ATRAC 2.7 % of the emulation thread, the rest is close to column 1.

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
- **The emulation thread by kind of work** (% of the thread, whole functions):

| Work | 1 | 2 | 3 | 2, skipping |
| --- | ---: | ---: | ---: | ---: |
| Translated code | 54.9 | 39.1 | 44.5 | 44.7 |
| Software transform (`RunSoftwareTransform`, `ProjectClipAndExpand`, `ClipCullPrims`) | 1.6 | 13.0 | 1.0 | 10.8 |
| Command loop (`FastRunLoop`, `Execute_*`, `SubmitPrim`) | 4.6 | 7.0 | 6.3 | 7.6 |
| Bounding boxes (`ScanBoundingBox`, `TestBoundingBox*`) | 1.6 | 7.2 | 4.9 | 5.9 |
| Sound voices (`SasInstance`, `VagDecoder`, reverb) | 3.1 | 3.1 | 7.9 | 3.7 |
| State, shader choice and uniforms | 3.2 | 4.3 | 4.9 | 3.4 |
| Vertex decoding and indices | 5.3 | 2.1 | 2.1 | 1.7 |
| Textures and palettes (`LoadClut` alone 0.6 to 1.7) | 2.0 | 3.5 | 2.9 | 3.1 |
| `XXH3` hashing | 1.6 | 3.1 | 2.5 | 2.2 |
| ATRAC decoding | 1.4 | 1.7 | 2.9 | 2.2 |
| libc | 11.4 | 4.0 | 3.3 | 3.2 |
| Everything else, no function above 0.5 | 9.3 | 11.9 | 16.7 | 11.5 |

- **In scene 1 one place in libc takes 9.5 % of the emulation thread and 20 % of the drawing thread.** It is most likely `memcpy`, not
  proven. Who copies so much is the first question there.
- **`DepthRaster4Triangles` is the one hot spot:** over 80 % of its thread lies in 512 bytes, the inner loop over four pixels.
  It runs only in the few games that `compat.ini` lists under `SoftwareRasterDepth`, on a thread of its own. So a faster
  loop saves battery and frees a core there, but doesn't by itself make such a game faster.
  Seen in the compiled loop: for each four pixels it crosses from the vector to the integer registers once (`smaxv`, `fmov`, `tbnz`), also over the empty pixels left of the triangle.

## Order that follows

1. Work that every picture repeats on the emulation thread: the software transform and why a draw needs it at all, bounding
   boxes, the command loop, state and hashing. Also who makes the large copies in scene 1.
2. Common patterns in the translated code: what a block costs at its entry, its end and at a call into the emulator.
3. Sound voices, 3 to 8 %. Games mostly use the PSP's compressed voices (VAG), so test those and not only plain samples.
4. The depth loop, as a saving of battery for the listed games.

Each has to give the same pictures, sound and memory to the last bit.
