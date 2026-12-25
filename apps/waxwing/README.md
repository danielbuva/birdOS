# Waxwing

A theme for the menu as the inside of a lava lamp. The rows stand on the left and the chosen one
lies on a bar of wax. When the choice moves, a drip stays behind for a moment and runs after it. On
the right, drops of wax rise and sink. A game's picture hangs among them; a row without a picture
gets one big drop with its sign, its console's name or how much is inside. Each root pours its own
two colours, so the whole lamp changes as you walk down Home. A waxwing is a bird with red tips on
its wings like drops of sealing wax.

The idea is Zhi's ["Lava lamp"](https://themezer.net) theme for the Switch, among the most
downloaded on Themezer. Its page states no licence, so nothing of it is here: the drawing, the
code and the sounds are our own, and it was not copied from screenshots.

State: in the source, **on no unit**. Host runs, and the emulated-handheld menu check
(`tools/frontend/check.py`, 2026-12-24) passes. Not meant for build 20.

## Moving

| | |
| --- | --- |
| Up, Down | The bar is on the new row in the first picture. The drip follows in 0.2 s, and the wax moves one step and settles in 0.4 s |
| A, B | The wax is stirred three steps |

Every button does what it does in the plain menu. A press is drawn at once and the next one can
come before the wax has settled. At rest nothing moves and nothing wakes.

## How a frame is drawn

The wax is a field of soft drops, so two that come close run together. It is worked out every
fourth pixel, filled in between and coloured through a table for each root. Words and pictures go
on top, and only the screen lines that differ from the last frame are written.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| One frame | 6.3 million |

**Estimate, never measured:** some 5 to 8 ms a frame on the handheld, at most 30 frames a second
for under half a second after a press.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work (the held one looks every 0.1 s whether applications
are ready, at most for 10 s). Pressed in that time, the first draws up to 13 frames and the second one.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 285 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 292 KB less to load, so about 12 ms
sooner (estimate, 4.2 ms per 100 KB). Its buffers are about 4 MB of memory.

**Owed on a handheld:** time to a usable menu and to ready games in both builds (the joint trial,
`tools/look/trial.py`, also has a variant that never moves), frames per step of wax, and the colours
and dark text on wax on the real screen.

## Files

| | |
| --- | --- |
| `launcher/waxwing/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Letters, icons and time zones are [xmbird's](../xmbird/README.md) generated tables, the drawing helpers [fantail's](../fantail/README.md) `draw.h` |
| `tools/waxwing/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-waxwing.sh` | Both builds, the tour, and that nothing moves at rest |

```sh
sh tools/look/build.sh waxwing /tmp/out              # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py waxwing /tmp/out       # film the real menu, invented titles
sh apps/waxwing/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY waxwing-1.birdapp BUILD_KEY
sh tools/look/build.sh waxwing /tmp/g -DLOOK_GUEST      # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```
