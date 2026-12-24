# Goldcrest

A theme for the menu as boxes inside boxes. Home is nine boxes, each with its rows to be seen inside.
The chosen row of a box is itself open a little and shows what it holds: its own small boxes, a
game's picture, a count. A brings that box up to fill the screen and B puts it back where it was. The
rims round the screen are the boxes you are inside, so how deep you are is always on screen. The
goldcrest is one of the smallest birds.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld
(`tools/frontend/check.py`). Not meant for build 20.

## Moving

| | |
| --- | --- |
| On Home, the d-pad | From box to box |
| Up, Down inside | The box that way opens, at once |
| A | The box grows to fill the screen |
| B | It shrinks back into the one around it |

Every other button does what it does in the plain menu, so finding a game takes the same presses.

## How a frame is drawn

A place is drawn once, out of sight. A zoom copies the picture underneath and scales the other into a
frame between its box and the screen, one sample a pixel. It takes 0.16 s, and a press during it
starts from the new place. Only screen lines that differ from the last frame are written. At rest
nothing wakes.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| Drawing a place | 2.9 million |
| A frame of a zoom | 1.2 million |

**Estimate, never measured:** the first frame of a zoom some 4 ms on the handheld, the rest 1 to 2.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work (the held one looks every 0.1 s whether applications
are ready, at most for 10 s). Pressed in that time, the first draws about 10 frames on an A and the
second one.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 288 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 290 KB less to load, so about 12 ms
sooner (estimate). Its buffers are at most 7 MB of memory, the most of the three looks made together.

**Owed on a handheld:** time to a usable menu and to ready games in both builds, frames per zoom and
tearing, and the small names in the Home boxes on the real screen.

## Files

| | |
| --- | --- |
| `launcher/goldcrest/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Shared drawing is [`fantail/draw.h`](../../launcher/fantail/draw.h) |
| `tools/goldcrest/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-goldcrest.sh` | Both builds, the tour, and that writing only changed lines shows the same as writing all |

```sh
sh tools/look/build.sh goldcrest /tmp/out            # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py goldcrest /tmp/out     # film the real menu, invented titles
sh apps/goldcrest/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY goldcrest-1.birdapp BUILD_KEY
```

All art, sounds (`tools/look/sounds.py`) and code are our own.
