# From one game straight to another

Hold **Menu** and tap **Select**: the name of the game played before this one appears. Tap
again for the one before that. Let go of Menu and it starts, without the menu in between. A
quick tap and release goes back to the previous game. **B** leaves
everything as it is, and so does stopping on the game that is running, the last stop of a
round, or waiting ten seconds. So does Start, but Menu + Start is also RetroArch's own way out and asks to be pressed again.

**Off.** It works only while `/run/bird/game-switch` exists, so until the next start, and until
[C has tried it](#on-c). Host-tested and tried in an ARM guest on 2026-12-24, in no build
and on no unit. Asked for by the owner after a look at other systems.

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

`touch /run/bird/game-switch` after each start. Leave `quick-close` off.

1. **GS1** GB to SNES, back, and on, ten times. Each goes on where it was left. Note from the end of the first to `provider` of the second in
   the content log, and by film from letting go of Menu to the second game's first picture. Compare with Select+Start, Up and A.
2. **GS2** (all but the name passed) Taps: one, two, a whole round, B, Start, and a quick tap with nothing read. The name is legible in RetroArch and in a PSP game, and stays long enough.
3. **GS3** DS or PSP to a RetroArch game, then out: the menu's picture is whole. The other way round too.
4. **GS4** Dreamcast or N64 to another heavy game: the first one's save is compressed meanwhile, for up to 4 s. No sound breaks in the second that a start from the menu doesn't have.
5. **GS5** A port to a game and back.
6. **GS6** (passed) Menu+Select+Start still recovers, Select+Start still leaves, Menu+volume still dims. B held in play and then the chord: it still opens.
7. **GS7** Choose Shutdown over SSH during a switch: it goes off, and both games go on where they were.
8. **GS8** Decide with the owner whether the taps and the wording are right. Then remove the file check, so it is on for everyone.
