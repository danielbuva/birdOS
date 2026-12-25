# Matched kernel compiler experiment (host / guest, unselected)

Tested source baseline a3159c82f5008b5a1a8c4e4fe8b79f3f44568daa, Linux
7.0.11 exact locked archive e56c8356… and selected vendor patches.
Current main subsequently enables another owner's drivers-beside
change, so this is a matched comparison of the tested base only.
No recipe, active kernel, loader, module or installed-state change.

Three nondefault switches were applied **only** in a disposable recipe
copy: small_parts=1, unused_calls_off=1, only_a53=1. Panel early=1,
rates=0, light=0; expected A53 config changes pass. The ARM64 compiler
is rootless Debian GCC14.2 or Clang19.1.7/LLD19. The compiler-derived
Kconfig delta is recorded in compiler-config-diff.txt. The Clang
auto-added optional 32-bit vDSO was kept off in the comparison to match
the GCC recipe control without a compat cross compiler. Not a proposal
to remove support from a real system. Clang pair differs only the
four LTO symbols in lto-config-diff.txt.

| Arm | Raw Image bytes | branch.py + zstd frame bytes | Build elapsed, cloud |
|---|---:|---:|---:|
| GCC | 13,056,008 | 4,815,120 | 5m43.627s |
| Clang no-LTO | 13,273,096 | 4,857,857 | 7m40.544s |
| Clang ThinLTO | 13,862,920 | 4,992,739 | 8m31.789s |

Frames are Zstd 1.5.7 level 19 single-thread, checksum, before the same
16-byte marker. ThinLTO grows the packed frame by 134,882 B vs Clang
(+2.78%) and 177,619 B vs GCC (+3.69%). All three original and revised
panel final DTBs are byte-identical to the pinned recipe hashes
cd9d2648… and 2b9331a6…. No device timing from build times.

## Guest

QEMU 8.2.2 exact archive
847346c1b82c1a54b2c38f6edbd85549edeb17430b7d4d3da12620e2962bc4f3,
current h700-qemu.patch applied zero fuzz, read-only profiling plugin
does not change guest state. Original-panel model, 2 GiB, four A53,
single-thread TCG, icount shift=0,sleep=off, same final DTB, fixed
simulated card. Actual existing play-calls.c compiled static ARM64 as
PID1. Synthetic 128 MiB ordinary regular-file image with FAT32 p1
(48 MiB; deterministic 64 KiB e.dtb and dummy SYSTEM files) and raw p2.
Nothing installed. Three independent runs per arm; every run completes
all ten calls and exits to the model power-off.

| Median work marker or call | GCC | Clang | ThinLTO |
|---|---:|---:|---:|
| Boot core 0 to first program | 49,837,397 | 39,769,923 | 30,459,022 |
| All core instruction callbacks to first program | 92,294,541 | 87,003,488 | 89,229,741 |
| button-event | 4559 | 4302 | 4338 |
| wayland-message | 5307 | 4693 | 4770 |
| event-wait | 2638 | 2623 | 2681 |
| timer | 4065 | 3942 | 3967 |
| udp-packet | 8499 | 7275 | 7496 |
| file-cached-48k | 24504 | 24449 | 24580 |
| card-read-64k | 515992 | 1565106 | 515340 |
| file-open | 4344 | 3938 | 4057 |
| screen-ioctl | 907 | 830 | 835 |
| gpu-buffer | 103422 | 95297 | 97071 |

Boot entry moved among CPUs across runs. Core0 only is therefore not
a wall-latency proxy; all-core count is also total work, not critical
path. Call data are the existing benchmark's virtual-clock counts,
including emulated I/O scheduling; card-read64k varies substantially
even within GCC, 515,952–2,969,493. All individual values, including
entry CPU, in results.json. Older reference build 36.5M boot-core
instructions used a different base/toolchain; do not compare directly.
Plain Clang lowers all-core count by 5.73% vs GCC here; LTO increases
it by 2.56% vs plain Clang and loses most comparable call counts.

This is a first-program fixture, not real menu/application readiness.
No full SYSTEM, modules build, physical GPU/input/audio/SD, resume,
energy or actual screen timings verified. In this matched source slice
LTO loses size and most call-count comparisons. Keep off. Plain Clang
merits an owner-controlled later physical comparison, not a selection.

## Reproduce the marker

Build the H700 model with its existing patch, AArch64 system target,
TCG single-thread and plugins enabled. Compile boot-count.c as a
shared plugin against the matching QEMU plugin headers; it only counts
instruction callbacks from the known kernel start to the first static
PID1 entry. For each exact Image, derive start_kernel from its System.map
and the entry point from the corresponding static play-calls ELF.
Pass those hexadecimal values as start= and entry= plugin options.
The plugin reports both core0 and all-core counts, including entry CPU.
Use the existing play-calls.c without changing its code or Kconfig.
Keep the initrd, virtual card, DTB, compiler controls and modeled
clock identical across experiments.

## AutoFDO

Pinned Linux 7.0.11 selects ARCH_SUPPORTS_AUTOFDO_CLANG only on x86.
Trying to enable AUTOFDO_CLANG in the Clang ARM64 scratch configuration
and running olddefconfig left the baseline config byte-identical.
Current upstream documentation describes ARM64 SPE/ETM profiling after
the pinned version; the actual H700 model and this VM have not supplied a
representative supported profile. Leave the option unselected; do not
force Kconfig or alter protection requirements to obtain a profile.
See https://docs.kernel.org/dev-tools/autofdo.html.
