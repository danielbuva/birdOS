# A game's life with everything at once

Models of a game from the menu and back, and of Play > Multiplayer, checked over every order of events with
[Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test
depends on it, and nothing in Blood ships.** It checks a model of the code, not the code.

[life.blood](life.blood): the in-game menu, sleep and presses in a bag, a clip of the last 30 seconds, the films of Last time,
a switch to another game, another player, the menu for kids, a crash, and a power off at any moment.
Saves have [their own model](../save-model/README.md), players' folders too.

[relay.blood](relay.blood): two games over the Bluetooth relay, which may hang up and connect again while messages are on the way.
[join.blood](join.blood): joining over Bluetooth until the games meet, with a lost link, a lid, leaving, and another pair nearby.
[linked.blood](linked.blood): what a linked game starts from, and what is left after it, a power cut or a supervisor that died.
[window.blood](window.blood): [the video window](#the-video-window) over a game, whose player may crash and whose lid may close.
[ready.blood](ready.blood): [the in-game menu that is drawn before the release](#the-menu-that-is-drawn-before-the-release).
[behind.blood](behind.blood): [the menu back at once](#the-menu-back-while-the-game-closes) while the game still closes, with one action that waits. On for PSP games from build 24, off for ports and RetroArch.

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

For Play > Multiplayer, never tried on a radio with a game, five more, fixed with tests:

| Found | How likely |
| --- | --- |
| Link cable over Bluetooth: after a silence of two seconds the core connects again, and bytes of the old connection reached the new one. Every later byte came one place late, in a trade too. The first fix let the same through when the game connected twice in a row; the model found that | A radio pause at the wrong moment |
| A power cut in a linked game left the resume point aside, and the next link threw it away. For a game without a battery save it is the only copy | An empty battery is enough |
| A link right after a game started from the save before that one, and the writer then wrote over what the link saved | Only with a slow or full card |
| With several players, that resume point could reach the one who was chosen after the power cut, and their next link threw away the only copy (found by the thread that owns the supervisor, then in the model) | A power cut in a link, then another player |
| A guest's session of a supervisor that died switched the saves off for that game, played alone | Rare |
| A resume point that could not go back at the start (a second cut, a card that refused) was thrown away by the next link. A cut while it moved could lose it on exFAT | Two faults at once, or a cut within a moment |

The linked game model now covers 16,607 states, including an unreadable save and a missing, damaged or misplaced record.
It tracks whether each player has an unresolved folder. The actual names, numbered folders and recovery after a failed
comparison are checked by `test-netplay.py`. The model treats a folder left for manual recovery as kept. It does not
decide which bytes a card will retain after it loses power.

For joining over Bluetooth, five more. Four are shown by the tests with the real program, the first also with BlueZ on two
emulated adapters. No handheld has tried them:

| Found | How likely |
| --- | --- |
| A guest that left or was lost before the game: the host went on saying linked, and nobody could join until it started over | Whenever somebody presses B or starts the wrong game |
| A guest whose link was gone waited 2 minutes for the other game | The same |
| Two pairs in one room: the other pair's host said no, so the right code was called wrong | Always, if that host was heard first |
| A relay that could not listen left the screen waiting for 2 minutes | Rare |
| B while Bluetooth was coming on killed the relay before it could hide the radio, so others went on finding it (by reading) | Rare |

Run it like the [others](../power-model/README.md#run-it). A second on four cores.

## The menu back while the game closes

The model came before the code. What was [built](../../docs/RETURN_PATH.md#the-menu-first) for ports, PSP games and RetroArch is its narrower half (`one_file`, 24,340 states): one game
closes at a time, and whatever would leave the menu waits for its file. While the writer then still has its position, games start, also the same one, which goes on
from the copy in memory ([save model](../save-model/README.md)). Everything else waits for the writer too. From RetroArch the panel is taken first (30,996 states). In the wider design the next game can be left while an earlier one still saves, the
lid can close, the battery can run out, the card can refuse a save and the supervisor can start again, all at any moment. With these
rules nothing is lost and nothing waits for ever (95,572 states). Each one left out is found:

| Rule | Without it |
| --- | --- |
| The same game waits until its save is on the card, not only until its programs are gone | It starts from the save before |
| Another game waits while the closing one has the memory, the graphics chip or the panel | Two at once |
| Off, sleep, update, another player and deleting look at **every** game that was left | Leave game 1, play game 2 and leave it, delete game 1: its save was still on the way |
| Before the last limit, force only for a game that neither writes nor uses the processor | A game that still computes its save is killed. "It doesn't write" is not enough |
| After the last limit, force whatever it does | A port that writes its log for ever keeps the handheld on |
| A refused save drops what waits, and its message comes first | The message is never seen |
| But a power off by an empty battery or after 15 minutes asleep goes on, after what is in memory was copied to the card | It stays on in the bag until the battery is empty |
| A closed lid freezes neither the closing game nor its writer | What waits, waits for ever |
| A supervisor that starts again looks for games that still close and for their saves | It switches off or starts the same game over them |
| Whoever needs the game gone takes over when the program that closes it died | A port that hangs is never ended, and what waits, waits for ever |
| The game that was left has no buttons before the menu shows, and a port that drives the panel itself keeps the menu waiting, unless the panel is taken from it | It hears the menu's presses, or both draw |

Read, not modeled: if the kernel refuses the menu's picture, RetroArch gets the display back and the menu is unseen until it has ended.

Assumed: a game that works ends before the last limit, the owner alone starts what waits, and at most two games are left at once.

## The video window

[Picture in picture](../../docs/PIP.md), 108 states. Reading its code for the model found six faults, repaired with tests that fail on
the old code, except the last, which only the model shows. It is in no build yet.

| Found, 2026-12-26 | How likely |
| --- | --- |
| A video that could not be played, or a player that crashed, left the game without sound | A broken file is enough |
| A player that crashed while it had the buttons: the game stood still until Select + Start | Rare |
| Presses in a bag reached the window at the wake and could close it | Likely, if the lid closes while it has the buttons |
| With many of them, a button counted as held for good and the game never got the buttons back | The same, less often |
| An in-game menu that could not open left the video standing still | Rare |
| Closed and opened again while the first still saved its place: a video that nobody could see or close | A second or less |

In `window.blood`, `Focus` starts once the window has the buttons. On the
RG35XX SP this waits for a held direction, including one sent as a stick,
to return to neutral. `Back` includes a tap of M. The
[button model](../menu-button-model/README.md) follows M + X and the
remembered D-pad choice while the window keeps focus.

The model also checks the time between closing the lid and entering standby. A closed lid stops the stick and
blocks button presses immediately. If the power button starts standby while the stick is held, the next movement
step stops it even without another input report. The model assumes standby lasts at least one movement step.

## The menu that is drawn before the release

RetroArch draws the in-game menu while Menu is still down, and a thread shows it when Menu is let go ([GAME_MENU](../../docs/GAME_MENU.md#ready-before-the-release)).
Three presses in a row, with the menu's program slow, gone by itself or its picture refused, in every order (5,835 states). No fault: the menu is on the panel and has the buttons only
after a tap or Menu + Y, every tap opens it, and nothing stays behind. Each rule left out is found:

| Rule | Without it |
| --- | --- |
| Another button, or too long a hold, says "no" | The prepared menu stays in memory |
| The thread waits for the release and for the drawing | A menu nobody asked for, or an empty one |
| The main loop ends the thread before it opens the menu | Both show it at once |
| It passes the release on if the thread didn't hear of it | A menu that takes no button |
| It drops what was prepared when it doesn't open the menu | The same as the first |

Only read: a button program that starts again between press and release leaves the prepared menu, unseen, until the next press of Menu.

## Assumed or left out

- One waiting film stands for all, player 2 stands for every child. Songs are not in it.
- The model knows which player is active and whether the menu is locked.
  In the program, a failed lock lookup stops a change of player. If the
  choice was renamed and the directory failed to sync, the program reads
  the choice back before it can drop a Kids lock. See [Players](../../docs/PLAYERS.md).
- Listing a clip is one step. In the code the file `clip/saved` goes to whoever removes it first.
- The relay: three connections of the guest's game, two messages on the air each way. Wi-Fi has a stream of its own for
  each connection and needs none of this. RetroArch's own netplay is taken as it is: its guest never opens its save.
- Joining: another try of the host has a new code in the code, not in the model. A headset or a pad at the same time was only read:
  it shares the radio, and if Bluetooth was off before, it is dropped when the session ends.
- A trade cut in the middle is the game's own matter, as with a real cable. The copy from before the link stays.
- **Known and left:** `bird-players enter`, after a supervisor that died, may change the folders while a film is being written. The
  film could then land with the other player. It needs a crash in those seconds and an unreadable choice, and no progress is lost.
