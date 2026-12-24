# Lookout

A theme for the menu: a round card of bird slides is clicked past a lens. Each place in the menu is a card, its
rows are the slides, and the lit one drops into the lens with its far, middle and near layers a little apart. A
game with a picture from the [scraper](../../docs/SCRAPER.md) shows it in the lens. All art and code are our own.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

## Buttons

| | |
| --- | --- |
| Up, Down | Click to the next slide. It goes round |
| A, B | Open, back |
| Left, Right in a list of more than 12 | The next card of 12. The heading says which card and which letters |
| Left, Right on a root's card | The next root's card |
| Left, Right on a setting | Change it |

Everything else is the plain menu's: Y, X, Start, Menu, L1 and R1 (page), L2 and R2 (letter).

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 285 KB (xmbird 302 KB). Ours is 220 KB plus a 388 KB wallpaper that a theme start leaves out, so about 320 KB less to load: about 14 ms sooner (estimate, never measured) |
| One frame | 8.3 million instructions against xmbird's 12.4 million, both counted the same way (callgrind, x86 host, Home). **No time on a handheld yet** |
| One click | About 10 frames in 150 ms. Built still, one frame |
| At rest | Nothing draws and nothing wakes (checked in the emulator) |
| Memory | About 3 MB more than the plain menu: two screens' worth of buffer and one picture (from the sizes, not measured) |

## Variants to measure

| Build | What differs |
| --- | --- |
| as is | Moves once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Still until applications are ready |
| `-DLOOKOUT_MOVE_MS=0` | Never moves |

All three pass [the frontend check](../../docs/FRONTENDS.md#adding-one) (emulator).

## The lever click

[`lever.wav`](lever.wav) is made from numbers by [`make-click.py`](../../tools/lookout/make-click.py). The same click is
the sound of a new card; the other menu sounds come from [`tools/look/sounds.py`](../../tools/look/sounds.py)
([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.

## Not there yet

Game clips, pictures behind or in rows, the colours of the in-game menu, accented letters in Spanish
and Portuguese (those words use the plain menu's letters). No clock: nothing would redraw it at rest.

## Legal

Not legal advice. What remains:

* **The idea.** A slide viewer with picture reels is what View-Master (a Mattel trademark) is known for. We use
  neither the name nor its reel: no pairs of images, no stereo, no sprocket layout of theirs, no red viewer shape.
  The first patents on such reels date from the 1940s and have run out. Later patents and design rights were not searched.
* **The name "Lookout"** has not been searched as a trademark.
* **Letters:** M PLUS 1p, SIL OFL 1.1, its text ships with the theme.

## Files

| | |
| --- | --- |
| [`launcher/lookout/lookout.h`](../../launcher/lookout/lookout.h) | The look, a [look of the launcher](../../docs/FRONTENDS.md#adding-a-look) |
| [`tools/lookout/`](../../tools/lookout) | The slides (drawn from shapes), letters, click and film |

```sh
python3 -B tools/lookout/demo.py /tmp/out        # film it on a computer, invented titles
sh tools/look/build.sh lookout /tmp/lookout      # both programs
sh apps/lookout/build.sh FOLDER                  # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY lookout-1.birdapp BUILD_KEY
```
