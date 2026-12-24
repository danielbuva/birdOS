# Roller

A theme for the menu as a pinball table. The nine roots are nine bumpers. Inside one, the rows are
lit inserts on an arc down the playfield, the ball stands at the chosen one, and the backbox above
spells where you are in dots. The roller is a bird named for how it tumbles in flight, and here it is
also what the ball does.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld
(`tools/frontend/check.py`). Not meant for build 20.

## Moving

| | |
| --- | --- |
| On Home, the d-pad | The ball hops to the bumper that way. Its lamps ring it |
| Up, Down inside | The next insert lights at once and the ball rolls after it |
| A | Served into a new table from above |
| B | Back to the table before |

Every other button does what it does in the plain menu, so finding a game takes the same presses.
The card at the side shows the game's picture, or what opens from the lit insert before you go in.

## How a frame is drawn

The table under the lamps (colour, rails, slingshots, flippers) is drawn once for each place and
copied into every frame. Only screen lines that differ from the last one are written. The ball rolls
for 0.13 s, a new table takes 0.18 s, a press is drawn at once and the next can come before it
arrives. At rest nothing wakes, and nothing on the table blinks by itself.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame of a table | 4.6 million |

**Estimate, never measured:** some 4 ms a frame on the handheld.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work (the held one looks every 0.1 s whether applications
are ready, at most for 10 s). Pressed in that time, the first draws about 8 frames and the second one.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 288 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 290 KB less to load, so about 12 ms
sooner (estimate). Its buffers are at most 5 MB of memory.

**Owed on a handheld:** time to a usable menu and to ready games in both builds, frames per roll, and
the dots and dim lamps on the real screen.

## Files

| | |
| --- | --- |
| `launcher/roller/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Shared drawing is [`fantail/draw.h`](../../launcher/fantail/draw.h) |
| `tools/roller/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-roller.sh` | Both builds, the tour, and that a kept table equals one drawn anew in every frame |

```sh
sh tools/look/build.sh roller /tmp/out               # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py roller /tmp/out        # film the real menu, invented titles
sh apps/roller/build.sh FOLDER                       # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY roller-1.birdapp BUILD_KEY
```

The dots are the menu's own letters. All art, sounds (`tools/look/sounds.py`) and code are our own.
No table, maker or machine is copied.
