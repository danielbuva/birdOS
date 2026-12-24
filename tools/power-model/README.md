# Can sleep and power conflict?

A model of the dispatches of `bird-fixed-controls`, `bird-standby` (with [deep sleep](../../docs/DEEP_SLEEP.md)),
the menu's auto sleep and `bird-powerstate`'s 70% cap, checked over every order of events with
[Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test
depends on it, and nothing in Blood ships.** It checks a model of the code, not the code.

## Result, 2026-12-24 (host, on no handheld)

Today's code, with no TV, auto sleep off, lid events in order and a cable that does not start an off handheld, breaks none of: no save left
in RAM at power-off, no timed power-off on a cable, nothing lit behind a shut lid, never awake
or unwakeable for good, the cap held and charging resumed below it. The same holds with all the
fixes and deep sleep on. Every state was walked: under 60,000 in each run.

Each true safeguard removed is found: the lid guard, waiting for saves, the timer's cable guard,
and stopping the charger before deep sleep (with a cable that fails to wake).

| Found | Where it applies | State |
| --- | --- | --- |
| The menu's auto sleep timer kept running under a sleep from the power button, and its request woke the handheld | On with Auto sleep, which release builds default to | Fixed, `menu-dim-host.c` |
| A cable arriving while deep sleep was on its way in could leave it sleeping with the charger on | Deep sleep, not active anywhere | Fixed, `test-bird-standby-deep.py` |
| Lid close and open that reach `bird-standby` the other way round leave it asleep with the lid open, the power button ignored until the lid is closed and opened again | Needs a lid bounce faster than the two dispatches. Never seen | Open. The real program does this when run in that order. Whether the order can flip on a unit is unknown |
| Lid shut on a TV, then the TV unplugged: awake behind the shut lid, and the power button is ignored | TV output, in no build | Fixed on main: `bird-dev` says that the lid is still shut. A plain second "close" was tried first, and the model showed it could overtake an open and leave the handheld asleep with the lid open |
| Power held (or Quit > Shutdown) on a cable below the cap leaves the charger on | From the source; charging while off is unverified | Fixed on main: the [charge voltage is lowered](../system/README.md#the-limit-while-switched-off). A forced off still leaves it full |
| A start with the lid already shut (a cable, if it starts an off handheld) stayed awake: nothing read the lid | Every build so far. Unverified that a cable starts it | Fixed on main: the switch is read once, 10 s after the controls start. [Check B38](../../docs/HANDHELD_CHECKS.md) |

## Run it

Blood 0.0.21 (tag `v0.0.21`, early pre-alpha). In a container or throwaway directory, not on a handheld:

```sh
blood pkg lock
blood test --show-output
```

Seconds on four cores. Only states are judged, never Blood's liveness, which can pass falsely when
every action is optional. "Never sleeps" and "doesn't wake" are states with no dispatch on its way.

## Assumed or left out

- **Each dispatch is one step.** A lid or press that lands between two lines of `bird-standby`'s
  save and shutdown is not modelled, apart from deep sleep's way in. `check-standby.py` covers
  cancellation and a power cut at each step.
- **Time.** Timers fire at any moment. How long anything takes, and the one-second hold, are not checked.
- At most two dispatches are on their way at once.
- One lasting stay-awake or stay-on lock, one game. Apps without a game session, downloads and
  dimming are not in it: dimming changes the backlight level, never who is asleep.
- A battery that empties is not in it. Nothing saves at a critical level: the power chip just cuts.
- A killed `bird-standby` or `bird-powerstate`, failed writes to the hardware, charger faults,
  passthrough, a local charge-limit unit and the playtime limit (it already refuses to ask a
  sleeping handheld) are not in it.
