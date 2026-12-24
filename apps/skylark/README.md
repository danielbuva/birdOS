# Skylark

A theme for the menu: a wide sky over still water, and one row of things on the horizon.

The idea of a plain row under a wide, colored sky is Hsushi's "Purple Skies", a Switch theme downloaded over 100,000
times on Themezer. Its page states no license, so **none of its art is here**: the sky, the icons, the sounds and the
drawing are our own. The letters are Nunito (SIL Open Font License).

State: in the source, **on no unit**, in no build. Computer films, the host test, and on 2026-12-24 the
[frontend check](../../docs/FRONTENDS.md#adding-one) in the emulated handheld (Ubuntu 6.8 arm64 kernel, plans
`adaaa=10 uaa=22 uaua=11`): passed, with no wake-ups in the quiet seconds. Its times say nothing about a handheld.

## What it shows

* **The sky is the time of day**, in the Clock app's zone: night, dawn, a clear morning, a deep noon, gold, a purple
  dusk. The sun's glow and its path on the water stand where the sun would be. It is a fixed day from 6:00 to 20:00,
  not the real sunrise of the place. The time and the battery are at the top.
* One row on the horizon, the middle tile larger, its name written large above. Left and Right walk it, L1, R1, L2 and
  R2 jump as in our menu.
* The nine roots and Play's first rows have icons; other rows have their first letters. A game shows its picture once
  the menu has read it, and keeps it in the row. Until then, and without a picture, it is a tile of its own color
  with its letters.
* Pages with settings or figures, search, "Add to" and the emulator page are a quiet card on the same sky.

Every button does what it does in the plain menu.

## Moving and resting

The name changes in the frame that answers the press; the row slides into place in about a sixth of a second. Then
**nothing moves and nothing wakes**. The sky is painted again only when a press finds that ten more minutes have
passed, so while the menu rests its sky and clock stand still.

The first picture of a boot is drawn before the card is open, so it does not know the zone yet and uses UTC until the
card is there. After a game the zone is known from the start.

| Build | The row slides |
| --- | --- |
| As built | From the first press |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready, before that it jumps |
| `-DSKYLARK_MOTION=0` | Never, it jumps |

## Cost

Host measurements of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 293 KB, no picture file. Ours is 217 KB and a 388 KB wallpaper, so about 13 ms sooner (**estimate**, 4.2 ms per 100 KB) |
| Memory | About 4 MB: the sky and the next screen at 720x480, and twelve small pictures. The largest cost of this look |
| A new sky | Computes all 345,600 pixels, at a start and at most once in ten minutes. **This is the thing to time on a handheld** |
| A press | Composes and writes the screen below the title |
| A frame of a slide | Composes and writes 176,000 pixels |

## Files

| | |
| --- | --- |
| [`launcher/skylark/`](../../launcher/skylark) | `skylark.h` paints the sky and draws the row and the card |
| `tools/skylark/` | The icons' and letters' generator, the film's tour, made-up box art and the variant for the joint trial |
| `apps/skylark/` | The package, and `look`, the colors of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py skylark /tmp/out                    # film it on a computer
BIRD_LOOK_FLAGS=-DSKYLARK_HOUR=8 python3 -B tools/look/demo.py skylark /tmp/morning
python3 tools/skylark/generate-assets.py                          # after changing an icon or a size
sh apps/skylark/build.sh FOLDER                                   # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY skylark-1.birdapp BUILD_KEY
```
