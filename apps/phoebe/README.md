# Phoebe

A magical anime theme for the menu. A list in a gold frame on the left, and on the right one of David Revoy's
Pepper&Carrot paintings for each Home root ([credits](CREDITS.md)). A small blue bird flies to the chosen row, a new
page blooms open with ribbons of light and stars, and picking a game leaves a burst of feathers on the screen while it
loads. A game with box art shows it in a gold frame over the painting; one without keeps the painting.

State: in the source, **on no unit**. Host runs only; the emulated handheld's
[menu check](../../docs/FRONTENDS.md#adding-one) has not been run, and no handheld has seen it.

## What moves

| | |
| --- | --- |
| The bird, row to row, with a trail | 160 ms |
| A page opening or closing: frame, ribbons, stars | 280 ms |
| A game picked | No movement: one frame |

A press is drawn at its end state at once; only ornaments move afterwards, and a new press cuts them short. Nothing
moves before the card is open, and nothing wakes while the menu is still. No full-screen flashing. Built with
`-DLOOK_ANIMATE_AFTER_APPS` nothing moves before applications are ready either; with nobody pressing, the two builds
draw the same frames, so no difference in start times is expected (estimate, not measured). `-DPHOEBE_MS=0U` holds it
still.

## The paintings and the start

The start archive takes one painting, 101 KB (69 KB packed, about 3 ms more start at 42 ms a MB, an estimate). The
other eight are in `card/Bird/app-files/phoebe/art.phb` (907 KB), to be copied over BIRD-DATA, and are read one at a
time, only after applications are ready. Without that file every root shows the first painting. Nothing installs card
files yet (as for [Plumage](../plumage/README.md)).

The repository holds no art: [`make-art.py`](../../tools/phoebe/make-art.py) fetches it from the author's site, checks
each file's SHA-256 and converts it (Pillow and numpy).

## Files

```sh
python3 -B tools/look/demo.py phoebe /tmp/out      # film the real menu on a computer, invented titles
sh tools/look/build.sh phoebe /tmp/phoebe          # both programs
sh apps/phoebe/build.sh FOLDER                     # the theme's folder
```

## Cost

Counted with valgrind on an x86 computer: a whole frame after a press is about 4 million instructions, since the
night and the painting are made once and then copied (1.4 MB more memory). An A53 has not been timed. The early
program is 271 KB packed with gzip -9, and the painting beside it 69 KB.
