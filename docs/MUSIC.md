# Sound that goes on

Radio, and songs, books and shows from Listen, keep playing after the screen
that started them is left. One program keeps them: `bird-music`
(`tools/music`). Built and tested on a computer; nothing here has been tried on
a handheld.

## What the person sees

- **Setting:** Manage > Content > KEEP PLAYING, on unless turned off. It covers
  anything under Listen.
- **Radio:** B on its first page leaves and the station plays on. X stops it.
- **A file from Listen:** B in the player leaves and it plays on, followed by
  the later files of its folder. Start quits and stops.
- **Menu panel:** while something plays it has a row for pause and play. Left
  and right go to the file before or after. The panel's title is the name.
- **In-game menu:** pause or play, next, music volume, and what the music does
  in games: quieter (35%, the default), as loud, or pause.
- **A film, a TV channel or an app with its own sound** pauses it. A new song
  from Listen takes its place.
- **A closed lid** darkens the screen only, while it sounds. Power off and
  standby end it cleanly.

## How it works

- `bird-music` runs only while there is something to play, as a service of
  bird-init, with one `mpv` that has no picture. It ends when the last file is
  over, when stopped, after half an hour paused, or with the station's sleep
  timer. Power off sends SIGTERM, and `mpv` saves its place first.
- It takes one-line datagrams on `/run/bird/music.sock` and writes
  `/run/bird/music.now`: state (`playing` or `paused`), name, volume, the games
  choice, and the address or path, a line each. The file is gone when nothing
  plays. Names are in `tools/system/bird-music.h`.
- Radio drives the player itself while it is open, then hands it over. Its
  stream is reopened if it drops. Wi-Fi is held only while a stream sounds.
- `bird-scope` says what starts (`content game|listen|watch|app`), so the
  keeper can lower, pause or end. A menu with nothing playing pays one failed
  send.
- A game's own sound is not delayed by this: the one audio process takes the
  smallest latency any stream asks for.

## Cost and what is owed

On a computer, `mpv` playing an MP3 with no picture took 59 MB of memory (18 MB
its own, the rest shared libraries) and about 1% of one core. A handheld's
memory, processor, battery use and sound in heavy games are not measured.
