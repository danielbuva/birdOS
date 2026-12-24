# tern

A theme for the menu as a strip of columns with no end: each of Home's roots is a column, the one in
the middle has the focus, and its neighbors peek in at both sides. Left of the first is the last. The
idea of an endless strip of columns is [niri](https://github.com/YaLTeR/niri)'s (GPL-3.0), a window
manager for computers. None of its code or pictures is here; ours are our own.

State: in the source, **on no unit**. Host runs and the emulated handheld only. Not meant for build 20.

## Buttons

| At a root | |
| --- | --- |
| Left, Right | The column beside, round and round |
| L1, R1 | Three columns on (the glide starts one column short) |
| Up, Down | The item |
| A | Open, in the column |

Inside a folder B goes back and Left and Right still move along the strip: a column is left as it was,
on its page and row. A list inside a folder (a system's games) comes back as its page, not the list.
On a setting Left and Right change the value. L1 and R1 turn pages inside a list. Y, X, Start, Menu,
L2 and R2 do what they do in the plain menu.

## How a frame is drawn

**The panel cannot be panned sideways for us.** Our menu draws through `/dev/fb0`. The kernel's
framebuffer there is exactly 720 pixels wide: `drm_fb_helper` refuses a wider one, and its
over-allocation setting (100 in our kernel) adds lines only. Panning a wide picture is possible one
level down, as a KMS plane with a source offset (the display engine does that; [PLANE_DISPLAY](../../docs/PLANE_DISPLAY.md)
says what our planes take). That would need the menu to drive KMS itself, a contiguous buffer of about
9 MB for the strip, a second plane for the parts that stand still and a hand-over to every program it
starts. It was not built: it would save about a millisecond of processor time a frame, during a
0.17 s glide (estimate).

So a glide is redrawn, as cheaply as it can be:

* Each column is drawn once, out of sight, into a buffer of its own (four are kept).
* A frame of a glide copies the columns and the colour between them to the screen: every pixel of the
  strip once, top to bottom, reading none back. It waits for the panel's vertical blank first.
* At rest only the rows that changed are drawn and copied: a press of Down writes two rows.

| Measured on a computer: AArch64 instructions in qemu, bytes by the code | |
| --- | --- |
| A glide frame | 0.68 million instructions, 1.27 MB written to the screen |
| A whole glide from Play to Listen, with the columns that come into sight | 12.5 million |
| Down to the next row | 0.80 million, 2 rows written |
| Every column drawn anew (the worst a press can cost) | 5.6 million |

**Estimate, never measured:** on the handheld a glide frame takes about 1 ms, perhaps 2, of the
16.7 ms between two refreshes, and the copy stays ahead of the panel. A film of a handheld has to show
that it does not tear.

## The two ways to start

Nothing moves unless a button was pressed, so an idle screen never wakes and nothing animates while
the handheld starts. Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press
cuts straight to its end. With no press the two builds do the same work (the held one also looks every
0.1 s whether applications are ready, at most for 10 s). Pressed Left or Right in that time, the first
draws about 11 frames and the second one.

| Early program, gzip -9 (host) | |
| --- | --- |
| As built | 287 KB, no wallpaper |
| `-DLOOK_ANIMATE_AFTER_APPS` | 287 KB |

Against our menu's program and wallpaper that is about 320 KB less to load, so about 13 ms sooner
(estimate, 4.2 ms per 100 KB). Its own buffers are at most 3.5 MB of memory.

**Owed on a handheld:** time to a usable menu and to ready games in both builds (the joint trial,
[`tools/look/trial.py`](../../tools/look/trial.py), also has a variant without any glide), frames per
glide and tearing, and the look on the real screen.

**Not there:** game clips, the in-game menu's
colours (a `look` file). Russian, Japanese, Korean and Chinese use the plain menu's letters, and their
columns have no names at the edges.

## Files

| | |
| --- | --- |
| [`launcher/tern/`](../../launcher/tern) | The [look](../../docs/FRONTENDS.md#adding-a-look). Everything else is the launcher. Its letters, icons and time zones are [xmbird's](../xmbird/README.md) generated tables |
| [`tools/tern/`](../../tools/tern) | The film's buttons and the trial's variant |
| [`test-tern.sh`](../../kernel/rocknix/tests/test-tern.sh) | Both builds, the tour, and that partial redraws equal whole ones in every frame |

```sh
sh tools/look/build.sh tern /tmp/out                 # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py tern /tmp/out          # film the real menu, invented titles
sh apps/tern/build.sh FOLDER                         # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY tern-1.birdapp BUILD_KEY
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
