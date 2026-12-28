# Whole pictures without source probes

See the [paired results](PAIRED.md) for repeated controls, all
27 switches together, picture 1 and the slowest later samples.

An instrumented function can have a different register allocation, or
lose a tail call. Use [window.py](window.py) to check a pair of builds
without `--probe`, `--work` or `--callouts`. First make the ordinary
correctness runs with the same optimization switches as in
[EXPERIMENTS.md](EXPERIMENTS.md). They provide the expected input,
settings, pixels, audio and state. Build the same pair without markers.
[audit.py](audit.py) checks **those very executables** in a separate
pass. No capture code, QEMU register reads or screenshots from this
audit enter the timing and counting passes.

Use the separate [interpreter call check](BLOCKS.md#when-a-different-link-changes-translated-calls)
if the translated instruction count changes after editing unrelated
code. A different link can change the cost of loading a call target.

## Display call

The [QEMU plugin](profile/window.c) locates the entry of
`sceDisplaySetFramebuf` using the unstripped executable, its `_start`
symbol and the relocated process entry point. Only the thread calling
that function contributes to the result. It must be the same thread at
every swap. For these loads the initial enable and 16 nonzero buffer
swaps must alternate between exactly two addresses with a stride of 512
and the 8888 format. The interval runs from function entry to function
entry. The correctness probe has its boundary slightly later, after
validation of the arguments. Both methods exclude startup before display
enable and termination after the last swap.

* The counting pass adds instructions and memory instructions to
  per-thread counters at the beginning of each QEMU block. Read the
  counts at consecutive swaps and take differences. This assumes a
  straight-line block completes without an intervening fault.
* The timing pass disables the additions. Only the display call has a
  runtime callback. It reads the monotonic clock and the calling thread's
  CPU clock. QEMU still checks for the symbol during translation. The
  softpipe render thread contributes no CPU time to the sample. Wall
  time includes waits for other threads.

The plugin smoke test uses an assembly loop unrolled into 16 intervals of
four instructions each, with one load, and checks every row. It also
requires positive timings with counters disabled.

In an identical-binary test on **calls** with the PPSSPP software
renderer, the later pictures averaged 1,193,242 instructions in one run
and 1,639,775 in the other. Tile work can move onto the emulation thread.
The corresponding host CPU means and maxima were 17.29 / 77.94 ms
(#13) and 11.78 / 30.88 ms (#2). The first pictures took 14,446,609 and
13,769,756 instructions, with CPU means and maxima of 511.89 / 591.77
and 565.94 / 643.34 ms. Use software rendering for correctness. Use
GLES for whole-picture comparisons in this setup.

## Checking the timing builds

[state.c](profile/state.c) observes the initial display enable and 16
swaps at function entry. It checks X0 against the relocated `mipsr4k`
symbol. It also finds the pointers to PSP memory and the stereo mix by
symbol. When `__AudioUpdate` stores zero to `audioMixing`, the plugin
reads the 64 stereo pairs that were just mixed. This works with the
headless sound output disabled. The guest still mixes all voices.

The plugin reads the CPU state, 32 or 64 MiB of RAM, VRAM and scratchpad
at each swap. The software renderer's 480×272 pixels come directly from
the alternating framebuffers. On GLES the external check uses the
release's own `--screenshot-at` and `--screenshot-render-target`. These
loads wait for vertical blank before each swap. The check requests a
render-target capture at 16.68 ms intervals in **emulated** time. It
discards startup images and requires the last 16 in order, with the
same RGBA bytes including alpha. It reads the headless writer's
bottom-up 512-pixel BGRA bitmap rows, keeping the visible 480. The
same run independently checks VRAM. It never uses VRAM as the GLES image.

This depends on the pinned field offsets, symbols, unstripped executable,
hardware block size and the swap pattern of these specific loads.
An unrelated program could present at different times. Every buffer
length and XXH3-128 digest must equal its original source-probe capture.
For each buffer on picture 3 a second digest after flipping its middle
byte's low bit must differ. Only private copies are changed. The raw
screenshots are temporary. `--audits` verifies the two SHA-256 binary
identities, reference digests, coverage of all requested loads, sample
records and fault results before starting the paired measurements.

New runs also record the SHA-256 of each count and timing CSV in
`window.json`. The report checks every file against the result for
that input, executable and repetition before printing any rows. The
reader tests change one instruction count and one wall time to values
that still pass the CSV checks. Both changes and a missing trace
entry fail the comparison. Older manifests without `traces` still
support the original checks on row order and contents.

## Reproduction

From the [README](README.md) working directory, `reference-gl` and
`experiment-gl` are the two checked result directories. Make two more
trees from the same archive. The following example isolates `--normals`.
Use the same switches on the instrumented and uninstrumented pairs.
Set `CXX` to the same AArch64 compiler or wrapper as in the toolchain.
Install the host's `libxxhash.so.0` for the GLES bitmap reader. Pass
the prepared PPSSPP directory as the second argument of the plugin
build so it also compiles `state.so` against the release's XXH3 header.

```sh
export CXX=aarch64-linux-gnu-g++
for src in raw-off raw-on; do
    "$lab/prepare.sh" ppsspp-2.0.2.tar.xz "$src"
done
"$lab/enable.sh" raw-off --egl --layout
"$lab/enable.sh" raw-on --egl --layout --normals
"$lab/profile/build.sh" /path/to/qemu/include/qemu raw-off
for src in raw-off raw-on; do
    "$lab/configure.sh" "$src" "$src-build" -DCMAKE_TOOLCHAIN_FILE="$lab/cross.cmake"
    python3 -B "$lab/../system/opt-check.py" "$src-build" 2
    python3 -B "$lab/check-build.py" "$src-build"
    ninja -C "$src-build" PPSSPPHeadless PPSSPPUnitTest
    aarch64-linux-gnu-readelf -hSWd "$src-build/PPSSPPHeadless" | grep -E 'Type:|Machine:| \.start |\(RELR\)'
    python3 -B "$lab/screens.py" "$src" "$src-build" "$src-screens" --control screens-control
    control=reference-gl
    if [ "$src" = raw-on ]; then control=experiment-gl; fi
    python3 -B "$lab/audit.py" --binary "$src-build/PPSSPPHeadless" --plugin state.so \
        --loads loads --control "$control" --out "$src-audit"
done
python3 -B "$lab/window.py" measure --loads loads --plugin window.so \
    --binaries raw-off-build/PPSSPPHeadless raw-on-build/PPSSPPHeadless \
    --checks reference-gl experiment-gl --audits raw-off-audit raw-on-audit --out windows
python3 -B "$lab/window.py" report windows
```

`--layout` generates the linker's `start.ld` with the provider's own
[order](../system/psp-start.txt) and [script](../system/start-order.awk)
and applies its link flags. The program is still headless. The set of
linked functions, library versions and physical addresses can differ
from the board's SDL executable. The release still uses `-O2`.

The driver checks the two captures and their hashes against the ELF
and INI inputs, records identities and writes fresh runs in **off, on,
on, off** timing order. Use `--repeat 4` for two such repetitions.
The report separates picture 1 and gives the slowest individual sample
and its picture index alongside the mean. It measures this host under
emulation. Only the handheld can determine cycles per picture.

## Reverse the first timing round

Repeat the same comparison with the second binary first. Use
fresh output directories and the same even `--repeat` for both
orders. Reverse all three pairs of arguments together. For
example, after preparing the builds above, use the following
commands for the skinning input.

```sh
python3 -B "$lab/window.py" measure --repeat 4 --only skin --loads loads --plugin window.so \
    --binaries raw-off-build/PPSSPPHeadless raw-on-build/PPSSPPHeadless \
    --checks reference-gl experiment-gl --audits raw-off-audit raw-on-audit --out first
python3 -B "$lab/window.py" measure --repeat 4 --only skin --loads loads --plugin window.so \
    --binaries raw-on-build/PPSSPPHeadless raw-off-build/PPSSPPHeadless \
    --checks experiment-gl reference-gl --audits raw-on-audit raw-off-audit --out second
python3 -B "$lab/window.py" order first second
```

In a single `report` the labels `off` and `on` refer to the
first and second argument slots. In `second` the candidate has
the `off` label. The `order` reader always reports **control →
candidate** with the control taken from the first slot of
`first`. ABBA and BAAB each describe two rounds, so `--repeat 4`
runs each sequence twice. A round starts one process per build.

The reader checks the CSV hashes and intervals in both runs.
It requires the same plugin, inputs and repetition count, with
the two executable, capture and audit hashes exchanged. It
rejects reused timing files. The test changes each identity,
removes the trace list and copies a timed run under its new
label with a matching hash. All fail. Keep the two `report`
outputs for counts, means and worst pictures. Use `order` to
compare the median CPU time, number of lower round means and
number of lower matched pictures. The last column gives each
round's change in mean thread CPU in ms, candidate minus control.
All comparisons use nanoseconds before rounding.
