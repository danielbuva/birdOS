# Dunnock

A theme for the menu as one row of squares on black, and nothing else. It is named for a small plain brown bird.

The idea of a bare row comes from **Project Clean by usiruktv** for the Nintendo Switch, one of the most downloaded
themes on Themezer. It states no license, so none of its files are here: this is our own take.

State: in the source, **on no unit**. Host runs and the emulated handheld's check (`tools/frontend/check.py`, 2026-12-24)
pass.

## What it shows

Four squares and the edge of the next. The chosen one is white. A square holds its row's name, a setting with its
value between an up and a down arrow, or a game's picture when the scraper has one. A chosen picture, or a name too
long for its square, is written out below the row. The top line says where you are (not on Home), the place in a long
list, and the battery.

* **Buttons:** Left and Right go along the row, L1 and R1 four squares. Up and Down change a setting, jump to the last
  or the next letter among games, and elsewhere go along the row too. Everything else does what it does in the plain menu.
* **Button hints show only while a button is held** for 450 ms, and leave when it is let go. A button does its work at
  once, so holding one never delays it. A question (replace a queued game?) keeps its two answers on the screen.
* **Games without pictures** are a square with their name, so a card with no art looks as intended.
* **Letters** are the plain menu's own dot letters at two, three and four times their size. No font, picture or table
  of its own goes into the start.
* **Nothing moves,** so there is no animated variant to measure. Nothing wakes the processor while the menu rests.
* Pictures are read from the card only after applications are ready, one a turn, after the buttons.

## Cost

Host measurements of 2026-12-24, gzip -9, clang 18. **No time was measured on a handheld.**

| Early program | Packed | |
| --- | ---: | --- |
| Our menu's program | 218 KB | and a 388 KB wallpaper |
| **Dunnock** | **219 KB**, no wallpaper | the smallest look (the next one, Duckling, is 226 KB) |

By the [measured rate](../../docs/FRONTENDS.md#size-is-the-start-time) that is about 16 ms sooner than our menu
(estimate). A press redraws only the strips of the screen that changed.

## Files

| | |
| --- | --- |
| [`launcher/dunnock/`](../../launcher/dunnock) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| `tools/dunnock/` | The film's tour and its card with invented games and pictures |
| `apps/dunnock/` | The package, and `look`, the same colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py dunnock /tmp/out        # film the real menu on a computer (needs Pillow)
sh apps/dunnock/build.sh FOLDER                       # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY dunnock-1.birdapp BUILD_KEY
sh tools/look/build.sh dunnock /tmp/g -DLOOK_GUEST    # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT araaa=10 laa=22 larra=11
```

## Sounds

Dry ticks, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds));
they play only with menu sounds on, and none has been heard on a unit.
