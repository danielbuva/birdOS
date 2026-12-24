# Dawn Chorus

A look for the menu: a radio dial. The Home tiles are stations on a lit glass, each named after a
bird, and a red needle with a brass weight is tuned from one to the next while a small bird rides
it. What is inside a station turns on a second dial, a drum. The art, the birds, the sounds and the
code are our own. It copies no radio maker's set.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

## Buttons

| At the top | |
| --- | --- |
| Left, Right | The station. Each remembers its row |
| Up, Down | The item. Held, the drum spins |
| A | Open |

Inside a folder, Left and B go back. On a setting Left and Right change the value. A long list is
crossed with L1 and R1 (a page), L2 and R2 (a letter) or a held Up or Down, and A to Z beside it
shows where it is. Y, X, Start and Menu do what they do in the plain menu.

## Movement

The needle answers a press in the first frame, swings past a little and rests after about half a
second. The drum rolls for 140 ms. Nothing moves without a press and nothing wakes the menu at rest.
Two variants exist to be measured against it, both built by
[`tools/look/build.sh`](../../tools/look/build.sh):

| Flag | What |
| --- | --- |
| none | Moves from the first press |
| `-DLOOK_ANIMATE_AFTER_APPS` | Jumps until applications are ready, then moves |
| `-DCHORUS_MOTION=0` | Never moves |

## Sounds and what is not there yet

**Sounds.** The detent click and bird calls of [`tools/chorus/sounds.py`](../../tools/chorus/sounds.py) are its menu sounds,
put into the package by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.

Also missing: game clips, pictures in rows or behind, a `look`
file for the in-game menu's colours, and accented letters in Spanish and Portuguese (those words use
the plain menu's letters).

## Cost

Host figures, **nothing measured on a handheld**.

| | |
| --- | --- |
| Early program, gzip -9 | 298 KB with any of the three variants. Ours is 217 KB plus the wallpaper a theme start leaves out |
| A press that changes station | The first frame is the whole screen. About 30 more follow in half a second: 8 of 408 rows, then the dial's 166 |
| A step in a list | The whole screen, then the drum's rows for 140 ms |
| Without movement | One whole frame a press |
| Memory | About 2.7 MB more than the plain menu (two screens' worth of buffers), plus the letters |

## Files

| | |
| --- | --- |
| [`launcher/chorus/chorus.h`](../../launcher/chorus/chorus.h) | The look ([how a look works](../../docs/FRONTENDS.md#adding-a-look)) |
| [`tools/chorus/`](../../tools/chorus) | Letters and birds (generator), sounds, the film's tour |

```sh
python3 -B tools/look/demo.py chorus /tmp/out        # film the real menu on a computer
python3 -B tools/chorus/long-list.py /tmp/out        # the same with a 61 game list
sh tools/look/build.sh chorus /tmp/dc                # both programs
sh apps/chorus/build.sh FOLDER                       # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY chorus-1.birdapp BUILD_KEY
```

Letters: Josefin Sans, [SIL Open Font License](../../tools/chorus/JosefinSans-OFL.txt).
