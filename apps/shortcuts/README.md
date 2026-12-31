# Shortcuts

Which buttons save, load, speed up or rewind a game. **Settings > Controls > Shortcuts** once the app is added.

State: the [app recipe](build.sh) builds the Shortcut settings UI.
[Native layout tests](../../kernel/rocknix/tests/test-shortcuts-screen-size.py)
cover 720 x 480 and 640 x 480. The
[isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-shortcuts-first-picture-budgets.py)
also cover 720 x 720. Neither exercises in-game saves.
The reader in `tools/system/bird-session.h` first appeared in build 17 (on A);
the UI checks do not establish an installed-image or in-game result.
Build 16 and older save choices that no game follows.

- **A**, then the new button. A button that was taken swaps places. **X** clears an optional action (not Hold), **Y** brings the usual ones back.
- The button to hold is Select, L3 or R3. **Hold + Start always ends a game** and can't be given away, nor can Menu, which belongs to brightness.
- Extra actions without a button at first: fast while held, screenshot, next and last save slot.
- It holds for everything that plays in RetroArch, from the next game on. PSP and DS games have Menu + R2, R1 and L1 too, from build 24, but
  [not to be changed here](../../docs/GAME_MENU.md#buttons-in-a-game). Ports have buttons of their own.

It is an app and not ten rows in the menu because a choice here is a pressed button, and two actions
can't share one. Knulli does the same in EmulationStation for each system
([how](https://knulli.org/configure/retroarch/custom-hotkey-shortcuts)). Its lesson is to not offer buttons that the system itself uses.

## The file

`Bird/state/shortcuts` on BIRD-DATA, one line an action: `hold select`, `save r1`. An action without a line has no
button. The usual choice has no file at all. Anything odd in it, such as a word twice, counts as no file. The reader does one
extra open when a game starts and nothing during play. An override for one game, made in RetroArch's own
menu, still wins. Removing the app keeps the choice, so press Y first to undo it.

It sits beside the menu's settings and not in the app's private folder, because the games read it.

## On a handheld

- **P1** Give SAVE STATE to A and FAST WHILE HELD to R2. In a Game Boy Advance game both work with Select held, R1 no longer saves, and
  plain A and R2 still reach the game. Start still ends it. Y in the app brings the old buttons back for the next game.
- **P2** The same with a Bluetooth pad.
