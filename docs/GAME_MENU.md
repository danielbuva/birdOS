# The menu inside a game

Decided 2026-12-24: Menu opens one birdOS menu in every game instead of the emulator's own. It offers
everything the emulator's menu had, and what birdOS adds: song, guide, notes, the last 30 seconds.

**State: written for RetroArch, PSP, DS and ports. RetroArch's half ran on C with build 20 (2026-12-25, below).
[The others](#psp-ds-and-ports) had only host tests. On for 21, with no switch.** Off in 20, where it works only while
`/run/bird/game-menu` exists (one start). To take it out again, revert the commit that removed that file.

## Buttons in a game

| | |
| --- | --- |
| Menu, tapped alone (at most half a second) | The menu, and out of it again |
| Menu, tapped twice | Off: the [switcher](GAME_SWITCH.md#a-double-tap) to the games played before |
| Menu + Y | The game's [guide](../apps/guide/README.md), and back to the game |
| Menu + B | Keeps the last 30 seconds, while they are recorded. Needs no menu |
| Menu + R3, Menu + L3, Menu + D-pad | [Zoom](ZOOM.md) in, out, and moves the zoomed picture |
| Menu + X | [The D-pad as the left stick](DPAD_STICK.md), and back. Up to build 26 it opens RetroArch's own menu as well |
| Menu + R2 | Fast forward, and back to normal speed. Also a row in the menu, from build 24 |
| Menu + R1, Menu + L1 | Save and load a state |
| Menu + Select, Start, volume, L2, A | As before: other game, quit, brightness, rewind, pause |
| Menu + A with a video window open | Gives the buttons to the [video](PIP.md) and back |

**R2, R1 and L1 are the same in PSP and DS games from build 24.** Until then:

- **PSP:** fast forward was on a keyboard's key only. R2 alone saved a state and L2 alone loaded one, both without asking, because
  ROCKNIX's settings for this handheld say so. They move to Menu + R1 and Menu + L1, and R2 and L2 alone do nothing. Only a card that
  still has those three as they came is changed: buttons picked in PPSSPP stay. PPSSPP also passed over the first press of L2 or R2
  in each session.
- **DS:** DraStic came without a button for any of the three. Its own list of buttons gets three that no pad has, and
  the library beside it presses them. Buttons picked in DraStic stay, and are what gets pressed then. DSperate has all three by itself
  ([birdos.ini](../tools/dsperate/birdos.ini)).
- **Ports** have none of the three. RetroArch's and the small player's can be [changed](../apps/shortcuts/README.md), these can't.

**Menu comes first.** A button that is already held when Menu is pressed belongs to the game: it saves, loads, speeds up, pauses or ends
nothing until it is let go and pressed again with Menu held. The same for a hotkey button that somebody moved elsewhere, for a second pad, and for a keyboard's.
RetroArch and PPSSPP both take the two in any order. On C with build 23, a tap of Menu with L1 held in play loaded the old state over what
had just been played, 3 of 3 times, and with R1 held it saved over the state, 3 of 3. That was so in every build up to 23. In both
emulators from build 24 ([bird-input.patch](../tools/system/bird-input.patch), [psp-menu.patch](../tools/system/psp-menu.patch)).
Two buttons pressed within one frame count as pressed together.

While the menu is open, Menu closes it on its press. Volume then still means brightness, and Select + Start still
ends the game: both repaired after the first round on C, in no build yet (20 changes the volume, and only closes the menu).

What is pressed in the moment the menu closes goes to the game. The menu still has the buttons alone then, so nobody
else heard of it, and Select + Start was lost in 4 of 7 tries at 0 ms (C, build 21), never from 2 ms on. Now the menu asks
the kernel what is down before it lets go, and says what it was not told of once more. Host test only, in no build yet.

A game that ends while the menu is open, by Quit, Select + Start or a power off, isn't seen or heard again. Before,
RetroArch took the menu away and started the sound first, then ended: the game's picture for a refresh or two, and with Quit
about 30 ms of play, since the menu's own Select and Start need that long to come back as a request. Now the menu says
"quit" before it presses them, the sound stays off, and the menu stays on the panel until the launcher's picture is under it.
If no request comes within half a second, the game goes on as before. The [small player](../apps/player/README.md) does the same.
Host test only, in no build yet. On a unit: Quit in a Game Boy and a PlayStation game, filmed or by the panel's planes, and the save after it.

Menu + Y showed RetroArch's speed before. With this menu that has a row of its own. Up to build 26 the handheld's own buttons still did both:
RetroArch binds them without reading a file, and only files went by our rules for hotkeys (`bird_pad_bound` in [bird-session.h](../tools/system/bird-session.h)).

## Power mode

POWER MODE, in every game: Balanced, Performance, or Saver where Saver does something (the light cores of RetroArch).
Left, right or A changes it, for this game from now on: the processor at once, the graphics as the game goes on. What the modes do: [gaming stack](GAMING_STACK.md#modes).
The row is the menu program's own, so no emulator was changed for it; the program that starts a game says in
`BIRD_PERF_CHOICE` which mode was chosen for it. Host tests only, on no handheld yet.

## How it works

1. `bird-fixed-controls` is woken by every press of Menu already. It asks
   the kernel for all buttons then, until Menu is let go. It tells whoever shows the game (`/run/bird/osd-target`).
2. That program, the **host**, finishes its picture, stops the sound and waits. RetroArch does this in its main loop
   between two frames ([`bird-menu.h`](../tools/system/bird-menu.h)). A save that is being written goes on.
3. It starts **`/usr/bin/bird-game-menu`** ([`apps/game-menu`](../apps/game-menu/game-menu.c)) and lends it a
   720 x 480 picture and a socket. The picture is a display plane above the game
   ([`bird-menu-plane.h`](../tools/system/bird-menu-plane.h)), so the GPU draws nothing and the game stays visible around the menu.
4. The host sends its rows as text, the menu answers what was picked, ends, and the host does it.
   [`game-menu.h`](../apps/game-menu/game-menu.h) is the whole contract and the host's half of the code.

| Why so | |
| --- | --- |
| A program of its own | Closed, it costs no memory and no time: RetroArch compares one number a frame. A crash in it can't take the game along |
| One menu for all hosts | Guide, notes, clip, lock, look and quitting are written once |
| It holds the buttons | From the moment none is pressed no other program sees them, so nothing leaks into the game. If the menu hangs the kernel ends it after 10 s and the buttons are back |
| Quit is Select + Start | The menu presses them for the person. There is one way out of a game and one owner of its saves |

| When | What happens |
| --- | --- |
| No free plane, or the menu can't start | RetroArch's own menu opens |
| Playing [together](NETPLAY.md) | RetroArch's own menu, because the game can't stop for one of two |
| Power off, Select + Start or a killed menu while it is open | The game saves and ends, or goes on (tested) |
| A list of [translations and hacks](PATCHES.md) is on the card | A `PATCHES` row. Not while locked |
| [Locked](MENU.md#locking-the-menu) | Only continue, states, song, guide, notes, clip and quit |
| A TV | The menu at its usual size in the middle |

**All settings** opens RetroArch's quick menu, so every option of every core is there and none can go
stale in a copy. B on its first page (or on RetroArch's main page) comes back to our menu, on the same row.
PSP and DS open their emulator's own menu, and B there still goes back to the game. Drawing its entries in our look is possible later, from RetroArch's own list.

**Asleep, a press does nothing.** Standby takes the buttons from everybody, but it can't take them from this menu,
which has them alone. So the kit drops what arrives while `/run/bird/standby.state` exists.

## Going back

Written 2026-12-28, in no build yet. [What is kept on the card](DATA_V1.md#what-a-game-keeps-to-go-back-to) and when.

- **Undo load** is there after a load, as before, and now also after the game was left or the handheld was off. Then it says how long ago that was
  and asks for A twice, because it is no longer the last thing somebody did. Using it can itself be undone.
- **In-game saves**, "2 of 5" and when it was written: left and right choose, A twice starts the game again from that save, and Undo load
  goes back. Hidden until it was tried on a handheld: it shows while `Bird/dev/in-game-saves` exists. The copies are kept without it.
- **Last position**, only after a [start at the title screen](MENU.md#where-a-game-starts).
- While the menu is locked, Undo load and Last position stay. In-game saves doesn't.

## Music

While something [plays on](MUSIC.md) the menu adds pause or play, next, its volume and what it does in games
(quieter, as loud, or pause). While locked the last of these is left out.

## Adding a row

* **In every game:** `own_rows()` in `game-menu.c`, and what A does beside `"guide"` and `"clip"` there.
* **Something RetroArch does:** a `menu_row()` in `bird_menu_rows()` and its id in `bird_menu_pick()`, or in
  `bird_menu_turn()` for a value that left and right change.

Labels have up to 23 letters, notes 63. A new label also needs its [translations](LANGUAGES.md).

## A frontend's own look

A frontend may bring one text file, `look`, in its [package](FRONTENDS.md#adding-one). `bird-scope menu` puts a link to it at
`/run/bird/look`. **The in-game menu, the guide, notes and every screen made with the [app kit](../apps/kit/README.md) follow it**
([`bird-look.h`](../apps/kit/bird-look.h), which also works without the kit).

```text
back f2efe4             behind everything            bar 2f5d8a, bar-text ffffff     titles
text 20242c             panel dcd8c8                 active 2f5d8a, active-text ffffff
quiet 5c6470            good 207040, bad b03040      button 2f5d8a, button-text ffffff   round buttons in hints
game-menu-place right bottom    left, center, right, top, bottom
game-menu-width 400             380 to 720
game-menu-rows 6                4 to 8
game-menu-border 2              0 to 12
game-menu-edge 2f5d8a           the border's colour, else active
```

One `name value` a line in the file; the columns above are only to save room. What is left out is ours. Without `button` the
circle is a dimmed shade of the hint's own color.

* **A look can't take a row, a save or the way out away.** It has no say in what the menu does.
* **One wrong value, or two colors too close to read, and the whole file is refused.** Then it is our look.
* Names a birdOS doesn't know are passed over, so a newer theme still works.

**Next, after the first version ran on C** ( a theme replaces the visuals completely). These names are kept free for it:
`font FILE` (letters, at most 256 KB) and `game-menu-picture FILE` (raw pixels as big as the box, at most 1.4 MB, mapped and not copied
to memory twice). Limits: opening the menu at most 20 ms slower than with our look, and nothing kept in memory while it is closed.
A frontend that wants to draw all of it itself can later replace the program: the text protocol is the border.

## PSP, DS and ports

They run under `bird-kiosk`, which is the second host, with the same menu program on the same kind of plane.

1. The kiosk stops the process whose window has the focus (`SIGSTOP`), so every program stands still without knowing of the menu.
2. While the menu is open it looks ten times a second whether the game was told to end, as at power off. Then the
   menu closes, the game goes on, saves and ends. If the kiosk itself crashes, the menu wakes the game.
3. What was picked goes to the emulator through one [page of memory](../tools/system/bird-pick.h) that both have open. The emulator
   looks at one number for each picture. No page, no change: its own menu opens as before.

| | Besides continue, guide, notes, clip and quit |
| --- | --- |
| PPSSPP ([`psp-menu.patch`](../tools/system/psp-menu.patch)) | Save and load in its five places, fast forward, restart, all settings (its own menu) |
| DraStic (`drastic-touch.patch`) | Fast forward, without saying whether it is on, since only DraStic knows. All settings, which is DraStic's own menu with its save states. A game can be ended while that menu is open: DraStic takes no notice of the request there, so the library closes it, page by page, with the player's own control for that (B) and asks again. A player who put that control on a stick gets no such press: DraStic is then ended after four seconds, and what the game saved just before can be missing. Save and load rows could use the same way as fast forward, once C has shown that it works |
| Ports | Nothing more: each is different |

The Show stats row, Keep this song and undo are RetroArch's only.

DSperate, the open emulator for DS (an optional part), draws to the panel
itself, so it is a host of its own ([`bird_host.c`](../tools/dsperate/bird_host.c)): save, load, fast forward, restart, all settings.

## Ready before the release

The Menu button opens the menu when it is let go, because held down it belongs to other buttons. In RetroArch most of the time after that was
waiting. Measured on A with build 24, middle of 5 to 10 openings, Menu held for 40 ms, in ms after it went down:

| | Game Boy | GBA | PlayStation |
| --- | --- | --- | --- |
| Memory for the menu's picture: RetroArch heard the button at its next look at the pad, ended that frame, and waited for the picture thread | 66 | 79 | 86 |
| The menu's program has drawn | 75 | 88 | 95 |
| The menu is on the panel, by the end of the call that puts it there | 82 | 111 | 119 |

So all of it that can be done before now is. **When Menu goes down alone**, `bird-fixed-controls` says `BIRD_MENU ready`. RetroArch makes the memory
and starts the menu's program between two frames. The program draws, takes no button and shows nothing, and the game goes on.
**When Menu is let go**, a thread of RetroArch that waited for this puts the menu on the panel at once. The program drops the presses from before and
takes the buttons. The main loop hears of it as always, at its next look at the pad, ends its frame and only then stops the sound.
**With another button** the word is `BIRD_MENU no`: program and memory go, before that button does what it does.

* It is not done where Menu wouldn't open this menu, and not with a frame or the performance display on: those lie on the same plane.
* If the menu isn't drawn yet at the release, or the thread missed the word, the main loop shows it as before.
* It costs nothing in play. Each press of Menu costs the game's thread about 3 ms, and another core 10.
* PSP, DS and ports do without: bird-kiosk needs no look at a pad and shows the menu 17 to 47 ms after the release.

From the press to the menu on the panel, A with build 24, before and now, ms (10 to 20 openings each, 5 in each start):

| | Game Boy | GBA | PlayStation |
| --- | --- | --- | --- |
| Menu held for 40 ms | 74 to 90, 56 to 72 | 111 to 119, 58 to 73 | 99 to 123, 58 to 74 |
| Menu held for 100 ms | 134 to 150, 119 to 129 | 168 to 179, 120 to 133 | 165 to 181, 117 to 131 |

60 presses with another button, or held for 600 ms, opened nothing and left no program behind, and the game drew as many pictures
late as before. With a frame or the performance display nothing changes: 123 to 140 ms.

## The flash at the first opening

The owner saw the picture behind the menu flash when it opened over a Game Boy Advance game (build 24). Read on A at every refresh, 30 openings
and 30 closings: the game's own picture never changes. The display engine's registers show it instead. It takes a plane's
size and place as they are written, but the address of its picture only with the next refresh. At the first opening after a start the plane still
held address 0, and for one refresh the menu's box showed whatever that gives. In the 19 openings after it the menu's memory lay at the
same address as before, so nothing was wrong. The address is also a new one in the first opening of a game after another game, and between
the menu and the guide's page, which show different corners of the same memory.

The kernel now changes such a plane only once its new address counts ([h700-plane-address.patch](../tools/system/h700-plane-address.patch)), and waits only when
the address is a new one. It holds for frames, the performance display and the video window too, which use the same plane. The first right
picture comes no later than before. A program that changes several planes at once hears that its old pictures are free only when all of them are
written. Tested against a small display engine in `test-plane-address.py`.

On A with build 24, the kernel started from memory: with 24's own kernel 4 of 4 first openings at a new address put size and address on the panel in the
same step, which is the flash. With the change 8 of 8 have the address first and the menu one refresh later. Later openings take the same time as
before, and games on RetroArch and DS keep their pace. Not tried: opening the lid with the menu open.

## Tested

| Where | What |
| --- | --- |
| Host tests | `test-game-menu.py` (rows, picks, lock, quit, look, guide, RetroArch's side of each way out), `test-bird-frame.py` (plane), `test-fixed-controls-c.sh` (tap, chords) |
| The real RetroArch on a PC, a small test core, memory in place of the plane | Freeze and go on, save, load, undo, three slots, restart, all settings and back, guide, power off with the menu open and with a hung menu, a killed menu, 60 times in a row, threaded video. Repeated by hand, no test in the repo |
| PSP, DS and ports | `test-kiosk-menu.py`: the kiosk's own lines with a real stopped process, rows, picks, power off, killed game. `test-drastic-menu.py`: All settings, fast forward and Menu with R2, R1 and L1 against a loop that takes every event first, as DraStic does |
| The real RetroArch on a PC with pretended pads, a mouse and a keyboard | [`check-input.py --order`](../tools/system/check-input.py): each hotkey's button held before Menu, pressed again with it, and pressed together with it |
| The real PPSSPP on a PC with a pretended pad | [`check-psp-buttons.py`](../tools/cloud/check-psp-buttons.py): Menu + R2 speeds a game up and back, Menu + R1 and L1 save and load, R2 alone does nothing, a player's own buttons stay |
| C | The rest of this page |

## On C with build 20

2026-12-25, 88 visits in five games, buttons sent over USB, every picture looked at. No crash, no lost save, no stuck button,
nothing left over. The menu was whole, centered and readable, all rows with their help.

| | Game Boy | SNES | N64 | PlayStation | GBA |
| --- | --- | --- | --- | --- | --- |
| Press to menu, middle and worst, ms | 54, 65 | 54, 64 | 54, 62 | 87, 100 | 88, 99 |

Closing takes 16 ms, and the game's next picture comes after 34 ms (a game with 30 pictures a second: 50). Save in place 1,
play on, load, undo, Quit and start again: all four games tried went on where they were. Quit takes 181 ms, N64 393 ms.
The old button pairs did what they did. Switched on and not opened, the menu [costs nothing](PERFORMANCE_DISPLAY.md#on-c-with-build-20).

**PSP and DS**, the same day, buttons sent over USB, sound recorded:

| | PSP | DS |
| --- | --- | --- |
| Opened and closed | 15 of 15 | 17 of 17 |
| Menu let go to our menu, ms | 21 to 45 | 17 to 35 |
| Closing press to the game's next picture, ms | 15 to 18, once 31 | 15 to 27 |
| Quit, and Select + Start beside it, ms | 235, 252 and 251, 262 | 85, 89, 120 and 100, 105, 106 |

The game stands still while the menu is open, the sound is silent for exactly that long and has no break after. No button stuck, no
plane left. The Menu button alone never opened the emulator's own menu, All settings always did, and leaving that menu goes back
to the game. A state saved in place 1 (PSP) or in DraStic's menu loads, and the next PSP start went on where Quit left it.

**Lid** (pretended through its own device, up to 6 s): the menu is still open on the same row, buttons pressed in the dark chose
nothing, and the game goes on after B. Twice in Yoshi's Island, twice in LocoRoco. Owed: a real lid, closed for longer.

One fault, repaired for 21 (`866efe8d`): All settings did nothing in DS games. DraStic takes every waiting event and only then looks
which buttons are down. Ours went down and up within one look, and a press of 5 ms does nothing there either. It is held for 60 ms now.
In DraStic's own settings on C its menu lies on the left stick's click, not on Menu, so in 20 the Menu button did nothing in DS games.

**Ports: not in 21.** Tapping Menu does nothing there. Every port took the way of the old script, which starts
no menu, because the card's list says `ports` and the launch table `Ports`. The first port after a start would have gone there anyway, and
so did every PSP, DS or port game with a guide beside it. All three are repaired on `main` for the build after 21 and tried on C over build 20:
the first port after a start and a second one, Menu 20 of 20, 21 to 47 ms, sound after 640 to 711 ms, and a DS game with a guide. Before, with the
other spelling asked for by hand C showed it working: 10 opens and closes in 6 Feet Under, 24 to 35 ms, 14 to 15 ms back, sound right.
In A Tower in the Forest 10 of 10 too, 34 to 45 ms and 13 to 30 ms. Quit takes 160 and 217 ms, Select + Start 153 and 199.
On the script's way Select + Start takes **3.06 s**, four times out of four, and the sound comes about half a second later.
What a port finds around it is the same both ways but for a few names nobody asks for. No own save of a port was written yet.

## On a handheld

On C with 21. On 20, `touch /run/bird/game-menu` first.
[visits.py and late.py](../tools/a53/gaming-trial/README.md#what-each-one-does) do GM1 to GM3, GM6 and GM8 without hands.

- **GM1** Tap Menu in a GB, GBA, SNES, PS1 and N64 game: the menu is in the middle, whole, with the still game around it. Film it: time from the press to the menu.
- **GM2** Close it with Menu and with B: the game goes on without a jump, a stuck button or a noise. Ten times.
- **GM3** Save in place 1, play on, load it, undo. Quit from the menu, start again: the game goes on where it was.
- **GM4** All settings, change one, back with Menu. Menu + Y to the guide and back. Notes.
- **GM5** With a bezel and with the performance display on: both come back after the menu.
- **GM6** Menu + volume, L1, R1, Select and Start do what they did and never open the menu. The tap also with a finger that is slow.
- **GM7** Hold Power, close the lid and pull a charger with the menu open.
- **GM8** Frame times in play with and without the trial file: equal.
- **GM9** With HDMI, and with the lock on.
- **GM10** PSP: GM1, GM2, GM3 and GM7 there. Listen when the menu opens: does the sound stop cleanly, and come back without a delay?
- **GM11** DS: All settings opens DraStic's menu once, and the Menu button alone never does. A state saved there loads.
- **GM12** With the build after 21, from the menu: three ports, one of them an X11 one, the first right after a start: open, close ten times, quit. Their saves land where they did.
- **GM13** One RetroArch game and one PSP game: open the menu, close the lid, press buttons, open the lid. The menu is on the same row and nothing was chosen.
- **GM14** With build 24, a RetroArch, a PSP and a DS game: Menu + R2 speeds up and the next one goes back, the row FAST FORWARD does the
  same and says ON or OFF (not with DraStic). Menu + R1, play on, Menu + L1: back at the save. R2 and L2 alone in the PSP game: nothing
  happens but what the game does. Menu let go before R2 and after it. Sound is right again at normal speed.
