# The menu inside a game

dani, 2026-12-24: Menu opens one birdOS menu in every game instead of the emulator's own. It offers
everything the emulator's menu had, and what birdOS adds: song, guide, notes, the last 30 seconds.

**State: RetroArch's half is in the source, tested on a computer with the real RetroArch. In no build, on no
unit, and off** until C has run it: it works only while `/run/bird/game-menu` exists (one start). PSP, DS and ports
are [designed](#psp-ds-and-ports), not written.

## Buttons in a game

| | |
| --- | --- |
| Menu, tapped alone (at most half a second) | The menu, and out of it again |
| Menu + Y | The game's [guide](../apps/guide/README.md), and back to the game |
| Menu + B | Keeps the last 30 seconds, while they are recorded. Needs no menu |
| Menu + Select, Start, volume, L1, R1, L2, R2, A, X | As before: other game, quit, brightness, load, save, rewind, faster, pause, RetroArch's menu |

Menu + Y showed RetroArch's speed before. With this menu that has a row of its own.

## How it works

1. `bird-fixed-controls` is woken by every press of Menu already. It looks whether the trial file is there, and only
   then asks the kernel for all buttons, until Menu is let go. It tells whoever shows the game (`/run/bird/osd-target`).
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
| [Locked](MENU.md#locking-the-menu) | Only continue, states, song, guide, notes, clip and quit |
| A TV | The menu at its usual size in the middle |

**All settings** opens RetroArch's own full menu, so every option of every core is there and none can go
stale in a copy. Drawing its entries in our look is possible later, from RetroArch's own list.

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
circle is a dimmed shade of the hint's own colour.

* **A look can't take a row, a save or the way out away.** It has no say in what the menu does.
* **One wrong value, or two colours too close to read, and the whole file is refused.** Then it is our look.
* Names a birdOS doesn't know are passed over, so a newer theme still works.

**Next, after the first version ran on C** (dani: a theme replaces the visuals completely). These names are kept free for it:
`font FILE` (letters, at most 256 KB) and `game-menu-picture FILE` (raw pixels as big as the box, at most 1.4 MB, mapped and not copied
to memory twice). Limits: opening the menu at most 20 ms slower than with our look, and nothing kept in memory while it is closed.
A frontend that wants to draw all of it itself can later replace the program: the text protocol is the border.

## PSP, DS and ports

They run under `bird-kiosk`, which becomes the second host with the same menu program. Not written.

| | Can be driven from outside | Plan |
| --- | --- | --- |
| Pausing | The kiosk knows the game's process and can stop and continue it | To check on C: does its sound stop cleanly? |
| PPSSPP | Our own build | A patch for save, load and its own menu |
| DraStic | Closed program, only by its own keys | Continue, guide, notes, clip, quit, and its own menu for the rest |
| Ports | Each is different | Continue, guide, notes, clip, quit |

## Tested

| Where | What |
| --- | --- |
| Host tests | `test-game-menu.py` (rows, picks, lock, quit, look, guide), `test-bird-frame.py` (plane), `test-fixed-controls-c.sh` (tap, chords, nothing without the file) |
| The real RetroArch on a PC, a small test core, memory in place of the plane | Freeze and go on, save, load, undo, three slots, restart, all settings and back, guide, power off with the menu open and with a hung menu, a killed menu, 60 times in a row, threaded video. Repeated by hand, no test in the repo |
| Not at all yet | The plane, sound and buttons of a handheld, and any time |

## On a handheld

On C, with the next RetroArch build and `touch /run/bird/game-menu`.

- **GM1** Tap Menu in a GB, GBA, SNES, PS1 and N64 game: the menu is in the middle, whole, with the still game around it. Film it: time from the press to the menu.
- **GM2** Close it with Menu and with B: the game goes on without a jump, a stuck button or a noise. Ten times.
- **GM3** Save in place 1, play on, load it, undo. Quit from the menu, start again: the game goes on where it was.
- **GM4** All settings, change one, back with Menu. Menu + Y to the guide and back. Notes.
- **GM5** With a bezel and with the performance display on: both come back after the menu.
- **GM6** Menu + volume, L1, R1, Select and Start do what they did and never open the menu. The tap also with a finger that is slow.
- **GM7** Hold Power, close the lid and pull a charger with the menu open.
- **GM8** Frame times in play with and without the trial file: equal.
- **GM9** With HDMI, and with the lock on.
