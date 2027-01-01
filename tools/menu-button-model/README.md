# What a press of Menu does

A tap opens the quick panel in the launcher or asks the game's host for its menu.
In an app the kit delivers the tap to the app. Holding Menu lets another button use it.

Follow `step` from `Browse`, `Game`, `App` or `Video`. A press is up, alone, prepared
(the launcher drew a hidden panel, or RetroArch its menu) or used by another button. Times are in milliseconds.
`Opening` separates asking for the game menu from its taking the buttons.
The double-tap switcher and Menu + Select need `/run/bird/game-switch`, absent by default.

[Rules and source functions](rules.md) · [Blood model](model.blood) · [Examples](model_tests.blood)

On the RG35XX SP, Menu is labeled **M**. With `no_sticks`, the model follows
the saved [D-pad choice](../../docs/DPAD_STICK.md) separately from the current
input mode. `App` covers a kit screen using arrows and `Window` covers a
picture-in-picture window that owns the buttons. The examples supply the
live mode on entry and the outcome of saving. They cover M + X and the
single M tap in the window. They leave other window commands to the
[game model](../game-model/README.md).

## Left out

The examples follow the usual H700 bindings and a working game host. They stop at
requests for things such as a save, a guide or another game. They leave out custom
bindings, individual apps' responses, network play, themes' own layers and drawing.
The examples take the lock as given. A failed lookup counts as locked in
the [in-game menu](../../docs/MENU.md#locking-the-menu).

Only read, not run beside the real code: the launcher's quick panel, the
kit in an app, and the in-game menu with its cards. The names of the examples
say which is which.

## Result, 2026-12-26 (host, on no handheld)

- `python3 -B replay.py --runs 300 --seed 1` gives the same random presses
  in a game to the real `bird-fixed-controls.c` and to `step`: Menu, Select,
  Start, volume, the D-pad and five more buttons, at the edges of 350 and 500 ms.
  900 of 900 runs of 30 presses agree, seeds 1 to 3.
- A lid or Power event while Menu is down is not in this model. That order was a
  fault: [Can sleep and power conflict?](../power-model/README.md) will have the repair.
- With no other game to go to and no music to close, a second tap is an ordinary tap: before the menu
  is up it is left out, once the menu is up it closes it.
- 2026-12-27: [the menu that is drawn before the release](../../docs/GAME_MENU.md#ready-before-the-release) is in both. The replay also
  compares when RetroArch hears "ready", "no" and "now": once, and before the request that comes with it. 900 of 900 agree, and
  three planted mistakes are found (a volume press that doesn't say "no", "now" after the request, "ready" with Start or Select down).
  What RetroArch does with these words is in [the game's model](../game-model/README.md#the-menu-that-is-drawn-before-the-release).

## Run it

With Blood 0.0.29, in a copy of this folder: `blood test --show-output`.
