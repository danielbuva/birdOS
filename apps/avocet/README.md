# Avocet

The menu drawn in lines of light, as an early vector game drew space. On Home a
ring of wire things stands over a grid, one for each part of the menu, and the
D-pad swings the next one to the front, where it turns gold inside a target
mark, with what is behind it under its name. A list is a column of names beside
a frame with the picture, or the row's wire thing, and what is known. Nothing
moves at rest. It fits 2 to 18 home tiles and screens 720 and 640 pixels wide.

## Cost

Counted on a computer (x86 instructions under callgrind), not measured on a
handheld. The grid is painted once and copied.

| What | Million instructions |
| --- | --- |
| A frame composed, on average over the look's frames | 2.4 (1.6 before it was finished) |
| Everything up to the first picture at rest | about 11 (7) |

The early-start program packs to 194 KB (191 before); memory set aside for kept drawings: no change.

## Where things are

| File | What |
| --- | --- |
| `launcher/avocet/avocet.h` | The look and its line drawing |
| `tools/avocet/shapes.py` | The wire things, written to `launcher/avocet/shapes.h` (`--check`) |
| `launcher/flock/kit.h` | What it shares with the other looks of the same research |
| `tools/flock/test.sh` | Its test, run by `kernel/rocknix/tests/test-avocet.sh` |

The letters are IBM Plex Mono (SIL Open Font License). The shapes are ours.
