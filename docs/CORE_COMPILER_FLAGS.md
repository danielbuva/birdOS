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

## Gambatte AArch64 ELF pair (verified host)

One provider measured; this is not the Buildroot SDK output or a gameplay
test. Both clean trees used the lock's 6924c76ba0 source, generated options and
the birdOS refused-state patch. There are no Gambatte vendor patches in the
locked ROCKNIX tarball. The Debian GCC 14.2.0-19cross1 / binutils 2.44
experiment reproduced the optimization order above with a Debian glibc
sysroot. Only the second build adds LTO to compilation and the shared link.

| Metric | Current optimization flags | + LTO |
| --- | ---: | ---: |
| .text (B) | 248,572 | 216,740 |
| .rodata (B) | 311,120 | 311,031 |
| Stripped ELF (B) | 793,264 | 727,576 |
| Static backward targets, mod 8 = 0 / 4 | 780 / 466 | 583 / 405 |
| Static calls / stack references | 491 / 5,133 | 203 / 3,412 |
| Static possible adjacent load-use sites | 963 | 831 |

LTO reduced .text by 31,832 B (12.8%) and the stripped ELF by 65,688 B
(8.3%). All 46 exported retro_* names and the three DT_NEEDED entries
matched. Stripped SHA-256 prefixes: 2b0b651e9321 / 135fcf62189d.
The layout scan is static: the share of 8-byte-aligned backward targets
fell (62.6% to 59.0%). Smaller counts do not prove faster hot loops,
better frame pacing or lower memory residency. Verify homebrew replay
and save/restore, then compare matched p95/p99 frame times before any flag
change. Genesis Plus GX, PCSX and the existing-LTO controls remain open.

### Reproduce this pair

From a clean checkout, set `R` to an extracted Debian cross-tool root
with gcc/g++-14-aarch64-linux-gnu, binutils-aarch64-linux-gnu, the arm64
cross libc and libstdc++ development packages (and unversioned compiler
wrappers). Put LLVM 19's llvm-objdump on PATH. Run:

```bash
set -euo pipefail
P=$PWD
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
export PATH="$R/usr/bin:$PATH"
export LD_LIBRARY_PATH="$R/usr/lib/x86_64-linux-gnu"
export BIRD_CROSS="$R/usr/bin" BIRD_SYSROOT="$R"
export CFLAGS='-mcpu=cortex-a53 -O2' CXXFLAGS='-mcpu=cortex-a53 -O2'
export SOURCE_DATE_EPOCH=1794939800
read -r hash owner package path repo revision < <(
    awk '$2=="gambatte"' tools/system/cores.lock)
curl -fsSL "https://codeload.github.com/$repo/tar.gz/$revision" -o "$W/core.tgz"
echo "$hash  $W/core.tgz" | sha256sum -c
mkdir "$W/source"
tar xf "$W/core.tgz" --strip-components=1 -C "$W/source"
(cd "$W/source"
 bash "$P/tools/system/core-options.sh" gambatte
 patch --fuzz=0 -p1 <"$P/tools/system/gambatte-refuse.patch")
cat >"$W/cc" <<'SH'
#!/bin/bash
set -eu
kind=gcc
[[ ${0##*/} != cxx ]] || kind=g++
extra=()
if [[ $BIRD_LTO = 1 ]]; then
    for i in "$@"; do
        if [[ $i = -c || $i = -shared ]]; then extra=(-flto); break; fi
    done
fi
exec "$BIRD_CROSS/aarch64-linux-gnu-$kind" --sysroot="$BIRD_SYSROOT" "$@" "${extra[@]}"
SH
chmod +x "$W/cc"
ln -s cc "$W/cxx"
for lane in 0 1; do
    cp -a "$W/source" "$W/$lane"
    (cd "$W/$lane"
     BIRD_LTO=$lane make -j8 -f Makefile.libretro platform=unix \
         "GIT_VERSION=\" ${revision:0:10}\"" CC="$W/cc" CXX="$W/cxx" \
         AR=aarch64-linux-gnu-ar RANLIB=aarch64-linux-gnu-ranlib)
    elf="$W/$lane/gambatte_libretro.so"
    aarch64-linux-gnu-size -A "$elf"
    aarch64-linux-gnu-strip -o "$W/$lane.so" "$elf"
    stat -c %s "$W/$lane.so"
    sha256sum "$W/$lane.so"
    python3 -B tools/a53/layout.py gambatte "$elf" --detail
done
```
