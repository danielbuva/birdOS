# Shearwater

A theme for the menu as a shelf of covers turned away in depth. The one you reach stands up straight and faces you.
It is named for a seabird that flies tipped on one wing.

State: in the source, **on no unit**. Host runs and the emulated handheld (`tools/frontend/check.py`, all pass, both animation builds).

**Credit:** the idea comes from [Tilted Home](https://github.com/TheRensei/SteamDeckCSSThemes) by TheRensei, a CSS
theme for the Steam Deck (MIT). Theirs is a style sheet over Valve's home screen; no code or art of theirs or Valve's
is here. The drawing, the covers, the sounds and the layout are our own.

## What it shows

| Screen | What is there |
| --- | --- |
| Home, consoles, games, Recent, Favorites, collections, media | The shelf. It opens on your games (Settings > Appearance > Home can put the whole menu there instead). Left and Right, or Up and Down, move along it. Under it the name, and for a game its console and what the scraper knows. A wide cover stands in the middle of its card, which carries on above and below in the cover's own colors, with the console under it |
| Pages of settings and tools, "Add to", search | A plain list in the same colors |
| Emulator and power | Two large rows |

Every button does what it does in the plain menu. L1 and R1 go a page on, L2 and R2 to the next letter.

What the plain menu shows faint stands in the dark on the shelf.

**Without box art** each thing has a cover of its own: a color for its console, one of three drawings and the name in
large letters. So the shelf is whole without the scraper.

## Movement

The shelf turns one place in 140 ms, and the arriving cover straightens as it comes. A press is drawn at once: the
first step is on screen before the turn goes on. At rest nothing wakes the processor.

**Box art never makes a press wait for more than one picture.** The shelf draws with what it has, and reads one
picture for each turn of the loop, from 70 ms after the last press. Each is at most 39 KB on the card.

Two builds differ in when movement starts, for measuring on a handheld: the usual one moves once the card is open,
`-DLOOK_ANIMATE_AFTER_APPS` only once applications are ready. Until then each press cuts. The first also reads box art
in that stretch if someone rests on a game. **Neither has been timed on a handheld.**

## Cost

Host measurements of 2026-12-24, gzip -9. Times are estimates, and drawing was not counted.

| Early program | Loaded at a start | Against our menu (4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Shearwater** | **255 KB**, no wallpaper | about 15 ms sooner |

Memory: a canvas of 1.4 MB, ten cover faces of 256 KB and 0.3 MB for decoding a picture, used only as touched. While
the shelf turns, each step composes and copies about 1.1 MB. **Whether that holds 60 pictures a second on the
handheld is not measured.**

## Files

| | |
| --- | --- |
| [`launcher/shearwater/`](../../launcher/shearwater) | The look. `paint.h` is what it shares with [Albatross](../albatross/README.md) |
| `tools/shearwater/` | The film's tour, its card with invented games, and the letters: Nunito, SIL Open Font License |
| `apps/shearwater/` | The package, and `look`, the colors for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py shearwater /tmp/out      # film the real menu on a computer, invented titles
python3 -B tools/shearwater/generate-assets.py         # the letters, after a change (needs Pillow)
sh apps/shearwater/build.sh FOLDER                     # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY shearwater-1.birdapp BUILD_KEY
```
