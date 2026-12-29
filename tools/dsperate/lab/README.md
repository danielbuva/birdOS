# Count DSperate drawing on a Cortex-A53

These are generated workloads. They contain no game data. The lab uses
[the same source](../source.lock). It leaves out the analog database,
upstream scenes and bundled compiler profiles. It applies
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

## Repeat with a fresh compiler profile

Use [profile.sh](profile.sh) in a new directory per version. Each pair
gets exactly the same generated training inputs. The instrumented code
and its counts come from that version alone. Do this **again** for each
switch under test. The plain builds below also use the combined
`drawing` executable to keep the link layout comparable.

```sh
for version in state-arrays fixed-sides; do
    THROUGH=$version DRAWING_ONLY=1 "$lab/build.sh" "$out/$name" "$out/$version-plain"
    THROUGH=$version "$lab/profile.sh" "$out/$name" "$out/$version-pgo"
done
cmp "$out/state-arrays-pgo/training.out" "$out/fixed-sides-pgo/training.out"
for mode in plain pgo; do
    before=$out/state-arrays-$mode/build/tests/drawing
    after=$out/fixed-sides-$mode/build/tests/drawing
    python3 -B "$lab/count.py" --plugin "$out/cycles.so" --against "$before" --through 4 "$after" raster 2 short
    python3 -B "$lab/count.py" --plugin "$out/cycles.so" --against "$before" --through 4 "$after" raster 2 long
done
```

To reproduce all columns at once, give [table.py](table.py) the paths
without the `-plain` and `-pgo` suffixes. It checks the build flags,
training output, profile files and every picture against the first
version. It reports mean cycles per marked interval and the executable's
section sizes. Use [count.py](count.py) for the individual measurements.

```sh
python3 -B "$lab/table.py" --fit --plugin "$out/cycles.so" raster "$out/state-arrays" "$out/fixed-sides"
```

For `raster`, `--fit` also runs a separate census on each binary.
It subtracts the first picture from the first four to count exactly the
lines and dots that contributed to the three measurements. It checks
that the census did not change a picture or the amount of work. The
reader solves `cycles = lines × line_cost + dots × dot_cost` on the two
scenes using the unrounded totals. Setup per polygon, overdraw and
frame overhead are folded into the two coefficients.

The four subcommands are `raster`, `geometry`, `layers` and `display`.
They take the same arguments as the standalone cost programs below.
[train.sh](train.sh) runs them without the plug-in, using separate
random seeds for training, inline drawing and both bin preparation paths.
The strip and wide tests use fixed commands. The profile has no frame
captures or game input. Generated counts stay in the build directory.

The compiler collects atomic counters with `-fprofile-generate`, then
uses `-fprofile-use`, `-fprofile-correction` and
`-fprofile-partial-training` as in
[the recipe](../../system/dsperate.sh). Both configurations use the
same source and object paths. The build checks the compiler fingerprint,
records hashes of the counts, and rejects mismatches and missing counts
for linked files. It also rejects missing function profiles inside a file.
Changing the absolute source path can invalidate local function IDs
even when GCC finds the right file and accepts its control flow.
GCC will also request counts when compiling archive
members the linker never uses, such as the PC sampler. The lab checks
those warnings against `build/drawing.map`.
A later training process could overwrite counters from an earlier
one, leaving a usable file that represents only part of the training.
[train.sh](train.sh) rejects GCC runtime diagnostics before recording
the hashes. It checks for 94 output rows plus 40 with `TRAIN_TEXELS=1`
and 16 with `TRAIN_POOL=1`. Keep `training.err`, `training.out`,
`use.log` and the profile directory with each measurement. The lab's
whole profile is tied to that lab build.

The table reader also compares separately linked drivers. It
checks the profile directory in CMake, compiler fingerprint, counts
and training output before pricing each pair. It compares the GPU
sources, C++ flags and tuning of the plain and profiled builds of
each version. This catches a switch applied to only one of the two.
Keep the extracted source directories through this check. Every
timed picture must match across versions and compiler modes.

* `mixed` measures pictures 2–9 of each held-out scene. Link
  `varied_cost` in the plain build and after training in the PGO build.
  Only the emulator code in that driver has a profile.
* `texture` compares pictures 2–4 of each size and format, plus the
  first decode of format 5. Set
  `TRAIN_TEXELS=1` for both builds of every version.
* `submit` compares the caller's work to start three workers on
  pictures 2–4. Set `TRAIN_POOL=1` for both builds of every version.
  The workers run, and the output check waits for them outside the
  measured interval. Their own cycles are absent from this table.
