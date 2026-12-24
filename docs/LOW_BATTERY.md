# The end of the battery

**Written on a branch and switched off, 2026-12-24. No build has it and nothing was tried on a unit.** birdOS should
save and switch off cleanly before the battery is empty, with a warning before. It reads the battery only: no register is
written, the power chip keeps its settings and the [70% cap](../tools/system/README.md) is not touched.

## Where it stands

The code is on `dani/project-thread-kjzht6`, to be read by the supervisor thread before it goes on `main`.
`BIRD_BATTERY_EMPTY 0` in `launcher/bird-battery-empty.h` keeps every build as before; 1 turns it on, and the levels are
in the same file.

Passed with the switch on: the host tests, and `check-standby.py` in an emulated AArch64 Linux (QEMU, Ubuntu's 6.8
kernel), including a fake battery run down under a game with `bird-powerstate` and `bird-standby` as compiled: saved and
off after 40 s. Game, exit script and poweroff were stand-ins there. Not birdOS's own system guest, which needs a full
build, and no handheld.

To run it again, give `check-standby.py` a third argument, a `bird-powerstate` built with `-DBIRD_BATTERY_EMPTY=1`.

**Waiting on [B32](HANDHELD_CHECKS.md)**, the run that lets the battery go flat, which dani put off on 2026-12-24. Its
levels are guesses until then.

**To finish it:**

- merge the branch and run the system guest;
- run B32 and put its `Levels:` line in the header;
- check the launcher's [size limit](../kernel/rocknix/build-bird-local-binary.sh) with the switch on;
- `tools/model-marks.py` will flag `tools/power-model` for `bird-standby.c`.

## Today

| | In play | Lid closed |
| --- | --- | --- |
| Warning | The light turns red at 35% (Manage > Hardware > Battery > RED LIGHT AT). Nothing on the screen in a game. The menu shows the percent | None |
| Saving | RetroArch writes changed battery saves [every 10 s](IDLE_MEMORY.md) | The game is frozen. After OFF AFTER (15 minutes) it is saved and the handheld is off |
| At the end | The power goes, as if the battery were pulled | The same, if it comes before OFF AFTER ends |

