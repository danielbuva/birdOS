# The D-pad as a stick

Press **M + X** on the RG35XX SP or **Menu + X** on the RG34XX SP to use the D-pad as the left stick. Press it again for the usual directions.
This lets you move a cursor or play an N64 game on a handheld without a stick.

**State: in every build from 23 on.** Up to 26 Menu + X opens RetroArch's own menu as well.

## RG35XX SP

**M + X** sets one choice for games, apps and [picture in picture](PIP.md).
It works from the launcher too. The choice stays across restarts. Menus, text
entry and the video player's seek buttons keep their usual directions.

In **Settings > Controls > Game shortcuts > D-pad as stick**, press **A** to cycle through
**Per game**, **On** and **Off**.

- **Per game** uses the setting saved for each game. This is how a new card starts.
  Change one game with **D-pad as stick** in the in-game menu.
- **On** and **Off** apply everywhere. You can still change the choice in the
  in-game menu. Pressing **M + X** in any mode sets **On** or **Off**.
- Go back to **Per game** to use your earlier choices again.

## Per-game controls on the RG34XX SP

- **Menu + X**, or the **D-PAD AS STICK** row in the [in-game menu](GAME_MENU.md). A line on screen says which mode is on.
- Settings > Controls > **Game shortcuts** lists it with the other buttons of the Menu button.
- It holds for RetroArch, PSP, DS and ports, and is remembered for each game.
- N64 games on a handheld without sticks start with the stick. Everything else starts with the D-pad.
- In the birdOS menu and its screens the D-pad is always a D-pad, and so it is while Menu is held (zoom).
- Menu + X opened RetroArch's own menu before. That is **All settings** in the in-game menu. With a
  [shortcut](../apps/shortcuts/README.md) of your own, hold + X still opens it.

## How it works

| Where | What |
| --- | --- |
| [Pad driver](../tools/system/h700-gamepad.c) | `dpad_stick` in sysfs. A press moves ABS_X and ABS_Y in place of its D-pad button: full way on one axis, 1272 of 1800 on each for a diagonal. `sticks` says whether there are any |
| [Controls](../kernel/rocknix/stock-root/bird-fixed-controls.c) | Menu + X writes it and tells whoever shows the game. They are woken while Menu is held anyway |
| [Global choice](../launcher/bird-dpad-mode.h) | On the RG35XX SP, `Bird/state/dpad-mode` holds 0 for directions, 1 for the left stick and 2 for per game. A missing file also means per game. Changing the choice leaves the game list alone. |
| [`bird-dpad.h`](../tools/system/bird-dpad.h) | A game starts with its mode. A changed one is kept in `Bird/state/dpad-stick`, and only one that differs from the usual |
| [supervisor.sh](../kernel/rocknix/stock-root/supervisor.sh) | Turns it off after every game and before every menu, also after a crash |

- **No added delay.** The same interrupt reports the press, on its first edge. One more branch.
- **Nothing sticks.** A press takes its form as it arrives and keeps it until its release. A held
  direction is let go when the pad is closed and opened.
- **No menu needs to know the stick.** A screen of ours takes the pad for itself (`EVIOCGRAB`), and the
  driver sends a D-pad to whoever holds it. The kernel ends the hold when the screen dies.
- **A screen takes the pad only when nothing is held** (`apps/kit/bird-held.h`): no button, and no
  stick more than half way out, or the game would never hear that it was let go.
- **With sticks**, a held direction stands in for the left stick. Released, the stick is itself again.
- A program that reads the pad and is none of ours sees only the stick. A RetroArch system whose own
  "stick as D-pad" is off then has no direction until the mode is turned back.

## Open

- **N64 C buttons** are the right stick. A handheld without one still can't press them.
- DraStic's own menu with the stick is not tried.

## Tests

`check-gamepad.c` (the driver's own functions: directions, diagonals, a change while held, Menu, a held
pad, the real stick, close and standby), `test-fixed-controls-c.sh` (the chord), `test-dpad-stick.py`
(global and per-game choices), `test-dpad-launcher.sh` (launcher and settings),
`test-dpad-kit.py` (text entry and input ownership), `test-pip-dpad.py` (the video window),
`test-stock-root-supervisor.sh` (after a killed game), `test-game-menu.py` (the row).
