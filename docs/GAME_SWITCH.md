# From one game straight to another

Hold **Menu** and tap **Select**: the name of the game played before this one appears. Tap
again for the one before that. Let go of Menu and it starts, without the menu in between. A
quick tap and release goes back to the previous game. **B** leaves
everything as it is, and so does stopping on the game that is running, the last stop of a
round, or waiting ten seconds. So does Start, but Menu + Start is also RetroArch's own way out and asks to be pressed again.

**Off.** It works only while `/run/bird/game-switch` exists, so until the next start, and until
[C has tried it](#on-c). Host-tested and tried in an ARM guest on 2026-12-24, in no build
and on no unit. Asked for by the owner after a look at other systems.

## A double tap

Asked for by the owner on 2026-12-26. Tap **Menu** twice for a switcher that can be looked at. The first tap does what it
always did, at once: nothing waits to see whether a second one comes. Off with the chord, by the same file.

| Where | The second tap |
| --- | --- |
| In a game or a port | The [in-game menu](GAME_MENU.md) that just opened becomes a row of [cards side by side](#the-cards): the games played before this one, and to their left what is open now. Left and right pick, **A** goes there, **B** or Menu stays, **D-pad up** closes an open card. A later tap closes the menu as before |
| On the main menu | The [quick panel](MENU.md#the-quick-panel) becomes [Recent](RECENT_GAMES.md), games and apps, with the game left last on top. **A** opens it, **B** goes back to where you were. Before the card is there, Recent opens and fills when it comes |
| In an app | Nothing new. Menu belongs to the app, which has its own way out that keeps unsaved work |
| Kids' lock, RECENT LIST off, nothing else played | Nothing new: the second tap closes what the first opened. With [music playing on](MUSIC.md) the switcher still comes, for its card |

- **How soon.** 350 ms from the first tap's release in a game, 400 ms from press to press on the main menu.
- **In a game** the menu program has the buttons once it is up and sees the second tap itself (within 300 ms). One that
  comes before that is heard by `bird-fixed-controls`, which writes `/run/bird/menu-twice` instead of asking for a second menu.
  The word holds the time on the clock that can't be set, and counts for 2 seconds. The menu looks for it as it opens and once
  more 300 ms later. A second tap it sees itself counts by when the button went down, not by when the menu got to it.
- **The same switch.** The list comes from `bird-scope switch-list`, with every refusal of the chord. A leaves the path in
  `/run/bird/switch-pick` and taps Menu + Select, so the controls start `bird-scope switch`, which takes that game in place of
  the taps. From there it is the chord's own way, and [the same rules for saves](#saves). The program that asks can't be
  started by the menu itself, which is one of the game's programs and ends with it.
- **A choice can't be left behind.** `switch-pick` holds the invocation of the game it was made over, the time, and the
  path. It is taken only over that game and for 2 seconds, and it is deleted by the next `bird-scope switch` whatever
  becomes of it. The menu deletes it itself when the keys can't be written. A choice over the running game that is only too old makes that
  `switch` do nothing, because the keys that started it are the menu's. Any other chord is an ordinary one.

### The cards

- The chosen game's picture is large in the middle and its neighbors, two thirds as large, stand half off the screen. Its
  name and the console's folder name are under it. No title bar: the pictures get the room.
- The row slides with a press and grows the card that reaches the middle; holding a direction glides on. At an end it
  gives a little and settles. It arrives from a little too large.
- While it moves, a picture is copied to the panel as the panel begins a new one (`DRM_IOCTL_WAIT_VBLANK`), so nothing
  tears. At rest nothing is drawn. Not timed on a handheld: 60 pictures a second is the aim, not a measurement.
- With **A** the choice is asked for first, and while the game it was made over ends, the chosen card grows to the
  whole screen (150 ms at most). Nothing waits for it: the word to end stops it at once, and the grown card stays until
  that word comes, at most 1 s, so the old game isn't seen again in between, and a kiosk told `leaving`
  looks every 4 ms for that word instead of every 100. In the guest, A to the game's
  end takes the same with the growth as without it (`GROW_MS=0`), 136 to 162 ms of an emulator's time in three runs each.
- **What is open now** stands left of the earlier games, and the row rests on the last game played, so two taps and **A**
  still go there. **This game** is the one under the menu: **A** goes back to it, **D-pad up** leaves it as QUIT GAME
  does, save and all. **Music** that [plays on](MUSIC.md), a song or a radio station, is left of that: **A** pauses or
  resumes, **D-pad up** stops it at once, the card leaves over the top and the row closes the gap. The hint line says
  `UP CLOSE` on these two only: an earlier game isn't open, so there is nothing to close.
- The running game doesn't shrink into a card: the menu has no picture of it.

- A game rested on for a quarter of a second begins to be read (`bird-scope switch-warm`).
- Pictures are the [scraper's](SCRAPER.md#the-files). A game without one shows its name.

| Cost | |
| --- | --- |
| Start-up | The launcher is about 0.2 KB larger |
| In play | None |
| The first tap | No file is read and no program started. In a game one look for a file that isn't there; on the menu one clock read |
| The second tap | One program for the list, one for reading ahead, and the pictures' files. Not timed on a handheld |

Tested: `test-game-menu.py`, `test-fixed-controls-c.sh`, `test-game-switch.py` and `recent-games-host.c` on a computer. The
whole way, from two taps to the next game and its save, runs in the guest (`tools/cloud/check-game-switch-guest.sh`,
with the real in-game menu and stand-ins for the games). It has run on no handheld.

## What others do

NextUI and spruceOS both have a switcher. Both save, close the emulator and start their
menu program on a page of recent games with pictures. spruceOS reads the page from a JSON list
and waits up to ten seconds for the emulator to end. That is a second menu to load, and the
person looks at a page instead of a game. (Read as ideas. NextUI's license forbids taking its code.)

Ours shows a name over the running game. Nothing is loaded to choose, the game you leave
keeps running until Menu is let go, and the only wait is that game's own end
and the next one's own start.

## What happens

1. `bird-fixed-controls` sees Select go down while Menu is held and starts `bird-scope switch`.
   Once for each hold of Menu, and never while Start is down.
2. That program reads [Recent's log](RECENT_GAMES.md#the-log), leaves out what is no game, is gone from the card
   or has nothing here that plays it, and names the next game through the volume display's
   channel: RetroArch's own message, or a line of text from the compositor.
   The controls have their own view of the mounts, as old as their start, so the program first takes PID 1's: a
   second card comes later (seen on C with a trial's mounts, repaired after 20).
3. At each name it asks Linux to read that game's core and file, up to 32 MB each, while the
   thumb is still on the button. A disc is read as it plays.
4. Menu goes up: it writes `/run/bird/switch-wanted`, with the running game's invocation
   first, and ends the game exactly as Select+Start does.
5. The game's owner (`bird-scope run`) turns that into `/run/bird/switch-next` only if the
   file names its own game, the game ended well, and what it left is whole.
6. The supervisor finds `switch-next` instead of starting the menu, notes the game in Recent and runs it.
7. After the last game the menu opens on that game's row, or on the top of Recent if it was
   opened from there. The supervisor passes its path as the first argument, only to our menu.

## Saves

- The next game starts only after the first has ended **and** its progress is on the card or
  whole in its [claim](RETURN_PATH.md). A game that had to be killed, crashed, or left half a claim brings the menu instead.
- Compression and the write to the card go on behind the next game, as they do behind the menu.
- Going back at once to a game whose save is still on its way goes on from the claim, as
  a second start from the menu does. The guest tries this.
- A power off or restart asked for from outside ends the game and starts no other
  (`/run/bird/switch-stop`).

## When it does nothing

The file is missing. An installed app is open. The game is one that `run-content.sh` runs itself. RECENT LIST
is OFF. The menu is locked for kids (`Bird/state/lock`), who see no Recent.
The newest thing in Recent is no game. There is no second game. [`quick-close`](RETURN_PATH.md) is on too:
the two trials have not been tried together, so try and turn on one at a time.

## Cost

| When | Work |
| --- | --- |
| Start-up | None |
| In play | None. Menu and Select wake the controls program already. Both together cost one file check |
| Unused, at a game's end | One look for a file that isn't there in the owner, one in the supervisor |
| While choosing | One process, which sleeps between presses. The sticks don't wake it |
| Size | About 5 KB in `bird-scope`, 1 KB in the controls, 35 letters in the compositor |

Games that read the pad themselves see Menu and Select too, as with every chord. A game that uses Select sees one tap.

## Tests

- [test-game-switch.py](../kernel/rocknix/tests/test-game-switch.py): the gesture, every reason to do nothing, and the owner's word.
- `fixed-controls-host.c`, `test-stock-root-supervisor.sh`, `recent-games-host.c`: the chord, the way from game to game, and the menu's row.
- [check-game-switch-guest.sh](../tools/cloud/check-game-switch-guest.sh): bird-init, supervisor, controls and owner with a pad the kernel
  made, over five switches and exits, one in the middle of a power off. Games count how often they were played: none was lost.

No RetroArch, graphics chip or real menu ran in the guest, and it says nothing about time.

## On C

**Tried on 2026-12-25 with build 20** and three small test games that count what they save (GB, SNES, GBA): GS1 for five rounds, GS2 and GS6.
From letting go of Menu to the next game's first picture 91 to 144 ms, against about 190 ms plus one's own presses by way of the menu. Every count was
right, every way to stay stayed, and recovery, leaving and brightness work as before.

**One fault: in RetroArch the name comes only when Menu is let go, too late to choose by.** RetroArch read no command at all
while its hotkey button is held, so the brightness line and [zoom](ZOOM.md) waited too. Repaired on `main` after 21 (`bird-input.patch`):
`check-input.py --commands` asks both builds something during the same random presses. Before, an answer took up to 1,093 frames, now
always one, and the game and the hotkeys read the same in all 68 runs (host). Owed: the name seen on C with a build that has it.

**Tried again on 2026-12-26 with build 22,** a DS game and a Game Boy game, twice each way, sound muted. Every game went on where it was left. In ms after
Menu is let go, and over the menu after Start of Select + Start. Over the menu the test asks for the game half a second after the menu is there, faster than a person finds it:

| | New picture | New sound |
| --- | --- | --- |
| DS to Game Boy, by the switch | 183 | 262 |
| Game Boy to DS, by the switch | 604 | 288 |
| DS to Game Boy, over the menu | 842 | 839 |
| Game Boy to DS, over the menu | 1229 | 892 |

By the switch the old game was gone after 87 ms (DS) and 55 ms (Game Boy). Most of the 604 is the DS game's own first picture.

`touch /run/bird/game-switch` after each start. Leave `quick-close` off.

1. **GS1** GB to SNES, back, and on, ten times. Each goes on where it was left. Note from the end of the first to `provider` of the second in
   the content log, and by film from letting go of Menu to the second game's first picture. Compare with Select+Start, Up and A.
2. **GS2** (all but the name passed) Taps: one, two, a whole round, B, Start, and a quick tap with nothing read. The name is legible in RetroArch and in a PSP game, and stays long enough.
3. **GS3** DS or PSP to a RetroArch game, then out: the menu's picture is whole. The other way round too.
4. **GS4** Dreamcast or N64 to another heavy game: the first one's save is compressed meanwhile, for up to 4 s. No sound breaks in the second that a start from the menu doesn't have.
5. **GS5** A port to a game and back.
6. **GS6** (passed) Menu+Select+Start still recovers, Select+Start still leaves, Menu+volume still dims. B held in play and then the chord: it still opens.
7. **GS7** Choose Shutdown over SSH during a switch: it goes off, and both games go on where they were.
8. **DT1** In a Game Boy, SNES and PSP game: tap Menu twice, at your own speed and as fast as you can, twenty times. The switcher opens each time, one tap still opens the menu as fast as with 21, and a tap a second later closes it.
9. **DT2** A in the switcher: the chosen game starts and the one left goes on where it was when opened again. Ten times, with a DS or PSP game among them. B stays, and the sound comes back cleanly.
10. **DT3** On the main menu: twice Menu shows Recent; A, then B from there. In a kid's menu and with RECENT LIST off it only closes the panel.
11. **GS8** Decide with the owner whether the taps and the wording are right. Then remove the file check, so it is on for everyone.
