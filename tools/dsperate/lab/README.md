# Count DSperate drawing on a Cortex-A53

These are generated workloads. They contain no game data. The lab uses
[the same source](../source.lock), omits the analog database, applies
`save-writer` and then [the series](../series). It builds the headless
program and tests. Nothing here runs in a game.

## Build two versions

On Linux with CMake, Ninja, an AArch64 cross GCC and a plugin-enabled
qemu-aarch64, start in the birdOS root. Use a new folder for each version.
The example uses Debian's cross libraries.

```sh
lab=tools/dsperate/lab
out=$PWD/kernel/work/ds-model
mkdir -p "$out"
read -r sha name url < tools/dsperate/source.lock
curl -fL "$url" -o "$out/$name"
THROUGH=state-arrays "$lab/build.sh" "$out/$name" "$out/base"
"$lab/build.sh" "$out/$name" "$out/new"
export QEMU_LD_PREFIX=/usr/aarch64-linux-gnu
python3 -B tools/a53/cycles.py build "$out/cycles.so" --headers "$QEMU_PLUGIN_HEADERS"
```

`THROUGH` stops after the named patch. Use `-DCMAKE_CXX_FLAGS=-DDS_NO_...`
as the last argument to disable a change in a complete build.
For quicker comparisons add `-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF`
to **both** builds. The system normally links with LTO. Use `CROSS=0`
for the host's scalar renderer, useful with sanitizers.

## Measure the work

```sh
bin=$out/new/build/tests
for shape in short long town race flat; do
    DS_PROFILE=2 DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/raster_cost" 32 "$shape"
    python3 -B "$lab/count.py" --plugin "$out/cycles.so" --families 16 "$bin/raster_cost" 2 "$shape"
done
python3 -B "$lab/count.py" --plugin "$out/cycles.so" --bins fwd "$bin/raster_cost" 2 short
python3 -B "$lab/count.py" --plugin "$out/cycles.so" "$bin/geometry_cost" 2 short
python3 -B "$lab/count.py" --plugin "$out/cycles.so" "$bin/layers_cost" 4
```

To reproduce a mean in [the results](RESULTS.md), run the exact same
pictures through both versions. The comparison fails on different output
or a missing marker. It prints the two counts for each picture and the
means for cycles, instructions and cache misses. QEMU reserves 256 GiB
of **virtual address space** for this test. That fits both 16 GiB fastmem
views and stabilizes code addresses for the model's branch predictor.
Use a 64-bit host. The handheld needs no extra RAM. Repeat with `long`,
`--bins fwd` or the two `geometry_cost` executables as needed.

```sh
python3 -B "$lab/count.py" --plugin "$out/cycles.so" \
    --against "$out/base/build/tests/raster_cost" --through 4 "$bin/raster_cost" 2 short
```

[shapes.h](shapes.h) sends perspective quads with sloping edges,
textures, random palettes, varying color, alpha and depth through the DS
command port. The two calibrated scenes vary sizes, counts and where
polygons overlap. The last two rows keep the original kart.cpp sizes.
These counts come from 32 pictures each on the patched AArch64 control.
Dots are clipped span lengths before the depth test. A hidden line has
dots but passes depth at neither layer, including the layer under an edge.

| Scene | Polygons per picture | Lines per picture | Dots per line | Hidden lines |
| --- | ---: | ---: | ---: | ---: |
| short | 1,332 | 8,618 | 8.49 | 24.54% |
| long | 435 | 2,022 | 35.38 | 7.21% |
| town | 1,340 | 10,029 | 25.70 | 18.62% |
| race | 704 | 3,068 | 30.63 | 9.29% |

`flat` keeps town but removes perspective slopes. The optional final
argument of raster_cost selects one size group from 0 to 6. The geometry
test also takes `strip` and `wide` for tied keys, manual translucent
ordering and large viewport products. It checks stable order and hashes
the sorted lists and vertices. The 2D test drives both engines, including
the mix of 3D and backgrounds. Use `layers_cost 1200 0 7305` to vary
registers and sprites and compare 2,400 hashes.

[The model](../../a53/README.md#where-a-program-would-lose-cycles)
starts with cold caches at the first marker. The last picture alone is
marked for raster and geometry. The raster includes texture preparation
and the final pass. Geometry covers command replay and sorting at VBlank.
For layers divide the total by the picture count. The hashes and scene
generation for 3D are outside the markers. Profile counters are off.
Each run uses one caller. `--bins fwd` draws eight bins on one renderer,
`--bins each` initializes the worker for each bin. Neither measures
scheduling, cache sharing or time waiting on the handheld.

## Compare

```sh
python3 -B "$lab/compare.py" "$out/base/build" "$out/base/build" "$out/new/build" --qemu qemu-aarch64
```

The first path supplies an inline redraw with reuse disabled. Each following
build runs the three tests and the calibrated scenes. Default coverage
is 1,200 random render pictures and 1,260 reuse pictures per mode.
The modes cover inline drawing, two ways to draw eight bins inline,
inline drawing alongside the geometry thread, and pools with one and
three band workers. The GPU unit test includes direct 2D scanline calls.
Only the scenes exercise the full raster split. For a native run omit
`--qemu`. Compare builds with the same target and compiler.

Add `--extra` to check the kernel tests, the geometry thread test,
list order and vertex values, both 2D engines, and the display register
journal. The 2,400-image 2D test temporarily holds about 450 MiB of
output to keep hashing outside the cycle counter. To measure the display
journal alone, pass `display_cost 64` to count.py. Each batch queues
and replays 192 writes on each engine, cycling through byte, halfword
and word writes. This isolates cost per write. A game may write the
display register only a handful of times.

For the six [test programs](../programs/README.md), run the ARM64 JIT and
the interpreter for 1,810 pictures each. The script uses new directories,
checks the programs' completion signals and compares both screens' hashes,
the final pixels and **all** raw PCM against the corresponding control.

```sh
QEMU=qemu-aarch64 "$lab/programs.sh" "$out/base/build" "$out/base-play"
QEMU=qemu-aarch64 "$lab/programs.sh" "$out/new/build" "$out/new-play" "$out/base-play"
```

Omit `QEMU` on AArch64. Use a runner that reports the ARM counter
frequency (`cntfrq_el0`). A zero value prevents the profiler printing
the capture count the blend test requires.

## Sanitizers

Use separate native builds on Linux. The native renderer also allows
ThreadSanitizer to observe the actual host threads. Raise the stack limit
for the tests that put an entire machine on the stack.

```sh
ulimit -s 65536
for kind in address thread; do
    flags="-O1 -g1 -DNDEBUG -fno-omit-frame-pointer -fno-pie -fsanitize=$kind"
    CROSS=0 "$lab/build.sh" "$out/$name" "$out/$kind" \
        -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF -DCMAKE_EXE_LINKER_FLAGS=-no-pie \
        "-DCMAKE_C_FLAGS_RELEASE=$flags" "-DCMAKE_CXX_FLAGS_RELEASE=$flags"
    python3 -B "$lab/compare.py" "$out/$kind/build" "$out/$kind/build" --seeds 3 --again 1
done
```

For the ARM64 vector kernels, repeat the address build with `CROSS=1` and
a matching ARM64 libasan. When using QEMU user mode set
`ASAN_OPTIONS=detect_leaks=0` and check leaks in the native build.
