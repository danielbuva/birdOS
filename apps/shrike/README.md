# Shrike

The menu as an action anime. The chosen row slams in on a slanted slash in huge leaning letters, halftone and speed
lines run behind it, and the shrike, a masked bird of our own with a thorn for a blade, takes a pose for where you
are. Deep violet, acid lime and white.

State: in the source, **on no unit**. Run on a computer and in an emulated handheld. Not for build 20.

## What it does

| | |
| --- | --- |
| A press | The new row's words are there in the first frame. They settle over three more frames (24 ms each), and a new press cuts that short |
| A new page | The shrike slides in and two thin streaks cross, then it rests |
| Poses | Four: standing, lunging, leaping, pointing. One for each root and depth, changed at most every 340 ms |
| Games without art | The shrike has that side to itself. With art, the picture stands framed in front of it |
| At rest | Nothing moves and nothing wakes the processor |
| Flashing | None. Only shapes move; no large area changes its brightness again and again |

Buttons do what they do in the plain menu, except that Left and Right jump letters in a list of games.

## Our own art, and a place for other art

The hero is drawn here, as flat shapes, by [`tools/shrike/hero.py`](../../tools/shrike/hero.py): no code, art, sound
or layout from any game or series. Real anime artwork under a free licence was looked for on 2026-12-24 (dani's
suggestion); the sites that could have it are blocked for cloud sessions. To use other art, give
`generate-assets.py` pictures in place of `hero.POSES`; it takes any size and up to ten colours. Record the author, link
and licence of each file here.

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld.**

| | |
| --- | ---: |
| Early program, gzip -9 (no wallpaper is read) | 273 KB (our menu: 217 KB and a 388 KB wallpaper) |
| One whole frame (qemu, instructions) | 6.4 million, so about 4 to 6 ms on the A53 plus the copy (estimate) |
| Frames for one press | 4, the whole screen each |
| Memory | one screen's buffer, 1.4 MB |
| `-DLOOK_ANIMATE_AFTER_APPS` | 128 bytes larger. Before applications are ready a press changes the screen without settling |

Whether moving before applications are ready delays them needs a handheld. `tools/look/trial.py` takes both builds,
and a still one (`tools/shrike/trial-variants`).

Sounds are computed by [`tools/look/sounds.py`](../../tools/look/sounds.py): a blade's ring, air and a hit. They play
only with menu sounds on, and none has been heard on a unit.

## Files

`launcher/shrike/` is the look, `tools/shrike/` the hero, the letters ([Anton](https://fonts.google.com/specimen/Anton),
SIL Open Font License) and the film's presses, `apps/shrike/` the package.

```sh
python3 -B tools/look/demo.py shrike /tmp/out       # film the real menu on a computer, invented titles
python3 -B tools/shrike/generate-assets.py          # after changing the hero or the letters (needs Pillow)
sh tools/look/build.sh shrike /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```
