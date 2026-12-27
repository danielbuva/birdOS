# Duckling: a menu for ages 2 to 4

A [look](../../docs/FRONTENDS.md#adding-a-look) for a child who cannot read. One big friend stands on a cushion by a pond.
Left and Right go to the next one, A opens it, Menu shows a present that A opens on a random favorite, and every other button makes it hop. A duckling keeps the child company.

**State: in the source, on no unit, in no build.** Seen on a computer and in the emulated handheld only.

## For the grown-up

1. Choose it under **Settings > Appearance > Themes**. Unlocked, the menu looks and works as before: that is your side of it.
2. Press **Y** on the games, music, books or films the child may have. That makes them favorites.
3. Turn **Settings > Screen & sound > Menu sound** to Clicks if you want it to make sounds. It is off on a new card.
4. **Hold L1, L2, R1 and R2 and press Select.** Now it is the child's. The same buttons give you the menu back.

It is the menu's own [lock](../../docs/MENU.md#locking-the-menu), with no second one: Kids or Kiosk, the child sees the
same pond with the favorites. The lock's unlock code works too, and is asked for on top of the pond.

## What the child can do

| Button | What happens |
| --- | --- |
| Left, Up, L1, L2 | The friend before |
| Right, Down, R1, R2 | The next friend |
| X | Some other friend |
| A | The friend glows, and the game, music, book or film starts. A system or an album opens |
| B | Back out of a system or an album. On the child's own list, a hop |
| Y, Start, Menu, Select | A hop and a peep |

Nothing under Settings opens, nothing is added, removed or changed, and there is no Quit. The list goes round, so there is no
end to get stuck at. While something is still loading, every button just hops, so pressing A again does not cancel it.
The power button sleeps and wakes as always.

**What this does not cover.** Inside a game the child has the game. A grown-up leaves it as usual. RetroArch's, the PSP's
and the DS's own menus are closed by the lock only once a build carries that part, and ports' menus are not
([Locking the menu](../../docs/MENU.md#locking-the-menu)).

## Friends instead of names

Ten friends: frog, fish, turtle, snail, owl, bee, whale, hedgehog, crab and ladybird. Which one stands for a thing follows
from its name, so a child can learn that the whale is the music. In a list of ten or fewer each has its own. A game without
artwork is therefore as recognizable as one with it. A game with a [picture](../../docs/SCRAPER.md) shows the picture, with
its friend in the corner. A music note, a book or a play sign marks what is not a game, and two cushions behind mark a place
with more inside. The name is written below, small, for the grown-up.

## Why it works this way

What was found about children this age, and what follows from it here. Looked up on 2026-12-24.

| Found | Source | Here |
| --- | --- | --- |
| Three-year-olds (40 of them) using a Nintendo pad: the youngest found it slightly easier when any button moved the cursor on than when each direction did its own thing. Older ones did better with directions | [This button makes you go up](https://www.sciencedirect.com/science/article/abs/pii/0003687092903712), Applied Ergonomics, 1992 | No button is wrong. Every direction moves, every other one answers |
| Children of 17 to 35 months with a joystick reached the target they meant poorly, often pushing forward first, and got better with age | [Forward first](https://pmc.ncbi.nlm.nih.gov/articles/PMC11658599/), PLOS ONE, 2024 | One row that goes round. No grid, no aiming. Up moves too |
| Under 5, designs should not need two hands working together or a quick action in answer to something on screen. Targets should be large | [Nielsen Norman Group](https://www.nngroup.com/articles/children-ux-physical-development/) | One press, one thing. Nothing is timed. The friend is 260 pixels wide, about 25 mm |
| Under 3, only an adult showing how reliably worked. Spoken and drawn prompts came into use around 3 to 3.5, and changes on the screen itself did not work as prompts at any age | [Touchscreen prompts for preschoolers](http://faculty.washington.edu/alexisr/TouchscreenPrompts.pdf), 2015 | No instructions for the child. A grown-up shows it once. Finding out by pressing is safe |

The last study is about touch screens, not buttons.

## Calm

Soft colors on a light ground. Nothing moves unless a button was pressed, and it stops within a fifth of a second. No
flashing. The sounds are short round notes with a soft start and a small peep, all quiet, made from numbers in
[`tools/look/sounds.py`](../../tools/look/sounds.py).

## Art

The pond, the duckling and the ten friends are ovals, triangles and rounded boxes written out in
[`duckling.h`](../../launcher/duckling/duckling.h) and drawn on the handheld. They are our own, GPL-2.0-or-later, and copy
no children's brand. There are no picture or font files.

## Cost

Computer figures. No time has been measured on a handheld.

| | |
| --- | --- |
| Early program against ours | 12.7 KB larger, 6.9 KB packed: about 0.3 ms later at the start (estimate) |
| Drawing one whole frame | About 3 million instructions (x86, valgrind), plus copying 1.4 MB to the screen |
| Memory while it draws | Two screens, 2.8 MB. Not touched while unlocked |
| At rest | No wake-ups (emulated handheld) |
| Unlocked | The plain menu's own drawing and buttons |

**Animation from the start, or only once applications are ready** (`-DLOOK_ANIMATE_AFTER_APPS`, the owner's question): the
difference is only between the menu and applications ready, where the second jumps to the next friend without the slide
and hop. Its program is 288 bytes larger. Which starts sooner needs the handheld.

**Two things it does differently from the plain menu.** While locked, a cold start shows the pond until the card has said
so, about 0.3 s on A (estimate). Unlocked, a cold start shows the pond for the same time and then the menu, unless a button
is pressed first: then the menu comes at once and takes the press. A game's picture comes a moment after its friend, as the
plain menu's does.

## Build, film, check

```sh
sh apps/duckling/build.sh /tmp/duckling                 # the package's folder
python3 -B tools/look/demo.py duckling /tmp/out         # film tools/duckling/tour.txt, locked
sh kernel/rocknix/tests/test-duckling.sh
sh tools/look/build.sh duckling /tmp/g -DLOOK_GUEST     # then tools/frontend/check.py with plans uaa=22 uaua=11
```

**Owed:** the start times and drawing cost on a handheld (in the themes' joint trial), a look at the colors and sounds on
the panel and speaker, and a real child with a grown-up beside them.
