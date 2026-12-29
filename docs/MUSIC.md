# Sound that goes on

Radio, and songs, books and shows from Listen, keep playing after the screen
that started them is left. One program keeps them: `bird-music`
(`tools/music`). Built and tested on a computer; nothing here has been tried on
a handheld.

## What the person sees

- **Setting:** Settings > Screen & sound > BACKGROUND PLAY, on unless turned off. It covers
  anything under Listen.
- **Radio:** B on its first page leaves and the station plays on. X stops it.
- **A file from Listen:** B in the player leaves and it plays on, followed by
  the later files of its folder. Start quits and stops.
- **Menu panel:** while something plays it has a row for pause and play. Left
  and right go to the file before or after. The panel's title is the name. The row
  has the place of the Settings row, so the panel stays at six rows.
- **In-game menu:** pause or play, next, music volume, and what the music does
  in games: quieter (35%, the default), as loud, or pause.
- **A film, a TV channel or an app with its own sound** pauses it. A new song
  from Listen takes its place.
- **A game** has sound of its own, so both sound at once: the music at 35% of
  its volume (QUIETER), as it was (AS LOUD), or paused until the game is left
  (PAUSE). The game's sound is not turned down.
- **A closed lid** turns the screen off and Listen plays on (Settings > Screen & sound >
  LID AUDIO, on unless turned off). An open game or film is stopped where it
  is, after the save the lid always does, and only the sound goes on. Opening the
  lid brings it back. Quit > Sleep and a press of Power do the same.
- **When the sound ends or is paused,** the handheld sleeps as usual 30 seconds
  later, so that skipping a song doesn't put it to sleep.
- **Headphones pulled out or Bluetooth headphones lost** with the lid closed
  pause it, so it doesn't play into a bag.
- **Volume buttons** work with the lid closed. No other button does.
- **LID AUDIO off:** closing the lid sleeps as it does without sound. Music
  pauses and goes on after waking.
- **A low battery** ends it: at 10% or less and not charging, the handheld goes
  to its ordinary standby and the music is stopped.
- **Power off** ends it. A file's place is saved first.

## How it works

- `bird-music` runs only while there is something to play, as a service of
  bird-init, with one `mpv` that has no picture. It ends when the last file is
  over, when stopped, after half an hour paused, or with the station's sleep
  timer. Power off sends SIGTERM. A file's `mpv` is asked to quit, which saves
  its place (waited for at most 1 s). A stream has no place and is killed.
- It takes one-line datagrams on `/run/bird/music.sock` and writes
  `/run/bird/music.now`: state (`playing` or `paused`), name, volume, the games
  choice, and the address or path, a line each. The file is gone when nothing
  plays. Names are in `tools/system/bird-music.h`.
- Radio drives the player itself while it is open, then hands it over. Its
  stream is reopened if it drops. Wi-Fi is held only while a stream sounds.
- The lid rule is in `tools/system/bird-standby.c`. The keeper holds a lock on
  `/run/bird/music-awake` while it sounds. The Listen player and Radio hold
  `/run/bird/stay-awake`, the lock of [APPS](APPS.md). Neither does with the
  setting off (`Bird/state/lid-sound`). Closed with only the keeper's lock, the
  foreground app is frozen and the processor and graphics clocks go to their
  lowest. An app that holds `stay-awake` itself keeps running. With the setting
  off the music rests beside such an app too.
- Time with the lid closed doesn't count as screen time.
- `bird-scope` says what starts (`content game|listen|watch|app`), so the
  keeper can lower, pause or end. A menu with nothing playing pays one failed
  send.
- A game's own sound is not delayed by this: the one audio process takes the
  smallest latency any stream asks for.

## Cost and what is owed

On a computer, `mpv` playing an MP3 with no picture took 59 MB of memory (18 MB
its own, the rest shared libraries) and about 1% of one core. A handheld's
memory, processor, battery use and sound in heavy games are not measured. Nor is
battery use per hour with the lid closed.
