# Plover

A theme for the menu as a small planet. It opens on your games (Settings > Appearance > Home can put
the whole menu there instead), each standing on it as its cover on a board. Every other row is a place, a house, a tower, a tree or a hall
with the row's sign on a round plate; a press turns the world until the next one stands on top. Its name is in the sky
with what is inside it, and for a game a billboard holds the picture, system, year, genre, maker and
players, as far as they are known. A plover is a small round bird that runs, stops and looks.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press turns the world by one place in 0.17 s,
another press can come before it ends, and held it never falls more than one place behind. The
ground turns with it, the arriving place's windows light and its flag or smoke stirs. Lists have
ends; Home goes all the way round from seven tiles up. At rest nothing moves.

## Cost

The sky and the planet are painted once and kept. A frame copies them, draws the ground, the places
and the words over them, and writes the lines that differ. Everything is flat shapes drawn by the
look itself; the only pictures are the games' covers, read one at a time when no button waits (about 0.9 MB
for nine).

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 4.0 million |
| Everything up to the first picture at rest | about 17 million |
| A picture of the first screen, on average, the painting among them | 5.0 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

The early program is 594 KB, 223 KB compressed. **Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/plover/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Nunito (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/plover/` | The film's buttons and its made-up card |
