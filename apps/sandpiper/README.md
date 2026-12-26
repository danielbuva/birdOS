# Sandpiper

A theme for the menu as a shore. On Home each part of the menu is a shell on the tide line; the chosen
one is larger and lifted, with what is inside written on a slip above. In a list every row is a photo
laid along the sand over a trail of footprints, and the chosen game's photo holds its box art, with
system, year, genre, maker and players above, as far as they are known. A sandpiper walks the edge of
the water.

State: in the source, **on no unit**. It runs on a computer.

The sketch showed the games last played on Home. They are not there: the menu in the early start does
not hold that list, and reading it would cost the start.

## Moving

The D-pad does what it does in the plain menu: each press walks one photo along the sand in 0.13 s, or
lifts the next shell; another press can come before it ends, and held it never falls more than one row
behind. A list has ends. At rest nothing moves, the sea included.

## Cost

The shore is painted once and kept, which costs about 1.3 MB of memory. A frame copies it, draws over
it, and writes the lines that differ.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 3.8 million (2.1 before it was finished) |
| Everything up to the first picture at rest, the backgrounds painted once | about 19 million (8) |
| The early-start program, packed | 219 KB (210) |
| Memory set aside for kept drawings | no change |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/sandpiper/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are EB Garamond (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/sandpiper/` | The film's buttons and its made-up card |
