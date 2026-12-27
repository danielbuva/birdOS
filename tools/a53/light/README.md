# Comparing six cores on AArch64

This lab builds only the selected libretro libraries. Keep it in a new
temporary directory. Use the generated test cartridges and the free author
diagnostics. Leave the system and save directories empty.

See the [per-program counts and checks](RESULTS.md) and the
[top ten functions for each core](PROFILES.md).
Nine later GBA switches have [their own page](GBA.md).

## Build

Use AArch64 Linux with GCC and G++ 14, Make, CMake, pkg-config, binutils,
Git, patch, Python 3 and the zlib headers. Start at the root of birdOS.
Set `INPUTS` to the directory containing `patches.tgz`, `source.tgz` and
the six `core/NAME.tgz` archives from [sources](../../system/sources) and
[cores.lock](../../system/cores.lock). The builder checks the hashes.

```sh
lab=$(mktemp -d)
base=683446854cae27700798492e2268676f0c636852
git archive "$base" tools/system | tar -xf - -C "$lab"
LIGHT_CHANGES='' tools/a53/light/build.sh "$INPUTS" "$lab/tools/system" "$lab/old"
LIGHT_CHANGES=all tools/a53/light/build.sh "$INPUTS" tools/system "$lab/new"
```

The system recipe names the changes it uses in `light_changes`
([why these](RESULTS.md#on-a-handheld)). For a lab build only, set
`LIGHT_CHANGES` to `all` or to a space-separated list such as
`"mgba-thumb mgba-objects"`. An empty list builds the cores
without any of them.
The output file `changes` lists the selection. Find the available names
with `awk '$1 == "light" {print $2}' tools/system/cores.sh`.

To build one core, append its name from the lock file. Give each build a
fresh output directory. Both sides use the recipe's source preparation,
Arm flags, stack protection and training runs. Five cores have to replay
the training cartridges with the same output before and after training.
mGBA uses link-time optimization. The lab keeps symbols and uses the
guest compiler and C library. The birdOS SDK, installation and timing
on the device are separate checks.

## Compare every frame

```sh
src=$PWD/tools/a53/light
gcc -O2 -mcpu=cortex-a53 -rdynamic -I"$lab/old" -Wall -Wextra -Werror \
    "$src/compare.c" -ldl -o "$lab/compare"
python3 -B "$src/check.py" "$lab/compare" "$lab/old" "$lab/new" "$lab/check"
```

Use `--system gb`, `gba`, `nes`, `snes`, `md` or `pce` to check just one
system. The two players are children of the same process, each with its
own working directory. They see the same button sequence, reference frame
interval and fixed wall clock. Neither player starts the next frame until
the reader has compared the current one.

* First run two copies of the original for 240 frames, including a reload.
* Run 3,600 frames and compare the visible bytes of every row, every signed
  stereo pair, system and cartridge RAM where available and the full
  serialized buffer. Clear the buffer before each write. Compare the bytes
  directly, including any padding the core writes. No fields are masked.
* Run 1,800 more frames with snapshots. At frame 1,200 each side reads
  the other's state from frame 600. Compare immediately and continue.
  Skip cartridge RAM queries here since they can complete a pending write.
* Run another 1,800 frames with no snapshots or memory queries. In every
  run compare callback order, frame and sample rates, dimensions, pitch,
  repeated pictures, audio batch sizes and input polls. This checks the
  timing seen by the frontend. It cannot measure device latency.

Each training run needs changing pictures, nonzero sound and a button read. The
reader then has to catch a flipped bit in each available byte stream,
a changed sample rate, a changed audio callback boundary and a skipped
reload. An unexpected error or a mismatch in the wrong stream fails the
check. Each system's `results.json` records the inputs, counts and first
mismatch for each fault.

For a single comparison, run `compare OLD.so NEW.so ROM FRAMES` in a new
scratch directory. Add `--active`, `--plain` or `--reload` as needed.
`--set KEY=VALUE` requires a listed option that the core actually reads.

### Run the full comparison

Install the [accuracy suite](../../cloud/core-accuracy/) prerequisites
and the assemblers listed under [other scenes](#test-other-scenes). Keep
the cache and output outside the source tree. Run these commands in Bash.

```sh
python3 -B "$src/programs.py" "$lab/extra"
python3 -B tools/cloud/core-accuracy/compare.py "$lab/accuracy" \
    --cache "$lab/cache" --before-dir "$lab/old" --after-dir "$lab/new" \
    --wide --identical --jobs 2
python3 -B "$src/check.py" "$lab/compare" "$lab/old" "$lab/new" "$lab/full" \
    --extra "$lab/extra" --assets "$lab/accuracy/assets"
```

This repeats the six training comparisons and adds 3,600 frames per
program. The 18 extra scenes include a two-way reload. The 18 distinct
diagnostics run straight through with the core defaults. Some stop at
a silent result screen. Compare every frame even then. The separate
accuracy run checks the expected answers, including both palette settings
for one diagnostic. An unchanged failure still counts as a failure.

## Count the work

Use AArch64 Linux with a plugin-enabled `qemu-aarch64` and its matching
`qemu-plugin.h`. Set `QEMU` to the executable and `HEADERS` to the
directory containing the header. The plugin build also needs the GLib
headers. For example, to measure the first Game Boy run after warmup,
use the following commands.

```sh
python3 -B tools/a53/cycles.py build "$lab/cycles.so" --headers "$HEADERS"
gcc -O2 -mcpu=cortex-a53 -rdynamic -I"$lab/old" -Wall -Wextra -Werror \
    "$src/play.c" -ldl -o "$lab/play"
python3 -B "$src/measure.py" "$QEMU" "$lab/cycles.so" "$lab/play" \
    "$lab/old/gambatte_libretro.so" "$lab/old/games/Frame.gb" 120 24 "$lab/profile"
python3 -B tools/a53/cycles.py report "$lab/profile/run" --top 10
```

The two numbers are frames to skip and frames to count. Only the play
loop is inside the markers. The cartridges have warmed up, and the
model starts the counted interval with empty caches. There is no state
capture or frame comparison during counting. The driver requires that
every instruction and model cycle map back to a file. In `profile.json`,
the nearest preceding symbol gets the cost, including any inlined work.
Brackets group code outside the core by library. The share is a
percentage of modeled cycles. Instruction counts and model estimates
cannot establish a speedup on a Cortex-A53.

## Find the frame with the most instructions

Assemble the extra scenes below first. Use the `assets` directory of a
[wide accuracy run](../../cloud/core-accuracy/) for the free diagnostics.
The counter uses each distinct program once with the core defaults.
The accuracy run separately checks the author's options and both palettes.

```sh
gcc -O3 -shared -fPIC -I"$HEADERS" $(pkg-config --cflags glib-2.0) \
    tools/a53/ahead/line-count.c -o "$lab/count.so"
python3 -B "$src/test-frames.py" "$QEMU" "$lab/count.so" "$lab/blocks"
for side in old new; do
    before=()
    if [ "$side" = new ]; then before=(--before "$lab/count-old"); fi
    python3 -B "$src/frames.py" "$QEMU" "$lab/count.so" "$lab/play" "$lab/$side" \
        "$lab/old/games" "$lab/extra" "$lab/accuracy/assets" "$lab/count-$side" "${before[@]}"
done
```

Count the first 3,600 calls from frame 1. Each must deliver one video
callback. A pair of marks brackets the frame time callback and `retro_run`.
The count includes the driver's callbacks and closing mark. The loop,
loading, snapshots and file output are outside. The mean uses every
frame. Ties for the largest count go to the first such frame. The raw
marks and hashes stay beside the results. A comparison requires the
same tools, input, frame, pixel and sample totals and different libraries.
The largest count can fall on a different frame from the longest time.

## Count up to the first picture

Use the same programs and both plugins.

```sh
for side in old new; do
    before=()
    if [ "$side" = new ]; then before=(--before "$lab/first-old"); fi
    python3 -B "$src/first.py" "$QEMU" "$lab/cycles.so" "$lab/count.so" "$lab/play" \
        "$lab/$side" "$lab/old/games" "$lab/extra" "$lab/accuracy/assets" \
        "$lab/first-$side" "${before[@]}"
done
```

Start just before `retro_load_game`. Stop at the first software picture
with data and nonzero dimensions, even if the core sends it while loading.
Allow up to 120 calls to `retro_run`. A request to repeat a picture does
not count. A blank picture with pixels does. This excludes opening the
library, initial setup and waiting for the panel. If the driver reads the
file into memory first, its count appears separately under `read`. If the
core reads the file itself, that work is inside `load`.

`load` includes the return check and its mark. `draw` includes the query
for picture and sound settings, the first run up to the video callback
and any preceding runs. The two counts add up to `total`. The model's
instruction count and the block counter must agree within the few
instructions needed for the outer marks. The results also list any
function or group above five million instructions in the whole interval.

## Test other scenes

`python3 -B "$src/programs.py" "$lab/extra"` needs z80asm, cc65,
binutils-arm-none-eabi and binutils-m68k-linux-gnu. It first rebuilds
each original [Frame program](../frame-roms/) and checks every byte
against the training input. Then it assembles the following programs
from the same sources with changes in memory. None is used for training.

| System | Files | What changes |
| --- | --- | --- |
| Game Boy | stereo.gb | Fast wave and noise, silence and midframe channel swaps |
| Game Boy Advance | switch.gba, tiles.gba | ARM and Thumb interworking, odd addresses, overlapping sprites and two palette sizes |
| Game Boy Advance | waits.gba, work.gba | ARM code jumps through three ROM wait regions or between the two work RAMs, with conditional instructions, unaligned accesses and open bus reads |
| Game Boy Advance | game.gba | Small Thumb functions that call each other, objects in work RAM, an ARM mixer and block copy, BIOS divisions and a slow picture in every 16 |
| NES | sprites.nes | Sprite priority and overflow, left edge masks and x = 255 |
| SNES | voices.sfc, math.sfc | Eight voices, noise, pitch modulation and echo, then half subtraction and two background modes |
| SNES | add.sfc, second.sfc | Fixed half addition, then an alternating sum and difference with the second screen |
| Mega Drive | layers.md, envelopes.md | Two planes, sprite overlap, shadow and highlight, then the FM envelope shapes |
| PC Engine | layers.pce, noise.pce | Layer enables, flips and sprite overflow, then volume changes and noise |
| PC Engine | banks.pce, registers.pce | All four work RAM mirrors, then an idle loop that uses only registers |
| PC Engine | modulation.pce | A muted channel that changes another channel's pitch, changes in volume and direct sample writes |

For example, exercise a different sound pattern and a reload.

```sh
mkdir "$lab/stereo"
(cd "$lab/stereo" && ../compare ../old/gambatte_libretro.so ../new/gambatte_libretro.so \
    ../extra/stereo.gb 1800 --active --reload)
```

## Check ARM, Thumb and GBA memory

These tests cover the first six GBA switches. The [later ones](GBA.md) go
around the small bus used here, so [check-gba-steps.py](check-gba-steps.py)
tests them in the whole core. Leave them off for this section.

These tests use the prepared source trees. The interpreter test uses a
small bus that records each access. Build each library against its own
headers. The new tree must have both instruction loops for both commands
to pass. For a single loop, run just its command.

```sh
for side in old new; do
    tree="$lab/$side/src-mgba"
    gcc -std=gnu11 -O3 -mcpu=cortex-a53 -fwrapv -ffast-math -flto \
        -fPIC -fstack-protector-strong -shared -Wl,-Bsymbolic -I"$tree/include" \
        "$tree"/src/arm/{arm,isa-arm,isa-thumb}.c -o "$lab/$side.so"
done
include="$lab/old/src-mgba/include"
gcc -std=gnu11 -O2 -fwrapv -I"$include" "$src/check-thumb.c" -ldl -o "$lab/isa"
"$lab/isa" --arm "$lab/old.so" "$lab/new.so"
"$lab/isa" "$lab/old.so" "$lab/new.so"
python3 -B "$src/check-memory.py" "$lab/old/src-mgba" "$lab/new/src-mgba" \
    > "$lab/memory-paths.h"
gcc -std=gnu11 -O2 -fwrapv -I"$include" -I"$lab" -fsanitize=address,undefined \
    -fno-sanitize-recover=all "$src/check-memory.c" -o "$lab/memory"
"$lab/memory"
```

Append `cpu`, `bus` or `event` to either interpreter command to inject a
fault. The memory test accepts `wait`, `prefetch`, `jump`, `memory` or `bus`.
Require exit 3 and a mismatch in the selected field each time.

## Check the SNES rows

Use the tree with the SNES switches on. Compare its tile and backdrop
rows with single-pixel drawing in the same tree.

```sh
tree="$lab/new/src-snes9x"
g++ -std=c++17 -O3 -mcpu=cortex-a53 -D__LIBRETRO__ -I"$tree" \
    -I"$tree/libretro/libretro-common/include" -ffunction-sections -fdata-sections \
    -Wl,--gc-sections "$src/check-snes.cpp" -o "$lab/snes"
"$lab/snes" --all-pairs
```

Omit `--all-pairs` for just the nine row tests. Run those with
`-fsanitize=address,undefined -fno-sanitize-recover=all` as well.
