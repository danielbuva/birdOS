# Toucan

A theme for the menu as a loud poster wall. Home gives the chosen part the whole screen: its own
colour and pattern, a big die-cut sticker, its number on a paper scrap, and its name in huge slanted
letters. The other parts wait as cut paper tiles along the bottom. A list is uneven paper strips beside
the game's picture taped up, with its name shouted across the card, and for a game year, genre, system,
maker and players, as far as they are known.

State: in the source, **on no unit**. It runs on a computer.

## Moving

On Home left and right walk the tiles, wrapping round. Up to 9 tiles stand in one row; from 10 there
are two, and up and down change row. On a press the chosen tile lifts, and the sticker and the name
slide in, in 0.16 s. Lists work as in the plain menu. At rest nothing moves.

## Cost

The wall, the name and the sticker are each made once when they change and only copied after that. The
stickers are drawn at build time (`tools/toucan/parts.py`).

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 5.0 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

| Size | |
| --- | --- |
| The early program | 839 KB, 259 KB compressed |
| Kept memory | about 4 MB more than the first drawing of this look |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/toucan/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Archivo Black and Space Grotesk (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h`, `sprite.h` | What it shares with the other looks from the same research, the grid's walking among it |
| `tools/toucan/` | The stickers (`parts.py`, `--check`), the film's buttons and its made-up card |
