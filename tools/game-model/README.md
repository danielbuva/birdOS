# A game's life with everything at once

One model of a game from the menu and back, checked over every order of events with
[Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test
depends on it, and nothing in Blood ships.** It checks a model of the code, not the code.

[life.blood](life.blood): the in-game menu, sleep and presses in a bag, a clip of the last 30 seconds, the films of Last time,
a switch to another game, another player, the menu for kids, a crash, and a power off at any moment.
Saves have [their own model](../save-model/README.md), players' folders too.

## Result, 2026-12-24 (host, on no handheld)

The two faults that others had found by reading are found: a film in another player's folder (before 83577f8a), and the menu
waiting for a recorder that never ends (before c3c44693). As it is now nothing is broken. Every rule left out is found.

Reading the code for the model found five more, fixed in b0b9a32a with tests that fail on the old code:

| Found | How likely |
| --- | --- |
| Lid closed with the in-game menu open: presses still reached it, because it has the buttons alone. Over PSP, DS and ports at once, over RetroArch at the wake. RESTART, LOAD or QUIT were possible | Likely in a bag |
| A clip asked for in RetroArch's in-game menu, then out of the game: the menu waited for the clip, and Select + Start ended it | Likely with clips on |
| A clip in one game and the next in another within seconds: both wrote one file | Rare |
| A clip that was ready only after the game had ended was not in Watch until the next game's end | Likely with clips on |
| ZOOM was in the in-game menu twice, a merge mistake | Always |

Run it like the [others](../power-model/README.md#run-it). A second on four cores.

## Assumed or left out

- One waiting film stands for all, player 2 stands for every child. Network play and songs are not in it.
- Listing a clip is one step. In the code the file `clip/saved` goes to whoever removes it first.
- **Known and left:** `bird-players enter`, after a supervisor that died, may change the folders while a film is being written. The
  film could then land with the other player. It needs a crash in those seconds and an unreadable choice, and no progress is lost.
