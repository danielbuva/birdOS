# Siskin

A theme for the menu as a shelf of tapes. Every row is a spine with a paper label; the chosen tape
slides out of the stack. Beside it is its inlay card: what is inside, or for a game the picture with
system, year, genre, maker and players, as far as they are known. Under that is the tape itself, whose
reels turn with each press. A siskin is a small bright finch with a busy song.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press moves the stack by one spine in 0.12 s and
turns the reels, and another press can come before it ends. A list has ends; Home goes round. At rest
nothing moves.

## Cost

A frame is composed whole and only the lines that differ are written. Shadows are solid strips, because
blended ones cost more than everything else together (7.0 million instead of 1.6).

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 1.2 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/siskin/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Nunito (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/siskin/` | The film's buttons and its made-up card |
