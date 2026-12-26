# Puffin

The menu as little things on a floor of tiles. Home is the floor: each part of
the menu is an object on its own tile (a handheld for Play, a record player for
Listen, a stack of books for Read), and a red pointer hops from tile to tile
with the D-pad. The chosen tile turns gold and its thing lifts. The things on Home are drawn in
big flat pixels; the floor and everything else is smooth. A list of games is a
stair of books with the chosen one pulled out, beside a card with what is known
and the picture, which names that book. Any other list is books with their names
on the spines. Nothing moves at rest. It fits 2 to 18 home tiles and screens 720
and 640 pixels wide.

## Cost

Counted on a computer (x86 instructions under callgrind), not measured on a
handheld.

| What | Million instructions |
| --- | --- |
| A frame composed, on average over the look's frames | 1.6 |
| Everything up to the first picture at rest | about 8 |

The early-start program packs to about 260 KB. Its screens are flat colour, so
it keeps no drawing of a background.

## Where things are

| File | What |
| --- | --- |
| `launcher/puffin/puffin.h` | The look |
| `tools/puffin/parts.py` | The objects, written to `launcher/puffin/parts.generated.h` (`--check`) |
| `launcher/flock/kit.h` | What it shares with the other looks of the same research |
| `tools/flock/test.sh` | Its test, run by `kernel/rocknix/tests/test-puffin.sh` |

The letters are Nunito (SIL Open Font License). The objects are drawn by us.
