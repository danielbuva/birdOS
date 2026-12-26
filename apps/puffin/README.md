# Puffin

The menu as little things on a floor of tiles. Home is the floor: each part of
the menu is an object on its own tile (a handheld for Play, a record player for
Listen, a stack of books for Read), and a red pointer hops from tile to tile
with the D-pad. The chosen tile rises and turns gold. A list is a shelf of
thick slabs with the chosen one pulled out, beside a card with what is known and
the picture. Nothing moves at rest. It fits 2 to 18 home tiles and screens 720
and 640 pixels wide.

## Cost

Counted on a computer (x86 instructions under callgrind), not measured on a
handheld.

| What | Million instructions |
| --- | --- |
| A frame composed, on average over the look's frames | 3.4 (3.3 before it was finished) |
| Everything up to the first picture at rest | about 22 (10) |

The early-start program packs to 311 KB (348 before); memory set aside for kept drawings: 2.5 MB more.

## Where things are

| File | What |
| --- | --- |
| `launcher/puffin/puffin.h` | The look |
| `tools/puffin/parts.py` | The objects, written to `launcher/puffin/parts.generated.h` (`--check`) |
| `launcher/flock/kit.h` | What it shares with the other looks of the same research |
| `tools/flock/test.sh` | Its test, run by `kernel/rocknix/tests/test-puffin.sh` |

The letters are Nunito (SIL Open Font License). The objects are drawn by us.
