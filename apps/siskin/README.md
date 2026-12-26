# Siskin

A theme for the menu as a shelf of tapes. Every row is a spine with a paper label
and the chosen tape slides out of the stack; on Home its label says what is
inside. Beside a list stand the chosen tape, its coloured label telling what is
known of it, with reels that turn with each press, and the deck it goes into.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press moves the stack by one spine in 0.12 s and
turns the reels, and another press can come before it ends. A list has ends; Home goes round. At rest
nothing moves.

## Cost

A frame is composed whole and only the lines that differ are written. It keeps
no drawing of a background.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 1.0 million |
| Everything up to the first picture at rest | about 6 million |
| The early-start program, packed | about 190 KB |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/siskin/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Nunito (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/siskin/` | The film's buttons and its made-up card |
