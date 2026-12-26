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
| Home, wall | A painted tile for each console, nine to a screen | D-pad: move. A: open. Select: the pages |
| A console, large | One large disc or cartridge with its neighbors, the game's name and details | Left and right: move. Up, down, L1, R1: change console. Select: grid |
| A console, grid | Fifteen to a screen | D-pad: move. L1, R1: change console. Select: list |
| A console, list | Names beside one large disc or cartridge | Up and down: move. L1, R1: change console. Select: large |

A plays and B goes back, as everywhere. Behind a console's games lies the chosen
cover, very soft.

Home is the consoles until the person says otherwise ([Home
style](../../docs/MENU.md#home-style)).

## Motion

A press counts at once; the picture follows in one eased run of 0.36 s, in which
the chosen disc turns upright, a cartridge turns to face the front and a
console's fan opens. Another press starts the run again from where it got to.
Nothing moves at rest, so it costs no battery while waiting.

## Limits

Checked on a computer only (`test-rook.sh`); no build and no handheld yet, and
no frame has been timed on one. A moving frame redraws the whole screen, more
work than the other classic themes. The view and the wall are not kept after a
restart. Collections are lists, not piles of covers, and console names are in
our own lettering until logos with a usable license are in.
