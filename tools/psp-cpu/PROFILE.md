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

- **In scene 1 one place in libc takes 9.5 % of the emulation thread and 20 % of the drawing thread.** It is the loop
  of `memcpy`. [Who calls it](#the-place-in-libc-in-scene-1).
- **`DepthRaster4Triangles` is the one hot spot:** over 80 % of its thread lies in 512 bytes, the inner loop over four pixels.
  It runs only in the few games that `compat.ini` lists under `SoftwareRasterDepth`, on a thread of its own. So a faster
  loop saves battery and frees a core there, but doesn't by itself make such a game faster.
  Seen in the compiled loop: for each four pixels it crosses from the vector to the integer registers once (`smaxv`, `fmov`, `tbnz`), also over the empty pixels left of the triangle.

## The place in libc in scene 1

From the second, exact recording: 30 s, one look for each 1,416,000 cycles of a thread, every picture drawn.

It is the loop for copies of more than 128 bytes in glibc 2.41's `sysdeps/aarch64/memcpy.S`. The function starts at file
offset `0x9c100` of `libc.so.6` and the next one, `memmove`, at `0x9c240`. A forward `memmove` over 128 bytes jumps into the same loop,
so these looks can be either. The recording holds no symbol. We know the function because the places hit fit that
source, assembled, instruction by instruction, with its first instruction `bti c`. birdOS's own change to this copy
(`glibc-copy.patch`) is off, and the places hit don't fit it.

| Thread | Looks in all | In libc | In this function | Up to 128 bytes, `+0x00` | A longer copy's start, `+0xd8` | Loop, `+0x100` | End, `+0x120` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `EmuThread` | 23,920 | 2,680 | 2,301 | 13 | 89 | 2,179 | 20 |
| Drawing | 11,095 | 2,763 | 2,306 | 12 | 11 | 2,283 | 0 |
| `SDLAudioP15` | 1,060 | 165 | 35 | 0 | 1 | 31 | 3 |
| `FlushMemInfo` | 128 | 49 | 16 | 16 | 0 | 0 | 0 |

Looks for each instruction of the loop:

| File offset | Instruction | `EmuThread` | Drawing |
| --- | --- | ---: | ---: |
| `0x9c200` | `stp q0, q1, [x3, #16]` | 19 | 11 |
| `0x9c204` | `ldp q0, q1, [x1, #80]` | 195 | 112 |
| `0x9c208` | `stp q2, q3, [x3, #48]` | 941 | 895 |
| `0x9c20c` | `ldp q2, q3, [x1, #112]` | 169 | 62 |
| `0x9c214` | `add x3, x3, #0x40` | 826 | 1,181 |
| `0x9c21c` | `b.hi` | 29 | 22 |

The time gathers just after the two loads, so the loop most likely waits for memory and not for its own instructions.

**Who calls it**, from a third recording of the same scene, 30 s with every picture drawn. This one keeps the return
address (`x30`) and the size of the copy (`x5 - x0`) for each look in libc. The program is the same source built with GCC 14.2, so its
offsets differ from the GCC 13.3 build of the other tables. The game drew 30 to 33 pictures a second. "Share" is of all looks at the thread:
25,672 for `EmuThread` and 11,873 for the drawing thread.

| Thread | Returns to | Function | Looks | Share | Most common sizes in bytes |
| --- | --- | --- | ---: | ---: | --- |
| `EmuThread` | program `0x329c48` | `GPUCommon::DoBlockTransfer + 0x1d08`, the straight copy | 1,887 | 7.4 % | 107,008, 154,112, 148,480, 106,496 |
| `EmuThread` | program `0x1f1480` | `DrawEngineGLES::Flush + 0x260` | 363 | 1.4 % | 82,116, 93,384, 84,888, 47,088 |
| `EmuThread` | program `0x1f1d1c`, `0x1f1f38`, `0x1f1608` | `DrawEngineGLES::Flush + 0xafc`, `+ 0xd18`, `+ 0x3e8` | 112 | 0.4 % | 3,498 to 40,960 |
| `EmuThread` | program `0x2b11f8`, `0x2b0fdc`, `0x2b0eec` | `LinkedShader::UpdateUniforms` | 42 | 0.2 % | 45,056, 11,264 |
| `EmuThread` | program `0x2bb6ec`, `0x2bb6a8` | `DrawEngineGLES::ApplyDrawState` | 28 | 0.1 % | 45,056 |
| `EmuThread` | program `0x2bdde0`, `0x2bde04` | `TextureCacheGLES::ApplySamplerByKey` | 28 | 0.1 % | 45,056, 11,264 |
| Drawing | `panfrost_dri.so` `0x126cd0` | in the graphics driver, no symbols here | 2,360 | 19.9 % | 1,509,652, 1,509,356, 1,509,076, 1,653,976 |

- The looks count time, so a large copy shows up more often than a small one. They are not numbers of calls.
- The driver's caller is most likely `glBufferSubData` of a `GLPushBuffer`: the sizes are about one picture's vertices and change by a few
  hundred bytes. Not proven. If so, those vertices are written twice, once into PPSSPP's memory and once into the driver's.
- Copies of 45,056 and 11,264 bytes look like a command list that grows. Together they take under 0.5 %.
- libc's build ID is still missing, the tool found none in the file.

## Order that follows

1. Work that every picture repeats on the emulation thread: the software transform and why a draw needs it at all, bounding
   boxes, the command loop, state and hashing. Also the block transfers and the vertices written twice in scene 1.
2. Common patterns in the translated code: what a block costs at its entry, its end and at a call into the emulator.
3. Sound voices, 3 to 8 %. Games mostly use the PSP's compressed voices (VAG), so test those and not only plain samples.
4. The depth loop, as a saving of battery for the listed games.

Each has to give the same pictures, sound and memory to the last bit.
