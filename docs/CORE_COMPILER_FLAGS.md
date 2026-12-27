# H700 compiler flag readback and core comparison (task 28)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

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
| PPSSPP 2.0.2 | AArch64 only for this provider. [Provider CMake invocation](../tools/system/providers.sh) uses the generated Buildroot toolchain file. Buildroot's support/misc/toolchainfile.cmake.in seeds the base flags and sets the release flags to -DNDEBUG where not defined, not CMake's usual release -O3. Pinned root CMakeLists.txt also adds -O2 to project code; some third-party targets (for example Snappy) add their own -O3. No general -flto or explicit frame-pointer override for the birdOS AArch64 provider. Its upstream Cortex-A15 arm branch is not our route. |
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

The mGBA row is the c758314 make route. From 0756cfb the core builds with
CMake only, and cores.sh passes the same flags plus `-ffast-math`, since the
CMake target appends `-O3` after them ([GAMING_STACK](EMULATORS.md#mgba-version)).
The matched pair below predates that change.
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

### Genesis Plus GX PGO rehearsal (host build / QEMU-user, task 41)

A disposable rehearsal using locked `e48a3717`, the current source-prep
recipe, Debian AArch64 GCC 14.2 (not the birdOS SDK), and existing original
frame/continuity diagnostics passed. Unstripped baseline: 6,755,648 B;
instrumented: 10,909,696 B; profile-use: 6,499,576 B. Two sequential training
processes wrote 111 profile files with cumulative run counts 1 then 2; the
profile-use build rejected missing/mismatched profile warnings. Ten matched
ordinary callback pairs (including independent fresh state reads on the
held-out diagnostics) agreed, and libretro exports and dynamic dependencies
matched. Whole lab duration 131.9 s is not a speed measurement. No separate
held-out Mega Drive scene, hardware frame timing, instruction count, power
or production build was established.

The portable [single-command rehearsal](../tools/a53/check-genesis-pgo.py)
retains these controls in scratch, without selecting PGO in `cores.sh`. Supply
a clean, trusted Genesis source prepared with `check-recipe.py`'s locked
`stage_core` operations (including generated core-options and state patch),
not a compiled tree. The expected source manifest digest defaults to the
reviewed `be06709c…`; if sources change, repeat the independent source
review rather than silently substitute a different tree. Use an AArch64
`core-observe.c` built with the same target headers, GCC 14.2-compatible
profile tools and an explicit QEMU-user sysroot/library path. Set any
host cross-compiler loader paths before invoking. The work directory must
not exist; all artifacts and logs remain there.

```sh
python3 -B tools/a53/check-genesis-pgo.py \
  --prepared "$prepared" --work "$work" \
  --cc "$cc" --cxx "$cxx" --ar "$ar" --ranlib "$ranlib" \
  --gcov-dump "$gcov_dump" --readelf "$readelf" --nm "$nm" \
  --observer "$observe" --qemu "$qemu" --sysroot "$sysroot" \
  --library-path "$target_libraries"
```

The audited scratch run used exactly two 120+600-frame training journeys
(Mega Drive and SMS), with the independent SMS and Game Gear diagnostics
only in ordinary 120+240-frame validation. Baseline and profile-use each
run ten journeys; strict profile counts and fresh-state checks fail closed.
No timing claim follows from the size reduction. A full fresh replay of
the portable command in an independently extracted source tree passed
(126.1 s total lab time), with 111 profiles and the same ten exact normal
callback pairs. Direct `cmp` matched both uninstrumented baseline and
profile-use ELF bytes across the two roots, respectively SHA-256
`a687aba1f22e60830b951a4a2146bcf26e187fc888f0ccd71ed3702130d2126c` and
`271e3351899615fb7cba329e0b5c8cf93502b4caaaf54d9d2fe6708ef069c34a`.
The instrumented training ELF digests differed across roots; those
auxiliary binaries were not retained for a first-byte comparison. The
profile-use ELF is 256,072 bytes (3.79%) smaller, not evidence of lower
latency. The pinned SDK, additional independent scenes and exact
executed-instruction measurements remain open; no flags selected.

### Gambatte PGO and LTO rehearsal (host build / QEMU-user, task 41)

**Verified**, 2026-12-22, source at `4c2963a` plus the test-only harness
extension. Two independent preparations of the pinned `6924c76ba0`
source applied the current options/refusal/state patches and produced
the same 176-row source manifest (SHA-256
`6e32a2e7698b3b8c90122e541149a5f3ba46dbfc5da0ec8f02fc9f6c5a08cffa`).
Used the recipe's `platform=unix` and explicit lock version, Debian
AArch64 GCC 14.2.0-19cross1 / binutils 2.44, glibc cross sysroot, and
QEMU-user 10.0.13, not the pinned SDK. The observer used the exact locked
frontend header. No production flag change.

| Unstripped ELF | Bytes | Difference from baseline | SHA-256 |
| --- | ---: | ---: | --- |
| Current flags | 929056 | — | `668eb24a5d63da3e44bc78286da5afbe1df63e10c42ee5bc4236885c9c707243` |
| Profile-use | 870112 | -58944 (-6.34%) | `0ce655dc7a72811f685ae252212a3a548d66954825fd13a5f228e4a2407445a1` |
| Separate LTO | 835392 | -93664 (-10.08%) | `02adb56b01c2b1509ec1bcd9fe6206a6634efe1904103f168ebba3fd10dd361e` |

Both baseline and profile-use binaries were byte-identical across the
two independent preparations; the instrumented auxiliary ELF was
1,856,320 bytes with differing digests and was not retained for a byte
offset comparison. The two runs trained 43 distinct profiles; cumulative
run counts 1 then 2 and strict profile-use compile checks passed, with
unchanged profile bytes after use and LTO. The lab rerun took 70.4 s,
not a latency measurement. Both alternatives matched ten ordinary
callback comparisons against baseline, with exact exports/dependencies.
Frame and Color require changing picture, nonzero sound and input;
Save and Pair are independently authored ordinary RAM-progress probes
with changing sampled battery/RAM counters, not extra visual games.
Color uses the same original Frame program in the other hardware mode.

The initial raw state comparison failed even though the callback rows
matched. Repeated ordinary writes by the same binary at different wall
times also differed. Source `initstate.cpp` initializes both cartridge
clock records from wall time. A separate matched-clock replay then
confirmed raw state bytes, not normalized bytes: the complete baseline
and alternative write journeys ran concurrently inside a single wall
second and produced identical 59,982-byte Color and 35,406-byte Pair
states. The reusable check repeats that bracket for both PGO and LTO,
checks all 240 callback rows, fails on a matched-clock difference, and
reports an inconclusive comparison if three brackets miss. Both actual
alternatives passed on the full rerun. No change to the device clock,
serializer, existing states or production build. This is not evidence
of full RTC cartridge compatibility or broader game coverage.

Use the same command above with `--core gambatte --compare-lto`
and `--source-sha256` set to the verified manifest above, supplying a
fresh prepared Gambatte tree. LTO is the smaller tested candidate;
neither can be selected without matched instruction/latency and memory
measurements, broader independent held-out games and canonical/device
checks. Keep both alternatives off; the cloud size comparison alone
does not choose between them. Task 41 remains open.

### Matched normal core dispatch, not full frontend timing (task 41)

**Verified QEMU-user**, source at `7406b1d` plus the optional test-only
single-frame observer. The [source-built QEMU10.0.13 plugin facility](../tools/cloud/launcher-action-measurement.md#verified-per-instruction-plugin-dispatch-counts-task-54)
counts guest instruction dispatches, not retired instructions. Use the
same PGO command with paired `--marked-observer` and `--dispatch-plugin`
options. Build the separately marked observer from the same pinned
frontend header and target compiler, with `-DBIRD_CORE_FRAME_DISPATCH
-fno-pie -no-pie` and the normal dynamic `-ldl` link. Its two distinct
symbol PCs bracket exactly one observed `run_frame` call, including
frame-time and input/audio/video callbacks and their digest work, not
warm-up, loader, row formatting or state/memory observation. The
unmodified ordinary observer still drives the existing PGO training
and 240-call validation. Require the marked result to equal its already
verified ordinary row, followed by normal close; no count on a missed
marker, exceeded limit, nonzero exit or output mismatch. These are
core-plus-observer dispatch costs, not the frontend's whole real frame.

Gambatte fresh rerun reproduced the prior baseline, PGO and LTO ELF
hashes, all 43 profiles, ten ordinary exact callback pairs per
alternative and both exact clock-matched genuine held-out states.
For each of the two existing held-out fixtures, compare the single
normal call at index 120 (pulse pressed) and 135 (idle within the same
sequence), each in a fresh process. All 12 measured rows matched their
ordinary references:

| Gambatte held-out frame | Current flags | PGO use | Separate LTO |
| --- | ---: | ---: | ---: |
| Color 120 | 1,534,991 | 1,203,052 (-21.62%) | 1,455,696 (-5.17%) |
| Color 135 | 3,844,149 | 2,077,030 (-45.97%) | 3,739,520 (-2.72%) |
| Pair 120 | 1,582,333 | 1,358,233 (-14.16%) | 1,505,050 (-4.88%) |
| Pair 135 | 1,581,932 | 1,357,928 (-14.16%) | 1,504,668 (-4.88%) |

These bounded normal guest dispatch measurements favor PGO over LTO
for this small sample, despite LTO's smaller ELF. A more substantial
held-out title set (including independent visual programs), matched
SDK/whole frontend, first launch, frame tails, memory and physical
latency/power measurements are needed before selecting a flag. The
tool does not change ordinary fixtures, save checks or production
flags. Whole lab time 65.8 s is not a speed measurement.

Genesis Plus GX fresh prepared rerun also reproduced the established
baseline and PGO-use hashes, 111 cumulative profiles and exact
ordinary callback/ABI/dependency controls for both alternatives.
Separate LTO ELF 6,866,448 B (110,800 B larger than baseline), SHA-256
`ec47bbf06495f08e6213ecf251ceae83dd0908a927932476abba7ae4220e2866`.
All 12 marked rows matched their already validated ordinary reference:

| Genesis Plus GX held-out frame | Current flags | PGO use | Separate LTO |
| --- | ---: | ---: | ---: |
| SMS 120 | 2,809,918 | 2,658,011 (-5.41%) | 2,825,879 (+0.57%) |
| SMS 135 | 2,811,157 | 2,659,282 (-5.40%) | 2,826,894 (+0.56%) |
| GG 120 | 1,439,403 | 1,275,213 (-11.41%) | 1,455,696 (+1.13%) |
| GG 135 | 1,439,958 | 1,275,800 (-11.40%) | 1,456,023 (+1.12%) |

Do not choose LTO for this core merely because it helped another
core: dispatch increased in these matched normal samples, as did ELF
size. PGO merits further matched tests, not selection; the two held-out
fixtures are SMS and GG, still no independently authored held-out
Mega Drive scene. The 151.3 s complete lab time is not latency. No
physical or full frontend measurements, and neither option is enabled.

All 24 marked measurements (12 per provider) were then independently
repeated in new disposable process directories using the same verified
binary outputs and ordinary reference rows: every count matched its
first measurement. No output digest or integrity requirement was
relaxed. This closes the small, explicitly defined guest dispatch
comparison, not the wider task 41/device decision.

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
change. The other measured providers are below.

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

## Remaining matched ELF lanes (verified host)

Same Debian GCC 14.2.0-19cross1 and binutils 2.44 optimization
experiment at 3fca818. These use Debian target libraries (including
arm64 zlib 1.3.1 for Snes9x), not the canonical Buildroot SDK or its
runtime. Baselines include each core's existing compiler options.
The candidate adds LTO only where it is absent. No shipped flag changed.

| Core / ABI | .text B: current → candidate | Stripped ELF B: current → candidate | Mapped 4 KiB pages Δ (executable Δ) | Stripped SHA-256 prefixes |
| --- | ---: | ---: | ---: | --- |
| Genesis Plus GX / AArch64 | 1,235,324 → 1,317,784 | 6,493,576 → 6,558,792 | +9 (+11) | b9b3e62a5dd0 / 901df7b1d56f |
| mGBA / AArch64 | 744,120 → 744,120 | 2,536,632 → 2,536,632 | +0 (+0) | 3e36ca703763 / 3e36ca703763 |
| Snes9x / AArch64 | 1,494,232 → 1,494,232 | 2,242,344 → 2,242,344 | +0 (+0) | 548d0b7853a4 / 548d0b7853a4 |
| PCSX ReARMed / AArch64 | 852,444 → 871,840 | 1,719,200 → 1,715,808 | -4 (-3) | a7cfe90bab87 / c4072696a6fe |
| PCSX ReARMed / armhf | 938,720 → 977,140 | 1,385,860 → 1,383,332 | +6 (+7) | 8cf1292b62dc / f767de428f0b |

| AArch64 | Backward targets mod 8 = 0/4 | Static calls | Stack refs | Potential adjacent load-use |
| --- | ---: | ---: | ---: | ---: |
| Genesis Plus GX | 3583/2352 → 4175/3126 | 817 → 453 | 25,084 → 26,216 | 11,248 → 9,503 |
| mGBA | 3001/2504 → 3001/2504 | 239 → 239 | 10,577 → 10,577 | 4,149 → 4,149 |
| Snes9x | 7462/4406 → 7462/4406 | 407 → 407 | 23,544 → 23,544 | 9,165 → 9,165 |
| PCSX ReARMed | 4251/3061 → 4299/3227 | 754 → 509 | 16,650 → 15,960 | 4,173 → 4,222 |

All exported libretro names and dynamic dependency sets match within
each pair: 61 names for Genesis Plus GX, 25 for mGBA, 27 for Snes9x
and 54 on either PCSX ABI. The mGBA and Snes9x pairs were byte-identical
after strip (existing LTO, no change). Both ARM32 PCSX files report
hard-float ABI. These checks do not exercise the runtime.

The Genesis result is the opposite of Gambatte: LTO made code and
the stripped file larger. The AArch64 PCSX file shrank a little even
though its code grew. Do not use whole-file size as an instruction-cache
proxy. Keep the current flags until matched gameplay, startup and
save-state checks show a benefit. Use the two already-LTO cores as
controls, not as candidates for a new blanket flag.

### Reproduce the additional lanes

Use the preceding runner with the following changes:

1. Verify each provider archive against its row in
   [cores.lock](../tools/system/cores.lock) and prepare a clean source
   per ABI. Set `GIT_CEILING_DIRECTORIES="$W"` if the scratch directory
   is under a checkout, so an upstream makefile cannot inherit the
   enclosing branch revision. Genesis Plus GX and mGBA otherwise embed
   the parent Git revision. In this experiment that changed stripped
   hashes without changing the measured code and file-size deltas.
2. Verify `patches.tgz` against [sources](../tools/system/sources).
   Extract with `tar --strip-components=6 -xf patches.tgz --wildcards
   '*/projects/ROCKNIX/packages/emulators/libretro/*/patches/*'` into
   a separate directory. Follow [cores.sh](../tools/system/cores.sh)
   for the common and ABI-specific patches and the PCSX threaded
   renderer option (its named `sync` edit, not applying that old patch).
3. Replace the Gambatte options/patch setup and make arguments with
   the matching row below. Use the same fixed epoch and C/C++ flags.
   In the wrapper, skip addition if an argument already matches
   `-flto`, `-flto=*` or `-fno-lto`; apply the existing `-c|-shared`
   rule otherwise. For armhf use the ARM hard-float Debian compiler
   and binutils prefix `arm-linux-gnueabihf-` throughout and
   `LDFLAGS=-Wl,-z,noexecstack`. Keep the armhf vendor's H700 flags.

| Provider | Prep applied before copying the two trees | Arguments after `make -j8` |
| --- | --- | --- |
| Genesis Plus GX | `bash "$P/tools/system/core-options.sh" genesis_plus_gx` | `-f Makefile.libretro` |
| mGBA (c758314, before the CMake move) | `mgba-bank.patch`, then `mgba-settle.patch`; replace A35 with A53 only in the goadvance platform block | `-f Makefile.libretro platform=goadvance` |
| Snes9x | Target arm64 zlib headers and library in the Debian cross sysroot | `-C libretro` |
| PCSX ReARMed | H700 patch and exact threaded option above, with matching `aarch64` or `arm` directory | `-f Makefile.libretro platform=H700 GIT_VERSION="$revision"` |

The size/ELF readback is the same as above. Use the corresponding
`readelf -W --dyn-syms` and `readelf -d` for the exported `retro_*`
and DT_NEEDED comparisons. For page spans on either ABI:

```sh
python3 -B tools/a53/layout.py pages candidate.so --against control.so
```

For AArch64 instruction hints use
`python3 -B tools/a53/layout.py "$core" "$elf" --detail`.
Use the ARM32 mapping result, not the A64 instruction scanner, on armhf.
These are ELF mappings and static hints, not resident pages, executed
instruction counts or handheld timing.
