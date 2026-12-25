# Roost

A theme for the menu: the list stands on the left of an evening sky, and a flock of starlings takes the shape of
what is lit. A press moves the words at once and the birds wheel after them. A minute after the last press they
land on two wires and in the reeds, and nothing wakes up. All drawing and code are birdOS's own; the letters are
M PLUS 1p (SIL Open Font License).

State: in the source, **on no unit**. Host runs and the emulated handheld only. A [look](../../docs/FRONTENDS.md#adding-a-look).

## Buttons

Every button does what it does in the plain menu.

## The flock

`launcher/roost/flock.h`, whole numbers only. A bird knows where it wants to be, the average way of the birds
around it (a grid, so the cost grows with the birds and not with pairs), how crowded its corner is, and whether a
turning wave is passing. A new shape reaches the birds one after another, from the side pressed. In lists whose
rows share a shape (the games of one system) a press sends a wave through the flock.

## Cost

Instructions for one frame, built for the Cortex-A53 and counted in an emulator (`tools/roost/cost.py`; host, not
a time on a handheld):

| Birds | move | take away | draw | to screen | one frame | a shape change, once |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | 0.12 M | 0.03 M | 0.15 M | 0.05 M | **0.35 M** | 0.11 M |
| 1,500 (built) | 0.31 M | 0.09 M | 0.46 M | 0.06 M | **0.92 M** | 0.32 M |
| 4,000 | 0.81 M | 0.23 M | 1.23 M | 0.06 M | **2.34 M** | 0.84 M |

The birds fly at 60 frames a second for 1.2 s after a press and while landing, and 30 at rest. With 1,500 that is
about 28 million instructions a second at rest, a few percent of one core (estimate). **Battery, frame time and
tearing are not measured.** A press also composes the whole screen anew (two 1.4 MB copies); not counted.

| | |
| --- | --- |
| Early program, gzip -9 | 265 KB. About 340 KB less than our menu with its wallpaper, so about 14 ms sooner to load (estimate) |
| Memory | About 3 MB more than the plain menu (two screens of pixels, estimate) |

`-DROOST_BIRDS=500U` (at most 4000) and `-DROOST_REST_MS=60000U` change them. The birds move once the card is open.
Built with `-DLOOK_ANIMATE_AFTER_APPS` they stand in their shape until applications are ready, so that both can be
measured on a handheld.

**Not there:** a clock, game clips, pictures in rows or behind, colours for the in-game menu, and
accented letters in the smooth font (those words use the plain menu's letters).

## Files

```sh
python3 -B tools/roost/generate.py                   # shapes, bird sprites, letters
sh tools/look/build.sh roost /tmp/roost              # both programs
python3 -B tools/look/demo.py roost /tmp/out         # film the real menu on a computer
python3 -B tools/roost/cost.py                       # the table above (pip: unicorn, pyelftools)
sh apps/roost/build.sh FOLDER                        # then sign where the keys are, as for xmbird
# the frontend check, in an emulated handheld:
sh tools/look/build.sh roost /tmp/g -DLOOK_GUEST -DROOST_REST_MS=1000U
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
