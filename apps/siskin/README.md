# Siskin

A theme for the menu as a shelf of tapes. Every row is a spine with a paper label; the chosen tape
slides out of the stack. Beside it is its inlay card: what is inside, or for a game the picture with
system, year, genre, maker and players, as far as they are known. Under that is the tape itself, a cassette
shell with screws, a window and reels that turn with each press, the tape crossing from one to the
other as you go down the list. A siskin is a small bright finch with a busy song.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press moves the stack by one spine in 0.12 s and
turns the reels, and another press can come before it ends. A list has ends; Home goes round. At rest
nothing moves.

## Cost

The cassette's shell is drawn at build time by `tools/siskin/parts.py`; the shelf's wood is painted once
and kept (about 1.3 MB of memory). A frame copies the wood, draws over it, and writes the lines that
differ.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 2.6 million (3.4 before it was finished) |
| Everything up to the first picture at rest, the backgrounds painted once | about 16 million (33) |
| The early-start program, packed | 256 KB (247) |
| Memory set aside for kept drawings | no change |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/siskin/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Nunito (OFL), made by `tools/flock/fonts.py` |
| `tools/siskin/parts.py` | The cassette's pictures, written to `launcher/siskin/parts.generated.h` (`--check`) |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/siskin/` | The film's buttons and its made-up card |
