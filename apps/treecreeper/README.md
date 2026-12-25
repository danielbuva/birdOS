# Treecreeper

A theme for the menu: a bonsai drawn in text characters, calm on black. The roots are its branches, with a
treecreeper on the one that is chosen, and the tree gains leaves and blossoms as you play.

The idea of a tree grown in characters is [cbonsai](https://gitlab.com/jallbrit/cbonsai)'s, by John Allbritten
(GPL-3.0 or later). **None of its code or art is here:** the tree, its characters, the bird and the growing are our
own.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only: the
[frontend check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 (no wake-ups at rest).

## What it shows

| Page | Shows |
| --- | --- |
| Front | The pot, the trunk and a branch for each root, up to nine. Left and Right cross the trunk, Up and Down go through the roots in the menu's order |
| Any page below | A bough at the left with a twig to each row, and the rows as text. Settings show their value, a game's picture stands at the right |
| Search, a game's emulator and power | The same words as the plain menu |

**Every button does what it does in the plain menu**, except Left and Right on the front page.

## What the tree gains

From the [Playtime app](../../docs/PLAYTIME.md)'s totals and its journal:

| | Is |
| --- | --- |
| Leaves | Time played: the square root, so 1 hour adds 10, 100 hours 100, 1,000 hours 316 (at most 460) |
| Blossoms | One leaf turns into a blossom for each game played, at most 90 |

A new card has a young tree, about 90 leaves. **Without Playtime there are no hours**, only a blossom for each game
in Recent. The leaves are never lost, because Playtime keeps its totals for good.

## Growing

* A new page's wood grows outward from the trunk and then its leaves, in half a second. **Its words are there at
  once**, and every press is answered at once: only wood and leaves grow.
* The first picture of a start has its wood whole. The leaves unfurl when the card is there.
* The history is read once, behind the first picture, after applications are ready. What it adds unfurls then. Its
  sum is kept in `/run/bird`, so after a game the tree is whole in the first picture.
* At rest nothing wakes up. A dimmed screen and the screensaver stop any growing.

Two things to compare on a handheld (dani, 2026-12-24: build both, decide afterwards):

| Build | Leaves and new pages grow |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DTC_GROW_MS=0U` | Never |

## Cost

Host measurements of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 226 KB, no wallpaper. Ours is 217 KB and a 388 KB wallpaper, so about 16 ms sooner (**estimate**, 4.2 ms per 100 KB) |
| Memory | About 45 KB for the cells, beside the program. No second screen |
| A selection moving | Writes the cells that changed, after working out all 3,200 |
| Growing | Up to about 30 frames of 16 ms, each writing only the cells that appear |
| Reading the history | One read of two files after applications are ready. Until then it looks for them every 100 ms, for at most 10 s |

## Files

| | |
| --- | --- |
| [`launcher/treecreeper/`](../../launcher/treecreeper) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| `tools/treecreeper/` | The film's tour, the made-up play history and the variants for the joint handheld trial |
| `apps/treecreeper/` | The package, and `look`, the colours of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py treecreeper /tmp/out       # film it on a computer (TREECREEPER_NEW=1: a new card)
sh apps/treecreeper/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY treecreeper-1.birdapp BUILD_KEY
```

**Not there yet:** the time of day (the battery only), pictures in rows or behind.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
