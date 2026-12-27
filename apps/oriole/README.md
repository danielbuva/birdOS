# Oriole

A theme for the menu as a card catalog drawer. It opens on your games (Settings > Appearance > Home
can put the whole menu there instead). Every row is a tabbed index card, its tab as wide as its name;
the chosen one stands up out of the drawer with what is inside typed on it, or
for a game its system, year, kind, players, maker and picture, as far as they
are known. The cards already leafed past stand behind it and the ones to come lie
over its foot.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press lifts the next card up in 0.11 s, another
press can come before it ends, and held it never falls behind. A list has ends; Home goes round from
seven tiles up. At rest nothing moves.

## Cost

A frame is composed whole and only the lines that differ are written. It keeps
no drawing of a background.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 1.5 million |
| Everything up to the first picture at rest | about 7 million |
| The early-start program, packed | about 260 KB |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/oriole/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are EB Garamond and IBM Plex Mono (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/oriole/` | The film's buttons and its made-up card |
