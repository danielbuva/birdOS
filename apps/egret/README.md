# Egret

A theme for the menu as a Swiss poster on e-ink. Home is one huge number and one word, with what lies
behind it and an index of every tile along the foot. A list shows the chosen name large, what is known
about the game and its picture, and six rows under a rule. Black on paper and one red.

State: in the source, **on no unit**. It runs on a computer. Sketched in the research for new looks
(2026-12-26) and not meant for the build before the next one.

## Moving

Every button does what it does in the plain menu. Moving within a page changes only what changed, at
once. Opening or leaving a page comes in as soft grain, like a paper screen's refresh: in 0.14 s, cell
by cell, what differs turns a light paper gray and then into the new picture. Nothing flashes and
nothing slides; pages opened close together cut straight. At rest nothing moves.

## Cost

One composed frame a press, only the changed lines written. No moving frames at all, so it should be
a cheap look to move about in. On a computer (x86 instructions under callgrind, **not the handheld's processor**), a frame is 1.5 million and everything up to the first picture about 7 million. **Owed on a handheld:** time to
a usable menu, and the colors on the real screen.

## Files

| | |
| --- | --- |
| `launcher/egret/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its big letters are Archivo Black and Space Grotesk (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/egret/` | The film's buttons and its made-up card |

Lists, search, "Add to" and the Start page use the shared drawing's sheets. The screen's width comes
from `INK_SW`; the test also runs it 640 wide, as the RG35XX SP's screen is.
