# Recent

The root **Recent** lists what was opened last, newest first:
games, songs, books, films and apps such as PortMaster. A opens one, a game where it was
left. B closes the list again, on the row it was opened from. The Menu button led here until
2026-12-24 and now opens the [quick panel](MENU.md#the-quick-panel). The owner asked for the list on
2026-12-22, after PaperPlane's list, with both the showing and the number set on the
handheld, and widened it from games to everything on 2026-12-23.

- Opening something again moves it to the front. It is never there twice.
- Moving through menus and changing settings are not activity.
- An empty list is not shown: the root is quiet.

State: in the source, host-tested, on no unit. Check B21.

## What A does

It starts the game the same way as its own row does, so nothing new decides where a
game goes on. RetroArch opens the resume point it wrote when the game was left, and so does
[PPSSPP](#psp-games-go-on-too). DOS games, DS, OpenBOR and ports have no automatic resume
point in birdOS, so they start as they always do. Giving them one is separate work.

**The list knows nothing about the player.** The log holds paths, and A hands over the
same request as any other row. Whatever plays the game decides how to resume it, so
birdOS's own player can replace RetroArch without a change to the list, its file or
its setting.

Songs, films and books go on where mpv and KOReader remember them.

Coming back from something opened here returns to the list, with it first.

[Menu held and Select tapped](GAME_SWITCH.md) walks the games of this list from inside a game (a
trial, off).

## The setting

**Settings > Appearance > RECENT LIST** changes it in place: 9, 18, 36, OFF.

`Bird/state/recent-games` on BIRD-DATA holds it, as a whole number in plain text.

| In the file | Meaning |
| --- | --- |
| no file, or anything else | 9 |
| `0` | Hidden |
| `1` to `36` | How many things show |
| above 36, two digits | 36 |

- **One number, not two.** Zero games and hidden are the same thing.
- **9 by default** because nine rows are one screen: no paging, a move redraws two
  rows, and going up from the first row wraps to the last, so every game is at most
  four presses away.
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
| Opening it | Nothing to open | One redraw, no file |
| Recent after a game | | No read: the list travels in the return record under `/run` |
| Recent after a start or a tool | | Two reads behind the menu, after input and Favorites |
| A start, hidden | | One read |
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

## Going on after power-off

**Hold Power in a game** and it is saved and switched off. The next start goes back into it.

1. The press sleeps at once, as always. Let go and it only sleeps.
2. Held one second longer, `bird-fixed-controls` runs `bird-suspend.sh power hold`. The sleeping
   [bird-standby](../tools/system/bird-standby.c) takes it as a wake that means "off": it ends the game through the normal exit, waits for
   every save, writes the note and starts the ordinary shutdown. All behind the dark screen, also on a cable or a TV.
3. A save that fails lights the screen again and leaves the unit on. So does a press during the save.
4. The 15-minute switch-off after a closed lid is the same code and leaves the same note.

The power chip cuts by itself after about 6 seconds. That is the hard cut it always was: the last
background save survives and there is no note.

**The note** is `Bird/state/resume`: the path of the game, the last line of the log. It is written after the saves
and only for a PSP game or a RetroArch game other than DOS, because nothing else opens where it was left.
If the last line contains zero bytes or the card returns a short read, there is no note.
An older line cannot identify the game that just closed. Quit > Shutdown leaves no note either.

**The next start.** The menu comes up exactly as it always does. When the card is ready it looks for the note, removes it
first (so a game that hangs is not opened twice), selects the game in its list and queues it as a
[pending launch](../ACTIVE_PATH.md). It goes the way of any other A press. A game that is gone, or any button pressed or held during the
start, means the menu. Without a note this is one failed open after the menu is usable. After the game the menu is on its row.

**RESUME GAME: LAST** opens the last game at every start, also after quitting to the menu and an ordinary
shutdown (2026-12-25). With a note the start is as above. Without one, the menu takes the newest game in
this log, passing over songs, films, books and apps. A DS or DOS game or a port starts from its title screen,
as A on its row would. The menu comes up instead with a button pressed or held, a locked menu, any player but
the first, RECENT LIST off, an empty battery without a charger, or a newest game that the card no longer has.
`Bird/state/resume-game` holds `always` (ON is no file or anything else, OFF is `off`).

A game that freezes the handheld is not opened twice: before it opens a game by itself under LAST, the menu
writes `Bird/state/resume-tried`, and the next menu that follows a game or a tool removes it. A start that finds
it stays in the menu, and so does every start until a game has been left for the menu. So a hard power cut
during play also means one trip through the menu. Cost: ON and OFF gain one failed open after the menu is
usable. LAST adds one read of the log and one small synced write before the game starts, not before the menu.

State: on `main`, host-tested, in no build, on no unit. The menu still shows before the game; starting on the
game's last picture instead is designed and not built.

The [plain rows](MENU.md) are **Settings > Games > RESUME GAME**, **Settings > Battery > AUTO SHUTDOWN**
(5 minutes to 4 hours, for menu and game alike; no "never", because an empty battery saves nothing) and
**Settings > Battery > AUTO SLEEP**. It counts
from the moment the menu dims with one timer, not on a cable, and wakes the menu no more often than before.

**Auto sleep until someone chooses** (2026-12-23): off in a development build, on in a release build, always a
setting. Release builds start at 10 minutes; the length is our choice. `release.sh` makes a release build when the keys folder
holds a file named `release`, and only the two copies of the menu differ. Every choice is written to `Bird/state/auto-sleep`,
off as `0`, so an update to the other kind of build keeps it. Without that file the default counts. Build 17 still removes
the file for off, so an off chosen there has to be chosen again if a release build follows.

One-second hold, automatic sleep and the return at start are how [MinUI](https://github.com/ProClifo/MinUI-Auto) works. The code is ours.

**On a handheld**, on build 17 or later (A), with a copy of a save:

- **H1** Tap Power in a Game Boy Advance game: dark at once, a second tap brings it back. Same time to a lit screen as before.
- **H2** Hold it until 1 second after dark, let go. Time until the light goes out. Start: the menu shows, then the game where it was. Film it for the time.
- **H3** The same in a big Nintendo 64 or Dreamcast game: the save must finish well inside the 6 seconds in which someone may still hold the button. Hold 5 seconds on purpose.
- **H4** Hold any button while it starts: it stays in the menu, and the next start does too. A port and DOS: saved as they are, then the menu.
- **H5** Auto sleep 5 minutes on battery: no flash of light before it sleeps, a press wakes it on the same row. On a cable it stays awake. A development build nobody changed shows AUTO SLEEP: OFF.
- **H7** RESUME GAME: LAST. Play a Game Boy game, quit to the menu, shut down, start: the game opens. Hold a button
  while starting: the menu. Play a DS game last: its title screen. Film one start for the time to a playable game.
- **H6** AUTO SHUTDOWN 5 minutes, on battery: close the lid on a Game Boy Advance game. The light stays for 5 minutes, then goes out, and Power starts it back into the game. The same once from the menu. Set it to 1 HOUR and close the lid for 20 minutes: opening it brings the game back at once. Set it back to 15.

## The last picture

[bird-picture.h](../tools/system/bird-picture.h): the save
writer behind the menu keeps the last game's thumbnail pixels as `Bird/state/resume-picture` (RGB565, at most
320x240), after the state and its PNG are on the card. Off unless the card has `Bird/dev/resume-picture`. Only the
first player, with the menu unlocked. It names the state it was made with, its size and date. The conversion is host-tested. RetroArch with the
patch compiles for x86 and passes `check-handover.py` with the switch off and on (gambatte, 160x144 picture written);
it is in no build and has not run on a handheld.

## A start without the menu

The builds' menu programs are compiled with `-DBIRD_STRAIGHT` ([bird-straight.h](../launcher/bird-straight.h)), 2.7 KB
more in the early menu. A card does it only with the file `Bird/dev/resume-picture`, until the checks below are done. A theme's
early menu shows its menu as before.

- **The word.** With `Bird/dev/resume-picture`, bird-standby writes it just before it asks for the power off, and clears it if that fails, when a game was left
  for the next start or RESUME GAME is LAST. It is [0x07000100](MENU.md#the-first-picture): half fixed, half from the release name.
  Quit > Shutdown from the menu doesn't write it.
- **The start.** The menu program clears the word first, and shows the menu if that fails. So one word gives one
  black start at most. It also shows the menu for another release's word, during a new build's try (0x0700011c), and
  after a start the loader counted as unfinished.
- **Black.** The menu is drawn into memory, not onto the screen. `/run/bird/bird-black-ready` is written and
  `black_frame_visible` logged, never `bird-first-frame-ready`. So the supervisor takes it for no drawn menu; it
  runs the game all the same, and judges health by the next menu that draws.
- **The end of black.** A button: the menu, and the game is dropped. No card after 1.0 s: the menu (the game still
  opens from it when the card comes, as today). No game to open, or it can't be started: the menu. Otherwise the
  picture, or the game's name without one, and the hand-over.
- **After the hand-over** no program of ours listens, so a button can't cancel the game any more. If the game never
  draws, the picture stays until its program ends and the menu starts again.
- **The limit.** After a black start the game's starter ([bird-owner.h](../tools/system/bird-owner.h)) has 10 s to
  reach the emulator. Time on a screen that waits for the person doesn't count. Then its own TERM ends the waits, the
  game is not started and the menu comes. Only the game of a black start has it: the starter takes the mark
  `bird-black-ready` away as it reads it, and so does a black start that ends in the menu. It leaves `/run/bird/bird-black-timeout`, and the menu then keeps the mark
  by which RESUME GAME: LAST doesn't open that game again. Never KILL: saves are settled on the way. It can't end a read
  that hangs in Linux itself, a shell that never reaches the starter, or a wait for the save lock: `flock` doesn't see
  the TERM, so while a long copy holds it the picture stays until that ends.
- **The early first game** ([bird-first.h](../tools/system/bird-first.h)) takes a black start's game too: it
  accepts the empty `bird-black-ready` where it wants the empty first-frame mark.

Both sides use the clock's `nvmem` file. The word lasted over an ordinary restart on A, written from the running system.
Not checked anywhere but the computer: opening the file this early and its cost, the word lasting over a switch-off, and how the
picture's size sits against the game's own.

## PSP games go on too

Build 17 has the code but never uses it: PPSSPP's environment ends before `BIRD_SAVE_WRITER=1`, so it neither keeps
nor opens a point. The fix is tested with the whole PPSSPP on a computer and comes with build 19.

Leaving a PSP game, by the buttons or by Exit in its own menu, copies its state to RAM. The
[writer behind the menu](RETURN_PATH.md#saving-behind-the-menu) compresses it to `<game>_resume.ppst` beside the slots.
The next start opens it, from RAM if the card doesn't have it yet. Nothing is said about it on the screen.

A point is used only when it fits, and one that doesn't is never deleted:

- **A newer save wins.** The point names the game's save folders as they were: names, sizes and dates, to a hundredth of a second. If a sync, a
  phone or a computer changed them, the game starts normally and its own menu offers the new save. The folder is
  `ROMS/PSP/PSP/SAVEDATA`. A game that keeps saves under another disc's code is not covered.
- **One that can't be read** (damaged, or from another PPSSPP) costs one restart of the game, once. One that took PPSSPP
  down is not tried a second time.
- The refused point moves to the last slot if that is free, else to `<game>_kept.ppst`.
- **Up to build 20 the first PSP game on a card keeps no point,** nor does the first after one of nine lines was changed
  in PPSSPP's own settings: the game started through the old script, which has no writer. Seen on C with 20 (2026-12-25),
  in-game saves were whole. Since then the quick start puts the settings right itself. A card whose `system.cfg` sets
  options for the PSP by hand still goes through the script.
- No point is made without room in RAM, in network play, in hardcore achievements, or before the game runs. The one
  before stays.

**The point is read while the game starts** ([psp-ahead.patch](../tools/system/psp-ahead.patch)). Recorded on C, the point took 0.26 s to
read and unpack on one processor core, and that began only after the game was loaded. Until it was done the game ran from
its beginning. Now a thread of its own reads it from the program's first moment, and gives way to the game's start where both want a
processor core. (PPSSPP's own worker was tried first: the game's start waits until that has nothing left to do, 70 ms.) Whether it fits is still
decided only when the game is loaded, and only for the very file that was read: if the writer has put a newer one in its place meanwhile,
that one is read as before. If the program ends while it reads ahead, the next start doesn't read ahead.

**A texture with several levels is made once** ([psp-levels.patch](../tools/system/psp-levels.patch)). Mesa made each of them twice and copied it on
the processor in between, some 45 ms of an opening, and as long as each such texture takes in play (14 ms at 256x256 on C).

On C, both together against the program before, December 28, 2026, build 33 with a trial program laid over it in memory. Milliseconds from A in
the menu, middle and worst:

| Going on where it was left | Openings each | First new picture of the position, before | After | Position in the game, before | After |
| --- | ---: | ---: | ---: | ---: | ---: |
| Racing game | 10 | 1,044 / 1,072 | 789 / 831 | 721 | 493 |
| Action game | 10 | 915 / 1,006 | 670 / 693 | 859 | 632 |
| Racing game, nothing in memory | 3 | 1,579 / 1,658 | 1,294 / 1,309 | 1,244 | 986 |

The game itself is loaded 51 to 73 ms later and its first sound comes 41 to 59 ms later, because both now share the four cores. Leaving takes as
long as before, and the memory in use is the same.

**The game's own loading starts before its window** ([psp-early.patch](../tools/system/psp-early.patch)). On C, the same day and in the same way,
against the program of the table above, middle and worst of ten: racing game 793 / 814 to 764 / 863 ms, action game 633 / 645 to 597 / 624, racing
game with nothing in memory 1,324 to 1,108 (three each), a game without a position 600 to 493 (five each). With a position most of the gain is lost
again: the game is loaded after 0.30 s, but its point is only in after 0.39.

So [psp-frames.patch](../tools/system/psp-frames.patch) unpacks the point with three threads. The writer makes frames of 8 MB with a list of their
sizes in front ([bird-psp-frames.h](../tools/system/bird-psp-frames.h)). zstd skips such a list, so every PPSSPP reads the file as before, and a point from
before is read by one thread. On C, both programs opening the same new points (not the ones above), middle and worst of ten: racing game 926 / 968
to 844 / 885 ms, action game 796 / 830 to 750 / 772, racing game with nothing in memory 1,460 to 1,300 (three each). The price is paid before
that: the racing game's first sound comes 45 ms later, 307 instead of 262, because three threads take the cores while it is loaded. Old and new
points opened both ways, and writing one takes no longer.

**Leaving a game before its point is in keeps the point.** Until then the mark that stands beside a point while it is loaded stayed behind, and the
next start took the point for one that had taken PPSSPP down: the game began anew and the point went to a slot. On C it happened 0.2 to 0.3 s
after the press.

The code is [bird-psp-resume.h](../tools/system/bird-psp-resume.h) and [bird-psp-write.h](../tools/system/bird-psp-write.h).
[check-psp-resume.py](../tools/cloud/check-psp-resume.py) plays a disc of our own through all of it and kills the writer
60 times. The state is 40 MB in RAM and 0.7 MB on the card for that disc. A real game leaves more.

**On a handheld**, on build 17 or later, with a copy of the saves:

- **PR1** Leave and start a small and a large PSP game ten times each, with this and with the build before, ABBA: seconds from the
  buttons to the menu, and from A to the game. Leaving must not get slower: the copy costs time, but PPSSPP no longer
  [waits up to half a second](RETURN_PATH.md#what-a-psp-game-waited-for) at its end.
- **PR2** Leave and start again at once: it goes on. Save in the game, leave, start: it goes on, and the save is in the game's list.
- **PR3** Hold Power in a PSP game (H2). An old slot from before the update still opens. An hour of play after a resume: sound and speed as usual.
- **PR4** With the achievements app on: a resumed game still earns one.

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
