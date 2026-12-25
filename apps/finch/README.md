# Finch

A theme for the menu: a small café in soft colours. Home is a counter of drinks and treats, one for each part
of the menu. Every other page is a menu card beside an arched window, with the treat of its part on the table.

All drawings, movement and sounds are our own, made for birdOS. It is modelled on no game, brand or character.
The letters are [Nunito](https://github.com/googlefonts/nunito) (SIL Open Font License).

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only: the
[frontend check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 with `-DFINCH_REST_MS=1500U`
(`adaaa=10 uaa=22 uaua=11`; no wake-ups in its quiet seconds).

## What it shows

| Part | Treat |
| --- | --- |
| Play | Strawberry shortcake |
| Listen | Milk tea with pearls |
| Read | A cup of tea |
| Watch | Parfait |
| Create | Cupcake |
| Tools | Croissant |
| Recent | A latte, the usual |
| Manage | Teapot |
| Quit | Warm milk and a moon biscuit |
| Favorites, Collections (when on a tile) | Macarons, the biscuit jar |

* Home: three to a shelf, and the D-pad goes where it points. A shelf that is not full is centred.
* Lists: nine rows. A name too long for its row is told whole beside the card.
* A game with a picture has it pinned up as a photograph. **A game without one gets a cup to take away with the
  console's name on the sleeve.**
* **It follows the time of day**, in the Clock app's zone: morning (from 5), day (11), evening (17) and night
  (20). The sky, the walls and the finch change; at night the finch sleeps.

Every button does what it does in the plain menu.

## Moving and resting

A press is shown in the first frame: the new choice is already raised. Then the treat hops (7 frames of 33 ms)
and a warm one steams, a cold one twinkles (10 frames a second). The steam thins over the last second and 5
seconds after the press everything is still and **nothing wakes**. A dimmed screen and the screensaver stop it
too. The light changes with the next press after the hour does.

| Build | It moves |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DFINCH_REST_MS=0U` | Never (the raised choice stays) |

The first two differ only for presses between "card open" and "applications ready": in the second, the choice
is raised but does not hop or steam. What that is worth in time has **not been measured**; it needs a handheld.
[`trial.py`](../../tools/look/trial.py) builds both.

## Cost

Host figures of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 352 KB, no picture file. Ours is 217 KB and a 388 KB wallpaper, so about 10 ms sooner (**estimate**, 4.2 ms per 100 KB) |
| Memory | About 0.5 MB: one band of the screen (184 KB) and a game's picture |
| A move on home | Draws the two places, the finch and the button line: about 120,000 pixels of 345,600 |
| A move in a list | Two rows, the side and the button line: about 180,000 pixels |
| A frame of steam | About 25,000 pixels on home, 44,000 beside a list |
| A new page | The whole screen |

## Files

| | |
| --- | --- |
| [`launcher/finch/`](../../launcher/finch) | `finch.h` draws; `assets.generated.h` is made by `tools/finch/generate-assets.py` |
| [`tools/finch/`](../../tools/finch) | `art.py` has the drawings, then the film's tour, made-up box art and the trial variant |
| `apps/finch/` | The package, and `look`, the colours of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py finch /tmp/out                    # film it on a computer
BIRD_LOOK_FLAGS=-DFINCH_HOUR=13 python3 -B tools/look/demo.py finch /tmp/day
sh apps/finch/build.sh FOLDER                                   # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY finch-1.birdapp BUILD_KEY
```

**Not there yet:** pictures behind or in rows (a picture is always beside), and the picture's text under it.
