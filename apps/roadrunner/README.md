# Roadrunner

A theme for the menu as the side of a road that runs into a setting sun, over a neon grid. The
rows stand on the left. Each press rolls the grid, the road's dashes and the cacti one stretch,
forward going down and back going up, while the roadrunner takes a few strides. Then everything
stands still. The further you go into the menu, the lower the sun. A game's picture stands on a
billboard; a row without a picture puts its sign in the sun, with its console's name or how much is
inside on the horizon.

The idea comes from the much downloaded sunset themes of other handhelds: "Vaporwave" on Theme
Plaza for the 3DS and "Outrun" on DeckThemes for the Steam Deck. Neither page states a licence, so
nothing of theirs is here: the drawing, the code and the sounds are our own, and it was not copied
from screenshots.

State: in the source, **on no unit**. Host runs, and the emulated-handheld menu check
(`tools/frontend/check.py`, 2026-12-24) passes. Not meant for build 20.

## Moving

| | |
| --- | --- |
| Up, Down | The lit row moves in the first picture. The road rolls one stretch back or forward in 0.36 s |
| A | The road rolls three stretches, and the sun sinks a little |
| B | It rolls back |

Every button does what it does in the plain menu. A press is drawn at once and the next one can
come before the road has stopped. At rest nothing moves and nothing wakes.

## How a frame is drawn

Sky, sun, hills, the road and the lines that run away from you are drawn once and kept, and drawn
again only when you go a level in or out. A frame copies them, lays the lines across, the dashes,
the cacti, the bird and the rows on top, and writes only the screen lines that differ from the last
frame.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| One frame | 2.9 million |

**Estimate, never measured:** a few milliseconds a frame on the handheld, for under half a second
after a press. Going a level in or out also draws the sky anew, which is several times that once.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work (the held one looks every 0.1 s whether applications
are ready, at most for 10 s). Pressed in that time, the first draws up to about 22 frames and the
second one.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 293 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 284 KB less to load, so about 12 ms
sooner (estimate, 4.2 ms per 100 KB). Its buffers are about 5 MB of memory.

**Owed on a handheld:** time to a usable menu and to ready games in both builds (the joint trial,
`tools/look/trial.py`, also has a variant that never moves), frames per roll, how long a step into a
page takes, and the thin grid lines on the real screen.

## Files

| | |
| --- | --- |
| `launcher/roadrunner/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Letters, icons and time zones are [xmbird's](../xmbird/README.md) generated tables, the drawing helpers [fantail's](../fantail/README.md) `draw.h` |
| `tools/roadrunner/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-roadrunner.sh` | Both builds, the tour, and that nothing moves at rest |

```sh
sh tools/look/build.sh roadrunner /tmp/out              # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py roadrunner /tmp/out       # film the real menu, invented titles
sh apps/roadrunner/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY roadrunner-1.birdapp BUILD_KEY
sh tools/look/build.sh roadrunner /tmp/g -DLOOK_GUEST      # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```
