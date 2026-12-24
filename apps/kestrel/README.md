# Kestrel

A theme for the menu as the computer of a film set: thin amber frames on black that draw themselves in, readouts of
the clock, the battery, the card and the library, and a bright block that the D-pad moves. The idea of a desk full of
framed readouts comes from [eDEX-UI](https://github.com/GitSquared/edex-ui) by GitSquared (GPL-3.0). **None of its
code, fonts, sounds or pictures is used**: the drawing is ours, the letters are our own strokes, and nothing is taken
from any film.

State: in the source, **on no unit**. Host runs and the emulated handheld only. Not for build 20.

## What it shows

It is the plain menu drawn another way: the tree, lists, settings, search, "Add to", a game's emulator and power,
pictures and languages with accents.

| On the screen | What it is |
| --- | --- |
| Clock | The time, date and town of the Clock app's zone, 12 or 24 hours as set there |
| Power | The battery, in figures and ten cells. Green while charging, red at 15 % and under |
| Card | Free space and size of the card's data partition, and a bar of what is used |
| Home | A block for each root, three across, and the library's games, systems and media files counted |
| A list | Nine rows. Beside them the chosen row's full name, its value and note, the page, or the game's picture |
| Bottom | Our buttons and what they do here, and what is queued |

The D-pad moves between Home's blocks in four directions. Everywhere else every button does what it does in the
plain menu.

**Readouts change only when their data does, and nothing wakes for them.** So the clock is the time of the last
thing that drew the screen (a press or a change of the battery): a menu left alone shows an older minute.

## Frames that draw themselves

A new page's words are there at once, and its frames are drawn round them over 180 ms by two pens. Any press
finishes them. The first picture of a start is always whole. To compare on a handheld (dani: build both, decide
afterwards):

| Build | Frames draw themselves |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DKES_DRAW_MS=0` | Never |

**The difference in start or ready time between these has not been measured**: it needs a handheld. Only pages
opened by a press draw themselves, so none of it runs during a start that nobody touches.

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld.**

| Early program, gzip -9 | Loaded at a start | Against our menu (estimate, 4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Kestrel** | **254 KB**, no wallpaper | about 15 ms sooner |
| Birdtext, for scale | 226 KB | |

| Drawing (AArch64 instructions counted in qemu) | Kestrel | Birdtext |
| --- | ---: | ---: |
| The whole screen | 3.0 million | 1.1 million |
| Opening a page | 2.4 million | 0.8 million |
| Moving down a list | 0.9 million | 0.3 million |
| Moving between Home's blocks | 0.8 to 1.0 million | |

It is the heavier of the two: it composes in a 17 KB strip and writes only the pieces (144 x 24) that changed. A
frame's line drawn while it animates writes only its new points. At rest nothing wakes up.

## Files

| | |
| --- | --- |
| [`launcher/kestrel/`](../../launcher/kestrel) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)). The clock's time zones are xmbird's |
| `tools/kestrel/` | The letters' generator, the film's tour and made-up box art, the variant for the joint handheld trial |
| `apps/kestrel/` | The package, and `look`, the same colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py kestrel /tmp/out      # film the real menu on a computer, invented titles
sh apps/kestrel/build.sh FOLDER                     # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY kestrel-1.birdapp BUILD_KEY
sh tools/look/build.sh kestrel /tmp/g -DLOOK_GUEST  # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 ddaa=22 ddaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
