# Heron

A theme for the menu as a museum at night. It opens on your games (Settings > Appearance > Home can
put the whole menu there instead): a gallery wall under a lamp, each game's box art in a flat gilt frame
cut to its shape, a cream name card below and its console on the wooden floor. A part of the menu hangs
there as a small composition of its own. In a list each game is a framed work, with a cream placard
beside it: system, year, genre, players and maker, as far as they are known. A long name takes two lines.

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
| A frame composed, on average over the look's frames | 2.0 million |
| Everything up to the first picture at rest | about 9 million |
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

Covers are read one at a time, only when no button waits, the chosen game's first, and kept at the size
the frames hold them (about 1.2 MB for seven). Until a cover is read its frame holds a bare canvas.
