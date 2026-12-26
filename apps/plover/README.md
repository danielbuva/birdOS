# Plover

A theme for the menu as a small planet. Every row is a place on it, a house, a tower, a tree or a hall
with the row's sign; a press turns the world until the next one stands on top. Its name is in the sky
with what is inside it, and for a game a billboard holds the picture, system, year, genre, maker and
players, as far as they are known. A plover is a small round bird that runs, stops and looks.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press turns the world by one place in 0.15 s,
another press can come before it ends, and held it never falls more than one place behind. Lists have
ends; Home goes all the way round from seven tiles up. At rest nothing moves.

## Cost

The sky and the planet are painted once and kept, which costs about 1.3 MB of memory. A frame copies
them, draws the places and words over them, and writes the lines that differ.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 1.9 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/plover/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Nunito (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/plover/` | The film's buttons and its made-up card |
