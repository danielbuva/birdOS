# Merlin

A theme for the menu as a patch panel. Home is a board of sockets, one for each part of the menu, and
an orange cable that swings to the one you choose; a knob and a green counter turn with it. A list is a
sequencer: a lamp for each row, a cable from the lit one to a green screen with the picture and, for a
game, system, year, genre, maker and players, as far as they are known. A merlin is a small fast falcon
with a wizard's name.

State: in the source, **on no unit**. It runs on a computer.

## Moving

On Home the D-pad walks the grid of sockets and the cable swings over in 0.17 s; another press can come
before it arrives. Lists work as in the plain menu and do not move. At rest nothing moves.

## Cost

A frame is composed whole and only the lines that differ are written.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 2.9 million |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.** The cable is drawn with fractions (48 short strokes), which counts
low on a computer and may not on the handheld.

## Files

| | |
| --- | --- |
| `launcher/merlin/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are IBM Plex Mono and Silkscreen (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/merlin/` | The film's buttons and its made-up card |

"Merlin" is used here as the bird's name; no maker's panel, name or art is copied.
