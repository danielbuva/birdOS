# Harrier

A games-first frontend of the classic kind (working name). Asked for on 2026-12-26.

| Where | What is there | Buttons |
| --- | --- | --- |
| Home | A carousel of consoles, each with its count, and the rest of the menu in a small dock | Left and right: turn it. Down: the dock. Up: back. A: open |
| A console, list | Its games beside box art, maker, year, genre and players | Up and down, L1 and R1: move. Left and right: the next console. Select: large. A: play. B: back to the carousel |
| A console, large | One cover as large as it goes, the games before and after it named at the sides | Left and right: move. L1 and R1: the next console. Select: list |
| Anywhere else | Plain rows | As in the menu |

The view stays after a game and a restart (`Bird/state/view-harrier`). A game's
own page is on its [Start page](../../docs/MENU.md#a-games-page) (Start, then X), because
Select changes the view here.

## Themes

One layout, three themes, chosen at Settings > Appearance > Theme: Night (the
first), Paper, a light one, and Deep Sea. The screen changes at once, with no
restart. The choice is a digit on the card (`Bird/state/theme-choice-harrier`),
and `themes.py home` puts it into the start so that a cold start draws it from
the first frame (`launcher/bird-look-theme.h`).
[Osprey](../osprey/README.md) has the same three.

Home is the consoles until the person says otherwise: Settings > Appearance > Home
still offers Everything and Games, and tiles they moved stay as they are
(`LOOK_HOME_DEFAULT`). Home holds 18 tiles, so a card with more than eleven
consoles shows the rest under Play in the dock; left and right in a game list
reach all of them.

The console drawings are our own plain shapes. No code, art or names from any
other frontend. Checked on a computer only (`test-harrier.sh`); no build and no
handheld yet.
