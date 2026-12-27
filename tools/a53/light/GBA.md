# Making the GBA core cheaper, one switch at a time

**All nine switches here are off in the system recipe**, like the
[six GBA switches before them](RESULTS.md). birdOS normally keeps no opt-in
switches. These exist because each change was asked for as its own patch
with its own switch, so that a handheld can time them one by one. What it
confirms should become the only version, and the rest should go.

Everything below is an instruction count or an estimate. No handheld was
used. Nothing here says how long a picture takes.

## Before and after

Instructions for each picture over the first 3,600, counted as in the
[lab](README.md#find-the-frame-with-the-most-instructions). *Today* has no
switch on. *Six* has `mgba-objects`, `mgba-thumb`, `mgba-arm`,
`mgba-stall`, `mgba-wram` and `mgba-region`, which this branch started
with. *All* adds the nine below. The slowest picture's number follows in
parentheses.

| Program | Mean: today | six | all | Slowest: today | six | all | All against today, mean / slowest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Frame.gba` | 9,301,329 | 7,944,428 | 5,759,217 | 9,360,950 (2,711) | 7,976,389 (2,711) | 5,789,056 (2,711) | -38.1% / -38.2% |
| `switch.gba` | 6,792,528 | 6,007,622 | 5,149,903 | 6,824,909 (2,695) | 6,036,511 (1,467) | 5,178,010 (1,467) | -24.2% / -24.1% |
| `tiles.gba` | 14,236,507 | 11,511,358 | 9,326,556 | 14,385,577 (1,345) | 11,632,703 (1,345) | 9,444,417 (2,118) | -34.5% / -34.3% |
| `waits.gba` | 4,164,403 | 3,766,791 | 3,419,492 | 6,777,226 (956) | 5,868,720 (956) | 5,171,898 (956) | -17.9% / -23.7% |
| `work.gba` | 5,729,604 | 5,194,744 | 4,609,010 | 5,760,610 (2,711) | 5,222,626 (2,711) | 4,636,752 (2,711) | -19.6% / -19.5% |
| `game.gba` | 2,736,336 | 2,592,658 | 2,311,099 | 6,580,302 (3,254) | 6,097,429 (2,486) | 4,446,890 (2,486) | -15.5% / -32.4% |
| `arm.gba` | 1,461,034 | 1,351,972 | 917,927 | 2,810,687 (2) | 2,684,435 (2) | 2,273,548 (2) | -37.2% / -19.1% |
| `thumb.gba` | 1,461,039 | 1,351,976 | 917,931 | 2,810,069 (2) | 2,683,914 (2) | 2,273,410 (2) | -37.2% / -19.1% |
| `memory.gba` | 1,461,038 | 1,351,975 | 917,934 | 2,808,578 (2) | 2,681,785 (2) | 2,273,164 (2) | -37.2% / -19.1% |
| `sram.gba` | 1,461,038 | 1,351,975 | 917,934 | 2,808,573 (2) | 2,681,809 (2) | 2,273,214 (2) | -37.2% / -19.1% |

The nine alone account for the step from *six* to *all*. That is 9 to 28%
of the mean and 11 to 27% of the slowest picture on the first six
programs.

`game.gba` is new and is the closest of these to a game. Small Thumb
functions call each other and save registers, objects lie in the large
work RAM, and an ARM mixer and block copy run in the small one. One
picture in 16 unpacks data byte by byte, so its slowest picture takes twice
the mean. It is still a program written for this test. `Frame.gba`
multiplies in a tight loop, which flatters `mgba-multiply`. The last four
programs wait at a result screen and mostly show the idle loop.

## The nine switches

Change in percent, mean / slowest picture. A plus means more work. A
switch that builds on another is compared with that one.

| Switch | On top of | `Frame.gba` | `switch.gba` | `tiles.gba` | `waits.gba` | `work.gba` | `game.gba` |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `mgba-jump` | nothing | -4.1 / -4.1 | -1.2 / -1.2 | -2.7 / -2.7 | -1.5 / -1.6 | +1.5 / +1.5 | -2.0 / -4.6 |
| `mgba-change` | `mgba-jump` | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | -0.1 / -0.1 | -3.6 / -3.5 | 0.0 / 0.0 |
| `mgba-flags` | nothing | -2.1 / -2.0 | -0.6 / -0.5 | -1.3 / -1.3 | -1.6 / -1.8 | -1.9 / -1.9 | -1.8 / -4.4 |
| `mgba-multiply` | nothing | -6.2 / -6.4 | -1.1 / -1.1 | -4.1 / -4.2 | 0.0 / 0.0 | 0.0 / 0.0 | -0.2 / -0.1 |
| `mgba-blocks` | nothing | 0.0 / 0.0 | -1.8 / -1.8 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | -0.3 / -0.1 |
| `mgba-thumb-hold` | `mgba-thumb` | -3.1 / -3.1 | -2.2 / -2.2 | -2.0 / -2.0 | 0.0 / 0.0 | 0.0 / 0.0 | -1.4 / -7.0 |
| `mgba-thumb-ram` | `mgba-thumb-hold` | -12.8 / -12.7 | -9.0 / -9.0 | -8.0 / -8.0 | 0.0 / 0.0 | 0.0 / 0.0 | -1.8 / -7.8 |
| `mgba-arm-hold` | `mgba-arm` | 0.0 / 0.0 | +1.3 / +1.3 | 0.0 / 0.0 | -0.3 / -0.6 | -0.1 / -0.1 | -1.0 / -0.4 |
| `mgba-arm-ram` | `mgba-arm-hold` | -0.1 / -0.1 | -2.0 / -2.0 | 0.0 / 0.0 | -7.7 / -12.3 | -8.3 / -8.2 | -1.7 / -0.7 |

| Switch | What was worked out again, and what happens now |
| --- | --- |
| [`mgba-jump`](../../system/mgba-jump.patch) | Every jump asked for the region, the cartridge size, the idle loop and the alignment, though nearly all stay where they are. Now the last answer covers a range of addresses, and a jump inside it asks one question. |
| [`mgba-change`](../../system/mgba-change.patch) | A program in the cartridge that calls work RAM changes region on every call and return. The core keeps what it found for each region until waits, options or the cartridge change. |
| [`mgba-flags`](../../system/mgba-flags.patch) | Four flags were rebuilt with shifts and masks after each sum. One host sum now gives all four. |
| [`mgba-multiply`](../../system/mgba-multiply.patch) | A chain of tests found how long a multiplication takes, then a call settled the prefetch. One count of leading zeros and an inline sum do both. |
| [`mgba-blocks`](../../system/mgba-blocks.patch) | LDM and STM tried all 16 registers and wrapped the address each time. In work RAM they now visit the listed ones in one straight run. |
| [`mgba-thumb-hold`](../../system/mgba-thumb-hold.patch) | The Thumb loop stored and reloaded its position, two fetched instructions and the clock for each instruction. They stay in registers until something outside needs them. |
| [`mgba-thumb-ram`](../../system/mgba-thumb-ram.patch) | Loads and stores in both work RAMs, and reads of the cartridge, are answered in the Thumb loop without a call. |
| [`mgba-arm-hold`](../../system/mgba-arm-hold.patch) | The same as `mgba-thumb-hold` for ARM code. |
| [`mgba-arm-ram`](../../system/mgba-arm-ram.patch) | The same as `mgba-thumb-ram` for ARM code. The many forms of an ARM load share one end for each size. |

`mgba-change` needs `mgba-jump`. `mgba-thumb-ram` needs `mgba-thumb-hold`,
which needs `mgba-thumb`, and the ARM ones likewise. The build stops at the
patch when one is missing. [`mgba-near.h`](../../system/mgba-near.h) holds
the work RAM and prefetch sums that three of them share.

### What did not help

- `mgba-jump` alone costs 1.5% more on `work.gba`, which changes region all
  the time. With `mgba-change` it comes out 2.1% below today. Time those two
  as a pair.
- `mgba-change` does next to nothing on the other programs.
- `mgba-arm-hold` alone gains nothing worth having and costs 1.3% on
  `switch.gba`. It is only there for `mgba-arm-ram`.
- `mgba-arm-ram` adds 2.0% to the mean of the four waiting programs when it
  is measured with the ARM switches alone.
- `mgba-blocks` shows on only two of the programs, by 0.3 and 1.8%.
- Savings from separate switches do not add up.

### Estimated cycles

The [cycle model](README.md#count-the-work) over 24 pictures after 120.
Instruction cache misses are for all 24.

| Program | Today | Six | All | All against today | Instruction cache misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| `Frame.gba` | 8,073,828 | 7,021,290 | 5,090,679 | -36.9% | 239,046 → 259,356 → 221,544 |
| `switch.gba` | 6,769,823 | 6,256,538 | 5,322,384 | -21.4% | 836,580 → 943,169 → 1,212,814 |
| `tiles.gba` | 13,153,710 | 10,473,238 | 8,575,299 | -34.8% | 251,585 → 275,010 → 281,794 |
| `waits.gba` | 3,508,881 | 3,335,687 | 3,021,869 | -13.9% | 363,956 → 360,652 → 248,335 |
| `work.gba` | 5,463,392 | 5,157,249 | 4,510,883 | -17.4% | 478,291 → 380,925 → 244,842 |
| `game.gba` | 2,628,953 | 2,578,786 | 2,263,352 | -13.9% | 184,085 → 230,202 → 153,972 |

On `switch.gba` the instruction cache misses rise by 45% against today, the
case to watch. The Thumb loop grew from 6 KB to 15 KB and
the ARM loop from 161 KB to 176 KB. The model does not know what
`mrs nzcv` costs on a Cortex-A53, which `mgba-flags` runs after every sum.
Time that switch before believing it.

## How it was checked

Pictures, sound, saved states, flags, cycle counts and open bus reads came
out the same with each switch alone and with all of them.

| Check | What ran | Result |
| --- | --- | --- |
| [check-gba-steps.py](check-gba-steps.py) | Every Thumb instruction and every kind of ARM instruction in the whole core, from chosen registers, regions, waits, processor modes and deadlines. Compares registers, flags, cycles, prefetch, open bus and all memory. | Same: 13.1 million short programs with all, 6.5 million with each alone, 3.9 million with all as AArch64 code |
| The same with `--faults` | 35 mistakes, one at a time, in all nine changes. Two of them exist only in AArch64 code | All seen |
| [gba-random.py](gba-random.py) | Whole random programs in every region with interrupts, waits and prefetch, compared after every picture | Same: 600 programs for 120 pictures with all, 100 for 20 with each alone as AArch64 code, 100 for 30 with all as AArch64 code |
| The same with `mgba_rest=1` | 600 programs for 60 pictures with the state repair planned for build 22 | Same |
| Reload | 100 random programs that exchange saved states between the two cores | 83 the same. The core refuses its own state in the other 17, with or without switches |
| [check.py](check.py) | The ten programs above for 3,600 pictures, and 600 as AArch64 code, with reloads on the first six | Same, and all planted faults seen |
| [check-gba-switches.py](check-gba-switches.py) | Every selection of the 16 GBA switches | Each patches without fuzz or is refused |

The four accuracy programs gave the same pictures and states, so the two
known STM failures in [RESULTS.md](RESULTS.md#accuracy-tests) remain. A
patch in the accuracy lab mends them and touches the same code as
`mgba-blocks`. Whoever takes both has to join them.

One address and undefined behavior run of the short programs with all
switches found only what the original core does too.

## Repeat it

On x86-64 or AArch64 Linux with GCC 14 for AArch64, CMake, Python 3 and
`arm-none-eabi` binutils. `QEMU` and `HEADERS` are as in the
[lab](README.md#count-the-work). `MGBA` is `core/mgba.tgz` from
[cores.lock](../../system/cores.lock). Run from the root of birdOS.

```sh
lab=$(mktemp -d) src=$PWD/tools/a53/light
six="mgba-objects mgba-thumb mgba-arm mgba-stall mgba-wram mgba-region"
LIGHT_CHANGES='' "$src/gba-build.sh" "$MGBA" tools/system "$lab/old"
LIGHT_CHANGES="$six" "$src/gba-build.sh" "$MGBA" tools/system "$lab/six"
LIGHT_CHANGES=all "$src/gba-build.sh" "$MGBA" tools/system "$lab/new"
python3 -B tools/a53/frame_roms.py "$lab/games"
python3 -B "$src/programs.py" "$lab/extra" --system gba

# The same code, instruction by instruction, then with planted mistakes
python3 -B "$src/check-gba-switches.py" "$MGBA" tools/system
python3 -B "$src/check-gba-steps.py" "$lab/old/src-mgba" "$lab/new/src-mgba" "$lab/steps" --rounds 200 --faults

# Random programs, natively
for side in old new; do
    changes=; if [ $side = new ]; then changes=all; fi
    CROSS=none LIGHT_CHANGES=$changes "$src/gba-build.sh" "$MGBA" tools/system "$lab/host-$side"
    cp -r "$lab/games" "$lab/host-$side/"
done
header=$(dirname "$(find "$lab/old/src-mgba" -name libretro.h | head -1)")
gcc -O2 -rdynamic -I"$header" "$src/compare.c" -ldl -o "$lab/compare"
python3 -B "$src/gba-random.py" "$lab/random" 600 --seed 1000
for game in "$lab"/random/*.gba; do
    (cd "$(mktemp -d)" && "$lab/compare" "$lab"/host-{old,new}/mgba_libretro.so "$game" 120 >log) || echo "$game"
done
python3 -B "$src/check.py" "$lab/compare" "$lab/host-old" "$lab/host-new" "$lab/check" \
    --system gba --extra "$lab/extra"
```

Then count. `ASSETS` holds the four programs that the
[accuracy suite](../../cloud/core-accuracy/) fetches.

```sh
gcc -O3 -shared -fPIC -I"$HEADERS" $(pkg-config --cflags glib-2.0) \
    tools/a53/ahead/line-count.c -o "$lab/count.so"
aarch64-linux-gnu-gcc-14 -O2 -mcpu=cortex-a53 -rdynamic -I"$header" "$src/play.c" -ldl -o "$lab/play"
export QEMU_LD_PREFIX=/usr/aarch64-linux-gnu
for side in old six new; do
    python3 -B "$src/frames.py" "$QEMU" "$lab/count.so" "$lab/play" "$lab/$side" \
        "$lab/games" "$lab/extra" "$ASSETS" "$lab/count-$side" --system gba
done
```

Name one switch and what it needs in `LIGHT_CHANGES` to test it alone.
Set `CC="aarch64-linux-gnu-gcc-14 -mcpu=cortex-a53"` and
`RUN="$QEMU -L /usr/aarch64-linux-gnu"` for the instruction check to run
AArch64 code.

GCC 14.3.0 and QEMU 10.0.9 on Ubuntu 26.04 gave these numbers. *Today* and
*six* agree with the earlier counts to within 0.6% on every program.

## What was not tested

- **No handheld.** Time each switch alone, then together, at a fixed clock,
  as [RESULTS.md](RESULTS.md#what-the-counts-cannot-settle) describes.
- No commercial game, and no homebrew beyond the programs above.
- No build with the birdOS SDK and compiler, and no install.
- Cheats, link play, and cartridge extras such as the tilt sensor, clock and
  camera. Their code is untouched but nothing here ran it.
- The original BIOS file. All runs used the core's own replacement.
- Run-ahead and rewind beyond the state exchanges above.

If only some can be tried on a handheld, start with `mgba-thumb-ram` and
`mgba-arm-ram` with what they need, then `mgba-jump` with `mgba-change`.
