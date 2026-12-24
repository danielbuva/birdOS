# Tanager

A look for the menu: pages of big bright icons on one flat colour, three small widgets beside Home,
tiles that pop, pages that slide, and each part of the menu pouring out of the tile that opens it.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only.

The idea of a cheerful paged icon grid with widgets comes from
[Cocoon](https://github.com/KansoMirai/CocoonFE) for the AYN Thor. Cocoon states no licence, so we
copied none of its code, art or layout. Everything here is our own.

## What it shows

| Where | What |
| --- | --- |
| Home | The roots as a 3 by 3 of icons, with the clock and date, the game played last and the battery beside them. The widgets can't be selected |
| Other pages and lists | 4 by 3 icons a page, the whole name under each |
| A page with settings | A column of cards, so that Left and Right change the lit value |
| Systems | A tile in the system's colour with its short name |
| Games | The box picture if the card has one, else a colour, a pattern and two letters made from the name |
| Search, "Add to", a game's emulator and power | Their own screens in the same look |

Every part of the menu has its own colour. **Not there:** game clips, pictures behind the menu,
"Last played", "Have a good one" and the day and month names in other languages than English.

## Buttons

| | |
| --- | --- |
| D-pad | Move. Left and right go on to the next tile, up and down stay in the column and go round |
| L1, R1 | A page back or on |
| Left, Right on a setting | Change it |
| Everything else | As in our menu: A starts at once |

## Movement, to measure

| Build | What moves |
| --- | --- |
| as is | The lit tile pops (150 ms), a page slides (200 ms), a part of the menu opens (220 ms) |
| `-DLOOK_ANIMATE_AFTER_APPS` | Nothing until applications are ready |
| `-DTANAGER_MOTION=0` | Nothing, ever |

A press is drawn at once, with the first step of the movement in it. Nothing moves by itself, also
not at the start, so the first two builds differ only for presses made before applications are ready:
they move in the first build and jump in the second. [`trial-variants`](../../tools/tanager/trial-variants)
adds the third to the shared trial.

At rest there is no timer, so **the clock is as old as the last press**. In every build the card is
not read for box pictures or the clock's zone until applications are ready: the menu asks every
0.1 s, for 10 s at most.

## Cost

Host measurements of 2026-12-24. **No time or battery use was measured on a handheld.**

| Early program, gzip -9 | Loaded at a start | Against our menu (estimate, 4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Tanager** | **340 KB**, no wallpaper | about 11 ms sooner |

| Drawing (qemu, instructions, without the copy to the screen) | |
| --- | ---: |
| A whole screen anew | 0.8 to 0.9 million |
| One frame of the lit tile popping | 0.13 to 0.15 million |

A slide or an opening copies the whole screen, 1.4 MB, each frame for about 0.2 s. Memory: two
screens' buffers (2.7 MB), 13 pictures kept (0.5 MB), the pictures' work buffer (0.3 MB) and the
letters and icons.

**Contract check** (`tools/frontend/check.py`, emulated handheld, Ubuntu 6.8 arm64 kernel): passes with
`araaa=10 uaa=22 uarra=11`, with 0 wake-ups in each 4 quiet seconds.

**Not tried:** a handheld, another language, the menu lock's code screen.

## Legal

Not legal advice. A grid of rounded icons with labels is what phones and many handheld frontends
show. The icons, patterns, colours, bird and layout are ours. The letters are
[Quicksand](../../tools/tanager/Quicksand-OFL.txt) (SIL Open Font License) and the time zones are
xmbird's table. "Tanager" is a bird's name; nobody has searched it as a trademark.

## Files

| | |
| --- | --- |
| [`launcher/tanager/`](../../launcher/tanager) | The look |
| [`tools/tanager/`](../../tools/tanager) | Icons and letters (generator), the font, the film's tour and card |

```sh
python3 -B tools/look/demo.py tanager /tmp/out   # film the real menu on a computer, invented titles
sh tools/look/build.sh tanager /tmp/tn           # both programs
sh apps/tanager/build.sh FOLDER                  # then pack it, as for xmbird
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
