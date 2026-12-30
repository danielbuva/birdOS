# The end of the battery

**Automatic shutdown on a low battery is off.** The normal low battery warning works independently.
The shutdown code reads the charge and voltage. It leaves the charge limit and power chip settings alone.

## How to check the code

[`launcher/bird-battery-empty.h`](../launcher/bird-battery-empty.h) defines `BIRD_BATTERY_EMPTY` as 0.
For a test with a simulated battery, compile `bird-powerstate` and the early launcher with
`-DBIRD_BATTERY_EMPTY=1`. This enables the readings that request shutdown and the check that
delays automatic resume. The supervisor and `bird-standby` already handle those requests.

Run [check-standby.py](../tools/system/check-standby.py) in a disposable AArch64 Linux guest.
Give it the standby worker, its wrapper and the test build of `bird-powerstate`, in that order.
The test supplies the battery readings and substitutes for the game, exit script and shutdown.
It checks that the game ends, the save finishes and the resume note survives. A guest cannot
establish how much time the battery has left under load.

The thresholds in the header are provisional. [battery_end.py](../tools/a53/battery_end.py)
calculates candidate levels from a discharge trace.

## Today

| | In play | Lid closed |
| --- | --- | --- |
| Warning | The light turns red at 35% (Settings > Battery > BATTERY LIGHT) and "Battery low. Plug in." shows once. The menu shows the percent | None |
| Saving | RetroArch writes changed battery saves [every 10 s](IDLE_MEMORY.md) | The game is frozen. After AUTO SHUTDOWN (15 minutes) it is saved and the handheld is off |
| At the end | The power goes, as if the battery were pulled | The same, if it comes before AUTO SHUTDOWN ends |

What the cut costs: the play since the last in-game save (at most about 10 s more for one RetroArch had not written),
the place in the game, and no [note to go back into it](RECENT_GAMES.md#going-on-after-power-off). Ports and DOS keep
only what they saved themselves. A write cut in the middle can lose a save file on builds before 19
(the exFAT fix).

**The power chip** (AXP717, [datasheet](https://server7.whycan.com/files/members/3946/AXP717_Datasheet_V1.2_en.pdf), not
checked on a unit): it switches off when the system voltage falls under VOFF, 2.6 V unless set otherwise. Its gauge's warning
(10%) and shutdown (1%) levels only raise interrupts. The battery pack's own protection may cut first. The cutoff on the handheld is still unknown.
[Deep sleep](DEEP_SLEEP.md) has its own 10% limit.

## What others do

| Who | What | Read |
| --- | --- | --- |
| [Onion](https://github.com/OnionUI/Onion) | Warns at a low percent (`batmon`), and `keymon` ends RetroArch or DraStic at 4% so that the auto save state is written. One reading decides, and only with auto save state on | Source |
| [ROCKNIX](https://github.com/ROCKNIX/distribution) | `battery_led_status` colors and blinks the light on some devices. No switch-off found in the packages searched | Source, in part |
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

**P, V-low and V-high need measurements under load.** P is the lowest percent with 5 minutes left. Exit,
save and copying at their limits take 196 s (26, 100 and 70), and each time a cable comes and goes after the first call
costs one more reading; after that call one reading is enough. A first guess is 5%.

**Is that early enough?** The slowest save measured was a Dreamcast state, safe after 4.4 s (worst 5.9), 2.8 s (3.9)
with [the save written behind the menu](RETURN_PATH.md). The limit for a live save is 21 s. Switch-off to really off has
never been timed. The 5 minutes above cover the limits, not these usual times.

**A second warning** goes to RetroArch after two low readings at P + 5 (at least 10%) or two empty readings.
It shows "Battery low. Plug in." through the message command the [screen limits](PLAYTIME.md) use.
This extra warning is off during standby. The normal warning can also appear in the menu or over
a game running under the kiosk.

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

**If shutdown fails or a charger cancels it**, `bird-powerstate` can ask again on the next empty reading.
If the request went unanswered and the battery still reads empty after 5 minutes, it asks again.

**The note to go on is left only when every save is complete and the game has ended.** After a failed or forced save the
next start opens the menu, and what was copied stays in `Bird/unsaved`, as after Shutdown.

**Updates** need nothing new: they already refuse to begin below 20% (30% on the handheld unless charging).

**Deep sleep**, in no build, must not begin near P: `bird-powerstate` does not run during it. It keeps 10% today.

## Cost

A game's start looks up one file in RAM (`/run/bird/battery-empty`), also with the switch off. Nothing on the start, a
press or a frame: no code in the menu or in a game with the switch off. No new wakes above 20%. Below, one
voltage read on a wake that happens anyway, and at most a few 20 s ones while deciding.

## Tests

- `test-battery-empty.py` checks the decision with simulated readings. `test-powerstate.sh` runs the reader.
- `test-launcher-runtime-c.sh` checks that the launcher keeps the resume note while the battery reads empty.
- `check-standby.py` covers the lid, button and cable during a save, a hung game, a full card, a power
  button held through a save and music with the lid closed. The optional third argument adds the
  simulated discharge during play.
