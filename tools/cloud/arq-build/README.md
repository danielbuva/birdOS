# Arqulation ARM64 first-start probe (Task B, host and guest QEMU)

This is an isolated source build, not the birdOS integration recipe, a device
test, a speed comparison, or a release. It does not fetch console BIOS/IPL
images, commercial games, prebuilt cores or application bundles.

```sh
# Cross GCC and G++ (aarch64-linux-gnu), binutils, Git, CMake, Ninja,
# native C/C++ compiler, Python 3.10+, QEMU user-mode, target C/C++ runtime.
# Normal Debian cross toolchain:
python3 -B tools/cloud/arq-build/build.py /tmp/arq-fresh \
    --qemu-root /usr/aarch64-linux-gnu --jobs 3

# When cross packages were extracted under a disposable root R rather than
# installed: export its usr/bin in PATH and host libraries in LD_LIBRARY_PATH.
# Both roots are explicit; the compiler root is not the QEMU runtime prefix.
python3 -B tools/cloud/arq-build/build.py /tmp/arq-fresh-rootless \
    --sysroot "$R" --qemu-root "$R/usr/aarch64-linux-gnu" --jobs 3
```

Use an empty output path; the script creates `dc-1`, `dc-2`, `n64-1`,
`n64-2`, each with separate Git objects, source checkout, build directory
and logs. `--project dc` or `--project n64` selects just one pair.
The script fetches exact Git commits and verifies the parent gitlink, both
checkout SHAs and Git connectivity. No tag retargeting, arbitrary submodule
URLs, generated test inputs, upstream sources, builds or screenshots belong
in this repository. It records sizes, SHA-256, ELF architecture, dynamic
dependencies, actual compiler-source dependency paths and test witnesses in
the output; `summary.json` compares independent runs.

## Pinned upstream inputs and interfaces

