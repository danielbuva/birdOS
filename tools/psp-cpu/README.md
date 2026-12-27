# PPSSPP CPU experiments

Offline only. Nothing here runs in the provider recipe. The control starts from
the SHA-256 in [providers.sources](../system/providers.sources) and applies the
four patches and copied headers in [provider order](../system/providers.sh).
Use the release archive, which includes pspautotests and the submodules.

From the repository root, with CMake 3.31, Ninja and a Linux AArch64 toolchain
with GLES, EGL, zlib and libpng, run

```sh
lab=$PWD/tools/psp-cpu
mkdir -p kernel/work/psp-cpu
cd kernel/work/psp-cpu
curl -fLO "$(awk '$2=="ppsspp-2.0.2.tar.xz"{print $3}' "$lab/../system/providers.sources")"
"$lab/prepare.sh" ppsspp-2.0.2.tar.xz base
"$lab/configure.sh" base build -DCMAKE_TOOLCHAIN_FILE="$lab/cross.cmake"
python3 -B "$lab/check-build.py" build
ninja -C build PPSSPPHeadless PPSSPPUnitTest
```

The example toolchain assumes Debian multiarch. For a private sysroot,
set its paths and keep both compilers at `-mcpu=cortex-a53`. This uses the release core at the provider's default
`-O2` with the headless and test frontends, bundled FFmpeg and no Wayland.
The SDL window, board sysroot, provider link order and physical GPU are
outside this test.

## Inputs

Build with [PSPDEV for Debian](https://github.com/pspdev/pspdev/releases/tag/v20261203)
(`pspdev-debian-latest.tar.gz`, SHA-256
`63ace3d6269e5ab213dcb787237f4904ffc01a91c5dbedbc83cf616cf4ec892b`).
Export `PSPDEV` pointing to its extracted directory and put `$PSPDEV/bin`
on PATH. Run `"$lab/loads/build.sh" loads`. Only the seven resulting ELF
files are run. No downloaded art, music, user input or card data is needed.

* **integer** mixes shifts, bit fields and data-dependent loads/stores in 16 KiB.
* **vector** uses aligned quad loads, products, sums, differences and dot
  products. The full outputs go to RAM.
* **skin** builds the SDK's BSD-licensed GU skinning example by Jesper
  Svennevid and Renaldas Zioma locally, with a fixed stop and stereo probe.
  Four indexed cylinders use eight weights per vertex and moving bones.
* **draws** changes scissor, pixel mask and shading around 512 small sprites.
* **textures** draws a grid of 256 sprites per picture from 128 distinct
  indexed 64×64 images. Each sprite reloads a 256-color palette from 64
  banks. The image and palette pairs change between pictures.
* **sas** feeds the PSP SAS mixer 32 looping mono PCM sources with independent
  loop points, pitches and channel volumes. It checks that all voices are
  still playing and queues the actual stereo mix. This does not test ATRAC.
* **calls** makes 2,048 indirect calls per picture across 256 short functions
  in changing order. Every target queries the kernel for thread ID or
  priority. Its result contributes to RAM, pixels and samples.

All run for 16 buffer swaps. Picture 12 doubles the loop count in integer,
vector and draws. Each load queues 704 stereo sample pairs
per picture. The build checks the sample source before editing a private
copy. Neither its source nor any SDK/test binaries are redistributed here.

## Measurement

Use a disposable Linux working directory as above. The measurement and
offscreen GLES patches are separate, opt-in changes. The latter reuses
PPSSPP's EGL pbuffer support in its Linux headless frontend. Enable both
on the freshly prepared tree and rebuild. No board binary loads these probes.

```sh
"$lab/enable.sh" base --probe --egl
ninja -C build PPSSPPHeadless PPSSPPUnitTest
python3 -B "$lab/test.py"
python3 -B "$lab/upstream.py" base build control
```

Use QEMU 10 Linux user mode with plugin support, the matching
`include/qemu/qemu-plugin.h`, host C compiler, glib development headers
and pkg-config. Check that `qemu-aarch64 -help` lists `-plugin`.
Set `QEMU_LD_PREFIX` to the AArch64 sysroot. Put that QEMU on PATH.
For GLES, install the target Mesa EGL and software rasterizer in that
sysroot. Set the vendor and driver paths to those of the target if necessary.
The smoke test compiles with `aarch64-linux-gnu-g++` (or `CXX`) and must
count four outer and three inner instructions. The test does not require
hardware performance counters.

```sh
"$lab/profile/build.sh" /path/to/qemu/include/qemu
export EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=softpipe
run_psp_loads() {
    python3 -B "$lab/run.py" --binary build/PPSSPPHeadless --plugin count.so --loads loads "$@"
}
run_psp_loads --out control --faults
run_psp_loads --out software --graphics software
python3 -B "$lab/report.py" control
```

Both runners append [bird.ini](bird.ini) after the headless defaults.
The capture and measurement paths reject any effective
`SkipGPUReadbackMode` other than 1. Explicit test readbacks run only in
the separate correctness pass. Each invocation gets a new empty memory stick. Use a fresh output directory
for each build. `upstream.py` requires all 54 shipped PRXs, the corresponding
reference files and successful comparisons, plus Arm64Emitter, VertexJit,
IRPassSimplify, strict CPUEquivalence, CPURoundingMode and VFPUDotJit.
This runs the release archive's own tests locally. Their placeholder license
does not establish redistribution permission.

### What is counted

1. The initial display enable starts the interval. The next 16 completed
   list submissions each end at a buffer swap. This is a boundary for these
   loads only. The first picture includes cold translation after display
   enable. Startup and shutdown outside the interval are excluded.
2. A correctness run checks the synchronized 480×272 render target including
   alpha, all signed 32-bit stereo mixer samples before the output gain and
   resampler, full mapped main RAM, VRAM, scratchpad, integer, FP and vector
   registers, VFPU controls and PC/HI/LO/FCR31/condition/address. Compare
   byte lengths and XXH3-128 for each part on each picture. The runner also
   checks format, activity and changing pixels. With `--faults`, ten extra
   integer runs each flip one bit of a different captured buffer before
   hashing. Each must fail only the expected part on picture 3.
3. A separate plugin run counts executed AArch64 instructions, memory
   instructions (including pairs and prefetch) and thread CPU ns by picture
   and Linux user-mode vCPU. The thread that swaps is marked `emu`. Fixed
   code, dot helpers and translated blocks are identified by their actual
   allocated code ranges. Scoped regions include callees, except work charged
   to an inner scope. `draw` includes GE command handling and submission,
   `state` covers GLES state application, `vertex` includes the generated
   decoder, `skin` and `transform` separate software work, and `render`
   includes the GL queue or software tiles. The `texture` and `palette`
   scopes cover texture application and CLUT loads. `sas` and `voice`
   separate the SAS mix from its per-voice work, and `syscall` counts the
   two HLE dispatch wrappers. `other` retains the remainder.
   A counter at the start of each straight-line segment assumes completion
   without a mid-block fault. A worker can be processing an earlier submission
   when the emulation thread swaps. Its row counts work during the interval.
4. Three further runs without the plugin or readbacks give wall time and emulation
   thread CPU time. The same measurement build retains no-op
   markers and timer calls. The tables separate picture 1 from pictures
   2–16. Timing cells give the mean and **largest individual sample** with
   its picture number. Totals count only the emulation thread. The GLES
   report excludes the entire softpipe render thread, including its
   unscoped work. Wall time can still include waiting for it. The local CSV
   retains thread detail. Plugin CPU time includes QEMU compilation and instrumentation.
   None of these times measure A53 cycles or physical presentation latency.
