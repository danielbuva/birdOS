# The same game through two graphics drivers

Does a new OpenGL ES driver draw what the old one draws, and if not, which of them is right? Two runs of a game never show the same
pictures, so a comparison of live games can't say. Here one run is recorded, every graphics call with its data, and the recording is
played through each driver. The game is out of it: every picture has to be the same, bit for bit. Where two drivers part, Mesa's software
renderer plays it too and decides.

**Every later driver has to pass this** beside the [picture tests](../../../docs/MESA_REPAIRS.md): on its first day it found
whole tiles missing from the ground in a Nintendo 64 game, with the installed driver and with the new one, after eight tests of our own had passed.

| File | What |
| --- | --- |
| `build.sh OUT [FOLDER]` | builds apitrace 12.0 (MIT) with `apitrace.patch`, and `swaps.so`, for the handheld |
| `play.sh LABEL SYSTEM NAME [PICTURES]` | on the unit: records the start of a game once, then plays it. `KEEP=1` keeps the recording |
| `record.py`, `games.py`, `swaps.c` | the recording. `games.py` by itself compares processor times of live games |
| `play.py TRACE OUT OLD=DIR NEW=DIR [SOFT=DIR]` | the comparison: all pictures by their sums, then draw by draw where the drivers part, with the whole state of the first draw that differs |
| `steps.sh LABEL [PICTURES]` | which patch does it? `steps/NN-name/panfrost_dri.so` holds the old driver with the patches added one after the other |

On the unit all of it lies in one folder in memory (`/run/bird-lab/games23`) with `starts.py`, `shadow.sh` and `quiet.sh` of
[gaming-trial](../gaming-trial), the new driver as `new/panfrost_dri.so` and the software renderer as `soft/swrast_dri.so`: the same
Mesa with `-Dgallium-drivers=swrast -Dllvm=disabled`.

- **It proves itself first**: some pictures of the live game are kept, and the recording played by the installed driver has to show the same ones. It plays that driver twice; a picture that
  isn't the same both times counts as unsteady, not as a difference.
- **Read the software renderer's word rightly**: it filters and rounds a little differently, so many pixels are a few steps off with every driver. Count those more than 24 steps off, and look at the picture.
- **Time**: 2,500 pictures of a Nintendo 64 game take 4 to 5 minutes a driver. The software renderer takes about 10 minutes to picture 500 and more than an hour to picture 1,600.
- **To find the cause** build one driver that changes one thing by an environment variable each, and play the pictures that differ with every one. 25 ways took
  six minutes and named the fault. A change that does nothing there rules a suspect out, which is worth as much.
- A recording holds parts of the game. It stays on the unit, never goes into the repository or to anyone, and is deleted at the end.
- **PPSSPP** first asks for OpenGL ES 3.2, is refused and goes on with 3.1. The player gives up at that call, so cut it off the start of the recording (`NAME.trace`), then `KEEP=1 play.sh` plays what is there:

  ```sh
  at=$(./apitrace dump --color=never --calls=0-400 NAME.trace | awk '/ eglGetPlatformDisplay/ {n++; if (n == 2) {print $1; exit}}')
  ./apitrace trim --calls=$at-999999999 -o NAME.cut NAME.trace && mv NAME.cut NAME.trace
  ```
- RetroArch's systems and PPSSPP only, so far. Ports: owed.

`apitrace.patch` keeps apitrace's license, the rest is birdOS's.
