# Workload screening, batch 2 (host and analysis)

MM continues the first-batch method. No modified binary, input, previous save
state, proprietary firmware or commercial game was used. The previous GBA
download is recovered as well. These are not release assets or hardware
performance measurements.

| Console | Disposition | Actual work / blocker |
| --- | --- | --- |
| GBA (follow-up) | Selected, limited | Umbalab's ProcessingGBA Rotate v0.2, silent geometric software drawing in double-buffered Mode 5. Slow/irregular visible updates, not high-churn gameplay. |
| Mega Drive | Selected | Stéphane Dallongeville's SGDK Bitmap Particle example. One hundred procedural particles: fixed-point integration and gravity, clearing and plotting into the bitmap, flipping buffers. Default unpaused. |
| PlayStation | Held | Animated triangle source looks suitable; cannot isolate the author's executable from a mixed release archive. |
| Nintendo 64 | Held | No fixed original executable for an ordinary, demonstrated emulator path. The Salsa64 graphics example specifically relies on recognition of its custom stub microcode. |
| Dreamcast | Held | No fixed downloadable original and independently verified licensing/setup combination. |

## Verified original bytes and licenses

[Rotate source](https://github.com/Umbalab/processingGBA/blob/f1d5227007d3c5bff4e73afed2259f6f9184b0cc/Examples/BasicFunctions/Rotate/source/scene.h)
automatically increments its angle and draws a rectangle. Graphics are
procedural and the demo uses no music. The
[GPL v3 license](https://github.com/Umbalab/processingGBA/blob/f1d5227007d3c5bff4e73afed2259f6f9184b0cc/LICENSE)
permits use, modification and redistribution subject to notice and
corresponding-source obligations.
[SGDK particle source](https://github.com/Stephane-D/SGDK/blob/d63c5bd24088bf4ef0cdb8ff371e0399ad6023fb/sample/bitmap/partic/src/main.c)
uses procedural geometry and the SDK's text overlay; no external artwork
or music. Its
[MIT license](https://github.com/Stephane-D/SGDK/blob/d63c5bd24088bf4ef0cdb8ff371e0399ad6023fb/license.txt)
permits reuse, modification and distribution while retaining notices.

| Exact original artifact from the author tree | Bytes | Git blob SHA-1 | SHA-256 |
| --- | ---: | --- | --- |
| [Rotate.gba](https://github.com/Umbalab/processingGBA/blob/f1d5227007d3c5bff4e73afed2259f6f9184b0cc/Examples/BasicFunctions/Rotate/Rotate.gba) | 662,432 | `325f3f9c7e6fbbde95fc1f09f4891f965b07b842` | `bb09ea9c0567ef367f58486c4e8ef1950cc85a742652a4d9dfb176c4f660ca15` |
| [rom.bin](https://github.com/Stephane-D/SGDK/blob/d63c5bd24088bf4ef0cdb8ff371e0399ad6023fb/sample/bitmap/partic/out/release/rom.bin) | 131,072 | `3724e364cc6099c923e1c14522a6147f75061cef` | `da810abc7744f819568a2b729bc87599a835a4784d7bef2beb5138fba6b64549` |

The standard raw download routes returned HTTP 503 twice in this environment.
The exact bytes were retrieved using the supported GitHub contents service,
decoded without modification, and verified by Git blob, size and SHA-256.
The manifest records direct immutable raw URLs; their availability remains
network-dependent. If downloads fail, obtain that single original artifact
from the linked author tree, retain its original bytes under the manifest
filename in the separate download directory, and run the usual fetch command
to verify the cache. Never replace it with a locally rebuilt variant.

## Two independent cold runs (host)

Linux x86-64, same shared core-accuracy frontend and replay script as batch 1.
Two new processes for each artifact, 4,200 frame calls apiece, no input.
Both independent complete traces matched exactly, including PCM lengths,
hashes and picture metadata. This confirms deterministic output only.

| Emulator | Picture size | Changes / 4,199 | Distinct pictures | Late changes / 3,899 | Longest late gap between changes | Nonzero PCM intervals |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| mGBA 0.10.5+dfsg-1 (signed Debian package) | 240 x 160 | 284 | 271 | 265 | 45 frames | 0 |
| Genesis Plus GX upstream e48a371733 (native GCC build of the exact locked source archive, no birdOS product patches) | 256 x 224 | 1,465 | 1,451 | 1,377 | 3 frames | 6 |

Neither complete settled picture sequence repeats at any offset from 1 to
1,400 frames. This is an unresolved exact scene period, not an infinite
non-repetition claim. Both continuously produce changing pictures during the
settled frame 301–4,200 interval (approximately 5–70 nominal 60 Hz seconds).
The GBA run has only 265 visible transitions during that interval; it is a
limited drawing test. The MD run consistently updates every two or three
frames. Neither establishes CPU saturation or that these match real-device
emulator frame pacing.

| Emulator library | Native library SHA-256 | Matching full trace JSON SHA-256 |
| --- | --- | --- |
| mGBA | `1ebfd9fe60ead75a5f949b617775a38febffd0cc13ac4f0eef14ab9cc1b6602f` | `6461d0cc940cf7c1a77f4f2d5084525260001555a4f59c5c00144f9f260045b2` |
| Genesis Plus GX | `84510f3a00c5530bec9474a96f27715569689e98336cee8d3645f622960cfa3d` | `7e01388a7b7c48dde3493946eb73d516a7f19891bf68aa83b3d8afcdca74ac60` |

Genesis Plus GX source archive SHA-256
`183f55d4784b6f38a0021cb13e8373318923bfc2e8109e0437f70b14a18372fa`,
from the existing cores.lock entry at
[e48a37173350b5aec2a6431add7c1a625d1f28bf](https://github.com/libretro/Genesis-Plus-GX/tree/e48a37173350b5aec2a6431add7c1a625d1f28bf).
Built using upstream Makefile.libretro, platform=unix, GIT_VERSION=e48a371733,
with no birdOS host or product modifications.

## Other screened candidates (analysis only)

* PlayStation: Jakub Czekański's
  [animated-triangle](https://github.com/JaCzekanski/ps1-tests/blob/build-158/gpu/animated-triangle/main.c)
  is MIT [licensed](https://github.com/JaCzekanski/ps1-tests/blob/build-158/LICENSE)
  and rotates a double-buffered Gouraud triangle using GTE and GPU, silent
  and input-free by source. The fixed build-158 artifact is a mixed archive
  also containing independently unreviewed image, movie and audio tests.
  No separately published executable was identified. A request for just
  the archive suffix returned HTTP 501 without acquiring the archive.
  No exact artifact SHA or playback claimed.
* Nintendo 64: [Salsa64 gfxtest](https://github.com/ricowp81/Salsa64/blob/69b4d844df702a9f138bd8fe5689eda4f607e8b0/tests/roms/src/gfxtest/main.c)
  identifies GPL-2.0-or-later original code and free libdragon IPL3.
  Its 3D workload is explicitly tied to a special emulator HLE marker;
  the stub microcode stops on physical RSP, so it is not a normal
  cross-emulator workload. No download. The MIT
  [Tiny3D project](https://github.com/HailToDodongo/tiny3d) has examples
  but no qualifying fixed author binary was identified. Hardware-only
  PureMetal samples and ambiguous / proprietary boot code were excluded.
* Dreamcast: [Dream Crawler](https://github.com/cegonse/dcjam2016/tree/d5a225e76814515a4bf51f75a65d53ed8720d445)
  offers GPLv3 source and assets, but no immutable standalone disc artifact
  was identified; its author links a dynamic itch download. Other prebuilt
  3D demo examples inspected lacked explicit license terms or contained
  unverified music. No disc retrieved. No complete GPU or HLE boot path
  for a selected original has been demonstrated in this VM; no firmware
  was acquired.

Holds are evidence gaps, not assertions that the systems cannot emulate
these programs. The manifest contains no entries for these three systems.
