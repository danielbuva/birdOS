# Crossbill

A theme for the menu as a crossword. Home is one grid in which the names of the nine roots cross
each other, with clue numbers, and the clue under it says what the chosen word holds. Inside one,
every row is a word in letter squares, a space in a name is a black square, and a card beside the
words is the clue: a game's picture, what a folder holds, a count. A carries the letters of the
chosen word up to be the heading; B carries them back.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld
(`tools/frontend/check.py` with the keys `adaaa=10 rrraa=22 rrraua=11`: Home is a grid, so the way
to Quit is not the plain menu's). Not meant for build 20.

## Moving

| | |
| --- | --- |
| On Home, Left and Right | To the next word across the grid; round and round, so each reaches all |
| On Home, Up and Down | The same from top to bottom |
| Up, Down inside | The row that way, at once |
| A, B | As in the plain menu |

Inside a root every button does what it does in the plain menu, so finding a game takes the same
presses. Home is a grid where the plain menu has tiles, so the way to a root is learned anew.

## The grid

It is laid out on the handheld from whatever names Home has, so hidden rows and other languages get
a grid of their own: one try from each word, each time adding the word that keeps the grid smallest,
and keeping the try with the largest squares. A name that shares no letter lies on its own
underneath. It is worked out once and kept until the names change.

## How a frame is drawn

A place is drawn once, out of sight. While letters travel, each frame copies it and lays the squares
on top, for 0.16 s; a press during it starts from the new place. Only screen lines that differ from
the last frame are written. At rest nothing wakes.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| Laying out the grid, once | 0.24 million |
| Drawing a place | 2.4 million |
| A frame with letters on the way | 0.3 million |

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work (the held one looks every 0.1 s whether applications
are ready, at most for 10 s). Pressed in that time, the first draws about 10 frames on an A and the
second one.

The early program is 290 KB after `gzip -9` and needs no wallpaper (host).

**Owed on a handheld:** time to a usable menu and to ready games in both builds, tearing while the
letters travel, the small clue numbers on the real screen, and how Home's d-pad feels.

## Files

| | |
| --- | --- |
| `launcher/crossbill/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Shared drawing is [`fantail/draw.h`](../../launcher/fantail/draw.h) |
| `tools/crossbill/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-crossbill.sh` | Both builds, the tour, and that writing only changed lines shows the same as writing all |

```sh
sh tools/look/build.sh crossbill /tmp/out            # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py crossbill /tmp/out     # film the real menu, invented titles
sh apps/crossbill/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY crossbill-1.birdapp BUILD_KEY
```

All art, sounds (`tools/look/sounds.py`) and code are our own.
