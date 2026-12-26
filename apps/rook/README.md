# Rook

A games-first theme where each console has its own page, its games are discs
and cartridges, and the view changes inside the theme. It takes the idea of the
flow from [RetroHrai!](https://retrohrai.app); the drawings, shapes and code are
our own, and the pictures are the ones on the person's card. It is drawn by
[harrier](../harrier/README.md)'s program with `CLASSIC 3`, its screens in
[rook.h](../../launcher/rook/rook.h). The name is a working name.

| Where | What is there | Buttons |
| --- | --- | --- |
| Home | A page for each console: name, count and a fan of its discs or cartridges | Left, right, L1, R1: change console. Down: the dock. A: open. Select: the wall |
| Home, wall | A square painted tile for each console, four across, the next row half in sight | D-pad: move. A: open. Select: the pages |
| A console, large | One large disc or cartridge with its neighbors, the game's name and details | Left and right: move. Up, down, L1, R1: change console. Select: grid |
| A console, grid | Fifteen to a screen | D-pad: move. L1, R1: change console. Select: list |
| A console, list | Names beside one large disc or cartridge | Up and down: move. L1, R1: change console. Select: large |

A plays and B goes back, as everywhere. Behind a console's games lies the game's
screenshot when the card has one, otherwise the chosen cover, very soft.
Collections are piles of box covers with their name and count. Other lists are
rounded rows, the chosen game drawn large beside them.

The painted tiles and page backgrounds are nine small countries of our own, in
square pixels ([polish.h](../../launcher/kit/polish.h), with the smooth boxes,
shadows and pills other looks can use).

Home is the consoles until the person says otherwise ([Home
style](../../docs/MENU.md#home-style)).

## Themes

One layout, three themes: the same screens, buttons and movement, another
ground and accent, chosen at Settings > Appearance > Theme. The screen changes at
once and the choice stays ([harrier's words](../harrier/README.md#themes)). The
view chosen with Select stays too.

| Theme | Behind a console's page, its tile and its games |
| --- | --- |
| Countries (the first) | The painted country; behind games, the screenshot or a soft cover |
| Studio | Near black with a lamp in the console's color, a pale accent |
| Poster | The console's flat color with a great ring, a yellow accent |

Where a card has screenshots they lie behind the games in every theme. Studio and
Poster have been seen only in films made on a computer.

## Motion

A press counts at once; the picture follows in one eased run of 0.36 s, in which
the chosen disc turns upright, a cartridge turns to face the front, a console's
fan opens and the wall scrolls. Another press starts the run again from where it
got to. After 0.9 s without a press, a chosen disc turns, once in six seconds,
at 30 frames a second, until a press or the menu dims. That costs battery while
it turns; a cartridge never turns by itself.

## Limits

Checked on a computer only (`test-rook.sh`); no build and no handheld yet, and
no frame has been timed on one. A moving frame redraws the whole screen, more
work than the other classic themes. The view and the wall are not kept after a
restart. Console names are in our own lettering until logos with a usable
license are in. A game without a cover gets a printed label in the console's
color.
