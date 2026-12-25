# Turnstone

A theme for the menu: the view from a seat on an evening train.

The idea of a menu seen from a train is SenpaiSensei's "Pixel Metro Train", a much loved 3DS theme on Theme Plaza. Its
page states no license, so **none of its art, sound or layout is here**: the car, the city, the sounds and the drawing
are our own, made by code.

State: in the source, **on no unit**, in no build. Computer films, the host test, and on 2026-12-24 the
[frontend check](../../docs/FRONTENDS.md#adding-one) in the emulated handheld (Ubuntu 6.8 arm64 kernel, plans
`adaaa=10 uaa=22 uaua=11`): passed, with no wake-ups in the quiet seconds. Its times say nothing about a handheld.

## What it shows

* On Home each root is a station: its name on the platform's sign, the one before and after below it. A press rides one
  stop. The city slides past in three layers (far roofs, houses, poles and platform), the next sign comes in and the
  hanging strap swings.
* Inside, the list is a card on the window, 8 rows of 3x letters, and the ride goes on behind it. Opening or leaving a
  page rides two stops.
* The line above the window says where you are: a dot for each row, or for a long list a little train and the numbers.
* A game's picture hangs on the platform. A game without one gets a poster with its first letters on a color of its own.
* A name too long for its row is told on under the window.

Every button does what it does in the plain menu.

## Moving and resting

The names change in the frame that answers the press; only the view takes about a third of a second to follow. Then
**nothing moves and nothing wakes**. Held down, the train keeps up and never falls more than two stops behind.

| Build | The city rides |
| --- | --- |
| As built | From the first press |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready, before that it jumps a stop |
| `-DTURNSTONE_MOTION=0` | Never, it jumps a stop |

## Sounds

Wheels over a rail joint for a move, two door notes for A and B, a low horn for an error
([tools/look/sounds.py](../../tools/look/sounds.py)).

## Cost

Host measurements of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 231 KB, no picture file. Ours is 217 KB and a 388 KB wallpaper, so about 16 ms sooner (**estimate**, 4.2 ms per 100 KB) |
| Memory | About 760 KB of pictures: the screen twice at 240x160, and the three strips the window is read from |
| A frame of a ride | Composes the 240x160 picture and writes only what changed, 30 times a second |

## Files

| | |
| --- | --- |
| [`launcher/turnstone/`](../../launcher/turnstone) | `scene.h` draws the car and the city, `turnstone.h` the sign, the list and the ride |
| `tools/turnstone/` | The film's tour, made-up box art and the variant for the joint handheld trial |
| `apps/turnstone/` | The package, and `look`, the colors of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py turnstone /tmp/out      # film it on a computer
sh apps/turnstone/build.sh FOLDER                     # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY turnstone-1.birdapp BUILD_KEY
```
