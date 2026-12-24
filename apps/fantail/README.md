# Fantail

A theme for the menu as a fan of paint swatches on one rivet. Home is nine colours, one for each
root, spread and always in the same places. Inside a root the rows are strips of its colour. The
fantail is a bird that opens and shuts its tail like a hand fan.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld
(`tools/frontend/check.py`). Not meant for build 20.

## Moving

| | |
| --- | --- |
| Up, Down | Swing the fan, so that the next strip lies flat. On Home the colours stay and the lit one moves |
| A | A new fan spreads from the rivet |
| B | Back to the fan before |

Every other button does what it does in the plain menu, so finding a game takes the same presses.
Beside the fan stands the game's picture, or the rows that open from the lit strip before you open
it. A long list shows four strips on each side and where you are in it.

## How a frame is drawn

A strip is drawn flat once, with its text, and kept. It is then turned onto the screen: smooth where
it lies still, one sample a pixel while it moves, and copied exactly where it is flat. A shadow is only
the band that shows below the strip. Only screen lines that differ from the last frame are written. A
swing takes 0.11 s and a new fan 0.15 s. A press is drawn at once and another press can come before
the movement ends. At rest nothing wakes.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A moving frame | 6.1 million |
| The frame it comes to rest on | 8.7 million |

**Estimate, never measured:** some 5 to 8 ms a frame on the handheld. This is the heaviest of the
movements a handheld has to show is smooth.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work (the held one looks every 0.1 s whether applications
are ready, at most for 10 s). Pressed in that time, the first draws about 7 frames and the second one.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 290 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 287 KB less to load, so about 12 ms
sooner (estimate, 4.2 ms per 100 KB). Its buffers are at most 5 MB of memory.

**Owed on a handheld:** time to a usable menu and to ready games in both builds (the joint trial,
`tools/look/trial.py`, also has a variant that never moves), frames per swing, and the colours and
small text on the real screen.

## Files

| | |
| --- | --- |
| `launcher/fantail/` | The [look](../../docs/FRONTENDS.md#adding-a-look). `draw.h` holds what fantail shares with the two looks made after it. Letters, icons and time zones are [xmbird's](../xmbird/README.md) generated tables |
| `tools/fantail/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-fantail.sh` | Both builds, the tour, and that kept strips equal ones drawn anew in every frame |

```sh
sh tools/look/build.sh fantail /tmp/out              # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py fantail /tmp/out       # film the real menu, invented titles
sh apps/fantail/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY fantail-1.birdapp BUILD_KEY
```

All art, sounds (`tools/look/sounds.py`) and code are our own.
