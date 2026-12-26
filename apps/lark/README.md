# Lark

A theme for the menu as the front panel of an old workstation: a teal backdrop, grey bevelled faces and
copper title bars. Home is a dock with a button for each part of the menu; the chosen one raises a
drawer that shows what is inside before anything is pressed. A list is a window with its rows on the
left, the picture on the right and labelled fields under it: name, system, year, kind and players, as
far as they are known. A lark is up before the others.

State: in the source, **on no unit**. It runs on a computer.

## Moving

The D-pad does what it does in the plain menu. On Home the drawer rises out of the dock in 0.13 s, and
another press can come before it arrives. Lists do not move. At rest nothing moves.

With many Home tiles the buttons grow narrow and keep only their signs; the drawer names the chosen one.

## Cost

A frame is composed whole and only the lines that differ are written.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 3.4 million (1.0 before it was finished) |
| Everything up to the first picture at rest, the backgrounds painted once | about 23 million (4) |
| The early-start program, packed | 186 KB (179) |
| Memory set aside for kept drawings | 1.3 MB more |
| Fantail's moving frame, a heavy look, for scale | 6.1 million |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/lark/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are IBM Plex Mono (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/lark/` | The film's buttons and its made-up card |

The look takes the idea of a front panel from old UNIX desktops; no art, name or file of any of them is used.
