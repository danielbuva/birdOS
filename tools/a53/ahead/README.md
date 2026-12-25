# Drawing ahead of the light: the lab

Lab only. Nothing here is in a build or on a unit. The study, its numbers and what a handheld still owes are in
[docs/AHEAD_OF_LIGHT.md](../../../docs/AHEAD_OF_LIGHT.md). [light-race](../README.md#drawing-ahead-of-the-light-isolated-lab-only)
was the first lab program for the idea: it draws made-up work on the real screen. This folder does the other half:
real cores, real games, and a screen that is only pretended, so that it runs on a computer.

| File | What it is |
| --- | --- |
| [ahead-screen.h](ahead-screen.h) | The rules: when a picture that is still being drawn may go on a screen that is being read, with a copy or with a flip. No clock and no screen in it, so a test can drive it with made-up time and a player with the real one |
| [ahead-check.c](ahead-check.c) | Those rules in made-up time, against a screen that keeps every row the light read, with stalls at any moment by the clock. Exits 1 at the first refresh that showed two pictures without the rules having counted it, and at any that a single stall shorter than the reach tore with a flip. `--stalls` counts what one stall of each length costs in each way of going on screen |
| [patches/](patches) | What five cores need to hand over rows while a frame is drawn, on top of the build's own patches |
| [ahead-core.h](ahead-core.h) | The least a core needs to play without a screen, a speaker or a person. The buttons are a script |
| [line-probe.c](line-probe.c) | Plays a game and holds every row a core handed over against the finished picture. Writes a sum of every picture and every frame's sound, to compare a changed core with the pinned one |
| [line-count.c](line-count.c), [profile.py](profile.py) | A QEMU plugin that counts instructions at every row, and what the counts mean for a panel that reads a game's row every 63 to 104 µs |
| [core-race.c](core-race.c) | The experiment. A changed core against the panel's clock on a handheld, or against a panel made from the clock on a computer. It draws nothing |
| [lab.sh](lab.sh) | Fetches, builds, compares, counts, and makes the kit |
| [kit/](kit) | What a handheld gets: [the steps and what decides](kit/KIT.md), and the script that runs them |

`kernel/rocknix/tests/test-ahead-screen.py` runs the rules, nine broken copies of them, the stall table, the probe
against a pretend core that lies, and core-race against a panel made from the clock, with a flip and with a copy. It
needs a C compiler and Linux, and takes about half a minute.

## What a core is asked for

```c
void retro_set_bird_line(void (*line)(unsigned first, unsigned count, const void *pixels, unsigned width, size_t pitch));
void retro_set_bird_strip(unsigned lines);      /* Gambatte, Nestopia, Snes9x */
```

A call says: rows `first` to `first + count - 1` of the next picture this core shows are final, and here they are. Rows
come from the top, in order, each once. A call with `count` 0 takes back what was handed over for that picture: only the
finished picture counts then. Rows that were never handed over come with the picture, as always. `pixels` is good only
during the call. A Snes9x row may be 256 wide in a picture that ends up 512 wide: each pixel is then doubled.

Three of the cores draw only when something forces them to. `retro_set_bird_strip` says after how many of the console's
lines they should catch up: 8 for Snes9x and Nestopia. For Gambatte 0 keeps its own rhythm of about nine lines.

A frontend that does not know these two functions never calls them, and the core then behaves as the pinned one to the
last instruction that matters: the checks below compare every picture and every sample.

## Repeating it

```sh
tools/a53/ahead/lab.sh fetch                    # the five cores' sources, sums from tools/system/cores.lock
for core in gambatte genesis_plus_gx mgba nestopia snes9x; do tools/a53/ahead/lab.sh build $core x86; done
tools/a53/ahead/lab.sh tools x86
tools/a53/ahead/lab.sh sets                     # 0.4 GB of public homebrew and test programs
tools/a53/ahead/lab.sh check-sets               # every one on both cores: a quarter of an hour on four processors
```

`check-sets` plays each file twice, with the pinned core and the changed one, with the same buttons, and compares a sum
of every picture and of every frame's sound. The changed core also has every handed-over row held against its finished
picture. One line a set, and exit 1 if anything differed. **A core's patch is only as good as this run: repeat it after
every change to a core's revision or to its patches.** The sets are in `lab.sh`, each at a fixed revision: the Free Games
catalogue's 76 Game Boy games, Christopher Pow's NES test collection, Peter Lemon's SNES and GBA tests, jsmolka's,
NanoBoyAdvance's and destoer's GBA tests, and the retrobrews collections for NES, SNES, Mega Drive, Master System and GBA.

For the handheld's processor, and to count instructions:

```sh
tools/a53/ahead/lab.sh build mgba arm64         # first: Snes9x takes zlib from its tree
tools/a53/ahead/lab.sh build snes9x arm64       # and so on
tools/a53/ahead/lab.sh tools arm64
QEMU=.../qemu-aarch64 QEMU_INCLUDE=.../include/qemu tools/a53/ahead/lab.sh count-all snes9x DIR snes.jsonl --frames 600 --strip 8
python3 tools/a53/ahead/profile.py --table "SNES=snes.jsonl"
tools/a53/ahead/lab.sh kit DIR                  # the folder for a handheld
```

`count` needs a QEMU built with `--enable-plugins` (10.0.3 was used) and the arm64 cross compiler
(`gcc-aarch64-linux-gnu`, `g++-aarch64-linux-gnu`). Counts are instructions, not time: `profile.py` turns them into
milliseconds at 0.6, 1.0 and 1.3 ns an instruction, which brackets the handheld. `core-race` on a unit measures the same
things with its clock.

The rules alone, with no core and no clock of this machine:

```sh
ahead-check 30000                               # 12 million made-up frames, a minute
ahead-check --stalls 4000 >stalls.json          # what one stall costs in each way, half a minute
python3 tools/a53/ahead/profile.py --stalls stalls.json 0.5 1.5 3.0 8.0
```

On a computer `core-race` plays against a panel made from the clock:

```sh
core-race CORE.so GAME --panel model --screen --seconds 60 --drag 7 --strip 8
core-race CORE.so GAME --panel model --screen --commit copy --decide last --stall 3/20
```

`--drag 7` makes the core take seven times as long, which is about what the handheld needs. `--screen` adds the pretend
screen that checks every refresh. A frame goes on screen with a flip, and before the last moment only with a lead of
8 ms on the light: `--commit copy` and `--decide last`, `soon` or a number change that. `--stall 3/20` stalls 3 ms in
every 20th frame, to see the rules at work. The times it prints on a computer say nothing about a handheld. That no
refresh showed two pictures without being counted does.
