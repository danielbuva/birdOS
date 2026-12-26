# Cormorant

A theme for the menu as a see-through pocket player from around 2001. A menu is a
list on a green-gray screen in dot letters, the chosen row large in the middle,
with what is inside it along the bottom. A list of games shows one track at a
time: its name, system, year, genre, players and maker as far as they are known,
and its picture on the disc below. The shell is clear blue plastic with gears
showing through, and a jog wheel turns with each press.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu: each press moves by one in 0.1 s and turns the
wheel a notch; another press can come before it ends, and held it never falls more than one row behind.
A list has ends; Home goes round from seven tiles up. At rest nothing moves.

## Cost

The shell is painted once and kept, which costs about 1.3 MB of memory. A frame
copies it, draws the screen over it, and writes the lines that differ.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 1.5 million |
| Everything up to the first picture at rest, the shell painted once | about 11 million |
| The early-start program, packed | about 170 KB |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/cormorant/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Silkscreen (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/cormorant/` | The film's buttons and its made-up card |
