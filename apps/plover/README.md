# Plover

A theme for the menu as a small planet at dusk. Every row is a place on it: Play an arcade, Listen a
bandstand, Read a library, Watch a cinema, Create a studio, Tools a workshop, Recent a clock tower,
Manage a lighthouse, Quit a camp; the rest take turns at cottages, a windmill and trees. A press turns
the world, ground and all, until the next one stands on top. Its name is in the sky
with what is inside it, and for a game a billboard holds the picture, system, year, genre, maker and
players, as far as they are known. A plover is a small round bird that runs, stops and looks.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press turns the world by one place in 0.15 s,
another press can come before it ends, and held it never falls more than one place behind. Lists have
ends; Home goes all the way round from seven tiles up. At rest nothing moves.

## Cost

The buildings, the ground, the moon, the clouds and the strata under the hints are pictures drawn at
build time (`tools/plover/parts.py`), packed as palettes and runs. The sky is painted once and kept. A
frame copies it, puts the ground turned by a table made once, turns the buildings, and writes the lines
that differ. While it moves the buildings are sampled roughly; the frame at rest is smoothed.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 9.0 million |
| Painting the sky and the planet, once, at the first screen | 11 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

| Size | |
| --- | --- |
| The early program | 841 KB, 340 KB compressed |
| Kept memory | 1.8 MB more than the programs' usual |

This is the heaviest of these looks to draw, and the largest. **Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/plover/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Nunito (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h`, `sprite.h` | What it shares with the other looks from the same research |
| `tools/plover/` | The pictures (`parts.py`, `--check`), the film's buttons and its made-up card |
