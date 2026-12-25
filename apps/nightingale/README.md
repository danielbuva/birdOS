# Nightingale

A look for the menu: a night sky in deep blue and plum, drawn over with fine gold lines as an old star atlas is. Each
root of the menu is a constellation that draws itself (a kite for Play, a lyre for Listen, an open book, a
spyglass, a quill, drawing compasses, an hourglass, a key and a candle just put out). A moon shows tonight's phase.

State: in the source, **on no unit**, not in build 20. Computer and emulated-handheld runs only.

Old celestial atlases, which draw figures behind their stars, are the manner it follows. **No art or code of anyone
else is here:** the figures, the moon's face, the sky and the drawing are our own. The letters are
[EB Garamond](../../tools/nightingale/EBGaramond-OFL.txt) (SIL OFL 1.1).

## What it shows

* **Home:** the roots on a round chart with degree marks. The chosen one stands large in the middle, with its name on
  the right under the moon. A tile without a figure of its own gets a constellation made from its name.
* **Lists:** large names, the page's figure beside its title, and to the right the game's picture in a gold frame.
* **A game without a picture gets a constellation of its own,** made from its name: the same game always has the same
  stars. Songs, books and films too.
* **The moon** is computed from the clock (mean motions and the largest terms of J. Meeus, *Astronomical
  Algorithms*), checked in the test against published new, quarter and full moons to two degrees. It is drawn as seen
  from the northern half of the earth. Its name is written in English, and left out when the menu is in another
  language.

Every button does what it does in the plain menu.

## Movement

A press is answered by the next frame, with the new name and its stars. The lines then trace from star to star in
0.4 s and the engraving is full after 0.7 s. After that **nothing wakes the processor**. The clock and the moon
change with the next press. In a list with pictures the frame stays empty until the launcher has read the next one.

| Build | A constellation draws itself |
| --- | --- |
| As built | From the first press, card or no card |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready, before that it appears whole |
| `-DNIGHTINGALE_MOTION=0` | Never |

The first frame of a start is always whole, so at a start nobody touches the first two draw the same. They differ
only when a press lands before applications are ready: one frame against about 21 frames of drawing
(dani, 2026-12-24: build both, decide afterwards).

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld, and battery was not measured.**

| Early program, gzip -9 | Loaded at a start | Against our menu (estimate, 4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Nightingale** | **360 KB**, no wallpaper | about 10 ms sooner |

| Instructions (x86-64 build on a computer, valgrind) | Home | List |
| --- | ---: | ---: |
| A whole frame, as after a press | 6.1 million | 2.7 million |
| One frame of a constellation drawing itself | 1.8 million | 0.9 million |

Memory: one 1.4 MB buffer the screen is composed in, 58 KB for the unpacked engraving and 15 KB of sums, so that only
the quarter lines that changed are written to the screen.

**Contract check** (`tools/frontend/check.py`, emulated handheld, Ubuntu 6.8 arm64 kernel): passes with
`adaaa=10 uaa=22 uaua=11`, with 0 wake-ups in each 4 quiet seconds.

**Not tried:** a handheld, another language, the menu lock's code screen.

## Files

| | |
| --- | --- |
| [`launcher/nightingale/`](../../launcher/nightingale) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)). The clock's time zones are xmbird's |
| `tools/nightingale/` | The generator of the figures, the moon and the letters (`--sheet out.png` shows the figures), the film's tour and card, the variant for the joint trial |
| `apps/nightingale/` | The package, and `look`, the colours of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py nightingale /tmp/out                       # film it on a computer, invented titles
BIRD_LOOK_FLAGS=-DNIGHTINGALE_MOON_DAYS=8 python3 -B tools/look/demo.py nightingale /tmp/out  # another night's moon
sh apps/nightingale/build.sh FOLDER                                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY nightingale-1.birdapp BUILD_KEY
```

## Sounds

Small music-box notes, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py)
([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a
unit.
