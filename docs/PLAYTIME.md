# Playtime and screen time

How long each game was played, per system, day, week and month, a year in review, how long the
screen was on, and limits a person sets for themselves or a child. An optional [app](APPS.md). Nothing leaves the card.

## State, December 23, 2026

| Part | State |
| --- | --- |
| The app: [counting](../apps/playtime/playtime.c), [screens](../apps/playtime/screen.c), [recipe](../apps/playtime/build.sh) | On main. Builds into an 80 KB package. Host-tested, the screens also as an ARM program in an emulator |
| Recorder hooks and the [limit program](../tools/system/bird-playlimit.c) in the base | In build 17, on A since 2026-12-24. Host-tested |
| History, game details, year in review and its picture | On main, for build 20. Host-tested with stand-in box art |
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
| `u` | supervisor.sh, with player profiles | Written in one write directly before a `g`: who that start is. The rest is the person's id. None for the first person |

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
- **People:** a start belongs to the person its `u` line names, only that one start, so nothing is
  carried across boots or journal trimming. Screen time and limits are the whole handheld's. The
  app shows the person chosen now (`Bird/state/player`, no file or `1`: the first) with their name
  from `Bird/players/names` (`ID<tab>NAME<tab>KIND`). Guests count together.
- **Screen time** is the time since boot without sleep, in the menu, in games and in players.
  Music playing with the lid closed counts as neither.
- **Playtime** is games and ports. Books, films, music and apps count as screen time only. When the time is up,
  Moonlight is refused as a game is; other apps still open.

`bird-playtime` moves finished boots into `playtime-totals` in its own folder on ext4 when someone
opens it, and remembers which boots it holds, so a power cut counts none twice. The running boot
stays in the journal. If either file can't be opened, it stops and both stay as they were. In a damaged one every whole line
still counts, once, and the damaged file stays beside the new one as `playtime-totals.damaged` or
`play-log.damaged`. It never runs by itself. Everything counted is kept for good: screen and
play time per day, each game's time per day, its totals, and when it was first and last started.
Five years of daily play is about 400 KB. The journal grows by a few KB a day of use.

In `playtime-totals`, after `bird-playtime 1`: `b BOOT` counted boots, `d DATE SCREEN PLAY`,
`t SECONDS STARTS LAST PATH`, `f FIRST PATH`, `p DATE SECONDS PATH`. `PATH` has `@ID ` in front
for anyone but the first person. The limit program reads only `b` and `d`, so history costs a
game start nothing.

## Screens

**Tools > PLAYTIME:** four views, switched with L1 and R1.

- **Games** and **systems:** X switches between all time, the last 7 days and today.
- **History:** what was played by day, week (from Monday) or month, switched with X, newest first.
  A opens one: its games, X for systems, with the time played and the screen time.
- **Year:** played time, games and days, the three games played longest with their box art, the
  main system, new games, the longest run of days and the months as bars. Left and right change
  the year. A saves it as a 1440 x 960 PNG in `MEDIA/Photos/My year`, where Photos shows it and
  File sharing can send it. Nothing is uploaded.

A on a game shows its box art, system, time, starts, average, first and last start, this year and
the last 30 days. Box art is read from the [scraper's files](SCRAPER.md#the-files) if they are
there. Without them the system's name stands in its place.

`bird-playtime history day|week|month` and `year YYYY` print the same for scripts and tests.

**Settings > System > SCREEN TIME LIMITS:** screen time a day, bedtime and morning, what happens at the
limit, a code, and what is used today. Left and right change a value. With a code set, the page
asks for it first. A code that isn't four buttons, which only damage leaves, counts as none. If the
file held more than the page understands, the first change keeps it as `play-limit.damaged`.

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

History, the year and its picture are worked out only while the app is open: no new writer, hook,
process or timer. On a computer, with five made-up years of daily play, opening took 0.05 s at
most and the limit's gate 0.003 s.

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
7. After a few days of play: History and Year against what was played. Time from opening the app
   to the first list.
8. With the scraper's pictures on the card: the box art of a game and on the year, its colors and
   shape. Without the scraper: the system's name stands there.
9. Save the year's picture, open it in Photos, fetch it with File sharing on a phone.
10. With a limit set, use a base from build 20: an older limit program drops the history when it
    counts.
