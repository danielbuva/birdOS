# Saturn checks without a commercial game

Four small games of our own (`course.py`: a forest, the sea, a swarm of 64 seeds and a winding river), a player for the
core without RetroArch (`view.c`) and one check for each kind of change in the
[list of the recipe](../../system/cores.sh) (`saturn_changes`). [SATURN](../../../docs/SATURN.md) says what each change is and what it brought.
Games, player and checks were written by Codex (branch `codex/saturn-speed`, 78b418e7c), which also has the counting
tools and the changes that did not go in.

You need Bash, Python 3.11, GCC, GNU Make, EGL, OpenGL ES 3 and Mesa's software drawing for AArch64, and
`gcc-sh-elf` with `binutils-sh-elf` for the games. `inputs` holds the archives `core/yabasanshiro.tgz` and
`patches.tgz` named in [cores.lock](../../system/cores.lock) and [sources](../../system/sources).

```sh
lab=$PWD/tools/a53/saturn; first="nuub-atlas nuub-dirty-bitmap nuub-scsp-idle sh2 draw"
cd "$scratch"
"$lab/build.sh" inputs control $first          # the five older changes
"$lab/build.sh" inputs trial                   # all of the recipe's
"$lab/build.sh" inputs one $first read         # one more by itself
python3 -B "$lab/course.py" games
python3 -B "$lab/replay.py" games control trial --faults --tapes buttons
python3 -B "$lab/random-sh2.py" control trial
python3 -B "$lab/check-sh2.py" control/core
python3 -B "$lab/check-sh2.py" trial/core --fault decode bases high dirty ram owner round charge
python3 -B "$lab/check-scroll.py" control/core trial/core
python3 -B "$lab/check-scu.py" rest control/core trial/core
python3 -B "$lab/check-scu.py" transfer control/core trial/core
python3 -B "$lab/check-audio.py" control/core --trial trial/core
```

The `check-` scripts work on another computer too with `--cc`, `--cxx` and `--runner qemu-aarch64`.
A new build needs a new folder.

## What must be the same

`replay.py` plays each game twice, once steered toward the nearest seed and once with random directions, and compares
after every picture: all 320 by 224 pixels, every sound sample, both processors' registers, both work RAM banks and
the sound chip's state. It saves a position halfway, compares its bytes and loads it in the other build. With `--faults`
it changes one bit of a pixel, a sample, a record and a saved byte, and each must be found.

`random-sh2.py` runs random programs for both SH-2s under both builds. Some stop early on an odd address: then both
have to stop at the same place, and the run doesn't count as passed.

The sound thread is held in step for these comparisons (the same link wrappers as in
[check-saturn.c](../../system/check-saturn.c)), because in ordinary play its order against the game changes from run to run.

None of this says anything about speed, and it didn't find everything: a picture fault of a change that is not in the
list showed only in NiGHTS on a handheld. So a change of the drawing also needs real games compared on a handheld.
