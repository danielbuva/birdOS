# Whole pictures without source probes

An instrumented function can have a different register allocation, or
lose a tail call. Use [window.py](window.py) to check a pair of builds
without `--probe`, `--work` or `--callouts`. First make the ordinary
correctness runs with the same optimization switches as in
[EXPERIMENTS.md](EXPERIMENTS.md). They provide the expected input,
settings, pixels, audio and state. The raw executables must be separate
builds of the same pair. They cannot supply their own memory or sound
captures. The extra [GLES screenshot checks](screens.py) work on both.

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

## Reproduction

From the [README](README.md) working directory, `reference-gl` and
`experiment-gl` are the two checked result directories. Make two more
trees from the same archive. The following example isolates `--normals`.
Use the same switches on the instrumented and uninstrumented pairs.
Set `CXX` to the same AArch64 compiler or wrapper as in the toolchain.

```sh
export CXX=aarch64-linux-gnu-g++
for src in raw-off raw-on; do
    "$lab/prepare.sh" ppsspp-2.0.2.tar.xz "$src"
done
"$lab/enable.sh" raw-off --egl --layout
"$lab/enable.sh" raw-on --egl --layout --normals
for src in raw-off raw-on; do
    "$lab/configure.sh" "$src" "$src-build" -DCMAKE_TOOLCHAIN_FILE="$lab/cross.cmake"
    python3 -B "$lab/../system/opt-check.py" "$src-build" 2
    python3 -B "$lab/check-build.py" "$src-build"
    ninja -C "$src-build" PPSSPPHeadless PPSSPPUnitTest
    aarch64-linux-gnu-readelf -hSWd "$src-build/PPSSPPHeadless" | grep -E 'Type:|Machine:| \.start |\(RELR\)'
    python3 -B "$lab/screens.py" "$src" "$src-build" "$src-screens" --control screens-control
done
python3 -B "$lab/window.py" measure --loads loads --plugin window.so \
    --binaries raw-off-build/PPSSPPHeadless raw-on-build/PPSSPPHeadless \
    --checks reference-gl experiment-gl --out windows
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
