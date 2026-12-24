# Albatross

A theme for the menu as a list whose chosen row opens into a wide banner, with the other rows folded thin around it
like the pleats of an accordion. It is named for the bird with the widest wings.

State: in the source, **on no unit**. Host runs and the emulated handheld (`tools/frontend/check.py`, all pass, both animation builds).

**Credit:** the idea comes from [Obsidian](https://github.com/EMERALD0874/Steam-Deck-Themes) by EMERALD0874, a pure
black CSS theme for the Steam Deck (MIT), and from the Steam Deck home screen under it, whose chosen game widens. No
code or art of theirs or Valve's is here. The drawing, the fold, the sounds and the layout are our own.

## What it shows

| Screen | What is there |
| --- | --- |
| Every list and page | Seven rows. The chosen one is open: box art, the whole name in up to three lines, and for a game its console and what the scraper knows, for a setting its value |
| Game and media lists longer than the screen | The first letters folded into tabs, the passed ones above and the coming ones below. **L2 and R2** jump from letter to letter, as in the plain menu |
| Folded rows | The name, a colour for its console or place, a small picture if there is one, a setting's value |
| Emulator and power, search | Large rows and keys in the same colours |

Every button does what it does in the plain menu.

**Without box art** the banner has a drawn cover in the console's colour and the name beside it, so the theme is whole
without the scraper.

## Movement

The new row opens and the old one folds in 130 ms. A jump of more than one row squeezes every pleat and lets it spring
open. A press is drawn at once: the first step is on screen before the fold goes on. At rest nothing wakes the
processor.

**Box art never makes a press wait for more than one picture.** The list draws with what it has, and reads one picture
for each turn of the loop, from 70 ms after the last press. Each is at most 39 KB on the card.

Two builds differ in when movement starts, for measuring on a handheld: the usual one moves once the card is open,
`-DLOOK_ANIMATE_AFTER_APPS` only once applications are ready. Until then each press cuts. The first also reads box art
in that stretch if someone rests on a game. **Neither has been timed on a handheld.**

## Cost

Host measurements of 2026-12-24, gzip -9. Times are estimates, and drawing was not counted.

| Early program | Loaded at a start | Against our menu (4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Albatross** | **256 KB**, no wallpaper | about 15 ms sooner |

Memory: a canvas of 1.4 MB and under 0.8 MB for pictures, used only as touched. While a row opens, each step composes
and copies about 1 MB. **Whether that holds 60 pictures a second on the handheld is not measured.**

In a long list the first letter of every name is found once, when the list is opened.

## Files

| | |
| --- | --- |
| [`launcher/albatross/`](../../launcher/albatross) | The look. The letters, boxes and pictures are `launcher/shearwater/paint.h`, shared with [Shearwater](../shearwater/README.md) |
| `tools/albatross/` | The film's tour and its card with invented games |
| `apps/albatross/` | The package, and `look`, the colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py albatross /tmp/out       # film the real menu on a computer, invented titles
python3 -B tools/shearwater/generate-assets.py         # the letters of both, Barlow Condensed (OFL), needs Pillow
sh apps/albatross/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY albatross-1.birdapp BUILD_KEY
```
