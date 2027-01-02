# Radio

Internet radio, as an optional [app](../../docs/APPS.md). The RG34XX-SP has no FM receiver that
we know of, so stations come over Wi-Fi.

Radio and [background playback](../../docs/MUSIC.md) check the server
certificate on HTTPS streams using the system trust store. Plain HTTP
stations still work without server authentication.

State: the [app recipe](build.sh) builds Radio, and the
[app store build list](../../tools/apps/list.tsv) includes it. That list alone
does not establish a published or installed package. [Native display tests](../../kernel/rocknix/tests/test-radio-screen-size.py)
and [isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-radio-first-picture-budgets.py)
cover 720 x 480, 640 x 480 and 720 x 720 with fictional station names.
These checks do not establish live reception, audio playback or a handheld result.

## Using it

Listen > Radio. The last station is on top, so A plays it at once. Otherwise pick Favorites,
Country, Style or Search by name. A plays, L1 and R1 go to the station before or after, X stops and
starts again, Y keeps or drops a favorite, B goes back. A sleep timer offers 15 to 90 minutes.
Country and style lists open where you were last. Power or a closed lid darkens the screen and the
station goes on (not with LID AUDIO off, [plays on](../../docs/MUSIC.md)). B on the first page leaves and the station [plays on](../../docs/MUSIC.md); with BACKGROUND PLAY
off it stops.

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
  Listen, Recent and Favorites with no change, and a playlist someone copies there by hand is a
  station too. Opened from the menu it starts Radio, which turns Wi-Fi on and plays it (`opens` in
  `app.tsv`).
- **The directory is [Radio Browser](https://api.radio-browser.info)**: free, no account or key,
  station data in the public domain. birdOS asks for CSV over HTTPS and names itself
  `birdOS-radio/1`, nothing else. The server still sees the address it is asked from.
- **Lost sound comes back by itself**: mpv reconnects a dropped stream; after 6 s without sound, or
  if the player dies, the stream is opened again with growing waits up to 8 s, until stopped.
- **A closed lid keeps playing** through the app format's stay-awake lock. Pausing lets go of it.

Radio draws Home from the last station and the exit setting. It reads the
directory when it is needed. On return to a playing station, Radio attaches to
the player without opening the stream again. [The socket helper](player-start.h)
watches the parent directory and the child together. It retries briefly when
the socket exists before the player is listening, and limits the wait if a
watch fails. A failed start leaves the next station free to try again.

## Parts

| File | What |
| --- | --- |
| `radio-data.c` | Directory requests, CSV, station files, downloads with curl |
| `radio-player.c` | mpv over its socket, reconnect, sleep timer, stay-awake lock |
| `app.c` | The screen, on the [app kit](../kit/README.md) |
| `radio-cli.c` | The same without a screen, for tests |
| `app.tsv`, `build.sh` | The package: `CC=aarch64-birdos-linux-gnu-gcc python3 -B tools/apps/app.py build radio KEY OUT` |

Real directory answers parse (2026-12-23): 234 countries, 60 styles, 200 stations for France.

Test: `./run-host-tests.sh radio`. The player and screen parts need mpv and ffmpeg.

## Open

- On a handheld: time from A to sound, battery drain with the lid closed, memory of the player,
  HTTPS and HLS stations with the system's mpv.
- Stations have not been played from the real internet: only the directory's host is reachable
  from the build machine.
