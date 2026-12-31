# Clock

Clock, calendar, alarms, timer and stopwatch in one app. Tools has Clock and Calendar; use L1/R1 in Clock to move between the clock, alarms, timer and stopwatch.
State: the [app recipe](build.sh) builds the Clock UI and its waiting helper. The
[display tests](../../kernel/rocknix/tests/test-clock-screen-size.py) and
[isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-clock-first-picture-budgets.py)
cover 720 x 480, 640 x 480 and 720 x 720. These tests use controlled times
and do not establish an installed-image, alarm hardware or handheld result.
Uses the [app kit](../kit/README.md).

## What was there

| | Does | Leaves out |
| --- | --- | --- |
| [TimeUtils](https://community.muos.dev/t/timeutils-clock-countdown-timer-stopwatch/198) (muOS) | Clock, countdown, stopwatch | Its page says nothing of ringing after leaving it, or of sleep |
| [Clock](https://onionui.github.io/docs/4.2/apps/clock) (Onion) | Sets the date and time | Everything else |
| birdOS so far | Keeps UTC, corrected over Wi-Fi | No way to set a time or a city |

Nothing found rings while a game runs. That is the part worth building, so this is our own code, with
the system's time-zone rules and audio library under it.

## What a person gets

- **It rings in a game, in the menu and with the lid closed.** The game goes on and shows one line. A volume key stops it, and
  for an alarm volume up means nine more minutes. Opening the lid stops it too.
- **It switches a turned-off handheld on** 15 seconds before an alarm or timer is due, then rings. The handheld stays on
  afterward. If the chip
  can't be set, the alarm page says it won't ring when turned off. Tried only in part, see [switched off](#switched-off). Whatever was missed is shown on the clock's page.
- **X on the clock page leaves only the time**, in the middle of the screen. Any button brings the page back and does
  nothing else. Alarms and timers ring as usual.
- Eight alarms, once or on chosen days, by the city's own time, across summer time and trips.
- A calendar: one month, today marked. Left or L1 moves back a month, Right or R1 moves forward, Up and Down move a year.
  A returns to today; Y switches the week between Monday and Sunday.
  It holds no appointments.
- A timer that keeps counting through a restart. A stopwatch with 99 laps that runs on after leaving.
- Setting city, date and time, 12 or 24 hours. The clock chip gets the time in UTC, as before. The city counts for this
  app only, the rest of birdOS stays in UTC.
- It starts gently and vibrates. It follows the volume, so at volume 0 it only vibrates.

An alarm nobody stops rings for five minutes, three more times nine minutes apart, and is then noted as missed. A timer
rings for two minutes.

## What it costs

| When | Cost |
| --- | --- |
| Nothing is set | Nothing: no process, no file that is read at start |
| A stopwatch runs | Nothing: it is a start time in `/run/bird/clock-stopwatch` |
| An alarm or timer waits | Nothing at a start or a power off. One static process sleeps on kernel timers. It wakes to ring or to take the standby lock a day before an alarm |
| It rings | One process, the audio library loaded only then |

## How it works

`clock.c` is the screen, `clock-data.c` what is remembered, `ring.c` sound and answers, `clock-wait.c` the waiting.

The app opens the stopwatch file only on the stopwatch page. It keeps a kernel timer only while waiting
for an alarm or countdown. Each second the clock redraws just the digits that changed. If an alarm rang
during standby, the app refreshes the list when it checks that alarm.

- `HOME/clock.tsv` holds the settings, alarms and timer. The app and its helper read the same times from it.
  The helper reads 1 KiB at a time, with a limit of 1 MiB. A file the app writes fits in one read.
- The presence of `HOME/waiting` starts the helper. The times there are for older versions of the app.
  The app puts this file in place before saving the first alarm or timer and removes it after saving the last
  cancellation. A power cut can leave an extra file. If there is nothing to wait for, the helper exits.
  The app writes each new file beside the old one, syncs it, renames it and syncs the folder.
- birdOS starts `clock-wait` through the hook `on waiting` whenever that file exists and the app itself can't run: after it
  ends, after a restart, and while standby has it frozen. At the time it becomes `clock ring`, and afterward itself again.
  Both use the same open standby lock. If the next alarm is more than a day away, the helper releases the lock.
- The clock chip has one alarm. `wake.h` sets it to the next time, 15 seconds early, whenever the clock saves and whenever
  `clock-wait` begins, and clears it when nothing is left. Nothing is added to a start or a power off.
- A timer counts on the clock that nobody can set. After a restart its end as a date is used.
- **Asleep:** standby mutes the speaker, so ringing unmutes it and mutes it again if the lid is still closed.
- **Staying asleep:** standby switches off after 15 minutes. While something is due within a day, `clock-wait` holds a shared lock on
  `/run/bird/stay-on`, and standby then stays asleep, unless the battery is at 10% or less. That half is `stay_on()` in
  `bird-standby.c`, on main since build 16 was frozen, so in the build after it.
- More than 10 minutes late counts as missed, for example after the handheld was off.

## Switched off

With the chip's alarm set 60 seconds ahead and an ordinary power off, the handheld came on by itself, twice of two on one
unit, on the cable. Not tried: on the battery alone, hours ahead, with the lid closed, or with this code.

- The loader does not look at why the handheld started, so a start by alarm goes to Linux like any other.
- Linux's driver (`rtc-sun6i`) clears the alarm and its wake switch at every start. That is why `clock-wait` sets it again,
  and why one alarm can't start the handheld twice.
- Deep sleep, which no build has turned on, clears the chip's alarm after each wake. It has to put it back first
  ([deep sleep](../../docs/DEEP_SLEEP.md)).
- With players, the chip holds the time the clock saved or waited for last.
- With RESUME GAME on LAST, a start by alarm opens the last game, like any start.

`zones.h` is made by `zones.py` from tzdata's `zone1970.tab`.

## On a handheld

- **K1** The clock opens and all four pages work. Time from A in the menu to the first picture.
- **K2** Start a one-minute timer, then a game with RetroArch, then a port: the sound is over the game, the line is readable, and the volume key
  stops it without changing the volume. Again in the menu.
- **K3** Set an alarm in the app, switch off and leave it: it starts by itself and rings on time. With the cable out, then
  with the lid closed, then eight hours ahead. After each, switch off again: it stays off.
- **K4** With the standby change: a 20-minute timer, lid closed. It rings, and opening the lid stops it. Battery level before and after eight
  hours asleep with an alarm set, unplugged.
- **K5** Set the date, switch off, wait a minute, start without Wi-Fi: is it still right?
