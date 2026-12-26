# Sandpiper

A theme for the menu as a shore. On Home the last three games played lie as
photos on the sand over a trail, and each part of the menu is a shell on the tide
line; the chosen shell is larger and lifted, with its name and what is inside
under it. In a list every row is a photo on the sand, the chosen one taller, with
its name and facts over the sea and every name under its photo.

State: in the source, **on no unit**. It runs on a computer.

The photos on Home appear once the menu has read the list of what was played,
which it does after its first picture. They show no day, as the list holds none.
The pictures on photos are read one at a time when the buttons have rested.

## Moving

The D-pad does what it does in the plain menu: each press walks one photo along the sand in 0.13 s, or
lifts the next shell; another press can come before it ends, and held it never falls more than one row
behind. A list has ends. At rest nothing moves, the sea included.

## Cost

The shore is painted once and kept, which costs about 1.3 MB of memory, and nine
pictures for the photos about 0.9 MB.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 2.4 million |
| Everything up to the first picture at rest, the background painted once | about 17 million |
| The early-start program, packed | 216 KB |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/sandpiper/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are EB Garamond (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/sandpiper/` | The film's buttons and its made-up card |
