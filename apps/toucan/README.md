# Toucan

A theme for the menu as loud colour blocks with hard black shadows. Home is a grid of blocks, each in
its own colour with its sign, name and number; the chosen one lifts off its shadow. A list is a column
of blocks beside a card with the picture and, for a game, year, genre, system, maker and players, as
far as they are known.

State: in the source, **on no unit**. It runs on a computer.

## Moving

On Home the D-pad walks the grid: left and right one block, up and down one row, wrapping round. From 2
to 18 tiles the grid takes 2 to 5 columns. A chosen block rises in 0.11 s. Lists work as in the plain
menu. At rest nothing moves.

## Cost

A frame is composed whole and only the lines that differ are written.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 2.0 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/toucan/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Archivo Black and Space Grotesk (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research, the grid's walking among it |
| `tools/toucan/` | The film's buttons (its own, for a grid) and its made-up card |