What the cut costs: the play since the last in-game save (at most about 10 s more for one RetroArch had not written),
the place in the game, and no [note to go back into it](RECENT_GAMES.md#going-on-after-power-off). Ports and DOS keep
only what they saved themselves. A write cut in the middle can lose a save file on builds before 19
([the exFAT fix](ALPHA.md#what-blocks-each-release)).

**The power chip** (AXP717, [datasheet](https://server7.whycan.com/files/members/3946/AXP717_Datasheet_V1.2_en.pdf), not
checked on a unit): it switches off when the system voltage falls under VOFF, 2.6 V unless set otherwise. Its gauge's warning
(10%) and shutdown (1%) levels only raise interrupts. The battery pack's own protection may cut first. **Where our handheld
really stops is not known**; [B32](HANDHELD_CHECKS.md) measures it. `deep sleep`, which is in no build, has its own 10% limit.

## What others do

| Who | What | Read |
| --- | --- | --- |
| [Onion](https://github.com/OnionUI/Onion) | Warns at a low percent (`batmon`), and `keymon` ends RetroArch or DraStic at 4% so that the auto save state is written. One reading decides, and only with auto save state on | Source |
| [ROCKNIX](https://github.com/ROCKNIX/distribution) | `battery_led_status` colours and blinks the light on some devices. No switch-off found in the packages searched | Source, in part |
| [muOS](https://muos.dev/tour/modules/muxpower) | A "low battery indicator" for the light. No switch-off described | Its page |
| [Knulli](https://knulli.org/configure/power-management/) | Nothing about a low battery described | Its page |

We take Onion's shape (warn, then leave through the normal exit) and not its single reading.

## Design

**Who decides: `bird-powerstate`.** It already reads the percent every 40 s on battery, also in standby, so a closed lid
needs no new wake. **Who acts: `bird-standby`**, the path of [Power held](RECENT_GAMES.md#going-on-after-power-off): screen
off, the game ends by its normal exit, every save is waited for, the note is written, ordinary shutdown.

**When.** Only while the status says Discharging; with a cable in, only V-low counts. Three readings in a row, 20 s apart once the first one
hits, of either:

- percent at or below **P**, and voltage at or below **V-high** (a gauge that suddenly says 0 on a full cell is not believed);
- voltage at or below **V-low**, whatever the percent (a gauge that reads somewhat high cannot hide an empty cell).

One reading that does not hit, or a charging one, starts the count again. So one wrong reading or one heavy moment does nothing.
An unreadable value never switches off. Voltage is only read at 20% and below, so a gauge that reads above 20% on an
empty cell is not caught.

**P, V-low and V-high come from B32, and this ships only after it.** P is the lowest percent with 5 minutes left. Exit,
save and copying at their limits take 196 s (26, 100 and 70), and each time a cable comes and goes after the first call
costs one more reading; after that call one reading is enough. A first guess is 5%.

**Is that early enough?** The slowest save measured was a Dreamcast state, safe after 4.4 s (worst 5.9), 2.8 s (3.9)
with [the save written behind the menu](RETURN_PATH.md). The limit for a live save is 21 s. Switch-off to really off has
never been timed. The 5 minutes above cover the limits, not these usual times.

**The warning**, once for each time on battery, at P + 5 (at least 10%): RetroArch shows "Battery low. Plug in." through
the message command the [screen limits](PLAYTIME.md) use. Other programs get nothing. Nothing with the lid closed. Not
written: a blinking light, and a second message just before the screen goes dark.

**What `bird-standby` does: one action, `power empty`,** like `power hold` but:

| | `power hold` | `power empty` |
| --- | --- | --- |
| Lid closed | Ignored | Accepted, a sleeping standby is told, also with music on |
| A cable | Goes on | Cancels only while the battery really charges, and only until the game is told to leave |
| A TV | Goes on | Goes on |
| A button or the lid during the save | Cancels the wait | Does not; if a cable then cancels, the screen comes on |
| Said during a hold's save | | The hold goes on as "empty" |

**A save that fails does not keep it on.** What is unsaved is copied whole to `Bird/unsaved`, as Quit > Shutdown does,
and the handheld switches off even if that fails, leaving a line in `Bird/log/empty-battery.log`. A game that hangs is
ended at the limit. A save of another game that failed earlier does not block.

**Started with an empty battery and no charger:** the [note to go on](RECENT_GAMES.md#going-on-after-power-off) stays and
the menu stays. The same readings switch off again after about a minute. A start without a note pays nothing.

**While a reading says empty, no game starts.** A game chosen by hand shows "Battery empty. Plug in." `bird-powerstate`
keeps `/run/bird/battery-empty` for it, from the first such reading until one that says otherwise, such as a charger. A
game start looks whether the file is there.

**A switch-off that does not happen is asked for again:** cancelled by a cable, refused by systemd or not started. And
whatever happened to the call, a handheld still on 5 minutes later is asked once more.

**The note to go on is left only when every save is complete and the game has ended.** After a failed or forced save the
next start opens the menu, and what was copied stays in `Bird/unsaved`, as after Shutdown.

**Updates** need nothing new: they already refuse to begin below 20% (30% on the handheld unless charging).

**Deep sleep**, in no build, must not begin near P: `bird-powerstate` does not run during it. It keeps 10% today.

## Cost

A game's start looks up one file in RAM (`/run/bird/battery-empty`), also with the switch off. Nothing on the start, a
press or a frame: no code in the menu or in a game with the switch off. No new wakes above 20%. Below, one
voltage read on a wake that happens anyway, and at most a few 20 s ones while deciding.

## Tests and checks

- Host, written: the decision with made-up readings (`test-battery-empty.py`), `bird-powerstate` running down, the copy
  of a failed save, the kept note, and `check-standby.py` (lid, button and cable during the save, a hung game, a full
  card, a hold's save, music behind the lid).
- Guest, written: a fake battery that runs down under a game (the third argument above).
- Unit: B32 first. Then, with dani: run down with a game open and once with the lid closed and OFF AFTER 4 HOURS; the
  save and the note are there, the card is clean.
