# Linnet

A theme for the menu: a journal of pressed flowers. Each root is a page with a coloured tab: its rows
written on the left, its plant pressed, taped and labelled on the right, over a wash of watercolour. Left
and Right turn the page. A linnet is a small finch named for the flax whose seed it eats.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only: the
[frontend check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 (game, Sleep, Shut down, no
wake-ups at rest). It is a [look](../../docs/FRONTENDS.md#adding-a-look): our launcher built with another
way of drawing and moving.

## Buttons

| | |
| --- | --- |
| Left, Right on a page | Turn to the next tab. Each root remembers its row |
| Left, Right in a list of games or songs | The previous or next first letter |
| Up, Down, L1, R1 | The row, and a page of nine |
| A | Open |
| B | Back |

Inside other folders Left also goes back. On a setting Left and Right change the value. Y, X, Start, Menu
and L2, R2 do what they do in the plain menu.

## Plants

| Root | Pressed there | The label says |
| --- | --- | --- |
| Play | Cosmos | by the back fence |
| Listen | Harebell | from the windy path |
| Read | Viola | between two paving stones |
| Watch | Field poppy | lost a petal in the press |
| Create | Oxeye daisy | a whole armful |
| Tools | Queen Anne's lace | roadside, after rain |
| Recent | Forget-me-not | down by the stream |
| Manage | Lavender | still smells of July |
| Quit | Evening primrose | opens at dusk |
| Favorites (a tile) | Blue flax | what the linnet eats |
| Any other tile | Fern | off the shady wall |

## Games

A scraped picture is taped onto the page. **A game without one gets a card with a small sprig**, one of
eight, either way round, with its own colour of tape, chosen by its name. It is the same every time, so a
list with no artwork still looks different on every row. A game in Recent says "opened lately". Nothing
else is read from the card.

## Two things to compare on a handheld

| Build | What differs |
| --- | --- |
| Default | Pages turn (300 ms) once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Pages turn only once applications are ready |
| `-DLN_TURN_MS=0U` | Pages never turn: they change at once |

The first frame of a turn is drawn on the press itself, and the tab has already moved. Nothing moves and
nothing wakes at rest. **The difference in start and game times between these has not been measured.**

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 641 KB (host). Our menu is 217 KB plus its 388 KB wallpaper, which a theme start leaves out: about 36 KB more to load, about 2 ms later (**estimate**) |
| Unpacked | 2.0 MB against our 0.6 MB and the wallpaper |
| Memory | About 4 MB of screen buffers (the page, the page turning away, the empty page), besides the program |
| A press on a page | One screen composed and copied |
| A new root | The empty page is drawn anew first (every pixel once) |
| A turn | About 18 full frames. Battery not measured |

## Files

| | |
| --- | --- |
| [`launcher/linnet/linnet.h`](../../launcher/linnet/linnet.h) | The look and what Left, Right and B mean |
| [`tools/linnet/flowers.py`](../../tools/linnet/flowers.py) | Every plant, petal by petal. No photograph, scan or anyone's art goes in |
| [`tools/linnet/generate-assets.py`](../../tools/linnet/generate-assets.py) | Plants, tape, labels, paper, washes and letters to the header the program is built with. Needs Pillow and numpy |

```sh
python3 -B tools/look/demo.py linnet /tmp/out       # film the real menu on a computer, invented titles
sh tools/look/build.sh linnet /tmp/linnet           # both programs
sh apps/linnet/build.sh FOLDER                      # then pack it, as apps/xmbird/README.md shows
```

The art and code are ours (GPL-2.0-or-later). The letters are Caveat and Lora, SIL Open Font License,
texts in [`tools/linnet/fonts`](../../tools/linnet/fonts). The name has not been searched as a trademark.

**Not there yet:** the colours of the in-game menu (a `look` file), accented letters in the menu's own
translations (those words use the plain menu's letters).

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py)
([how](../../docs/FRONTENDS.md#a-looks-sounds)): dry petal taps, small plucked notes and a page. They play
only with menu sounds on, and none has been heard on a unit.
