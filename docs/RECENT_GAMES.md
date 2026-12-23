# Recent

The root **Recent**, or **Menu** from anywhere, lists what was opened last, newest first:
games, songs, books, films and apps such as PortMaster. A opens one, a game where it was
left. Menu or B closes the list again, on the row it was opened from. dani asked for it on
2026-12-22, after PaperPlane's list, with both the showing and the number set on the
handheld, and widened it from games to everything on 2026-12-23.

- Opening something again moves it to the front. It is never there twice.
- Moving through menus and changing settings are not activity.
- An empty list is not shown: the root is quiet and Menu does nothing.

State: in the source, host-tested, on no unit. Check [B21](HANDHELD_CHECKS.md).

## What A does

It starts the game the same way as its own row does, so nothing new decides where a
game goes on. RetroArch opens the resume point it wrote when the game was left. DOS
games, PSP, DS, OpenBOR and ports have no automatic resume point in birdOS, so they
start as they always do. Giving them one is separate work.

**The list knows nothing about the player.** The log holds paths, and A hands over the
same request as any other row. Whatever plays the game decides how to resume it, so
birdOS's own player can replace RetroArch without a change to the list, its file or
its setting.

Songs, films and books go on where mpv and KOReader remember them.

Coming back from something opened here returns to the list, with it first.

## The setting

**Manage > Content > RECENT LIST** changes it in place: 9, 18, 36, OFF.

`Bird/state/recent-games` on BIRD-DATA holds it, as a whole number in plain text.

| In the file | Meaning |
| --- | --- |
| no file, or anything else | 9 |
| `0` | Hidden. Menu does nothing |
| `1` to `36` | How many things show |
| above 36, two digits | 36 |

- **One number, not two.** Zero games and hidden are the same thing.
- **9 by default** because nine rows are one screen: no paging, a move redraws two
  rows, and going up from the first row wraps to the last, so every game is at most
  four presses away. PaperPlane shows 20.
- **An on-device settings screen can take it over** without a change here. Write the
  file (temp, sync, rename, as `store_setting()` does). The menu reads it at its next
  start or after any tool, so it may offer every number, not only the row's four.
- **It is not a configurator choice.** An everyday preference stays on the handheld
  ([feature policy](../DEV_PLAN.md#feature-policy)), and there is nothing to leave
  out: the code is about 6 KB inside the menu, and hidden costs one small read a start.
- Hiding stops the showing, not the log. Turned on again, the list is right at once.

## What it costs

| Moment | Before | Now |
| --- | --- | --- |
| Starting a game | Create a temp file, two writes, close, rename | Open, one write, close |
| Starting the newest game again | The same five | Nothing |
| Pressing Menu | Nothing happened | One redraw, no file |
| Menu after a game | | No read: the list travels in the return record under `/run` |
| Menu after a start or a tool | | Two reads behind the menu, after input and Favorites |
| Menu after a start, hidden | | One read |
| Resting | | No wakeup |

Operations, counted by the host test. Times are for B21. The menu program grows
by about 6 KB in both copies and 112 bytes of RAM.

## The log

`Bird/state/recent.txt` was one path, replaced at each launch. It is now a list of
launches, newest last, one [address](MENU.md#addresses) a line: a path, or `app:` and a name. [Installed apps](MENU.md#rows-of-installed-apps) are in it the same way.
Old files are valid as they are.

- **A launch only adds.** It writes a newline, the path and a newline in one write,
  without a sync, so nobody waits for the card. A power cut can lose that line and
  can't touch the ones before it. The old rename without a sync could have lost the
  whole file. The first newline closes a line that a cut left open.
- **Reading is forgiving.** Lines that aren't addresses are skipped. A game that is no
  longer on the card isn't listed, and its line stays in case it comes back.
- **Only the last 8 KiB are read,** about 130 launches. A longer log is tidied to its 64
  newest different games, 6,000 bytes at most, with temp, sync and rename. That
  waits for the card, so it happens only when the menu has rested a minute and dims.
- [Renaming a game](../kernel/rocknix/provision/relocate.py) already corrects every line.
- The cartridge menu ([slot-launcher.c](../launcher/slot-launcher.c)) adds to the same
  log. It has no list yet: its Menu button opens its settings.

## Menu is also the brightness key

Menu and a volume key change the brightness. The list opens when Menu goes down, not
when it comes up, because waiting for the release would delay every press by
as long as the finger stays. If the backlight then changes while Menu is still held,
the menu goes back to where it was. So the list shows for a moment during a
brightness change. At the lowest or highest level nothing changes, and the list stays
open until the next Menu or B.

## Checks

[recent-games-host.c](../kernel/rocknix/tests/recent-games-host.c) runs the real menu
loop over many starts on a pretend card: order, resume from the list, restart,
an app and a song among the games, the setting, the chord, damaged logs, and a power cut at every byte of a launch and
every step of tidying. Drawing is compared with full redraws in
[launcher-runtime-host.c](../kernel/rocknix/tests/launcher-runtime-host.c).
Not covered: a real exFAT card losing power, which the guest in
[USER_STATE_POWER_CUTS](USER_STATE_POWER_CUTS.md) can add.
