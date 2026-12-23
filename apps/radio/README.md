# Radio

Internet radio, as an optional [app](../../docs/APPS.md). The RG34XX-SP has no FM receiver that
we know of, so stations come over Wi-Fi.

State: **station data, station files and the player are written and tested on a computer. The
screen and the package recipe are not written yet (they wait for the app kit). Nothing has run on
a handheld.**

## What exists elsewhere

| | Good | Bad for us |
| --- | --- | --- |
| [PocketKode Radio](https://pocketkode.com/apps/pocketkode-radio/) (muOS, Knulli, stock) | Radio Browser, search, favorites, sleep timer, screen off keeps playing | Its own app and controls. GPL-3.0 on muOS only, closed license on the others |
| [rg35xxh-radio](https://github.com/rafarq/rg35xxh-radio) | | Not read |
| A desktop player plus a phone | Nothing to build | Not the handheld |

No code of either is used.

## The choices

- **The player is the music player, mpv, unchanged**, into the one [sound process](../../docs/AUDIO_SESSION.md).
  Only the station list and its screen are ours. One mpv lasts the whole visit, so a station
  change is only a new stream.
- **A favorite is a file**, `MEDIA/LISTEN/Radio/<name>.m3u`. The menu already lists it under
  Listen, and its own Favorites and Recent work on it with no change. A playlist someone copies
  there by hand is a station too.
- **The directory is [Radio Browser](https://api.radio-browser.info)**: free, no account or key,
  station data in the public domain. birdOS asks for CSV over HTTPS and names itself
  `birdOS-radio/1`, nothing else. The server still sees the address it is asked from.
- **Lost sound comes back by itself**: mpv reconnects a dropped stream; after 6 s without sound, or
  if the player dies, the stream is opened again with growing waits up to 8 s, until stopped.
- **A closed lid keeps playing** through the app format's stay-awake lock. Pausing lets go of it.

## Parts

| File | What |
| --- | --- |
| `radio-data.c` | Directory requests, CSV, station files, downloads with curl |
| `radio-player.c` | mpv over its socket, reconnect, sleep timer, stay-awake lock |
| `radio-cli.c` | The same without a screen, for tests |

Real directory answers parse (2026-12-23): 234 countries, 60 styles, 200 stations for France.

Test: `./run-host-tests.sh radio`. The player part needs mpv and ffmpeg.

## Open

- The screen, `app.tsv` and `build.sh`. Format 1 promises mpv, curl and the root certificates
  (app store thread, 2026-12-23), so the package holds only our program.
- bird-standby's half of the lock is on branch `dani/project-thread-rjk1io` until build 16 is frozen.
- Wi-Fi through `bird-phone online`, once it exists.
- On a handheld: time from A to sound, battery drain with the lid closed, memory of the player,
  HTTPS and HLS stations with the system's mpv.
- Stations have not been played from the real internet: only the directory's host is reachable
  from the build machine.
