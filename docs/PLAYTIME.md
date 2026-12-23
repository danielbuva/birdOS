# Playtime and screen time

How long each game was played, per system, day and week, how long the screen was on, and limits a
person sets for themselves or a child. An optional [app](APPS.md). Nothing leaves the card.

## State, 23 December 2026

| Part | State |
| --- | --- |
| The app: [counting](../apps/playtime/playtime.c), [screens](../apps/playtime/screen.c), [recipe](../apps/playtime/build.sh) | On main. Builds into an 80 KB package. Host-tested, the screens also as an ARM program in an emulator |
| Recorder hooks and the [limit program](../tools/system/bird-playlimit.c) in the base | On branch `dani/project-thread-v32bbo` until build 16 is frozen. Host-tested |
| On a handheld | Nothing tried |

## What others show

| | Shows | Limits |
| --- | --- | --- |
| [muOS](https://muos.dev/tour/modules/muxactivity) | Per game: total, average, longest and last session, launches, core, device; "play styles" | None found |
| [Onion](https://onionui.github.io/docs/apps/activity-tracker) | Per game: total, average, launches; total overall | None found |
| [Switch](https://en-americas-support.nintendo.com/app/answers/detail/p/989/c/868/a_id/22508) | Who played what and how long, in a phone app | Daily time, bedtime; a notice or sleep at the limit, extension by the parent |

We keep total, today, last 7 days, sessions and last played per game, the same per system, and
screen and play time per day. Play styles, averages of averages and per-core figures are left out.

## The journal

One file, `Bird/state/play-log` on BIRD-DATA, written only while the installed list
(`Bird/apps/installed.tsv`) has a `use ... play-log` line. Sync and achievements may read it.

```text
<type> <boot: 8 hex> <seconds since boot> <clock, Unix seconds>[ <address or exit status>]
```

| Type | Written by | When |
| --- | --- | --- |
| `g` | supervisor.sh | Something starts. The rest of the line is its [address](MENU.md#addresses) |
| `e` | supervisor.sh | It ended. The rest is the exit status |
| `q` | supervisor.sh | Restart or power off |
| `s`, `w` | bird-standby | Asleep, awake |
| `a` | bird-powerstate | The battery moved by a percent |

Each line has a newline before and after it, one write, no wait for the card (except `s`, where the
screen is already off). A reader skips anything else and a last line without its end.

`/run/bird/playing` holds the address while something runs and is empty otherwise. "Ended" does not
mean the saves are on the card: they may still be written behind the menu (`/run/bird/unsaved-*`).

## Counting

- **Durations come from the clock since boot**, which no setting can move. Only the day a time
  belongs to comes from the wall clock.
- **A wrong clock:** the latest believable clock of a boot dates all of that boot, so setting it
  repairs what came before. A boot that never had one counts in the totals, on no day.
- **Sleep and a closed lid** are taken out of game and screen time. The game is frozen then.
- **A crash or an empty battery:** the game lasts until the last line of that boot, at most one
  battery percent short while discharging.
- **Screen time** is the time since boot without sleep, in the menu, in games and in players.
  Music playing with the lid closed counts as neither.
- **Playtime** is games and ports. Books, films, music and apps count as screen time only.

`bird-playtime` moves finished boots into `playtime-totals` in its own folder on ext4 when someone
opens it, and remembers which boots it holds, so a power cut counts none twice. The running boot
stays in the journal. It never runs by itself. Days are kept for 400 days, a game's days for 62,
a game's totals for good. The journal grows by a few KB a day of use.

## Screens

**Tools > PLAYTIME:** games, systems and days, switched with L1 and R1. X switches between all time,
the last 7 days and today. A on a game (all time) shows how often and how long on average.

**Manage > System > SCREEN LIMITS:** screen time a day, bedtime and morning, what happens at the
limit, a code, and what is used today. Left and right change a value. With a code set, the page
asks for it first.

## Limits

`Bird/state/play-limit`, written by the app: `daily=MINUTES` (screen time), `bedtime=HHMM`,
`morning=HHMM`, `sleep=0|1`, `code=`. No file, no limit. `bird-playlimit`, part of the base,
runs only with that file and the app installed:

- **A running game is never closed and no save is touched.** Five minutes before and at the limit
  RetroArch shows a message and the red light blinks. Other programs get only the light.
- **Starting something after the limit** shows "Time is up". A gives 15 minutes more, after the
  code if one is set. B goes back to the menu.
- **With sleep chosen** the handheld sleeps a minute after the limit. The game is frozen in memory.
  Every waking gives another minute to save.

A failure of the limit program lets the game start: it must not lock a handheld. The code is stored
as plain text on the card and stops a child, not someone with a computer. Without a believable
clock the daily limit counts the running boot only and bedtime is off.

## What it costs

Estimates, nothing measured on a handheld. Without the app: one failed open at each game start and
end, sleep, wake and battery step. With it: one small read and one append at those moments, with
builtins in the supervisor, and no new process, timer or wakeup.

With a limit set a start also runs the gate, which reads the totals and the journal (an estimate
of a few milliseconds), and one watcher sleeps beside the game on one timer. [On a handheld](#on-a-handheld) lists what to check before it ships.

## On a handheld

1. Time a game start and return with and without the app, several runs each.
2. Play ten minutes with the lid closed for five of them: the game shows five.
3. Pull the power during a game: the time is there, short by at most a battery percent.
4. Play on the battery: `a` lines appear as the percent drops.
5. Set 30 minutes a day: the RetroArch message and the light come, the next start asks, and with
   sleep chosen the handheld sleeps and wakes without losing the game.
6. Time a start with a limit set against one without.
