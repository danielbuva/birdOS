# Goshawk

The menu as a mecha cockpit. The rows are numbered modules in a hangar, four amber corners close on the chosen one and
a sight marks a machine standing on its launch pad beside them. The top bar has a reactor gauge (the battery) and the
clock, the foot of the list shows what the card has free, and starting something fills the screen with a launch.
Vermillion, amber and cyan on deep navy.

State: in the source, **on no unit**. Run on a computer and in an emulated handheld. Not for build 20.

## What it does

| | |
| --- | --- |
| A press | The new row's words are there in the first frame. The plate and the corners settle over three more frames (24 ms each), and a new press cuts that short |
| A new page | The modules slide in from the left and the machine walks in from the right |
| Machines | Four, one for each root and depth, changed at most every 340 ms |
| Power-up | When the card opens, the machine lights from the feet up and the gauges fill, over six frames. A press ends it at once |
| Starting | One frame, "LAUNCH" and the name, drawn when the launcher writes its starting status. Nothing waits for it, and it stays up while the game loads. A start queued before the card is ready has no launch frame |
| Games without art | The machine has that side to itself. With art, the picture stands framed in front of it |
| Instruments | Battery and charging from the launcher; clock in the Clock app's zone (none shown without one); free space from `fstatfs`. Card and clock are read once, not before applications are ready. The clock shows the time of the last redraw |
| At rest | Nothing moves and nothing wakes the processor |
| Flashing | None. No large area changes its brightness back and forth |

Buttons do what they do in the plain menu, except that Left and Right jump letters in a list of games.
"LAUNCH", "PWR", "CARGO" and "GB FREE" are in English in every language.

## The machines and their licences

The four machines are other people's 3D models, drawn here as cel pictures by
[`render.py`](../../tools/goshawk/render.py) with our own colours. Authors, links and licences are in
[CREDITS.txt](CREDITS.txt), which goes into the package. The panels, motion and sounds are our own. Nothing is taken
from any game or series.

The pictures are CC BY-SA 4.0 and are **not** part of the program: they are one file, [`art.gsk`](art.gsk), which the
start archive carries beside the menu and the program maps at its first frame. So the program stays
GPL-2.0-or-later, and one model's CC BY 3.0, which is not clearly allowed inside a GPL program, never goes into one.
Without the file, or with another build's, the menu works and no machine stands on the pad.

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld.**

| | |
| --- | ---: |
| Early program and pictures, gzip -9 (no wallpaper is read) | 256 KB and 48 KB, 304 KB together. Our menu: 217 KB and a 388 KB wallpaper |
| Of that, the three machines the first picture does not show | about 30 KB, about 1 ms of reading (estimate). They are in the start so that they can change before anything is read from the card |
| One whole frame (qemu, instructions) | 4.8 million, so about 3 to 5 ms on the A53 plus the copy (estimate) |
| Frames for one press | 4, the whole screen each |
| Frames after a start or a return from a game | the first, complete and usable, then 5 for the power-up |
| Memory | one screen's buffer, 1.4 MB |
| `-DLOOK_ANIMATE_AFTER_APPS` | 224 bytes larger. Before applications are ready the machine stays dark and a press changes the screen without settling |

Whether moving before applications are ready delays them needs a handheld. `tools/look/trial.py` takes both builds,
and a still one (`tools/goshawk/trial-variants`).

Sounds are computed by [`tools/look/sounds.py`](../../tools/look/sounds.py): servos, a lock's two beeps and a hatch.
They play only with menu sounds on, and none has been heard on a unit.

## Files

`launcher/goshawk/` is the look, `apps/goshawk/art.gsk` the pictures as the menu reads them, `tools/goshawk/` their sources (`art/`), the letters
([Chakra Petch](https://fonts.google.com/specimen/Chakra+Petch), SIL Open Font License) and the film's presses,
`apps/goshawk/` the package.

```sh
python3 -B tools/look/demo.py goshawk /tmp/out      # film the real menu on a computer, invented titles
python3 -B tools/goshawk/render.py MODELS           # after changing a machine's angle or colours (needs bpy)
python3 -B tools/goshawk/generate-assets.py         # after that, or after changing the letters (needs Pillow)
sh tools/look/build.sh goshawk /tmp/g -DLOOK_GUEST  # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```
