# Nuthatch

A theme for the menu as a vending machine. Home is nine lit compartments behind glass, a packet on a
coil in each, with a letter and number that the keypad beside them lights. Inside a root the rows are
packets on shelves, and a window beside them shows the chosen game's picture. The tray at the bottom
holds the packets you took to get where you are, so the way back is always on screen. A nuthatch,
the bird that stores its food, walks head first down the side of the machine.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld. Not meant
for build 20.

## Home

The machine is stocked with games ([Home style](../../docs/MENU.md#home-style)): a
packet each, in its console's color, with the game's cover on it, and the chosen one large where the
keypad otherwise is. Going round the end of a page turns it; the roots come after the games.
Settings > Appearance > Home changes it: Systems stocks a packet for each console, Everything the
nine roots. Covers are read one at a time once no button is waiting, and until then the packet shows
its console. Ten are kept, 660 KB.

## Moving

| | |
| --- | --- |
| On Home, the d-pad | From compartment to compartment |
| Up, Down inside | From shelf to shelf |
| A | The chosen packet drops into the tray, and its shelves are there at once |
| B | The last packet in the tray flies back to where it was taken from |

Every other button does what it does in the plain menu.

## How a frame is drawn

A page is drawn once, out of sight, and is on screen from the first frame. A frame of a drop copies
it and draws one packet over it, for 0.23 s. A press during it starts from the new page. Only screen
lines that differ from the last frame are written. At rest nothing wakes.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| Drawing Home | 3.6 million |
| Drawing shelves | 2.4 million |
| A frame of a drop | 0.2 million |

The AArch64 program does the same work with different instruction counts. None of this has been
timed on the handheld.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready nothing falls. With no press
both builds do the same work.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 298 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 279 KB less to load, so about 12 ms
sooner (estimate, 4.2 ms per 100 KB).

Checked 2026-12-24 on the emulated handheld: `tools/frontend/check.py ... adaaa=10 uaa=22 uaua=11`.

**Owed on a handheld:** time to a usable menu and to ready games in both builds, tearing during a
drop, the colors and small letters on the real screen, and the sounds.

**Not there:** game clips and the in-game menu's colors (a `look` file).

## Files

| | |
| --- | --- |
| `launcher/nuthatch/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Shared drawing is [`fantail/draw.h`](../../launcher/fantail/draw.h) |
| `tools/nuthatch/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-nuthatch.sh` | Both builds, the tour, and that writing only changed lines shows the same as writing all |

```sh
sh tools/look/build.sh nuthatch /tmp/out            # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py nuthatch /tmp/out     # film the real menu, invented titles
sh apps/nuthatch/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY nuthatch-1.birdapp BUILD_KEY
```

The machine, sounds (`tools/look/sounds.py`) and code are our own. No company's machine or brand is
copied. The letters and icons are xmbird's generated tables.
