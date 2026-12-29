# Robin

A theme for the menu that follows the seasons: one garden with a robin in it, a cottage, a tree and a pond, and an
ordinary, large list beside it.

State: in the source, **on no unit**, in no build. Host runs only. Not meant for build 20.

| Season | Months (north) | The garden |
| --- | --- | --- |
| Winter | December to February | An early blue night, snow falling, a lit window |
| Spring | March to May | A clear morning, blossom on the tree, petals |
| Summer | June to August | A long golden evening, fireflies |
| Autumn | September to November | A low afternoon, orange leaves falling |

**The winter holidays** (December 1 to January 6) hang warm lights on the tree and the cottage. They are lights and
nothing else, for anyone, and they follow the calendar: in the southern half they hang in the summer garden.

## The date, and the Seasons card

The handheld's own date decides. **Start** on anything but a game or a system (where it opens emulator and power, as
everywhere) opens the Seasons card:

* **Season:** follows the date, or one season all year. A garden kept in another season than the calendar's has no
  holiday lights.
* **Where you live:** northern or southern half. The southern one is six months on.

Up and Down pick the row, Left, Right and A change it, anything else closes. The card is not opened under the menu
lock. Its words are in English only.

A clock that was never set says a year before 2026. The garden then stays in the season last seen, spring at first,
with no holidays.

## Moving and resting

A press is answered at once. Snow, petals, leaves or fireflies move at 10 frames a second and the robin blinks, for
60 seconds after the last press. Then everything holds still and **nothing wakes** (checked on a computer: after the
rest time the menu waits with no timer). A dimmed screen and the screensaver stop it too.

| Build | The garden moves |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DROBIN_REST_MS=0U` | Never |

The difference between the first two is **not measured**: it needs a handheld. The programs differ by 235 bytes.

## What to know

* **The first picture of a boot** is drawn before the card is open, so it can't know what was chosen: it shows the
  northern season of the date. For the southern half or a kept season the garden changes once, when the card is there.
  After a game it is right from the start.
* **The card:** 3 bytes are read (`Bird/state/robin.txt`) when storage is ready, and written when the Seasons card
  changes something or the season has turned. A damaged file is kept as `robin.txt.damaged` when that happens. One that
  can't be read is left alone.
* **The date is the clock's in UTC**, so a season can turn some hours early or late.

## Cost

Computer measurements of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 256 KB, no picture file. Ours is 217 KB and a 388 KB wallpaper, so about 350 KB less to load (**estimate** 15 ms sooner, at 4.2 ms per 100 KB) |
| Drawing a season, once at start | 5.8 million x86 instructions. **Estimate** 4 to 8 ms on the handheld, to be taken off the 15 |
| Memory | About 2.9 MB of pictures: the garden, the next screen, a line of text |
| A press | Copies the garden (1.4 MB of memory) and writes the list's card (0.7 MB of screen) |
| A frame of movement | About 250,000 x86 instructions, 10 times a second |

Only the season on the screen is drawn. All four are numbers in the program: there are no picture files and nothing
to load for the other three.

## Files

| | |
| --- | --- |
| [`launcher/robin/`](../../launcher/robin) | `scene.h` draws the garden, `robin.h` the list. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)). Its letters are [xmbird's](../xmbird/README.md) generated tables (M PLUS 1p, OFL) |
| [`tools/robin/`](../../tools/robin) | The film's tour, made-up box art and the variant for the joint handheld trial |
| [`test-robin.sh`](../../kernel/rocknix/tests/test-robin.sh) | Builds, the tour, partial redraws equal whole ones, the seasons differ, rest and waking |

The code and the pictures are our own.

```sh
python3 -B tools/look/demo.py robin /tmp/out          # film it on a computer
sh apps/robin/build.sh FOLDER                         # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY robin-1.birdapp BUILD_KEY
```

## Sounds

A robin's short notes, a small bell and a soft step, computed by
[`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only
with menu sounds on, and none has been heard on a unit.
