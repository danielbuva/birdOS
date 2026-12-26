# Merlin

A theme for the menu as a patch panel that looks like hardware: brushed aluminium and black
powder-coated modules with screws, metal jacks with a dark inside, a knurled knob, lamps, screens let
into bezels and an orange cable with a gleam and a soft shadow. Home is a board of jacks, one for each
part of the menu, and the cable goes to the one you choose. A list is a sequencer: a lamp for each row,
a cable from the lit one to a green screen with the picture and, for a game, system, year, genre, maker
and players, as far as they are known. A merlin is a small fast falcon with a wizard's name.

State: in the source, **on no unit**. It runs on a computer.

## Moving

On Home the D-pad walks the grid of sockets and the cable goes over in 0.17 s; another press can come
before it arrives. Lists work as in the plain menu and do not move. At rest nothing moves.

## Cost

A volume or brightness press turns the knob on the screen to the new level, fills its scale, renames
its label and writes the number on the green screen beside it, for about a second. A screen without
the knob (search, a details page) shows a plain bar in Merlin's colors. It costs nothing until such a
press. Never tried on a handheld.

The parts (jacks, knob, screws, plug, lamps) are drawn at build time by `tools/merlin/parts.py`. The
panel is painted once and kept, which costs about 1.3 MB of memory; a frame copies it, draws the parts
and cable over it, and writes the lines that differ.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 3.5 million |
| Everything up to the first picture at rest | about 18 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.** The cable is drawn with fractions (72 short strokes), which counts
low on a computer and may not on the handheld.

## Files

| | |
| --- | --- |
| `launcher/merlin/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are IBM Plex Mono and Silkscreen (OFL), made by `tools/flock/fonts.py` |
| `tools/merlin/parts.py` | The hardware's pictures, written to `launcher/merlin/parts.generated.h` (`--check`) |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/merlin/` | The film's buttons and its made-up card |

"Merlin" is used here as the bird's name; no maker's panel, name or art is copied.
