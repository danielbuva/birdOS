# Owlet

A theme for the menu: a rainy window with a small owl on its sill, and an ordinary, large list beside it.

The idea of a living pixel scene behind a menu is [qylock](https://github.com/Darkkal44/qylock)'s, by Darkkal44 (its
code is GPL-3.0; many of its scenes use other people's art). **None of its code or art is here:** the room, the owl,
the movements and the list are our own, drawn by code.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only: the
[frontend check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 with `-DOWLET_REST_MS=1500U` (no wake-ups
at rest; as built the check would see the minute of rain).

## What it shows

* The list on the left, 9 rows of 3x letters, with the page's name and the battery above and the buttons below. A name
  too long for its row is told on below the list. Search covers the window while you type.
* The window: rain at two depths, drops running down the glass, steam from a mug, a neon sign that stutters, and the
  owl. A game's picture hangs over the window.
* **It follows the clock**, in the Clock app's zone: dawn, a grey day, dusk and night. After dark the lamp is on, the
  windows across the street are lit, the moon is out and the owl is awake and blinks. By day it sleeps. The light
  changes in ten-minute steps.

Every button does what it does in the plain menu.

## Moving and resting

A press is answered at once: nothing waits for an animation. The scene moves at 10 frames a second for 60 seconds
after the last press, then holds still and **nothing wakes**. A dimmed screen and the screensaver stop it too. While it
rests the light does not change either; the next press brings the present hour.

The first picture of a boot is drawn before the card is open, so it does not know the zone yet and uses UTC until the
card is there. After a game the zone is known from the start.

Two things to compare on a handheld (dani, 2026-12-24: build both, decide afterwards):

| Build | The scene moves |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DOWLET_REST_MS=0U` | Never |

## Cost

Host measurements of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 234 KB, no picture file. Ours is 217 KB and a 388 KB wallpaper, so about 15 ms sooner (**estimate**, 4.2 ms per 100 KB) |
| Memory | About 460 KB: three pictures of 240x160 (the room, the next screen, the screen) |
| A press | Works out the whole 240x160 picture and writes only the parts that changed |
| A frame of rain | About 36,000 screen pixels written (from the film), 10 times a second |

## Files

| | |
| --- | --- |
| [`launcher/owlet/`](../../launcher/owlet) | `scene.h` draws the room, `owlet.h` the list. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| `tools/owlet/` | The film's tour, made-up box art and the variants for the joint handheld trial |
| `apps/owlet/` | The package, and `look`, the colours of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py owlet /tmp/out                    # film it on a computer
BIRD_LOOK_FLAGS=-DOWLET_HOUR=13 python3 -B tools/look/demo.py owlet /tmp/day   # at another hour
sh apps/owlet/build.sh FOLDER                                   # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY owlet-1.birdapp BUILD_KEY
```

**Not there yet:** pictures in rows or behind, weather other than rain.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
