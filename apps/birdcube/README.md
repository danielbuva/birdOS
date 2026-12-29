# birdcube

A glass cube on black turns a quarter at a time. Its motion takes inspiration from
the GameCube system menu. The words and drawings belong to this menu. The large
letters on the inner pages use its dot alphabet. The other lettering uses the
[Inter](../../tools/wheelbird/Inter-OFL.txt) masks from wheelbird and the extra
characters each language supplies.

## Buttons

| On the cube | |
| --- | --- |
| Left, Right, Up, Down | A quarter turn to the next [Home tile](../../docs/MENU.md#tiles) that way |
| A | Into the root that faces you |
| B | From another face, back to the first Home tile |

The tiles stand three across in Home order. Each row and column wraps. With
three or more tiles, the first face names its four neighbors and the A prompt
names the first tile. The other faces each carry a moving figure made of little
blocks. Listen carries a turning disc and Read has two glass pages.
Settings can show the current battery percentage and menu language.
Recent shows local date and time when the clock is enabled. It reads the Clock
app's settings once, on a visit after applications are ready, and keeps time
during the sway. No timer wakes the resting cube.

A tile alone in its row (Quit, on a card with seven tiles) has nothing beside it, so there Left and Right go to the
tile before and after it in Home's order.

A name or setting lights up in blocks above the grid. Left and Right change a
value between the two chevrons. B goes up a level and from the first page of
a root back to the cube. Tapping Menu opens a glass panel over the screen.
Its button hints take the place of the ones below the cube.

### Systems and games

The left bank shows up to 16 systems. The right bank previews the first 16
games on the highlighted system. A opens the system. Left and Right step
through the items in order. Up and Down move a row. The shoulder buttons
keep the menu's page and letter jumps.

A list of up to 16 items leaves room for the selected game's cover, or names
when there is no cover. Longer lists use both banks for games. When a bank
opens, dim copies of the blocks mark their places until the ring forms. The
banner shows the selection immediately, even while the blocks are moving.
Recent, Favorites and the contents of a collection use the same controls.

The small consoles are drawn from 33 of Nightjar's own models, covering 62
folders. The [generator](../../tools/birdcube/generate-inserts.py) renders a
44-pixel picture per shape in a shared palette. The theme builds with the
finished pictures. The models never need to be on the handheld.

The optional [Scraper](../../docs/SCRAPER.md) supplies the player's pictures
and details. While the cursor moves, the menu can use initials. Once it
rests for 120 ms and applications are ready, a service step reads the selected
cover and details or one small cover. Turning pictures off keeps the initials.

## What moves, and for how long

| | Length | Build switch to compare |
| --- | --- | --- |
| The cube tumbles in at the start, under a live menu | 1.1 s | `-DCUBE_INTRO_MS=0U` |
| A quarter turn | 367 ms | `-DCUBE_TURN_MS=0U` |
| The face fades in place as the grid and name form | 1.1 s, rows readable in the first frame | `-DCUBE_BURST_MS=0U` for none of it, `-DCUBE_DIVE_FAITHFUL=1` for the original's order |
| Back to the cube | 184 ms | `-DCUBE_BACK_MS=0U` |
| The idle sway | 30 frames a second for a minute after a press | `-DCUBE_SWAY_MS=0U` |

A press acts even in mid-turn. The rows appear on the first frame after A.
The comparison switch lets the letters finish moving first. The sway
[waits for the card](../../docs/FRONTENDS.md#adding-a-look), or with
`-DLOOK_ANIMATE_AFTER_APPS` until applications are ready. The opening tumble
starts on the first frame.

For the joint start and memory trial (`tools/look/trial.py`), [`trial-variants`](../../tools/birdcube/trial-variants)
adds the look in the original's order, without the tumble, without the burst into a screen, and held still.

## Cost

With clang 22 on macOS, the early program is 226,630 bytes at gzip -9,
up from 220,253 before the wider bevels and solid blocks. The large words
sit inside the front pane. Each little block turns with its figure and
shows up to three lit sides. On the outline, circular arcs meet the two
projected edges at a tangent. Light on the front lip and color on the back
pane move by different amounts as the cube turns.

The counts below are from before that change (71e44a796), using the
film runner under QEMU on a computer.
They include drawing and copying the frame. They measure AArch64 instructions.
Handheld timing and battery use still need measurement.

| Sample | Cost |
| --- | --- |
| Early program built with clang, gzip -9 on Linux | 212 KB |
| From starting the launcher to its first wait | 1.32 million instructions |
| First face, full redraw | 4.53 million instructions |
| Listen, full redraw | 4.45 million |
| Mid-turn | 3.67 million |
| Idle sway | 4.27 million |
| Play | 1.20 million |
| A on Home, from the press to the next wait | 5.07 million |
| Early in the transition to Play | 1.86 million |
| The blocks flying out into Systems | 2.57 million |
| Systems with a bank of game covers | 1.99 million |
| Game grid with a large cover | 2.63 million |

The launcher projects eight corners and shades the glass on the CPU. It samples
light at 16-pixel intervals, then fills the panes between those points. Each
bevel uses a table of 65 light levels. Each wall reflects light between
the near and far edges. The words on the cube use filtered
texture samples. They change with the card, language and Home order. For
the short dissolve the menu draws the glass without its labels. It borrows the quick panel's buffer until the
panel needs it again or the dissolve finishes.

## Legal

The design is intentionally reminiscent of a familiar console interface.
That resemblance remains a point to review before distribution. The package
uses original drawings, software and computed effects, plus the Inter font
under the SIL Open Font License. It includes no console firmware, artwork,
logo, recording or music. The name and patent questions have not been checked.

## Files

| | |
| --- | --- |
| [`launcher/birdcube/`](../../launcher/birdcube) | The look. Without it the menu's programs are byte for byte the same |
| [`tools/birdcube/tour.txt`](../../tools/birdcube/tour.txt) | The film's button presses |
| [`tools/birdcube/test-menu.c`](../../tools/birdcube/test-menu.c) | Checks the turns, movement through short rows, clock readiness, the idle timer, the first frame after A and the rounded outline and its highlight |

```sh
python3 -B tools/look/demo.py birdcube /tmp/out      # film the real menu on a computer, invented titles
sh tools/look/build.sh birdcube /tmp/cube            # both programs
sh apps/birdcube/build.sh FOLDER                     # the theme's folder; signed where the keys are
```

## Sounds

Each press makes a short glass sound. On a turn the first tap gives way to a
low sweep with a second reflection as the new face comes into view. The six
[computed effects](../../tools/look/sounds.py) take 123,552 bytes of samples.
They play only with [menu sounds](../../docs/FRONTENDS.md#a-looks-sounds)
on. They still need a listening test on the handheld.
