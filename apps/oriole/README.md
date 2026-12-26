# Oriole

A theme for the menu as a card catalog drawer. Every row is a tabbed index card; the chosen one stands
up out of the drawer with what is inside typed on it, or for a game its picture, system, year, kind,
maker and players, as far as they are known. The cards already leafed past stand behind it and the ones
to come in front. An oriole weaves a hanging nest.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press lifts the next card up in 0.11 s, another
press can come before it ends, and held it never falls behind. A list has ends; Home goes round from
seven tiles up. At rest nothing moves.

## Cost

A frame is composed whole and only the lines that differ are written.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 3.4 million (1.0 before it was finished) |
| Everything up to the first picture at rest, the backgrounds painted once | about 30 million (4) |
| The early-start program, packed | 205 KB (193) |
| Memory set aside for kept drawings | 2.4 MB more |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/oriole/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are EB Garamond and IBM Plex Mono (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/oriole/` | The film's buttons and its made-up card |
