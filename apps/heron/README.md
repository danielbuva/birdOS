# Heron

A theme for the menu as a museum at night. Home is a gallery wall under a lamp: a flat gilt frame for
each part of the menu, holding a small composition of its own, with a cream name card below and what is
inside written on the wooden floor. In a list each game is a framed work with its box art, and a cream
placard beside it with system, year, genre, players and maker, as far as they are known.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press walks one frame along the wall, in 0.16 s,
and another press can come before the walk ends. A list has ends; Home goes round. At rest nothing
moves.

## Cost

The wall, lamp light and floor are painted once and kept, so a moving frame copies them and draws the
floor boards, frames and placard over them, then writes the lines that differ. That costs about 1.3 MB of memory.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 4.1 million |
| Everything up to the first picture at rest | about 18 million |
| The early-start program, packed | 212 KB |
| Memory set aside for kept drawings | 1.3 MB |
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
neighbors wear the museum's own works until you reach them.
