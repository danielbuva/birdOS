# Condor

A theme for the menu in the biggest letters the screen can carry while still saying where you are. It is named for one
of the largest flying birds.

State: in the source, **on no unit**. Host runs only, not yet the emulated handheld (`tools/frontend/check.py`).

## What it shows

One row fills the middle of the screen. The row before it and the row after it stand above and below. It is the plain
menu drawn another way, so every button does what it does there, with one addition: **Left and Right jump to the last
or the next letter** in a list of games or media, where they only repeated Up and Down. L2 and R2 still do.

| Part | What | Capital height |
| --- | --- | ---: |
| The chosen row | As large as its whole name allows: 128, 84, 58 or 40 pixels | up to 128 px (13 mm) |
| The rows around it | One line each, a setting with its value | 40 px |
| Top line | Where you are, the place in the list such as 31/303, the battery | 26 px |
| Bottom line | What A, B, Y and X do | 26 px |
| Right edge | A bar that shows how far down the list you are | |

Our plain menu's rows are 14 pixels high for comparison (host, from the font's size, not a photograph).

* **Long names** wrap between words. A name that does not fit at 40 pixels in four lines loses its middle and keeps its
  end, so two discs of a game still read differently. A single word wider than the screen is broken.
* **Settings** show the label, then the value large between `<` and `>`, then the note.
* **Search** shows what was typed, the best match and keys 72 pixels wide. On a result it is the large list again.
* **Pictures**, when on, stand at the right of the chosen row, cut off at 220 pixels of height.
* **Contrast:** black on one light colour per root (Play yellow, Manage mint, Quit coral), white on black around it.
  The chosen row is also marked by its place and size, not by colour alone.
* **Nothing moves.** A press shows its result at once and nothing wakes the processor while the menu rests, so there
  is no animated variant to measure.
* Capitals only, as every name in the menu is. Accented capitals of the Spanish and Portuguese menus are in the font.
  The unreleased Cyrillic and CJK menus would be drawn from their dot letters, which no run has looked at.

**Not there:** the Clock app's time.

## Cost

Host measurements of 2026-12-24, gzip -9. **No time was measured on a handheld**, and drawing was not counted.

| Early program | Loaded at a start | Against our menu (estimate, 4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Condor** | **284 KB**, no wallpaper | about 13 ms sooner |

The letters are 56 KB of it. A frame is composed in a 135 KB strip and copied out, and a strip that would not change is
not drawn, so a battery change redraws the top line only. A move in a list redraws most of the screen.

## Files

| | |
| --- | --- |
| [`launcher/condor/`](../../launcher/condor) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| `tools/condor/` | The film's tour and its card with 303 invented games, and the letters: Atkinson Hyperlegible Bold by the Braille Institute, made for low-vision readers, SIL Open Font License |
| `apps/condor/` | The package, and `look`, the same colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py condor /tmp/out         # film the real menu on a computer, invented titles
python3 -B tools/condor/generate-assets.py            # the letters, after a change (needs Pillow)
sh apps/condor/build.sh FOLDER                        # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY condor-1.birdapp BUILD_KEY
sh tools/look/build.sh condor /tmp/g -DLOOK_GUEST     # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
