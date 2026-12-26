# birdcube

A theme for the menu: a glass cube on black sways slowly and turns a quarter at a time, with the roots of the menu
on its faces. It follows the layout and motion of the GameCube's system menu. It is our own work and takes nothing
from Nintendo: no code, pictures, icons, sounds, font or names of theirs. The icons are xmbird's, drawn by us; the
big letters are the menu's own dot letters; the small ones are M PLUS 1p (SIL OFL).

State: in the source, **on no unit**. Host runs only; the emulated handheld's [menu check](../../docs/FRONTENDS.md#adding-one)
has not been run.

## Buttons

| On the cube | |
| --- | --- |
| Left, Right, Up, Down | A quarter turn to the next [Home tile](../../docs/MENU.md#tiles) that way |
| A | Into the root that faces you |

The tiles stand three across in reading order, as Home has them. The front face shows the root that is chosen and
names its four neighbours on its edges, and every row and column goes round, so any of nine is at most two presses
away. A small map at the lower left shows where you are.

A tile alone in its row (Quit, on a card with seven tiles) has nothing beside it, so there Left and Right go to the
tile before and after it in Home's order.

Inside a root the buttons do what they do in the plain menu, on a grid of light with the chosen row in big dot
letters. B goes back, and from the root's first screen to the cube.

## What moves, and for how long

| | Length | Build switch to compare |
| --- | --- | --- |
| The cube tumbles in at the start, under a live menu | 700 ms | `-DCUBE_INTRO_MS=0U` |
| A quarter turn | 300 ms | `-DCUBE_TURN_MS=0U` |
| From a face into its screen: the rows are there at once, while the cube falls to a point, a ring of squares opens and the screen's name and the grid form | 1.1 s, rows readable in the first frame | `-DCUBE_BURST_MS=0U` for none of it, `-DCUBE_DIVE_FAITHFUL=1` for the original's order |
| Back to the cube | 260 ms | `-DCUBE_BACK_MS=0U` |
| The idle sway | 30 frames a second for a minute after a press | `-DCUBE_SWAY_MS=0U` |

No press waits for a movement: it acts at once and the next frame shows where it led. Nor does reading: the original
brings a screen's rows in only after its squares have flown (faint until about half a second in, whole at 1.1 s), and
birdcube shows them in the first frame, because latency comes first. The original's order stays as a switch, to
compare. The sway waits
for the card as [every look's does](../../docs/FRONTENDS.md#adding-a-look), or with `-DLOOK_ANIMATE_AFTER_APPS`
until applications are ready. The tumble at the start does not wait: it plays from the first frame.

**Not there yet:** the clock, game clips, pictures in rows or behind, the colours of the in-game
menu, smooth accented letters (words that need them use the menu's square letters, and **no other language has been
looked at**).

For the joint start and memory trial (`tools/look/trial.py`), [`trial-variants`](../../tools/birdcube/trial-variants)
adds the look in the original's order, without the tumble, without the burst into a screen, and held still.

## Cost

Counted with qemu (instructions of the whole frame, host). Times on an A53 are estimates from them.

| | |
| --- | --- |
| Early program, gzip -9 | 283 KB. Ours is 212 KB plus a 388 KB wallpaper that a theme start leaves out, so about 320 KB less to load: about 13 ms sooner (estimate, never measured) |
| A whole frame of the cube | 4.6 million instructions, about 3 to 4 ms |
| A frame of a turn | 5.1 million; 60 a second while it turns |
| A frame of the idle sway | 4.5 million; 30 a second, about a tenth of one core. **Battery cost not measured** |
| A frame of a list | 2.1 million |
| The first frames after A on the cube | About 7 million, the cube and the list together (their sum, not counted) |

### Drawn live or from pictures made beforehand

There is no graphics driver that early, so both ways draw on the processor. Live was built. The other was sized by
drawing the same frames to files (360x306, gzip -9):

| | Live | Pictures |
| --- | --- | --- |
| Size | In the program's 283 KB | 34 KB a frame: 6.6 MB for one root's sway, 0.3 MB for one of its turns. About 70 MB for nine roots |
| Work a frame | 4.5 million instructions | A 430 KB copy, plus unpacking unless all of it sits unpacked in memory (85 MB for one root's sway) |

Pictures with the labels in them don't fit, and the labels change with the Home tiles, the language and the card. So
the cube is drawn live.

## Legal

The owner asked for this look on 2026-12-24. Not legal advice. What remains:

* **Look and layout.** A glass cube with a section on each side and a grid of squares behind the sections is
  recognisably Nintendo's menu, and Nintendo acts quickly on lookalikes. This is the largest risk. Our own colours,
  words, icons, letters and nine-root arrangement lower it but do not remove it.
* **Name.** "birdcube" uses neither "GameCube" nor "Nintendo". It has not been searched as a trademark.
* **Patents.** Not searched. Nintendo held patents from that time on menu and game interfaces; none was checked
  against this.
* **Sounds and boot animation.** None of theirs, and nothing that draws their logo.

## Files

| | |
| --- | --- |
| [`launcher/birdcube/`](../../launcher/birdcube) | The look. Without it the menu's programs are byte for byte the same |
| [`tools/birdcube/tour.txt`](../../tools/birdcube/tour.txt) | The film's button presses |

```sh
python3 -B tools/look/demo.py birdcube /tmp/out      # film the real menu on a computer, invented titles
sh tools/look/build.sh birdcube /tmp/cube            # both programs
sh apps/birdcube/build.sh FOLDER                     # the theme's folder; signed where the keys are
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
