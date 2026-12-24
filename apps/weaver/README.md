# Weaver

A theme for the menu as a technical drawing of the handheld it runs on. Home is the open clamshell
in white lines on blue, and each root of the menu is a numbered balloon with a leader line to a part
of it. Inside a root the rows are a parts list, the chosen one is drawn large in a detail circle (a
game's picture with its sizes marked), and a dimension line on the left measures how far down the
list you are. A title block holds the name of the sheet, the clock and the battery. The weaver is
the bird that builds the most intricate nest.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld. Not meant
for build 20.

## Moving

| | |
| --- | --- |
| On Home, Up and Down | Round one column of balloons |
| On Home, Left and Right | Across to the other column |
| A | A circle opens out of the chosen part onto the next sheet |
| B | It draws in again, onto what you had chosen |

Every other button does what it does in the plain menu.

## How a frame is drawn

A sheet is drawn once, out of sight. A frame of the circle copies whole spans of the old sheet and
the new one and draws the rim. It takes 0.17 s, the first frame already shows the press, and a press
during it starts from the new sheet. Only screen lines that differ from the last frame are written.
At rest nothing wakes.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| Drawing Home | 5.2 million |
| Drawing a list | 1.6 million |
| A frame of the circle | 0.4 million |

The AArch64 program does the same work with different instruction counts. None of this has been
timed on the handheld.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 301 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 276 KB less to load, so about 12 ms
sooner (estimate, 4.2 ms per 100 KB).

Checked 2026-12-24 on the emulated handheld: `tools/frontend/check.py ... adaaa=10 ruaa=22`.

**Owed on a handheld:** time to a usable menu and to ready games in both builds, tearing during the
circle, the thin lines and small letters on the real screen, and the sounds.

**Not there:** game clips and the in-game menu's colours (a `look` file).

## Files

| | |
| --- | --- |
| `launcher/weaver/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Shared drawing is [`fantail/draw.h`](../../launcher/fantail/draw.h) |
| `tools/weaver/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-weaver.sh` | Both builds, the tour, and that writing only changed lines shows the same as writing all |

```sh
sh tools/look/build.sh weaver /tmp/out            # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py weaver /tmp/out     # film the real menu, invented titles
sh apps/weaver/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY weaver-1.birdapp BUILD_KEY
```

The drawing, sounds (`tools/look/sounds.py`) and code are our own. The letters and icons are
xmbird's generated tables.
