# Avocet

The menu drawn in lines of light, as an early vector game drew space. On Home a
ring of wire shapes (cubes, pyramids, gems) stands over a grid, one for each part
of the menu, and the D-pad swings the next one to the front, where it turns gold,
with its name and what is behind it under the ring. A list is a column of names
beside a frame with the row's wire shape and what is known. Nothing moves at
rest. It fits 2 to 18 home tiles and screens 720 and 640 pixels wide.

## Cost

Counted on a computer (x86 instructions under callgrind), not measured on a
handheld. The grid is ruled anew for each frame, so it keeps no drawing of it.

| What | Million instructions |
| --- | --- |
| A frame composed, on average over the look's frames | 2.7 |
| Everything up to the first picture at rest | about 12 |

The early-start program packs to about 210 KB.

## Where things are

| File | What |
| --- | --- |
| `launcher/avocet/avocet.h` | The look and its line drawing |
| `launcher/flock/kit.h` | What it shares with the other looks of the same research |
| `tools/flock/test.sh` | Its test, run by `kernel/rocknix/tests/test-avocet.sh` |

The letters are IBM Plex Mono (SIL Open Font License). The shapes are drawn by the look itself.
