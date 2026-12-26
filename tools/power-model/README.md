# Can sleep and power conflict?

A model of the dispatches of `bird-fixed-controls`, `bird-standby` (with [deep sleep](../../docs/DEEP_SLEEP.md)),
the menu's auto sleep and `bird-powerstate`'s 70% cap, checked over every order of events with
[Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test
depends on it, and nothing in Blood ships.** The model is written by hand;
its part of `bird-standby` is [compared with the real program](#compared-with-the-real-program).

## Result, 2026-12-24 (host, on no handheld)

Today's code, with no TV, auto sleep off, lid events in order and a cable that does not start an off handheld, breaks none of: no save left
in RAM at power-off, no timed power-off on a cable, nothing lit behind a shut lid, never awake
or unwakeable for good, the cap held and charging resumed below it. The same holds with all the
fixes and deep sleep on. Every state was walked: under 80,000 in each run.

Each true safeguard removed is found: the lid guard, waiting for saves, the timer's cable guard,
and stopping the charger before deep sleep (with a cable that fails to wake).

| Found | Where it applies | State |
| --- | --- | --- |
| The menu's auto sleep timer kept running under a sleep from the power button, and its request woke the handheld | On with Auto sleep, which release builds default to | Fixed, `menu-dim-host.c` |
| A cable arriving while deep sleep was on its way in could leave it sleeping with the charger on | Deep sleep, not active anywhere | Fixed, `test-bird-standby-deep.py` |
| Lid close and open that reach `bird-standby` the other way round leave it asleep with the lid open, the power button ignored until the lid is closed and opened again | Needs a lid bounce faster than the two dispatches. Never seen | Open. The real program does this when run in that order. Whether the order can flip on a unit is unknown |
| Lid shut on a TV, then the TV unplugged: awake behind the shut lid, and the power button is ignored | TV output, in no build | Fixed on main: `bird-dev` says that the lid is still shut. A plain second "close" was tried first, and the model showed it could overtake an open and leave the handheld asleep with the lid open |
| Power held, then the lid shut while the game's save is written, and the save fails: the screen came back behind the shut lid, the lid forgotten, and it stayed awake until the battery was empty | Hold and shut is ordinary, a failed save is rare | Fixed, `test-bird-standby-awake.py` fails on the old one |
| Power held (or Quit > Shutdown) on a cable below the cap leaves the charger on | From the source; charging while off is unverified | Fixed on main: the [charge voltage is lowered](../system/README.md#the-limit-while-switched-off). A forced off still leaves it full |
| A start with the lid already shut (a cable, if it starts an off handheld) stayed awake: nothing read the lid | Every build so far. Unverified that a cable starts it | Fixed on main: the switch is read once, 10 s after the controls start. Check B38 |

## Compared with the real program

`replay.py` runs `bird-standby` itself in disposable chroots of plain files: random orders of lid, button, cable, TV, games,
apps or [music](../music-model/README.md) that sound on in the dark, and power offs whose game or save fails, now and then two at once. Whatever it settles in has to be a
state the model can settle in: 100 of 100 runs on 2026-12-26. The program before the last fix is refused, and so are three models with a rule taken out.
Deep sleep and `bird-fixed-controls` are still only read here, not run.

## The idle menu

`light.blood` has the menu's own clock: after a minute it dims or shows the screensaver, which dims four minutes later, and it asks for
sleep after the chosen wait. It runs on behind a shut lid. `light-replay.py` puts the real menu loop and the model through the same
presses, volume keys, sleeps, cables and open panels: 1,200 of 1,200 random runs agree (2026-12-26, on a PC).

| Found | State |
| --- | --- |
| A menu left with the Menu button's panel or a game's page open dimmed but never slept by itself, until the battery was empty | Fixed, `menu-dim-host.c` |
| Behind a panel or a screensaver, brightness set with the volume keys did not count as somebody being there: sleep could follow seconds later | Fixed with it |

The brightness always comes back, and a menu that slept past its deadline gets a whole wait again after the wake. Left out: a press
in the microseconds while `bird-standby` reads the brightness, which could bring back the dimmed level until the next brightness key.

## The empty battery, off

`empty.blood` is [the design](../../docs/LOW_BATTERY.md) of "power empty", written before the code: `bird-powerstate` says it
once, `bird-standby` saves and switches off. Every order of lid, button, cable (twice), a hold already saving, a hanging game,
a failed save, music behind the lid, an update and a start afterward: 307,000 states, no save lost. The code (off, on `main` since
2026-12-25) was read against it and has all nine rules. With the switch off, the replay's 40 random runs of the changed `bird-standby` all fit `model.blood`. **Each rule is needed;
without it a run is found that breaks:**

1. The words on the pipe are told apart. "Empty" never counts as a wake. Once it is known, a lid or button no longer cancels.
2. It is heard behind a shut lid, during music, and in the middle of a hold's save, which then goes on as "empty".
3. A failed save, an older failed save or a game that hangs never keeps it on. What is unsaved is copied to `Bird/unsaved` first.
4. **Whoever lights the screen looks again.** After `standby()` returns, the pipe is read no more, but the owner's lock is still
   held: a word that comes then is lost. So `bird-powerstate` leaves a file first, then speaks. `bird-standby` lets go of the
   lock first, then looks for the file.
5. **A cable that cancels also takes the file away.** Otherwise a cable in and out between two readings leaves "already said", and
   it is never said again.
6. **A lid or button ignored meanwhile counts when a cable cancels.** Otherwise the screen stays dark with the lid open.
7. A cable cancels only while the battery really charges. One too weak would cancel each time until the battery ends.
8. After such a start without a charger the note is kept and no game starts.
9. An update either does not begin at P + 5 or is waited for. If it is waited for, the readings go on and the word is said as it ends.

**P has to last** for the exit, the save and the copy at their limits (207 s), one reading for each time a cable comes and goes
after the first word (two were checked), and, if an update is waited for, the longest it writes. So refusing the update is the
cheaper choice, and one reading must be enough after a cable: three cost 4 steps of about 20 s more.

Accepted: a game begun on a charger while still below P, and unplugged at once, has less than P. Left out: deep sleep, during
which `bird-powerstate` does not run, so it must not begin near P, and a power off that systemd refuses.

## The start from the charger, off

[Its code](../../docs/CHARGER_START.md) (fe1ef511a, on `dani/project-thread-enh57x`) is in `model.blood` as `charger_start`: the cable starts it, a battery shows for 5 s, then dark
until a button, the lid, or the cable gone for 10 s. With one fix nothing breaks (25,716 states, 250,002 with deep sleep, a TV and auto sleep):
**a button that ends the picture must leave the lid's flag.** Otherwise it stays lit behind the shut lid. The real program did that in its chroot.
Left out: the mark on the card, the resume note, and the empty battery during the picture (read only).

## Run it

Blood 0.0.21 (tag `v0.0.21`, early pre-alpha). In a container or throwaway directory, not on a handheld:

```sh
blood pkg lock
blood test --show-output
python3 replay.py --runs 100      # Linux, root
python3 light-replay.py           # needs clang
```

Seconds on four cores. Only states are judged, never Blood's liveness, which can pass falsely when
every action is optional. "Never sleeps" and "doesn't wake" are states with no dispatch on its way.

## Assumed or left out

- **Each dispatch is one step.** A lid or press that lands between two lines of `bird-standby`'s
  shutdown is not modeled, apart from the wait for a game and its save, and deep sleep's way in. `check-standby.py` covers
  cancellation and a power cut at each step.
- **Time.** Timers fire at any moment. How long anything takes, and the one-second hold, are not checked.
- At most two dispatches are on their way at once.
- One lasting stay-awake or stay-on lock, one game. Apps without a game session, downloads and
  dimming are not in it: dimming changes the backlight level, never who is asleep.
- A battery that empties is not in `model.blood`: in today's builds nothing saves, the power chip just cuts. The code for it has
  [a model of its own](#the-empty-battery-off).
- A killed `bird-standby` or `bird-powerstate`, failed writes to the hardware, charger faults,
  passthrough, a local charge-limit unit and the playtime limit (it already refuses to ask a
  sleeping handheld) are not in it.

## The lid and Power during a wake

`wake.blood` has what `bird-fixed-controls` does while it waits for `bird-standby`'s answer (two of Codex's rules, corrected). Every
order of lid and Power is walked. **Two faults, both fixed with a case in `fixed-controls-host.c`:**

- Sleep with Power, shut the lid, press Power, open the lid within 10 s: it stayed dark, and Power did nothing until the lid was
  shut and opened again. Standby doesn't answer a press behind a shut lid, so the controls waited 10 s and swallowed the open.
- Lid shut and Power pressed, both during a wake: the press took the lid's place, and the next press lit the screen behind the lid.

## A button held while the lid closes

Standby takes the pad, so nobody else hears a button come up behind the lid. Until 2026-12-26 it stayed held after the
wake: a game went on running to the right, a held volume key went on repeating, and with Menu held Select and Start
started the emergency recovery instead of closing the game. Now standby lets every held button up first, and the stick that the
D-pad can be. Menu let up that way is no tap: the lid and Power cancel it, as the volume keys do.
[held.py](held.py) shows it with the real `bird-fixed-controls` on a real kernel in QEMU.
