# H700 compiler flag readback and core comparison (task 28)

**Analysis / host recipe readback, dadd203.** No shipped flags changed.
Buildroot 2025.02.20 was verified against the locked archive. Resolving
both [AArch64](../tools/system/rg34xx_sp_defconfig) and
[armhf](../tools/system/armhf_defconfig) defconfigs with its printvars
gives GCC configured with --with-cpu=cortex-a53 on both; no separate
configured --with-arch or --with-tune. Armhf adds --with-mode=arm,
--with-fpu=neon-fp-armv8 and --with-float=hard. TARGET_CFLAGS and
TARGET_CXXFLAGS contain -O2 -g0 and fortify, not an LTO or frame-pointer
switch. The SDK can support LTO without using it.

| Consumer | What the recipe supplies |
| --- | --- |
| PPSSPP v1.20.2 | AArch64 only for this provider. [Provider CMake invocation](../tools/system/providers.sh) uses the generated Buildroot toolchain file. Buildroot's support/misc/toolchainfile.cmake.in seeds the base flags and sets the release flags to -DNDEBUG where not defined, not CMake's usual release -O3. Pinned root CMakeLists.txt also adds -O2 to project code; some third-party targets (for example Snappy) add their own -O3. No general -flto or explicit frame-pointer override for the birdOS AArch64 provider. Its upstream Cortex-A15 arm branch is not our route. |
| SDL2 2.30.12 | Both ABIs use the -O2 Buildroot autotools environment. The pinned SDL configure.ac promotes -O2 to -O3 only when the original CFLAGS is empty (line 149), not on this route. Buildroot package/sdl2/sdl2.mk adds -marm to CFLAGS only to override a Thumb selection; the selected armhf SDK already uses ARM mode. No recipe-level LTO or frame-pointer override. |
| Mesa 24.0.9 and PipeWire 1.2.8 | Both ABIs get TARGET_CFLAGS/CXXFLAGS as the Meson cross file's built-in arguments (Buildroot package/pkg-meson.mk and support/misc/cross-compilation.conf.in). A minimal reproduction with pinned Meson 1.7.0 emitted -O3 **before** the -O2 cross argument on both architectures. No LTO or frame-pointer switch in those common flags; this is not a per-unit production Ninja readback. [armhf.mk](../tools/system/armhf.mk) changes library/plugin paths, not compiler optimization. |

## Hot cores: actual make argument order

Pinned archives and matching vendor patches were verified/extracted, then
the [core recipe's](../tools/system/cores.sh) environment and platform
choices were expanded with make -n -B and Debian 14.2 cross tools.
Only PCSX has these specific hot-core builds in **both** ABIs; armhf
stages only PCSX, DeSmuME and Snes9x 2005 Plus, not the arm64 Snes9x
listed below. No change to DeSmuME is proposed.

| Core | ABI | Ordered optimization flags observed | LTO / explicit frame pointer |
| --- | --- | --- | --- |
| Gambatte | AArch64 | -mcpu=cortex-a53 -O2 -O2 | neither |
| Genesis Plus GX | AArch64 | -mcpu=cortex-a53 -O2 -O2 | neither |
| mGBA | AArch64 | -Ofast -Ofast -march=armv8-a+crc+fp+simd -mcpu=cortex-a53 -flto -fomit-frame-pointer -O3 (compile); link retains -Ofast and -flto | already LTO; omit explicit |
| Snes9x | AArch64 | -mcpu=cortex-a53 -O2 -flto -O3 -fomit-frame-pointer | already LTO; omit explicit |
| PCSX ReARMed | AArch64 / armhf | -mcpu=cortex-a53 -O2 -O3; armhf also passes -marm | neither in this H700 route |

No explicit pointer flag does not imply the compiler keeps every frame
pointer. “Enable A53 + LTO” is **not** a new setting for mGBA or Snes9x.
Use their existing builds as controls rather than claiming a speedup
from an unchanged setting. Do not remove explicit ISA features when
adding LTO to an otherwise matched build.

## PGO design only

Train on original homebrew and fixed input sequences. Freeze source, ABI,
core options, provider, save, scene length, and device governor/cap. Use a
boot-to-first-frame pass plus a fixed warm-up and 600 frames each across
Gambatte scrolling/audio, mGBA sprite/interrupt work, Snes9x scrolling and
audio, Genesis Plus GX scene changes, and PCSX CPU/GPU-heavy scenes. Give
each scene an equal weight across runs and keep a separate held-out scene
per provider. Keep PCSX profiles separate by ABI, and keep JIT setup,
steady-state, and save/reload as separate windows. Profile-generate and
profile-use must have matched source paths; verify all profile files are
consumed. Then compare size, p95/p99 frame time, first input/PCM/display,
audio underruns, save/restore replay and play-time power. Reject lost
correctness, boot/return regressions, or an improvement limited to the
training scene. Cloud ELF layout cannot establish hardware latency.
