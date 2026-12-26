# Dipper

A theme for the menu in which the screen's border is one body of liquid. The nine Home tiles are swellings of it,
three down the left, three along the foot and three up the right. The chosen one swells further; A stretches it into
the panel that holds the list, and B lets it sink back into its tile. Named after the bird that walks under water.

The idea of panels that grow out of the screen's border comes from
[Caelestia](https://github.com/caelestia-dots/shell) (GPL-3.0). No code, art or wallpaper of theirs is used: the
shapes, colours, the bird and the background are our own, the icons are xmbird's (ours), and the letters are
M PLUS 1p (SIL OFL).

State: in the source, **on no unit**. Host runs only; the emulated handheld's
[menu check](../../docs/FRONTENDS.md#adding-one) has not been run.

## Buttons

| At the top | |
| --- | --- |
| Left, Right | The tile before or after in Home's order, round from the last to the first |
| Up, Down | The next tile along the border, the way the eye sees it |
| Left stick | The tile the stick points at; let go and it stays chosen |
| A | Into the chosen tile |

The tiles keep Home's order, walked once round: 1 to 3 down the left, 4 to 6 along the foot, 7 to 9 up the right. A
card with fewer tiles (Create and Tools show only once they hold an app) leaves the upper right empty, and the walk
goes round past it. The middle of the screen names the chosen root and the first rows inside it.

The stick counts from half way out, and between two tiles the one already chosen stays. It works only at the top,
and does not light a dimmed screen. Which way is up is the usual convention and **has not been checked on a unit**.

Inside a root the buttons do what they do in the plain menu. The panel comes from the edge its tile is on (from the
foot for Search and for a root without a tile), and the other side shows the game's picture or the root's sign.

## What moves

| | |
| --- | --- |
| A step to the next tile | The old one sinks to its small size and the next swells |
| A on a tile, B back | The swelling stretches into the panel and draws back |
| Further into a root | The panel draws in 34 pixels and fills out again |

Each takes 210 ms (`-DDIPPER_MS=...U`, 0 for none). The side that reaches outward leads and goes a little past. A
press acts at once: the first frame already shows it, rows and names stand in their final places, and a new press
starts the next movement from wherever the liquid is. Nothing moves by itself, so a still menu has no wake-ups.

Nothing moves before the card is open. Built with `-DLOOK_ANIMATE_AFTER_APPS` nothing moves before applications are
ready either; a press in between changes the screen without the movement. With nobody pressing, the two builds draw
the same frames (estimate: no difference in start times; neither has been measured).

Its menu sounds are water drops and swells, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) and heard
only with menu sounds on.

## Cost

Counted with qemu (instructions of one frame, host). Times on an A53 are estimates from them.

| | |
| --- | --- |
| Early program, gzip -9 | 301 KB, about as xmbird's. No wallpaper is read |
| A whole frame | 9.1 million instructions, about 6 to 8 ms |
| A step from tile to tile (its rectangle) | 5.3 million, about 4 ms |
| Memory | One buffer of the screen, 1.4 MB, and the letters and icons |

The shapes are rounded boxes, joined by a smooth union of their distances. That is read once for each 8x8 block;
only blocks by the surface go finer, every fourth pixel with straight lines between. Reading it at every pixel cost
25 million instructions a frame. A frame redraws one rectangle: the shapes that moved, or the panel.
`-DDIPPER_WHOLE` draws every frame whole, and [the test](../../kernel/rocknix/tests/test-dipper.sh) checks that
both give the same film.

**Not there yet:** the clock, game clips, pictures in rows or behind, the colours of the in-game
menu, smooth accented letters (words that need them use the menu's square letters, and **no other language has been
looked at**).

## Files

```sh
python3 -B tools/look/demo.py dipper /tmp/out      # film the real menu on a computer, invented titles
sh tools/look/build.sh dipper /tmp/dipper          # both programs
sh apps/dipper/build.sh FOLDER                     # the theme's folder
```

`launcher/dipper/` is the look, `tools/dipper/` the film's presses and the extra build for the joint start trial.
