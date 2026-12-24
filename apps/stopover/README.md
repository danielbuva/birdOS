# Stopover

A theme for the menu: a departures board of split flaps, where the birds' migrations would be the
flights. The name is where a travelling bird rests. Art, flap code and sounds are our own.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

## What it does

The menu moves as ours does: the same buttons, tree, lists, search, settings and Start page. Every
letter is a flap with two halves, a hinge seam and pins, a shade and height of its own, and a shadow
under the falling half. A wave of flaps runs from the left, now and then a bird passes on a drum,
and one perches on the chosen row. **The chosen row never turns:** it reads at once while the rest
catches up, in about half a second. A selected game's picture stands at the lower right as a
postcard. The clock uses the Clock app's zone and turns when the board next changes, so nothing
wakes up to keep time.

**Sounds** of its own: a flap for a move and flutters for a board turning
([`generate-sound.py`](../../tools/stopover/generate-sound.py)), played as any
[look's sounds](../../docs/FRONTENDS.md#a-looks-sounds) while menu sounds are on. **Never heard on a
handheld.**

## Ways to build it, for measuring

| Build | What turns |
| --- | --- |
| as is | Everything, from the first board |
| `-DLOOK_ANIMATE_AFTER_APPS` | Nothing until applications are ready |
| `-DSP_FLIPS=0U` | Nothing, ever |

[`trial-variants`](../../tools/stopover/trial-variants) adds the last one to the shared trial on A.

## Cost

Counted on a computer (qemu, instructions for one frame, `FILM_COST`); times are estimates, **nothing
is measured on a handheld**, and neither is battery use.

| Frame | Instructions | On an A53, estimate |
| --- | --- | --- |
| One press that moves the lit row | 1.8 million | about 1 ms |
| A whole new board | 7.5 million | about 5 ms |
| Every flap on the board turning at once (the worst, never reached by a real page) | 11 million | about 8 ms of each 16 |

At rest there is no timer. Only flaps that changed are drawn again. It needs no wallpaper, so a
start with it loads less than ours. Early program, gzip -9: about 260 KB.

## Files

| | |
| --- | --- |
| [`launcher/stopover/`](../../launcher/stopover) | The look (`stopover.h`) and the flaps themselves (`flaps.h`), which know nothing of the menu |
| [`tools/stopover/`](../../tools/stopover) | Letters and birds, sounds, the film's button script |
| Font | [Barlow Condensed](../../tools/stopover/Barlow-OFL.txt), SIL Open Font License. The time zones are xmbird's table |

```sh
python3 -B tools/look/demo.py stopover /tmp/out     # film the real menu on a computer
sh tools/look/build.sh stopover /tmp/sp             # both programs
sh apps/stopover/build.sh FOLDER                    # then pack it, as for xmbird
```
