# Kingfisher

A look for the menu: an aquarium in the glossy "Frutiger Aero" style of the mid-2000s. Home is nine glass tiles in
bright water. A lens of glass slides from one to the next, bubbles rise from it, and A pops the tile open into its
list. B folds it back.

State: in the source, **on no unit**, not in build 20. Computer and emulated-handheld runs only.

The idea of an aero menu in water comes from [diinki-aero](https://github.com/diinki/diinki-aero) (MIT). The name,
drawing, icons, colours and code here are our own. None of its code or art is used, and its wallpaper, which has no
credited source, is nowhere near this.

## Buttons

Home is a grid: Left and Right go along it, Up and Down jump a row (they stop at the top and bottom). A setting that
was given a Home tile keeps Left and Right for its value. Everywhere else every button does what it does in the plain
menu. Search, "Add to", a game's emulator and power, settings with `<` `>`, pictures, queued starts and notes are all
on the glass pane. The clock and battery change with the next press: nothing wakes for them.

## Movement

| What | How long |
| --- | --- |
| The lens slides to the new tile or row, and a glint passes over it | about 0.1 s, the glint 0.3 s |
| A on Home: the pane grows out of the tile. B: it shrinks back into it | 0.17 s |
| Bubbles rise from a tile on Home, and once when the card is first ready | gone within 2 s |

A press is drawn at once with the first step already in it, and a second press cuts a movement short. When the
movement ends, **nothing wakes the processor**: the bubbles do not rise for ever. The still bubbles and weeds are
part of the water.

| Build | What moves |
| --- | --- |
| As built | From the first press. The opening bubbles when the card is ready |
| `-DLOOK_ANIMATE_AFTER_APPS` | Nothing until applications are ready: presses jump, then the opening bubbles |
| `-DKINGFISHER_MOTION=0` | Nothing, ever |

The first two differ in one thing at a start nobody touches: whether the opening bubbles (at most 2 s of small copies,
30 a second) run while applications are getting ready, or after. Whether that costs anything has **not been measured**;
the joint trial has both (dani, 2026-12-24: build both, decide afterwards).

## The glass is made ahead

The tiles are drawn once into a picture of Home, and the empty pane once when the first list is opened. After that:

* A move on Home draws nothing new: the lens is laid over a copy of the rows it covers.
* A move in a list redraws only the hints and the picture, then moves the lens.
* A and B copy a growing or shrinking rectangle of a finished picture.
* Coming back to Home redraws its tiles only if one of them changed.

## Cost

Host and emulator measurements of 2026-12-24. **No time, memory or battery figure was measured on a handheld.**

| | |
| --- | --- |
| Early program, gzip -9 | 299 KB, no wallpaper. Ours is 217 KB and a 388 KB wallpaper, so about 300 KB less to load: about 13 ms sooner (estimate, not counting drawing) |
| Drawing Home's tiles, once at a start | 9 million instructions (qemu count), about 6 ms on an A53 at full clock plus the copy (estimate) |
| Memory | About 4 MB more than the plain menu once a list was opened: Home, the empty pane and the open list, a screen each. About 1.5 MB at Home |

The memory is the price of not blending glass at each press. Dropping the kept empty pane would save 1.3 MB and add a
few milliseconds to every list that opens (estimate).

**Contract check** (`tools/frontend/check.py`, emulated handheld, Ubuntu 6.8 arm64 kernel): passes with
`adaaa=10 ddaa=22 ddaua=11`, with 0 wake-ups in each 4 quiet seconds.

**Not tried:** a handheld, another language, the menu lock's code screen.

## Files

| | |
| --- | --- |
| [`launcher/kingfisher/`](../../launcher/kingfisher) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)). The clock's time zones are xmbird's |
| `tools/kingfisher/` | The icons, bubbles and letters ([Nunito](../../tools/pigeonholes/Nunito-OFL.txt), SIL OFL), the film's tour and card with made-up box art and apps, the variant for the joint trial |
| `apps/kingfisher/` | The package |

```sh
python3 -B tools/look/demo.py kingfisher /tmp/out       # film the real menu on a computer, invented titles
sh apps/kingfisher/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY kingfisher-1.birdapp BUILD_KEY
sh tools/look/build.sh kingfisher /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 ddaa=22 ddaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
