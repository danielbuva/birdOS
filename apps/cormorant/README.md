# Cormorant

A theme for the menu as a see-through pocket player from around 2001. The list is on a green-grey
screen in dot letters, the chosen row large in the middle; on Home what is inside it runs along the
bottom. A second screen holds the picture and, for a game, year, players, genre, maker and system, as
far as they are known. The shell is moulded blue plastic with the board
faintly showing through, the screens sit in chrome rims, and a chrome jog wheel turns one notch with
each press. A cormorant dives and comes up with
what it went for.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press moves the rows by one in 0.1 s and turns the
wheel a notch; another press can come before it ends, and held it never falls more than one row behind.
A list has ends; Home goes round from seven tiles up. At rest nothing moves.

## Cost

The blue shell is painted once and kept, which costs about 1.3 MB of memory. A frame copies it, draws
the screens over it, and writes the lines that differ.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 3.1 million (2.1 before it was finished) |
| Everything up to the first picture at rest, the backgrounds painted once | about 34 million (10) |
| The early-start program, packed | 233 KB (226) |
| Memory set aside for kept drawings | 2.5 MB more |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/cormorant/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Silkscreen (OFL), made by `tools/flock/fonts.py` |
| `tools/cormorant/parts.py` | The wheel's pictures, written to `launcher/cormorant/parts.generated.h` (`--check`) |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/cormorant/` | The film's buttons and its made-up card |
