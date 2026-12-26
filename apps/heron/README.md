# Heron

A theme for the menu as a museum at night. Home is a gallery wall with one framed work for each part of
the menu, the chosen one under a lamp with its name on a brass-edged plate. In a list each game is a
work of its own: its box art in the frame, and a placard beside it with system, year, genre, maker and
players, as far as they are known. A heron waits a long while and then takes one thing.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press walks one frame along the wall, in 0.16 s,
and another press can come before the walk ends. A list has ends; Home goes round. At rest nothing
moves.

## Cost

The room (wall, floor, lamp light) is painted once and kept, so a moving frame copies it and draws the
frames and placard over it, then writes the lines that differ. That costs about 1.3 MB of memory.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 5.5 million (2.0 before it was finished) |
| Everything up to the first picture at rest, the backgrounds painted once | about 35 million (11) |
| The early-start program, packed | 220 KB (213) |
| Memory set aside for kept drawings | 0.6 MB more |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld**, where a frame has to fit 16 ms: the thing to measure before this
look is offered.

## Files

| | |
| --- | --- |
| `launcher/heron/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are EB Garamond (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/heron/` | The film's buttons and its made-up card |

Only the chosen game's picture is read from the card, as in every look with one picture; its
neighbours wear the museum's own works until you reach them.
