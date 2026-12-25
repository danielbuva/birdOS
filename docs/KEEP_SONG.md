# Keep this song

Hear a tune you like in a game, keep it, and play it later from **Listen > Game songs**, also with the lid closed.

State: on `main` behind a switch that is **off**, tested on a computer with six real cores. In no
build, on no unit. Turn it on with the word `on` in `Bird/state/keep-song` on BIRD-DATA.
It is a row of the [menu in games](GAME_MENU.md), which is off as well until C has run it.

## What it does

A song is not a recording. It is the game's exact state at that moment. To play it, the same core
starts the same game from there and nobody presses a button, so the music goes on
as the console would play it, without a loop to find and in full quality.

- **Keep:** the state is written beside the running game and the screen says "Song kept".
- **Play:** a still picture of the game with a line of help. **A** marks the end of the tune, which then starts again from the beginning. A again takes the
  mark away. The mark is stored in the song. **B** goes back.
- **Sleep:** closing the lid turns the screen off and the song plays on.

**It changes nothing in the game.** While a song plays there is no save, state,
achievement, rewind or shortcut, and the frontend is told not to write (`-Mnoload-nosave`).

## Limits a person will notice

- The game really runs. An enemy can reach the hero or a timer can run out, and then the tune changes. A pause screen or
  a quiet spot keeps best. That is what the mark is for.
- Sound effects are part of it.
- A song needs its game on the card, and the same core and version. After an update that changes a core's states it says "TOO OLD.  B: BACK".
  Nothing is lost but the song.
- GB, GBC, SGB, GBA, NES, SNES, MD, Master System, Game Gear and PCE. No others yet.

## The file

`MEDIA/LISTEN/Game songs/NAME N.song`, 3 to 68 KB in the test. Lines: `BIRDSONG1`, the game below ROMS, the core,
the loop's length in frames (0 for none), "size packed crc". After them the state, compressed with zlib. A
player that isn't ours can't open it. The game's owner ([bird-run.h](../tools/system/bird-run.h)) reads only the first three lines, and refuses
anything that isn't a plain path into a folder it knows. The rest is
[bird-song.h](../tools/system/bird-song.h).

After a game in which a song was kept, the [catalogue](LIBRARY_INDEX.md) is made again in the background.

## What it costs

Off, or on and not used: nothing at start-up, and one test for each picture. Keeping a song makes
one state and writes it, on the game's own thread, so expect one hitch as when saving a state. KS4 measures it.

## For the menu in games

`content.h` has `bird_song_can()` (show the row?) and `bird_song_keep()` (do it, true if kept), both for the main
thread. The menu must not open while `bird_song_on()`. The [row](GAME_MENU.md) is there and
off like that menu. `check-song.py` asks through RetroArch's command `STREAMING_TOGGLE`, which has no button.

## Tests

`test-bird-recap.py` (the file, damage), `test-song-launch.py` (the request) and
`tools/system/check-song.py` (the real frontend, in the build container).

## On C

- **KS1** Keep a song in a GB, a GBA, a SNES and an MD game. Each is in Listen > Game songs after the game and sounds as it did there.
- **KS2** A marks and unmarks the end, the tune goes round without a click, and the mark is there the next time.
- **KS3** Close the lid: the screen is off and the sound goes on for ten minutes. Open it: the picture is back. Note the battery's drain.
- **KS4** Listen for the hitch when a song is kept, and count late frames then. C, build 20: five songs kept in V-Rally 3 (GBA) and in Yoshi's Island (SNES), no late picture within half a second of any. The ear is owed.
- **KS5** (passed on C with build 20, 5 plays in GBA, 1 in SNES) Date and content of the game's saves and states are the same after its song was played.
- **KS6** Move the game's file away: the song goes back to the menu, without a hang.
- **KS7** B, Select+Start and the Power button each end a song. **Up to build 21 Select+Start doesn't end a GBA song: it is killed after 4.1 s**, 5 of 5 on C, nothing lost. A SNES song ends in 118 ms.
  Every system with a drawing thread has it, because a song draws nothing. [Repaired on `main`](RETURN_PATH.md#counted-again-2026-12-24).
