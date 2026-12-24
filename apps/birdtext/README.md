# Birdtext

A theme for the menu in the manner of television text pages: 40 columns by 24 rows, eight colours, 2x3 block
graphics, a page number for every row, coloured links on our buttons, and pages that write themselves in from the
top. A block-graphic bird stands on the front page. It is our own work: no broadcaster's name, logo, pictures or
font.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

## What it shows

It is the plain menu drawn another way, so **every button does what it does there**: the tree, lists, settings,
search, "Add to", a game's emulator and power, pictures and languages with accents.

| On the screen | What it is |
| --- | --- |
| P100 to P900 | The roots, always the same: Play 100, Listen 200, Read 300, Watch 400, Create 500, Tools 600, Recent 700, Manage 800, Quit 900. A hidden root keeps its number. Rows below them count on: 130, 131. The front page is P000 |
| Header | The page number, the battery, the date and the Clock app's time and zone. It changes with the next press, not by itself: nothing wakes for it |
| Red, green, yellow, cyan | B, A, Y and X |
| Right of the title | Which page of a long list this is, such as 2/5 |
| Under the list | A note, what is queued, or the rest of a name that was too long |

**Not there:** pictures in rows or behind.

## Writing itself in

A new page is written row by row, 8 ms a row, so a whole page takes 0.2 s. Anything that changes on the page while
it writes, a press above all, shows the whole page at once, so no press waits for it. The first picture of a start
is always written at once. To compare on a handheld (dani, 2026-12-24: build both, decide afterwards):

| Build | Pages write in |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DTTX_ROW_MS=0` | Never |

## Cost

Host measurements of 2026-12-24, gzip -9 for sizes. **No time was measured on a handheld.**

| Early program | Loaded at a start | Against our menu (estimate, 4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Birdtext** | **226 KB**, no wallpaper | about 16 ms sooner |
| Birdtext without the built-in game list | 75 KB | about 22 ms sooner, but lists say LOADING until the card's list is read |
| xmbird | 302 KB | |
| Jotter | 240 KB | |

Nearly two thirds of every menu program is the game list built into it, so the last but two rows are not the look:
our menu without that list would be 67 KB. The list stays in by default.

| Drawing (AArch64 instructions in qemu) | |
| --- | ---: |
| A whole page | 1.4 million |
| Opening a page from another | 0.67 million |
| Moving the selection | 0.25 million |

It draws straight to the screen and keeps only what stands in each of the 960 cells, so a change writes the cells
that differ: no second screen and no wallpaper in memory. At rest nothing wakes up.

## Files

| | |
| --- | --- |
| [`launcher/birdtext/`](../../launcher/birdtext) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)). Letters are the launcher's own, tripled with rounded diagonals; the clock's time zones are xmbird's |
| `tools/birdtext/` | The film's tour and the variant for the joint handheld trial |
| `apps/birdtext/` | The package, and `look`, the same colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py birdtext /tmp/out       # film the real menu on a computer, invented titles
sh apps/birdtext/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY birdtext-1.birdapp BUILD_KEY
sh tools/look/build.sh birdtext /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
