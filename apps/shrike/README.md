# Shrike

The menu as an action anime. The chosen row slams in on a slanted slash in huge leaning letters, halftone and speed
lines run behind it, and Marya Morevna with her katana, or Ivan Tsarevich, stands for where you are. Deep violet,
acid lime and white.

State: in the source, **on no unit**. Run on a computer and in an emulated handheld. Not for build 20.

## What it does

| | |
| --- | --- |
| A press | The new row's words are there in the first frame. They settle over three more frames (24 ms each), and a new press cuts that short |
| A new page | The figure slides in and two thin streaks cross, then it rests |
| Poses | Four pictures, three of Marya and one of Ivan. One for each root and depth, changed at most every 340 ms |
| Games without art | The figure has that side to itself. With art, the picture stands framed in front of it |
| At rest | Nothing moves and nothing wakes the processor |
| Flashing | None. Only shapes move; no large area changes its brightness again and again |

Buttons do what they do in the plain menu, except that Left and Right jump letters in a list of games.

## The art and its licence

The figures are from [Morevna](https://morevnaproject.org/), an open-source anime made by the Morevna Project. They
are not ours and not GPL. Checked on the source pages on 2026-12-24; details in [CREDITS](CREDITS), which goes into
the package. The panels, type, motion and sounds are our own. No code, art, sound or layout is taken from any game or
series. A first version with a masked bird drawn by us is in Git history (commit `0965aac9`).

The art is compiled into the menu program. CC BY-SA 4.0 can be combined with GPL version 3, not version 2; our code is
"version 2 or later", so the built program is shared under GPL version 3. To use other figures, put pictures in
`tools/shrike/art/` and name them in `generate-assets.py`.

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld.**

| | |
| --- | ---: |
| Early program, gzip -9 (no wallpaper is read) | 320 KB. Three of the four figures are not in the first picture; they are in the start so that they can change before anything is read from the card. Our menu: 217 KB and a 388 KB wallpaper |
| One whole frame (qemu, instructions) | 4.5 million, so about 3 to 5 ms on the A53 plus the copy (estimate) |
| Frames for one press | 4, the whole screen each |
| Memory | one screen's buffer, 1.4 MB |
| `-DLOOK_ANIMATE_AFTER_APPS` | 144 bytes larger. Before applications are ready a press changes the screen without settling |

Whether moving before applications are ready delays them needs a handheld. `tools/look/trial.py` takes both builds,
and a still one (`tools/shrike/trial-variants`).

Sounds are computed by [`tools/look/sounds.py`](../../tools/look/sounds.py): a blade's ring, air and a hit. They play
only with menu sounds on, and none has been heard on a unit.

## Files

`launcher/shrike/` is the look, `tools/shrike/` the figures (`cut.py` makes them from the downloads), the letters ([Anton](https://fonts.google.com/specimen/Anton),
SIL Open Font License) and the film's presses, `apps/shrike/` the package.

```sh
python3 -B tools/look/demo.py shrike /tmp/out       # film the real menu on a computer, invented titles
python3 -B tools/shrike/generate-assets.py          # after changing the figures or the letters (needs Pillow)
sh tools/look/build.sh shrike /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```