| Source | Commit | Arqulators gitlink |
|---|---|---|
| [arqDC](https://github.com/Arqulation/arqDC/tree/8e6c397cce2fad838e305c8326363e3ce789ad15) | `8e6c397cce2fad838e305c8326363e3ce789ad15` | [`2a3d7910d90f218052fb3b637c64012c173016a3`](https://github.com/Arqulation/Arqulators/tree/2a3d7910d90f218052fb3b637c64012c173016a3) |
| [arqN64 1.10](https://github.com/Arqulation/arqN64/tree/8d228efbd46292f1b14b98a5aa070c444efa990d) | `8d228efbd46292f1b14b98a5aa070c444efa990d` | [`31e9cfb5a9366ebc8fd118c68e973c368f4ed880`](https://github.com/Arqulation/Arqulators/tree/31e9cfb5a9366ebc8fd118c68e973c368f4ed880) |

The DC pin predates a subsequent upstream AICA sound-thread commit; this
experiment intentionally retains the immutable inspected revision.

- Both use AArch64 code-generation backends with `-march=armv8-a -mtune=cortex-a53`.
  Shared vendored zlib is selected using `ARQULATORS_STATIC_ZLIB=ON`.
  DC is C11; N64 also needs C++17 for gfx/allocator and a native shader
  compiler. The pinned N64 CMake builds gfx unconditionally, notwithstanding
  an older README reference to a Vulkan-off switch. Its separate native
  glslang/SPIRV-Cross executable builds the SPIR-V/GLSL headers; this is a
  build-machine tool, not ARM64 emulated rendering.
- DC uses `ARQ_DC_GPU=OFF`: CPU PowerVR2 tile renderer, libretro frontend and
  headless dcrun. Disc support uses Arqulators' disc/archive/compressed-audio
  pieces, libchdr, zstd, LZMA, miniz and LZ4. Real Dreamcast boot requires
  the 2 MiB `dc_boot.bin`, optional 128 KiB flash; none were obtained.
- N64 compiles both CPU and gfx paths. The gfx implementation dynamically
  loads Vulkan or uses GL/GLES from the caller context; neither library is
  a direct link dependency in this build. n64run executes the CPU-only VI
  path; no Vulkan/EGL/display device is accessed. 64DD IPL remains optional
  for cartridge operation, untested. Both upstream standalone apps are
  disabled: they would require SDL2, app dependencies and display/audio
  integration. Both libretro cores report 44.1 kHz and deliver stereo samples
  through frontend batch callbacks; this is not a physical audio-path test.
- No upstream patch needed. The initial rootless C compiler configure failed
  because the Debian cross libc linker script names absolute
  `/usr/aarch64-linux-gnu/lib` paths. A clean C and C++ QEMU probe established
  `--sysroot` as the correct fix; no header/library/script was patched.

## Source/license evidence (not redistribution clearance)

The two root READMEs state GPL-2.0-or-later; the linked components preserve
their own terms. Read the 160 first-party C/C++/header/INC/shader/CMake
headers at the pinned commits, then inspect the actual compiler dependency
closure and its vendored notices rather than applying one root license to
everything. The generated `license-inventory.tsv` records per-file paths,
SHA-256 and observed notices, including unmarked files for review; it also
includes first-party unbuilt source, build descriptions and license references.

| Scope | Notices in exact checked-in source |
|---|---|
| arqDC | GPL-2.0-or-later; `src/sh4/sh4fipr.h` MIT, `src/board/m2tables.inc` MAME BSD-3-Clause, `src/board/sets.inc` generated MAME LGPL-2.1+ board metadata. |
| arqN64 | GPL-2.0-or-later; 19 `src/audio_hle/` source headers acknowledge Mupen64Plus GPL v2-or-later, directory LICENSES wording GPLv2; `src/rdp_timing.h` ares ISC; `src/rdp.c` and `src/shaders/rdp.comp` include MIT paraLLEl-RDP portions. `app/hooks.c` MPL-2.0, excluded. |
| Arqulators | Its README and `LICENSES/` document GPL-2.0-or-later and imported exceptions (e.g. ares ISC, generated Z80 opcode list, OFL1.1 fonts). |
| Archive and disc code | `deps/README.md` names RetroArch `bdba046fa6766380bc2457532f38e589df769aaf` MIT libretro-common, public-domain LZMA SDK 7zip; libchdr BSD-3-Clause with mixed zstd (BSD/GPLv2 choice), LZMA public-domain and miniz MIT; LZ4 BSD-2-Clause; zlib own license. Compressed audio dr_mp3/dr_flac/stb_vorbis have their own permissive/public-domain alternatives. |
| N64 graphics/build tools | glslang 16.5.0 mixed notices and `deps/glslang/LICENSES/`; Vulkan-Headers 1.4.359 Apache-2.0 OR MIT; VMA 3.5.0 MIT; SPIRV-Cross tag vulkan-sdk-1.4.363.0 mixed Apache-2.0/MIT/Khronos notices, host-tool only; the generated `spirv.hpp` and `spirv.hpp11` explicitly MIT. |
| N64 controller Pak UI | Inter-Medium OFL1.1, stb_truetype MIT/public domain alternatives; app/Rcheevos not built. |

The generated rows total 305 DC (58 no explicit notice in initial 20 KB,
38 other notice/reference) and 401 N64 (31 no explicit, 26 other).
The no-notice rows include build descriptions, generated/include wrappers,
vendor headers and some first-party board includes and shaders. This
does not make those files automatically GPL or unlicensed. E.g. the LZMA
wrappers include SDK code covered by their directory notice, zlib files
refer to its license, unpacking/CHD codecs to libchdr's. Preserve individual
notices and inspect unresolved coverage before a release. No linked
binaries or upstream source are redistributed by this experiment.

## Verified result (December 26, 2026)

**Host:** rootless signed Debian snapshot `20261221T000000Z`,
GCC/G++ 14.2.0, binutils 2.44, target glibc 2.41, CMake 3.31.6, Ninja
1.12.1. **Guest:** QEMU user-mode 10.0.13. One command from a fresh output,
two independent clean checkouts and builds per project, exited 0.
The seven target binary sizes and SHA-256 values were identical between
pairs; no forced stripping, no canonical Buildroot SYSTEM-size claim.

| AArch64 target | Bytes | SHA-256 (same twice) |
|---|---:|---|
| arq_dc_libretro.so | 1581208 | `a96390ff07fd020138af0103c262df4e868042ecf2f4331a45d999c700f8db04` |
| dcrun | 1529264 | `657cba170ea8b0da7f0fce44268be76e8171c7421963b96503511621da93344c` |
| sh4test | 205376 | `f296180a56103d7210f92d4ebf6a7c7c1f0ae715aa74b7d2306c0e99654425e9` |
| coretest | 72720 | `925f3323f3112e0814e82ace27c417865270187a51a65edf69a369914dc6536f` |
| aicatest | 73224 | `16106f1cca7b103e4347911d5bf51eca410934404c7be039f75de013e562e399` |
| arq_n64_libretro.so | 4357608 | `430eb6b18cfbf8bbe637d7b67bb1cc881047b4991dba3689ec562319d5941e5b` |
| n64run | 3567384 | `5063a8ab77d73beba4000753ac189843285d527a074e8f15e0e0ef7cf296f2de` |

DC linked `libm.so.6` and `libc.so.6`; N64 additionally
`libstdc++.so.6` and `libgcc_s.so.1`. The highest GLIBC requirements
observed by readelf were DC core/runner 2.38, N64 core 2.34 and runner
2.38; N64 GLIBCXX 3.4.11. Neither pair directly links a graphics/audio
driver.

- **DC, guest:** sh4test 278/278, coretest 47/47 software renderer,
  aicatest 81/81 synthetic audio checks, i.e. 406 positive checks in each
  run. dcrun then explicitly refused the empty BIOS directory with exit 1
  and the required missing 2 MiB boot-ROM message. This is not a complete
  Dreamcast boot or game start; the firmware boundary is deliberately held.
- **N64, guest:** source pifBoot's documented blank-region development
  cartridge route accepts an original 8192-byte diagnostic generated at
  runtime (no copied boot code). Its MIPS program writes VI registers and
  two halves of RGB data through the uncached RDRAM mapping. n64run
  executes two CPU-rendered fields; the exact 16×16 PPM matches all 256
  expected pixels, twice. This is a real original cartridge workload and
  software VI picture, not full RDP game accuracy or JIT/hardware proof.
  ROM SHA `ff6f53d29c2d10b9c4d4de29407bdd2d053ed00d4c47648360549330dda2bbbe`,
  PPM SHA `fe9f2b36bc414c049f710bb5f022727eb3ccb79f8542f2db4f02725c428eeeb6`.
- Both repeated license inventories were byte-identical, DC SHA
  `1574bbd8310f270324898fd0985e7724fab5fb9bdb1ec2767ed7585f43cdb95e`,
  N64 SHA `0b5b1f04172037569bc4b21bb34446dfa81a91dcfafd04fb5deaab63c31a2219`.
  Combined summary SHA
  `0a87760cb644f0c3edd012949fc1a1ea9e9b22c0799b31fc0da5723f5cf4f276`.

Stop at these start witnesses. A canonical target-SDK/release-source audit,
licensed real Dreamcast BIOS/game tests, actual libretro frontend route,
GPU driver and panel, audio output, controller, persistence and gameplay
measurements require separate owner review; no hardware or speed claim.
