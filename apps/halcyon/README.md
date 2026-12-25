# Halcyon

A look for the menu: a quiet evening sea and one small island at the top that holds everything. On Home it is only
as big as the root's name. A grows it into the list, only as far as the list needs, and B draws it in again. The
halcyon is the bird that was said to nest on a floating island and calm the water.

State: in the source, **on no unit**, not in build 20. Computer and emulated-handheld runs only.

The idea of one shape that changes to fit what it holds comes from
[Tide Island](https://github.com/enhaoswen/Tide-island), which was itself inspired by a phone feature. The name, shape,
colours, bird, drawing and code here are our own, and none of Tide Island's code or art is used.

## Buttons

Every button does what it does in the plain menu. On Home, Left and Right (and Up and Down) go from root to root
with a dot for each, A opens and B goes back. Inside a list Left and Right keep their plain meaning, so they change
a setting's value. Search, "Add to", a game's emulator and power, settings with `<` `>`, queued starts and notes
are all inside the island. A game's picture stands at the island's right, and the island grows to hold it.

The clock and the battery are inside the island. They change with the next press: nothing wakes for them.

## Movement

The island springs to its new size, a little past it and back, in about 0.3 s. New contents start at 40% and are
full after 0.13 s. A press is drawn at once with the first step already in it, and the next press turns the
movement from where it is. At rest nothing wakes the processor. Moving the light down a list is instant.

| Build | The island moves |
| --- | --- |
| As built | From the first press, card or no card |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready, before that it jumps |
| `-DHALCYON_MOTION=0` | Never |

It never moves unless a button was pressed, so at a start nobody touches, the first two draw the same frames. They
differ only when a press lands before applications are ready (dani, 2026-12-24: build both, decide afterwards).

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld.**

| Early program, gzip -9 | Loaded at a start | Against our menu (estimate, 4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Halcyon** | **286 KB**, no wallpaper | about 13 ms sooner |

| Drawing, over the film's tour | Pixels copied to the screen |
| --- | ---: |
| The first frame | 345,600, the whole screen |
| Median of every later frame | 108,000, under a third |

The sea is computed, not kept: one buffer, of which only the island's box is composed and copied.

**Contract check** (`tools/frontend/check.py`, emulated handheld, Ubuntu 6.8 arm64 kernel): passes with
`adaaa=10 uaa=22 uaua=11`, with 0 wake-ups in each 4 quiet seconds.

**Not tried:** a handheld, another language, the menu lock's code screen.

## Files

| | |
| --- | --- |
| [`launcher/halcyon/`](../../launcher/halcyon) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)). The clock's time zones are xmbird's |
| `tools/halcyon/` | The bird and letters ([Nunito](../../tools/pigeonholes/Nunito-OFL.txt), SIL OFL), the film's tour and card with made-up box art, the variant for the joint trial |
| `apps/halcyon/` | The package |

```sh
python3 -B tools/look/demo.py halcyon /tmp/out       # film the real menu on a computer, invented titles
sh apps/halcyon/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY halcyon-1.birdapp BUILD_KEY
sh tools/look/build.sh halcyon /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