* `workers` counts each worker in a [replay](#count-the-three-workers)
  of the submitted bins. Use the same pool builds.

For example, to check how the two calibrated shapes transfer to the
mixed scenes, keep the same builds and link one additional driver.

```sh
for version in state-arrays fixed-sides; do
    for mode in plain pgo; do
        ninja -C "$out/$version-$mode/build" varied_cost
    done
done
python3 -B "$lab/table.py" --plugin "$out/cycles.so" mixed "$out/state-arrays" "$out/fixed-sides"
```

To check the same compiled core after training, build the test drivers
after `profile.sh` finishes. They do not contribute any counts. An
untrained test translation unit can produce a missing-profile warning.
The training check for the linked drawing workload runs first.

```sh
ninja -C "$out/fixed-sides-pgo/build" render3d_scenes again_scenes test_gpu raster_cost \
    fixed_cases segment_cases span_cases footprint
```

### Check a rollback in the complete series

First measure successive patches with `THROUGH`. A later change can
make an earlier one less useful. To see what a patch still buys in the
combined build, leave `THROUGH` unset and disable just that patch.
This example trains on all three drivers. It uses 150 lines of training
output per build. Keep the enabled pair and use a new prefix for each
further rollback.

```sh
(
    set -e
    unset THROUGH
    export TRAIN_TEXELS=1 TRAIN_POOL=1 DRAWING_ONLY=1
    for version in no-fixed enabled; do
        flags=
        if [ "$version" = no-fixed ]; then flags=-DDS_NO_FIXED_SIDES; fi
        "$lab/build.sh" "$out/$name" "$out/$version-plain" "-DCMAKE_CXX_FLAGS=$flags"
        "$lab/profile.sh" "$out/$name" "$out/$version-pgo" "-DCMAKE_CXX_FLAGS=$flags"
        for mode in plain pgo; do
            ninja -j"${JOBS:-2}" -C "$out/$version-$mode/build" render3d_scenes again_scenes test_gpu \
                raster_cost varied_cost workers footprint
        done
    done
)
python3 -B "$lab/table.py" --plugin "$out/cycles.so" --fit raster "$out/no-fixed" "$out/enabled"
python3 -B "$lab/table.py" --plugin "$out/cycles.so" mixed "$out/no-fixed" "$out/enabled"
python3 -B "$lab/compare.py" "$out/base/build" "$out/no-fixed-pgo/build" \
    "$out/enabled-pgo/build" --qemu qemu-aarch64
```

The last command compares both sides with a full redraw from the
original series. For bin changes run `submit` and `workers` as well.
Use `texture`, `geometry`, `layers` or `display` to measure changes to
those stages. Keep the same training recipe across both sides of a
comparison. Changing which drivers train the core can change the
compiler's inlining decisions even for an unchanged function.

The [patch list](../../../docs/DSPERATE.md) gives the definition for
each change. Use the same definitions for the whole C++ build. Some
affect the layout of a renderer or the choice of kernel.

* Turning off `span-runs` also removes its depth setup, strict depth
  test and reciprocal correction. To measure any one of those, leave
  the row loop enabled.
* Turning off `palette-lanes` also prevents the combined modulation
  lookup. Turning off `tex5-block` bypasses the four-row selector read.
* The switches restore the earlier algorithms. The geometry handoff,
  bin lifetime, unfetched row and atomic display register safeguards
  stay active. For the original code use `THROUGH=state-arrays`.

### One test link per switch

For repeated comparisons of individual switches, set `LINK_CHECKS=1`
when running `build.sh` or `profile.sh`. After training, link only
once for the three untimed scene and GPU checks. The optional
[rule](checks.cmake) compiles their three source files separately.
It renames each entry point and makes the two implicit zero returns
explicit. A [driver](checks.cpp) selects the entry by executable name.
Each invocation still starts a new process. No change to the core,
cost drivers, training inputs or normal test targets.

```sh
for version in no-fixed enabled; do
    for mode in plain pgo; do
        ninja -C "$out/$version-$mode/build" switch_checks
    done
done
python3 -B "$lab/compare.py" "$out/base/build" \
    "$out/no-fixed-pgo/build/tests/checks" "$out/enabled-pgo/build/tests/checks" \
    "$out/no-fixed-plain/build/tests/checks" "$out/enabled-plain/build/tests/checks" \
    --qemu qemu-aarch64 --switch-checks
```

`--switch-checks` also works with normal build folders. It selects
`test_gpu`, `render3d_scenes` and `again_scenes` in all six modes.
Use the ordinary separate executables for `--extra` and full builds.
The optional link was compared to separate links from the same profiled
core in all 18 combinations, with three random seeds and one redraw seed
for this check. The driver rejects an unknown program name with exit 64.

### Refresh the drawing part of a release profile

The comparisons above always use profiles trained from scratch on each
version. The packaged program also needs counts for the CPU, audio and
front end. Start with the original 201-file birdOS profile. Keep the
193 other counter files byte for byte, including the unmodified GPU
files. [refresh.py](refresh.py) replaces only the two 2D units,
`gpu`, `gpu3d`, `render3d`, both kernel units and `texcache`. The
manifest identifies the original archive, training output and eight
replacements.

Use the release cross compiler and sysroot in a private build environment
where `/work/dsperate` does not yet exist. GCC identifies local functions
by source path as well as name. A profile generated elsewhere can link
while missing many of those functions.

```sh
git show f40c4cd6731b98d561c98d42729b0a4dffe0e425:tools/dsperate/profile.tar.xz > "$out/original.tar.xz"
(
    unset THROUGH
    export TRAIN_TEXELS=1 TRAIN_POOL=1
    THROUGH=state-arrays "$lab/profile.sh" "$out/$name" "$out/control" -DCMAKE_SYSROOT="$sysroot"
    "$lab/profile.sh" "$out/$name" /work/dsperate -DCMAKE_SYSROOT="$sysroot"
    python3 -B "$lab/refresh.py" "$out/original.tar.xz" "$out/control/training.out" \
        /work/dsperate "$out/candidate.tar.xz"
)
```

The two sets of 150 training outputs must agree. The tool checks the
release path, tuning, compiler feedback, manifest and every replacement
before writing a new archive. Test the candidate in a clean SDL build
at the same release path, using [the recipe](../../system/dsperate.sh)
and its existing refusal limit. Compare warnings about missing function
counts with a build made from the original source and profile. The
recipe's control flow check alone cannot catch a wrong path.

### Check additional seeds

Use [sample.py](sample.py) to challenge a small gain. It checks the
two builds of each version and their training outputs as in
[table.py](table.py). Then it measures the second picture for each
of 12 new seeds. The output gives both counts for every pair, a saving
computed from the sums, the smallest and largest savings and the number
of pairs that gained. It stops on different pictures or repeated
outputs. The range shows scene sensitivity. The cost model is
deterministic for an instruction trace, so the range says nothing
about the variation in hardware timing.

```sh
python3 -B "$lab/sample.py" --plugin "$out/cycles.so" raster "$out/no-fixed" "$out/enabled"
python3 -B "$lab/sample.py" --plugin "$out/cycles.so" --bins fwd --shape short raster "$out/no-fixed" "$out/enabled"
```

Use `geometry` for the command replay. To investigate a particular
seed, use the same picture count with [count.py](count.py).

```sh
python3 -B "$lab/count.py" --plugin "$out/cycles.so" --seed 17541311 --families 16 \
    "$out/enabled-pgo/build/tests/drawing" raster 2 short
```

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

### Separate the costs of polygons, lines, dots and hidden layers

The two calibrated workloads fit two coefficients, so they cannot
distinguish polygon setup from line setup. The [grid](grid_cost.cpp)
is an independent test. It sends perspective quads through the command
port. Antialiasing is off and the texture is opaque so the first layer
writes every dot. The camera and initial seed stay fixed. No grid
contributes to compiler training.

```sh
for b in no-fixed-pgo enabled-pgo; do
    ninja -C "$out/$b/build" grid_cost
done
python3 -B "$lab/grid.py" --plugin "$out/cycles.so" \
    "$out/no-fixed-pgo/build/tests/grid_cost" "$out/enabled-pgo/build/tests/grid_cost"
```

Use the two plain directories, then the two profiled directories.
Add `--bins fwd` or `--bins each` for the inline bin tests. To check one
cell in detail, pass `PICTURES WIDTH HEIGHT [LAYERS [PITCH]]` to
`grid_cost`. Pitch is the horizontal spacing between the left sides of
adjacent quads. A separate run with the heavy counters on verifies
every count. The measurement compares every picture against that run
and also checks that the hidden layers leave the front picture intact.

| Vary | What changes | What stays constant per picture |
| --- | --- | --- |
| Lines | 32 × 2 down to 2 × 32 dots per quad | 384 polygons, 24,576 dots |
| Polygons | Heights from 64 down to 2 | 3,072 lines, 24,576 dots |
| Dots | Widths from 4 to 32 at pitch 32 | 96 polygons, 768 lines |
| Hidden lines | One to three layers of 8 × 8 quads | Front 384 polygons and all visible pixels |

[grid.py](grid.py) reports mean cycles per picture and the difference
between the two ends of each sweep divided by the change in work.
The last slope includes the polygons and dots needed to draw the
extra layers. The other slopes still include changes in batching,
edge setup and cache use. Check the intermediate points for jumps
at a vector width or chunk boundary.

### Calibrated and original shapes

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

## Isolate the texture reads

[texture_cost](texture_cost.cpp) sends identical triangles and quads
with 128 × 128 textures in four formats. It alternates horizontal and
rotated reads, and varies clamp, repeat and flip. Formats 2, 3 and 4
read 4, 16 and 256 colors directly from the palette. Format 5 uses
the decoded cache for the DS's 4 × 4 compressed blocks. The first
picture warms that cache. With `DS_PROFILE=2`, the control reported
32 decodes on picture 1 and 32 cache hits with zero decodes on each
of pictures 2 and 3 in both sizes. The other formats reported zero
lookups. One lookup can serve many polygons within the picture.

Set `TRAIN_TEXELS=1` on both the control and the candidate to add
40 texture pictures to the profile. Use new output directories. The
first two commands below are for the candidate. Repeat them with
`THROUGH=state-arrays` and the `tex-base` prefix for the control.

```sh
TRAIN_TEXELS=1 DRAWING_ONLY=1 "$lab/build.sh" "$out/$name" "$out/tex-plain"
TRAIN_TEXELS=1 "$lab/profile.sh" "$out/$name" "$out/tex-pgo"
cmp "$out/tex-base-pgo/training.out" "$out/tex-pgo/training.out"
for mode in plain pgo; do
    for fmt in 2 3 4 5; do
        for shape in short long; do
            python3 -B "$lab/count.py" --plugin "$out/cycles.so" --through 4 \
                --against "$out/tex-base-$mode/build/tests/texture_cost" \
                "$out/tex-$mode/build/tests/texture_cost" 2 "$shape" "$fmt"
        done
    done
done
python3 -B "$lab/table.py" --plugin "$out/cycles.so" texture "$out/tex-base" "$out/tex"
```

For format 5 the table prices picture 1 on its own as well as the
mean of pictures 2–4. The first price includes decoding the blocks,
building any extra texture representation and using it to draw a picture.
The other price measures reuse. A texture that changes on every picture
pays the first cost each time. In both cases the processor cache model
starts cold at the measurement marker.

### Check compressed textures

The [texture cases](texture_cases.cpp) use a 32 × 32 map crossing a
16 KiB page and an 8 × 8 map. They check all four compression modes
against known colors, a second lookup without an edit, and edits to
the palette, mode and texel selectors in turn. Both color-zero settings
must still have separate keys. The test checks every texel, the
transparency grid, cache identities, versions and decode counts.
On AArch64 it also compares the renderer's actual gather function with
independent coordinate wrapping for all nine S and T combinations.

```sh
ninja -C "$out/new/build" texture_cases
DS_TEXCACHE_VERIFY=1 qemu-aarch64 "$out/new/build/tests/texture_cases"
```

Expect `texture cases passed`. In temporary test builds, shifting a
selector by one bit corrupted the decoded words. Reusing a packed row
or leaving the packed copy stale after a palette change failed the
gather comparison. Excluding mode 1 from transparent blocks failed the
grid comparison. Each fault by itself caused exit 1.

The same test also compares texture and palette snapshots against
individual VRAM reads. It crosses 16 KiB boundaries and wraps the
address space with overlapping banks, single banks and unmapped
ranges. Disconnecting both banks must zero the old bytes, invalidate
a live texture once and hit the new entry on the next picture.

[texture_capacity](texture_capacity.cpp) checks a 64 × 128 map
with holes in grid cells 17 and 63. Two banks contribute different
bits of each selector. Move the combined palette to one bank, then
unmap both. Keeping the same bytes must preserve the cache version.
The test then fills the 1 MiB optional view budget with 32 different
128 × 128 maps. Map 33 must still sample correctly from the original
words, with no eviction. Clearing the cache must restore the budget.

```sh
ninja -C "$out/new/build" texture_capacity
DS_TEXCACHE_VERIFY=1 qemu-aarch64 "$out/new/build/tests/texture_capacity"
```

These checks passed on the profiled control, the trial with packed
reads and the trial with row lookups in registers. In separate runs,
`--fault=overlap`, `--fault=equal`, `--fault=grid` and `--fault=fallback`
each failed with exit 1. The packed trials also failed with
`--fault=packed` and `--fault=limit`. Those last two return 77 for a
build without packed reads.
Two separate faults filled an empty range with ones or treated every
null direct pointer as an empty range. Both failed the byte check.

### Two palettes in the same slot

[collision](collision.cpp) draws three quads with the same texture
and palette numbers A, B, A. Both keys hash to slot 126. Palette A
is directly readable. For B, banks F and G go through five mappings
in each of two shading modes. When both banks supply a color, read
their bitwise OR. When neither supplies it, the result at index 1 is
opaque black. The probe compares 129,720 interior pixels across ten
pictures, then checks which quads used decoded entries on each picture.

```sh
for build in base new; do
    cmake --build "$out/$build/build" --target collision
    DS_TEXCACHE_VERIFY=1 DS_HOST_CORES=1 DS_GX_THREAD=0 \
        qemu-aarch64 "$out/$build/build/tests/collision"
    DS_TEXCACHE_VERIFY=1 DS_HOST_CORES=4 DS_GX_THREAD=1 DS_R3D_BANDS=3 \
        qemu-aarch64 "$out/$build/build/tests/collision"
done
```

The control and the profiled trial passed inline and with three
workers. Four independent input faults must fail at a pixel. Add
`--fault=alias` to substitute A for B, `--fault=single` to drop bank G,
`--fault=last` to draw the last quad with B or `--fault=stale` to
retain both banks for the second picture. The first three failed on
picture 0 and the last failed on picture 1. A crash or a setup error
does not count as detecting a wrong color.

### A descriptor change the control misses

[cache_wrap](cache_wrap.cpp) is a separate diagnostic for an existing
format 5 cache discrepancy. It compares a retained entry and an empty
cache on three pictures with a 32 × 32 texture. The optional packed
view must agree with the ordinary decoded words throughout. Compare
the entire log, including the decode count. A successful exit checks
the setup, the independent decode and the recovery picture. The
second picture is reported so a later accuracy fix can change it.

```sh
for build in base new; do
    cmake --build "$out/$build/build" --target cache_wrap
    qemu-aarch64 "$out/$build/build/tests/cache_wrap" >"$out/$build.wrap"
done
cmp "$out/base.wrap" "$out/new.wrap"
```

| Texture base | Descriptor changed | Retained in picture 2 | Fresh in picture 2 |
| --- | --- | --- | --- |
| `0x7fff8` | `0x20000` | `001f001f` | `001f03e0` |
| `0x5fff8` | `0x30000` | `001f001f` | `001f03e0` |

The decoder calculates the descriptor address for each block.
At the boundary those addresses leave the single range saved for
comparison. Only the descriptor changes for picture 2. Changing
the first selector byte in picture 3 causes a new decode, and both
paths then read `001f03e0` at x = 8. The control through state-arrays
and the packed-view trial gave identical logs. Changing what the
cache watches here would change the control picture.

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
Only the scenes exercise the full raster split. For both inline bin
walks, the comparison enables `DS_DEBUG_R3D_BINS_LOG` on the random
scenes. It checks all nine ordered cut points, including 0 and 192,
and requires at least one picture with multiple nonempty bins.
A binary that ignores the bin setting fails this check even when the
picture hashes match. For a native run omit
`--qemu`. Compare builds with the same target and compiler.

On Linux with QEMU user mode, add `--check-threads` to confirm the
geometry and band workers run during `render3d_scenes`. A pool may
create three threads and give work only to the first. The check reads
the child’s thread names and user CPU ticks in `/proc` every 50 ms.
For each name it takes the largest observed increase on a single
thread. A worker must reach two ticks to count. The check expects
geometry alone in `geometry`, band 0 alone in `pool1`, and geometry
and bands 0–2 in `pool3`. This requires a runner that passes on thread
names and a long enough sample. These ticks only establish that a
worker ran. All performance estimates use the A53 model separately.

Add `--extra` to check the kernel tests, the geometry thread test,
list order and vertex values, the texture cases, both 2D engines and the display register
journal. It also compares all 32 bits of every dot of 48 additional
pictures in each mode. [varied_cost.cpp](varied_cost.cpp) mixes triangles
and quads, reverses the winding and moves the top and bottom corners
independently. It varies clipping, texture formats, alpha tests, W and Z
depth, edge marking and anti-aliasing. These pictures are kept out of
training. Use `varied_cost 24 short` or `varied_cost 24 long` for the
hashes and add `--pixels` for the original 256 × 192 words per picture.

The 2,400-image 2D test temporarily holds about 450 MiB of output to keep hashing outside the cycle counter. To measure the display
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

The existing program checker also reports whether JIT sound matches
interpreter sound within a build. The two modes already differ on the
control's audio program. The extra `cmp` in [programs.sh](programs.sh)
compares each mode with that **same mode** on the control. A single
changed byte fails the run.

Omit `QEMU` on AArch64. Use a runner that reports the ARM counter
frequency (`cntfrq_el0`). A zero value prevents the profiler printing
the capture count the blend test requires.

### Plant one error per patch

[faults.py](faults.py) writes a diff against a **disposable** copy
of the current series. The diff gives each error a number. Zero
leaves the program unchanged and each subsequent process activates
just one error. Keep this build out of the timings and profiles.

```sh
bad="$out/faults"
DRAWING_ONLY=1 "$lab/build.sh" "$out/$name" "$bad" -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF
python3 -B "$lab/faults.py" patch "$bad/src" >"$bad/inject.diff"
git -C "$bad/src" apply --whitespace=error-all <"$bad/inject.diff"
ninja -j"${JOBS:-2}" -C "$bad/build" render3d_scenes test_gpu span_cases \
    texture_cases geometry_cost display_cost texture_cost
python3 -B "$lab/faults.py" check "$bad/build" --qemu qemu-aarch64
```

Expect one report per drawing patch. Each names the test and the
first difference or specific failed check. For example, changing a
strict depth comparison to accept equality changes the number of jobs
in batch 8 of `span_cases`. To reproduce only that failure, add
`--only strict-depth` to the last command. The same command on a clean
build must report an undetected fault and exit 1.

The checker rejects a crash, an incomplete output, an unchanged
result or a broken zero-fault run. It checks the list against
[series](../series). Keep using the independent full redraw for
the normal builds. The zero-fault run alone cannot establish that the
renderer is correct.

## Count palette bytes by mapping

[palette_cost](palette_cost.cpp) repeats the mixed workload using
four maps. `partial` keeps the original 64 KiB in E. `extra` adds F
and G for 96 KiB. In `covered` and `overlap`, two bits of each block
offset in slot 1 are cleared so every request fits in 80 KiB. This
also changes the generated data for other texture formats in that
slot. Compare like maps. `covered` and `overlap` produce identical
pixels by construction. In the latter, F and G supply alternate bits
of the word that F supplies alone in the former.

Link the driver against the already trained core. Keep the census
outside the cost run. Set `first` and `second` to the two build roots
as in the worker test. Each build should have its own compiler profile.

```sh
(
    set -e
    export DS_HOST_CORES=1 DS_GX_THREAD=0
    for version in "$first" "$second"; do
        ninja -C "$version/build" palette_cost
    done
    for shape in short long; do
        for map in partial extra covered overlap; do
            for version in "$first" "$second"; do
                qemu-aarch64 -R 256G "$version/build/tests/palette_cost" 9 "$shape" "$map" --census \
                    >"$version/$shape-$map.out" 2>"$version/$shape-$map.bytes"
                test "$(wc -l <"$version/$shape-$map.out")" -eq 9
                test "$(wc -l <"$version/$shape-$map.bytes")" -eq 9
            done
            for ext in out bytes; do
                cmp "$first/$shape-$map.$ext" "$second/$shape-$map.$ext"
            done
            python3 -B "$lab/count.py" --plugin "$out/cycles.so" --through 9 \
                --against "$first/build/tests/palette_cost" \
                "$second/build/tests/palette_cost" 2 "$shape" "$map"
        done
        cmp "$second/$shape-covered.out" "$second/$shape-overlap.out"
    done
)
```

Each census line separates single-bank texture and palette bytes,
unmapped palette bytes and palette bytes read from overlapping banks.
It checks the size of each new or replaced cache entry against its
source ranges and their count against the decoder. A direct pointer
needs one bank. Overlap can force a lookup through the cache even for
an ordinary indexed texture, so the two equivalent images can have
different snapshot counts. The bytes describe source ranges copied
at decode time. They exclude comparisons of unchanged entries.

## Count how often a path applies

Use [coverage](coverage.cpp) in a full lab build. It replays each
generated list after drawing it normally. Only the test sees the private
renderer state. It sets depth to zero for that replay so that the
production block selector runs without writing any pixels. This counts
eligibility before occlusion. Use the separate raster census to count
hidden lines. The extra replay must stay outside all timings.

```sh
for scene in short long mixed-short mixed-long flat; do
    DS_HOST_CORES=1 DS_GX_THREAD=0 DS_3D_KEEP=0 qemu-aarch64 "$bin/coverage" 24 "$scene"
done
```

The mixed pictures use the same [scene generator](mixed.h) as
`varied_cost`. They include W buffering every eleventh picture.
The difference between block and single-line counts is the number
of eligible rows that follow an exceptional row in the same polygon
visit. A build without a given shortcut reports zero for that path.

## Check polygon order

[order_cases](order_cases.cpp) compares every pointer in a sorted list
with a stable partition and comparison sort. It includes 63, 64 and
65 polygons, half-opaque lists around 128, a full bank of 2,048, ties,
manual translucent order and nonstandard restored keys. It checks
all four banks. Sorting tied polygons in a different order can change
the picture even when the keys are correct.

```sh
DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/order_cases"
```

Expect 1,792 lists and 827,392 matching pointers. Set
`DS_LAB_ORDER_FAULT=1` to swap two equal-key entries in the first
list of 64. The test must report a difference at position 0 and exit
2. Exit 3 means it missed the fault.

## Compare saved geometry

Changing the in-memory polygon layout must preserve the saved lists
and the 3D plane. [list_state.cpp](list_state.cpp) draws eight generated
pictures, writes just the GPU's chunks to memory, restores them into
another machine and compares the chunks byte for byte after saving
again. It also writes the original chunks to standard output for
comparison between builds. Use the same runner and libraries throughout.

```sh
for version in control series; do
    b="$out/$version-pgo/build"
    ninja -C "$b" list_state footprint
    qemu-aarch64 "$b/tests/footprint"
    for cores in 1 4; do
        DS_GX_THREAD=0 DS_HOST_CORES=$cores qemu-aarch64 "$b/tests/list_state" \
            > "$out/$version.$cores.gpu"
        cmp "$out/control.1.gpu" "$out/$version.$cores.gpu"
    done
done
```

With seed 128233, the control wrote 4,625,522 bytes, SHA-256
`7a8ba3594834ad87ab094d6826f4fd50a59a0256095c1b32091ced36c8e1c10b`.
Passing `--fault` to the program flips one W bit in a restored polygon.
It must exit 1 on the first short picture. The program opens no state
file and writes nothing into the emulator's save directory.

## Check every field of a line

The standalone [fixed_cases](fixed_cases.cpp) test compares two edge
slots on the same polygons. One goes through normal initialization.
The other stays on the original walker. Only the test can access private
fields. The test compares coverage, fill, depth, color, texture, W and
clipping at every row, including a restart in a bin and a rewind.
It reuses both slots across triangles, quads, flat and crossed polygons,
both windings and inconsistent bottom vertices from saved lists.

```sh
DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/fixed_cases"
```

Expect 4,280 polygons and 185,880 matching lines. Builds without the
direct path report zero fixed cases. On ARM64 with fixed sides enabled,
add `DS_LAB_EDGE_FAULT=1` to change a one-row connector's coverage.
The test must report a line mismatch and exit 2. Exit 3 means the fault
was never caught. Exit 1 means a polygon bypassed a required check.

[segment_cases](segment_cases.cpp) extends this comparison to sides
with interior vertices. It reuses an edge across route changes, checks
the top and bottom rows, restarts in the middle, revisits the first
two rows and jumps over gaps between bins. One edge stays on the
ordinary slope walker throughout. The test varies vertex order,
height-one edges with W of zero or one, signed texture coordinates,
45-degree slopes, clipping, W buffering and malformed list bounds.

```sh
DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/segment_cases" 12500
```

On AArch64 set `DS_LAB_REQUIRE_SEGMENTS=1` to require segment coverage.
A control without the optimization must fail that requirement. The
row count depends on the chunk height. In a 14-line chunk build
12,500 polygons gave 1,110,386 row comparisons, including 878,179 on
ordinary segments, 70,351 on fixed sides and 516,548 on repeated visits.
With `DS_LAB_SEGMENT_FAULT=1`, trial zero caught the last right-hand
texture coordinate changing from −32,768 to −32,767 on row 28. Expect
exit 2 for the mismatch and 3 for a missed fault.

The same command first checks a separate 17-row polygon, one row
at a time. On row 9 the left perspective numerator wraps at 32 bits
and the right denominator is zero. The two S coordinates must be 30
and −30,000. Set `DS_LAB_REQUIRE_FIXED=1` to require the direct sides
on that polygon. `DS_LAB_WRAP_FAULT=1` substitutes 271, the result
of using a wider numerator. Expect exit 2 with `wrapped edge y=9`.
The fault was caught with both optimizations, with segments disabled
and with both disabled.

## Check depth and interpolation

[span_cases](span_cases.cpp) tests 32,768 batches with widths 1–256.
The reference uses the existing single-line path. The test compares all
job boundaries and every depth pass bit, then Z, RGB, S and T at each
hit. There are cases with no hits, hits only on the lower layer, equal
depth and up to 511 dots in one batch. A six-dot case with W = 4,097 at
both ends checks for S = 254 at x = 3. Using exact division in place of
the original truncated 16.16 step would sample the adjacent texel.
Five additional spans have independently known S. They cover both
directions of quotient rounding, a proposal of 256, a factor just
below 256 and a shifted numerator above the signed 32-bit limit.
When the block path is present these cases must use it. W = 65,535
and 65,533 at opposite ends still pass the combined range check.

To check the first visible coordinate, the test also hides all but
one dot on rows of widths 2 through 256 with equal W at both ends.
It checks the interval and S at the actual batch offset for W of
1, 4,096, 4,097 and 65,535. At width 18, after nine hidden dots,
W of 4,096 gives S of 256 while W of 4,097 gives 254. Adding one
to the truncated step for width 18 failed at W of 1 with S of 256
instead of 254. These 1,020 cases precede the randomized rows.

Run `node tools/dsperate/lab/span_math.js` separately for the
[depth products and quotient bounds](RESULTS.md#depth-and-quotient-checks).
Each of `--fault=z`, `--fault=high` and `--fault=low` must fail.

```sh
DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/span_cases"
qemu-aarch64 "$bin/footprint"
```

On the enabled AArch64 path, add `DS_LAB_SPAN_FAULT=1` to change a
texture coordinate on the lower layer. Expect a lane mismatch and exit
2. The [footprint](footprint.cpp) program reports object sizes for the
target ABI. Each extra renderer has its own edge list, ring, job array
and span buffer. The renderer size already includes those arrays and
its schedule (zero bytes for builds without one). The same probe gives
the size of the texture cache object and one entry. Add any live entries
and allocated texel arrays separately. The thread and condition variable
sizes help account for the slots reserved in a worker pool. Linked
sections, heap capacities and thread stacks need separate measurements.

### Last ring row and batch tail

[span_boundaries](span_boundaries.cpp) places polygon spans of each width
1–256 against the right edge of the last physical row in the ring.
It sets all spare lanes to pass, including when the real line is
entirely hidden. It checks signed depths, both depth directions, ties,
lower-layer hits, and integer S and T. A full-width line with
W = 65,400 and 1 needs a downward correction even though the shifted
numerator exceeds the signed 32-bit range.

The second part writes the last 1–7 interior dots of an opaque run,
with and without an eight-dot prefix. It enumerates the possible pass
bytes including the shadow stencil bit. It checks depth, attributes
and color on **both** layers, including the surrounding dots.

```sh
ninja -C "$bin/.." span_boundaries
DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/span_boundaries"
```

Expect 10,240 spans (3,072 empty, 17,536 lower hits) and 88,392
tail cases. Set `DS_LAB_TAIL_FAULT=1` to drop top hits with a
stencil marker. It must fail at the first such dot (length 1, mask 3).
Exit 77 means the AArch64 span and opaque-row paths are unavailable.

## Cross the end of deferred 2D work

[journal_cases](journal_cases.cpp) follows a deferred display-control
write with an immediate one. Check the guest word and the renderer's
word separately, including after draining the queue. The immediate
write can reach the renderer before the earlier write. A precomputed
replacement of the entire word can overwrite unrelated bytes changed
in the meantime.

```sh
(
    set -e
    export DS_HOST_CORES=4 DS_GX_THREAD=0 DS_2D_BWORKER=1 DS_2D_EARLY=0
    qemu-aarch64 "$bin/journal_cases"
    qemu-aarch64 "$bin/journal_cases" jump
)
```

Both cases check all seven byte, halfword and word writes against
each possible following write on each engine, 98 pairs per run.
The first test fills the journal after HBlank on the last visible
line. The other moves VCOUNT from 202 back to 191 and ends the
visible portion of the frame again with space left in the queue.
In a discarded version that only accounted for overflow, the second
case failed on engine A with a byte at offset 0 followed by a byte
at offset 1. The drained value was `00010103` instead of `0001c303`.

## Compare the two layers after shading

Run [resolve_cases](resolve_cases.cpp) on an AArch64 build with NEON.
The driver submits the same row twice, once through the scalar resolve
and once through the vector path. It compares the full color, depth
and attribute arrays, both layers, the stencil and the mask flags
after every case. This includes dots outside the current job. It
varies the fringes, coverage steps, shadows, alpha thresholds and
direct texture formats. The [compressed texture test](#check-compressed-textures)
covers format 5.

```sh
DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/resolve_cases"
DS_HOST_CORES=1 DS_GX_THREAD=0 DS_LAB_RESOLVE_FAULT=1 qemu-aarch64 "$bin/resolve_cases" 256
```

The default 65,536 cases include 62,032 lower-layer depth candidates.
The second run discards those candidates on the vector path. Expect the
first difference at case 3, seed `67df3191`, and exit 1.
A build without NEON exits 77.

### Batches across the end of the ring

[batches](batches.cpp) compares a single vector batch with the same
rows flushed one at a time using scalar shading. It checks both layers
of the whole ring plus the stencil and shadow state. One case suppresses
a translucent write to the top because it already has that polygon ID.
The edge still needs a write underneath.

The 7,776 batches include 95, 96, 97 and 511 dots, all nine clamp,
repeat and mirror combinations, and both kinds of depth. Each map and
palette for formats 2 and 3 has exactly the necessary allocation so
AddressSanitizer can catch a read off the end. Some rows have hidden
ends, a completely hidden neighbor, then a row with equal W.

```sh
ninja -C "$bin/.." batches
DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$bin/batches"
```

Repeat with one of `--fault=uv`, `--fault=lower`, `--fault=alpha` or
`--fault=shadow`. Expect a different result at case 0, 2, 4 or 57
respectively and exit 1. Exit 2 indicates invalid input or a test
precondition failure. Exit 77 means the build lacks AArch64 NEON.

## Protect an unfetched 3D line

Build [split_case](split_case.cpp) on Linux. This case alternates
between resolving 3D in software and merging it later. It compares
all 256 output pixels and merge words in the split passes. A red
half-tile over a blue backdrop forces both layer lookups. A green
line is present only for the intervening software pass.

```sh
cmake --build "$out/new/build" --target split_case
for arg in "" --guard; do
    DS_HOST_CORES=1 DS_GX_THREAD=0 qemu-aarch64 "$out/new/build/tests/split_case" $arg
done
```

With `--guard` the green line is unreadable during the last pass.
The first split lookup passed with the readable row and took signal
11 with the protected one. Both switch positions now pass on AArch64.

## Count the geometry worker's command loop

[geometry_worker](geometry_worker.cpp) runs the actual worker function
on the calling thread. Give it one publication of the full generated
command list. The test requires an idle geometry thread and checks
that the worker consumed all commands and parameters. Both windows
include VBlank and list sorting. The inline version consumes its
commands during VBlank. Rendering and hashing happen afterward.
These counts exclude wakeups, scheduler waits and lock contention.
Use the next test for concurrent handoff.

Link this driver after training in both builds. Set `first` and
`second` to the build roots, each containing `build/tests`.

```sh
for version in "$first" "$second"; do
    ninja -C "$version/build" geometry_worker
done
for route in inline worker; do
    for size in short long; do
        python3 -B "$lab/count.py" --plugin "$out/cycles.so" --through 4 \
            --against "$first/build/tests/geometry_worker" \
            "$second/build/tests/geometry_worker" 2 "$size" "$route"
    done
done
```

For the same picture count and size, compare stdout also against
`drawing raster` and across the two routes. Only the work inside
the markers differs.

## Geometry at the end of a picture

Build the optional [handover test](handover.cpp) in a native lab
directory. Its [private copy of the decoder](handover.cmake) has
a pause between checking for VBlank and checking for a raster
request. The normal library and all timing runs omit that pause.

```sh
cmake --build "$out/thread/build" --target handover
(
    export DS_HOST_CORES=1 DS_GX_THREAD=0 DS_GX_LATE=2
    "$out/thread/build/tests/handover"
    for trial in repeat power disabled; do
        "$out/thread/build/tests/handover" "$trial"
    done
)
```

The test first renders inline. It then enables the geometry worker
and holds it while the scheduler publishes VBlank and line 215.
With the previous decoder this gave **zero** polygons in place of
435. The `repeat` run revisits line 192 before 215 and used to leave
a pending request. The last two runs alternate the screen swap bit
with rendering enabled and disabled. ThreadSanitizer caught conflicting
accesses in both cases before the guard.

Both switch positions return the same 435 polygons and
`081a56bb54853aac` with no request pending. The disabled result is
zero polygons and `b1c3695b6c660383`. The native runs included
24 repeats of each of the three extra schedules per switch position.

## Workers across a state load

Run [dispatch](dispatch.cpp) with the geometry thread disabled so the
test can check the context for an unclaimed bin just after publication.
Leave `DS_HOST_CORES` and `DS_R3D_BANDS` unset. The program sets core
counts directly. It compares the entire saved output chunk against inline
drawing for each picture, including a write, a read and another write
after one, two or three short pictures. Two further runs request two
workers followed by three, once through lag selection and once through
the host core setting. They also retain the previous frame reference and
ask for both ends after the pool has grown. Individual cases take `load`, `lag` or `cores`.

```sh
DS_GX_THREAD=0 qemu-aarch64 "$bin/dispatch"
```

On the control, all three cases report a stale context on frame 2.
Restoring the output used to reset the renderer's generation while the
worker pool kept its generation. Growing a pinned pool restarted its
counter while the renderer remembered the preceding one. A thread
taking extra work could read the other slot's list and bin boundaries.
The check exits before making a claim on stale data. It also catches
a repeated generation even when slot contents happen to agree.

### Count the cost of handing a picture to the workers

With a picture count and shape, `dispatch` instead measures the caller
from `render_frame()` entry through submission to three workers. It
stops **before** `sync_raster()`, where the caller might draw an
unpredictable number of bins. The cycle reader ignores the other CPUs.
It still checks the worker count and hashes every completed picture.
Use this to look for added work on the thread that prepares a frame.

For this comparison set `TRAIN_POOL=1` on both builds and both profiles.
This adds a separate executable and trains the real pool as well as the
four usual workloads. Repeat for the control, the candidate and each
disabled switch. Only compare runs with the same set of workloads. Bin
assignment during multithreaded training can vary.

```sh
TRAIN_POOL=1 DRAWING_ONLY=1 "$lab/build.sh" "$out/$name" "$out/pool-plain"
TRAIN_POOL=1 "$lab/profile.sh" "$out/$name" "$out/pool-pgo"
for mode in plain pgo; do
    for kind in short long; do
        python3 -B "$lab/count.py" --plugin "$out/cycles.so" --through 4 \
            --against "$out/control-pool-$mode/build/tests/dispatch" \
            "$out/pool-$mode/build/tests/dispatch" 2 "$kind"
    done
done
```

Make the two `control-pool` folders with the first two commands and
`THROUGH=state-arrays` (or the preceding patch) before comparing.

### Count the three workers

The [worker test](workers.cpp) first draws each picture with the real
pool. It saves the eight bin boundaries and replays the final picture
on the caller. Worker 0 draws bins 0, 3 and 6, worker 1 draws 1, 4 and 7,
and worker 2 draws 2 and 5. This fixes the distribution for repeatable
comparisons. It exercises the production setup, overlap, seeding and
raster paths for all three workers. The replay starts with every bit of
every output pixel inverted and must match all 49,152 original pixels.
The table also checks every picture hash and bin boundary across builds.

```sh
for version in control-pool pool; do
    for mode in plain pgo; do
        ninja -C "$out/$version-$mode/build" workers
    done
done
python3 -B "$lab/table.py" --plugin "$out/cycles.so" workers "$out/control-pool" "$out/pool"
```

Each invocation measures one worker, starting with a cold model cache.
The reader sums the three means. Submission, claims and synchronization
are outside the markers. A device can distribute those bins differently,
share cache lines and run the threads simultaneously. Use the sum to
compare processor work. Measure elapsed time and deadlines on the device.

Add `--fit` to the `workers` command to estimate cycles per submitted
polygon line and per dot. A separate inline `drawing` run from the
same build supplies the line and dot totals. It checks the four
picture hashes before taking the difference of the counters at
pictures 4 and 1. The left sides of the two equations are now sums
over three workers on pictures 2–4. A line repeated at a bin boundary
adds cycles, but counts once in the input. The two coefficients
include setup and other work correlated with line or dot count.
Use the [grid](#separate-the-costs-of-polygons-lines-dots-and-hidden-layers)
to vary the number of polygons independently.

Both `workers` and `pool` report the full cycles the
[model](../../a53/cycles.c) assigns to waits in the three workers.

| Group | Counters in the model |
| --- | --- |
| Load | `load_miss`, including waits for stores feeding a load |
| Fetch | `taken_branch`, `wrong_guess` and `icache` |
| Dependency | `address`, `interlock` and `simd` |
| Port/unit | `port` and `unit` |
| Remaining | Total minus the four groups, including issue and unpaired instructions |

These are delays that held up issue. A cache miss or a wrong
prediction need not appear as a separate delay. Lost pairing slots
already affect the total, so adding the `alone_*` counts again
would overstate the cost. Repeat small differences. In a repeat
of two builds in both compiler modes, the largest movement in
the eight worker sums was 0.021% or less. The executable hashes,
cuts, input counts and all picture hashes matched.

To include the caller's share, use the same builds and run

```sh
python3 -B "$lab/table.py" --plugin "$out/cycles.so" pool "$out/control-pool" "$out/pool"
```

This cross-checks the worker replay against the actual dispatched
picture. The first total adds submission and the work of all three
workers. The second adds submission and the largest worker count on
each picture **before** taking a mean. Use it to spot a change that
saves total work but increases the cost of a busy band. It assumes a
fixed distribution of bins, no overlap with submission, no work
stealing and no contention. Neither total predicts button latency.
Concurrent activity during dispatch can move the estimates slightly
between runs.

Set `DS_LAB_WORKER_FAULT=1` when invoking `workers 2 short 0` directly
with `DS_GX_THREAD=0 DS_HOST_CORES=3 DS_R3D_BANDS=3`. It omits bin 0.
Expect exit 1 and a mismatch at (0,0).

### Replay sloping polygons on the three workers

`mixed_workers` uses the [mixed shapes](mixed.h) and the seed and
hash of `varied_cost`. Use the same two versions as for `workers`,
including `TRAIN_POOL=1` for the profiled builds. Link after training.
The reader checks all nine bin boundaries for each picture and every
worker against the other builds. It measures pictures 2–9. The
generated lists have different lengths and include off-screen
vertices. The calibrated line and dot fit does not apply here.

```sh
for version in control-pool pool; do
    for mode in plain pgo; do
        ninja -C "$out/$version-$mode/build" mixed_workers varied_cost
    done
done
python3 -B "$lab/table.py" --plugin "$out/cycles.so" mixed_workers "$out/control-pool" "$out/pool"
```

As an independent check, run `varied_cost 9 short` inline and
`mixed_workers 9 short 0` with the three-worker settings above.
The first five fields of each worker result must match the inline
line. Repeat for long. Setting `DS_LAB_WORKER_FAULT=1` for
`mixed_workers 2 short 0` must fail at pixel (0,0) in each build.

## Measure on the handheld

The [handheld](handheld.cpp) executable times the raster on Linux.
It reads the clocks around `render_frame()` and `sync_raster()`. It
generates the list and executes geometry on the caller before that
interval. Hashing and printing also stay outside. The process clock
includes all workers and the caller, including any bins the caller
takes. The thread clock measures the caller alone. Elapsed time
includes waiting for the last worker. Clocks have overhead, so use
the same binary configuration and clock settings for each pair.

Build this extra target after training the core on the host. As with
`varied_cost`, the timing driver itself has no compiler counts. Keep the
toolchain and runtime libraries compatible with the target system.

```sh
THROUGH=state-arrays TRAIN_POOL=1 TRAIN_TEXELS=1 "$lab/profile.sh" "$out/$name" "$out/before-pgo"
THROUGH= TRAIN_POOL=1 TRAIN_TEXELS=1 "$lab/profile.sh" "$out/$name" "$out/after-pgo"
cmp "$out/before-pgo/training.out" "$out/after-pgo/training.out"
for version in before after; do
    ninja -j"${JOBS:-2}" -C "$out/$version-pgo/build" handheld
done
```

Copy the two executables and [measure.sh](measure.sh) into a scratch
directory on the device. Name the executables `before` and `after`.
Start without DS overrides. Leave the runtime profiler off. A census
can take different rendering paths even with the same compiler settings.
At 1,416 MHz and a stable temperature run the following in that directory.

```sh
sh measure.sh ./before ./after results
```

Use a new output directory each time. For each calibrated and mixed shape
the script runs three workers and then inline, in order **before, after,
after, before**. It saves each hash and timing file and compares all
3,624 pictures to the first control run, including the 24 warmup pictures.
A missing or different picture fails the run. The summary reports the
two orders separately, always printing the control first. Check that
both orders agree on the direction of the change. Investigate a higher
elapsed p95 or p99 even if total CPU time falls.

At 60 pictures per second, multiplying mean process microseconds by
0.06 gives milliseconds of one core per second. The per-run `.time`
files also show time on the caller. For a quick check set
`PICTURES=3 WARMUP=1`. Use the default counts for measurements.
This run has a synchronization point after every raster. It cannot
measure scanline deadlines or input latency in the frontend. Host and
QEMU runs only check the pictures and the reporting code.

## Button to picture

[response.py](response.py) builds an original [test scene](response.c)
with Clang and LLD, using the same startup code and packer as the six
test programs. It replays 90 pictures with 38 changes to the A button.
Each sample sets engine B's palette and submits two colored quads to
engine A. The control shows the palette on the sampled picture and the
quads after one geometry swap. A repeated or missing picture at a
transition fails the test. This checks emulated picture boundaries.
Measuring physical panel latency still needs a handheld.

```sh
python3 -B "$lab/response.py" "$out/base/build" "$out/new/build" --qemu qemu-aarch64 \
    --modes whole fwd each geometry pool1 pool3
```

For a negative control add `--negative`. It selects the older line 0
frame boundary through the existing headless option. The first press
is then a picture late and the test must fail at picture 12.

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
