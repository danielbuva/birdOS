# Card file reference: app-owned data

Source audit, 2027-01-02, main `3fbd0da5`. These are card contracts and
ordinary reader semantics, not a new format, migration policy, or test of
a real card. This reference complements [DATA_V1](../DATA_V1.md), which
specifies preservation and ownership. It records names used by the
current writers; a provider's opaque files must be copied unchanged, not
converted using guesses about the format.

## Root and lifetime

| Symbol | On the card / when mounted |
| --- | --- |
| DATA | Games volume, mounted at `/storage/bird-data`; paths below such as `MEDIA/READ` or `Bird/notes` are relative to it. |
| STORAGE | Writable system ext4, mounted at `/storage`. |
| HOME(id) | `STORAGE/.config/bird-apps/<id>/`. The app and its hooks own small settings and databases; removal normally keeps the home. |
| FILES(id) | `DATA/Bird/app-files/<id>/`. App-owned extra files, normally removed with the app; do not move people's own work into this tree. |
| MEDIA | `DATA/MEDIA/`, exposed to apps by the launcher. App `folder` declarations reserve user-visible directories independently of package installation. |
| RUN | `/run/bird/`: current session only, not a persistent backup. |

See [app ownership contract](../APPS.md#where-data-lives), [app paths](../../tools/system/bird-app.h)
and [app environment](../../tools/system/bird-app-run.h). Text below uses
LF line endings where the current writer emits them. Distinguish
an absent file (defaults/first use) from one that could not be read; do not
discard unknown or old data because the current display does not show it.
Records containing account material or network identities remain private;
examples and ordinary conformance fixtures never use real accounts.

## Clock / Calendar / Alarms

`HOME(clock)/clock.tsv` is a small version-1 text file. The screen and
`clock-wait` share the event definitions; the UI writes ordinary settings
on change. Source: [clock-data.c](../../apps/clock/clock-data.c),
[clock-events.h](../../apps/clock/clock-events.h),
[clock-data.h](../../apps/clock/clock-data.h).

The app emits first line `bird-clock 1`, followed by tab-delimited
records. These are **record grammars**, not active alarm fixtures.

| Record (fields after the key) | Meaning and ordinary limits |
| --- | --- |
| `zone <zone>` | IANA timezone identifier; default UTC. |
| `hours <12-or-24>` | Clock display format, default 24. |
| `sound <decimal>` | Selected alarm sound index. |
| `length <seconds>` | Last chosen timer length; positive and below 360000; default 300. |
| `week 1` | Optional Monday as first weekday; otherwise Sunday. |
| `alarm <on> <hour> <minute> <days> <due>` | Up to 8 in order. On is 0/1, 24-hour hour (0–23), minute (0–59), weekday bits (0=Sunday, through bit 6=Saturday; mask 0 means once), and due as Unix seconds (0 means recalculate if enabled). |
| `timer <boot-id> <end-boot-ms> <end-unix-seconds>` | Running timer; within the same boot use monotonic elapsed time including sleep, after restart use wall-clock deadline. |
| `paused <remaining-ms>` | Paused timer, positive and below 720000000. Idle has neither timer record. |
| `snooze <due-unix-seconds> <count>` | Optional pending snooze; count 0–3. |
| `missed <kind> <when-unix-seconds>` | Up to 3 missed entries, oldest first; kind 1 alarm, 2 timer. |

Clock events use a Unix-time upper bound of 4102444800 (start of 2100).
Treat saved absolute times, timezone and weekday mask as distinct values;
never reinterpret a running timer's boot milliseconds as wall-clock seconds.
A reader accepts older lines without a version header, defaults absent
settings, and keeps recognized complete rows; an unreadable file remains
alone. The app keeps an earlier unrecognized version as
`clock.tsv.damaged` before writing understood state, when that is possible.
Preserve that companion too.

`HOME(clock)/waiting`: companion presence marker consumed by the package
hook. Current content is `bird-wait 1\n`, then optional
`real <due-unix-seconds>\n` and
`boot <boot-id> <end-boot-ms> <end-unix-seconds>\n` (space delimited).
Older helpers read the times; current helper reads `clock.tsv`.
The file accompanies active alarms or a running timer and may exist
when nothing remains due. Preserve both together; do not synthesize live
waiting actions during migration. The stopwatch file is RUN
`clock-stopwatch`, not a card format.
See [Clock README](../../apps/clock/README.md). DATA_V1 currently
does not enumerate this HOME or its companion record.

## Game notes

`DATA/Bird/notes/<system-folder>/<title>.txt` stores one note per LF line,
without header or count. Current title mapping strips the final extension
and playlist fragment, flattens nested title components into underscores,
and uses at most 200 bytes for the flattened component. For an ordinary
`/storage/roms/GB/Original/Test.gb`, the name is
`Bird/notes/GB/Original_Test.txt`. Do not invent a new key from a
display name or a file's contents. The game menu (or Notes app wrapper)
owns this file; it may also accept user-entered or imported notes.

The ordinary writer supports 64 notes of at most 480 bytes each.
Empty/whitespace-only lines are not notes. Edits trim surrounding spaces
and convert ASCII control characters to spaces, respecting UTF-8 code
point boundaries at the display limit. A final line without LF is read;
longer notes and larger collections can be viewed within display limits
but must not be silently reduced to the editable subset. An unreadable
file is not an empty one. Sources:
[notes.c](../../apps/notes/notes.c), [Notes README](../../apps/notes/README.md).
DATA_V1 names the right directory and plain-text format, but not the
title mapping, record-size limit, or read-only presentation.

## Reading, listening, and watching

| Path | Format / owner / interpretation |
| --- | --- |
| DATA `MEDIA/READ/`, `MEDIA/LISTEN/`, `MEDIA/WATCH/`, `MEDIA/PHOTOS/` | The player's own original files (and book or other sidecars). Keep filenames, extensions, subdirectories, ordinary playlist files and metadata. Formats belong to their producers. Photos opens the user's photos; no general Photos history file is specified here. |
| STORAGE `.config/koreader/` | KOReader's provider-owned tree. The standalone launcher sets its home here. Preserve settings, annotations, bookmarks and book sidecars with the correct book; no generic birdOS serializer for the provider's formats. [Launch](../../tools/system/bird-run.h), [reader build](../../tools/system/reader.sh). |
| STORAGE `.local/state/mpv/bird-positions/<key>` | birdOS MPV's private record, exactly `bird-mpv-1 <decimal-seconds-six-fraction-digits> <mtime>\n`. Key is 32 uppercase hex digits of MD5 of the name used by MPV (absolute local pathname or basename under the existing basename setting; URL for streaming). Time zero means start at the beginning. Optional mtime matching binds the position to the media file. Preserve the existing key and time; no code or options are loaded from a position. Writer: the patched player on normal playback transitions. Unknown/future private records are left unchanged. |
| STORAGE `.local/state/mpv/watch_later/`, `.config/mpv/watch_later/` | Older MPV position trees, read in that order only when the private position is absent; read a single ordinary `start=<unsigned decimal seconds>` line if appropriate. Other old provider options are not imported by this birdOS reader; keep the files as they are. |
| STORAGE `.config/bird-guide/places` | Guide's fact log, newest last. `G<TAB>game-path<TAB>guide-path` associates title with guide; `P<TAB>guide-path<TAB>at<TAB>size` records location/size. Text at is a source text position, document page view at packs page number × 100000 plus scaled vertical location. Earlier position-only P rows remain readable with default size. Matching key/kind uses the last row; the writer retains a bounded recent window (up to 400 prior lines plus the new one). Preserve original text and any companion damaged copy. |
| RUN `music.now`, `music.sock` etc. | Transient playback status/socket. The keeper's normal exit writes a media position through MPV; RUN is not the user library. |

Sources: [MPV bookmark format](../../kernel/rocknix/stock-root/bird-position.h),
[MPV ownership](../../tools/system/bird-mpv.h), [Music](../MUSIC.md),
[Guide](../../apps/guide/guide.c), [page units](../../apps/guide/guide-pages.h),
[Guide README](../../apps/guide/README.md), [Photos](../../apps/photos/README.md).
DATA_V1 already lists the two older and private MPV directories and book
sidecars but not the private position grammar or Guide places.

### Radio and TV

| Path | Format / ordinary handling |
| --- | --- |
| DATA `MEDIA/LISTEN/Radio/*.m3u`, HOME(radio) `last.m3u` | Radio writes a one-entry M3U: `#EXTM3U`, `#BIRDRADIO:<station-id>`, `#EXTINF:-1,<display-name>`, one stream URL; LF after each. User playlists without a radio ID or name can be read; filename supplies the name if needed. The visible media file is a favorite, the HOME copy is the remembered station. Preserve both; a user can have two stations with the same display name. |
| HOME(radio) `country`, `style` | Last selected country key or genre key, plain text (writer emits without newline). Match key rather than row index; no match uses the ordinary list start. |
| HOME(radio) `servers`, `cache/` | Retained directory hosts (one host per line) and fetched data; service-derived rather than user favorites. |
| DATA `MEDIA/WATCH/TV/*.m3u`, HOME(tv) `last.m3u` | M3U channel playlists, with ordinary `#EXTINF` names and optional channel ID, agent and referrer metadata. The app writes single-channel favorites and last-channel M3U, retaining supported metadata; full original lists are user content. Do not flatten an extended list into a list of names. |
| HOME(tv) `links`, `source`, `quality` | One playlist link per LF line; selected source key (path or link, one LF-terminated line); quality `best` or `auto` (default otherwise). Links and channel lists may contain private provider information; no real records in portable examples. Missing links/default quality are ordinary startup cases. |
| FILES(tv) fetch/cache records | Service-derived playlists and guide caches, not a substitute for the user's original lists. |

Sources: [radio-data.c](../../apps/radio/radio-data.c),
[radio app](../../apps/radio/app.c), [TV records](../../apps/tv/list.c),
[TV app](../../apps/tv/app.c), [guide cache](../../apps/tv/guide.c).
DATA_V1 groups the directories as media but does not separately enumerate
favorite files or the private selected-source records.

### Warbler Deck and creation

| Path | Format / ordinary handling |
| --- | --- |
| HOME(warbler-deck) `state` | Text, one space-delimited key line: `volume N`, `repeat N`, `shuffle N`, `eq N`, `gain G0 ... G10` (preamp plus ten bands), `skin <choice>`. Volume clamped to 0–100, gains –12..12. Missing state keeps defaults; recognize old known rows independently. Preserve previous/damaged companion if present. |
| HOME(warbler-deck) `last`, `help-seen` | Last song path (writer no terminating LF, reader accepts LF); presence marker for dismissed help. `skin.bin` is generated from a chosen skin, not the original. |
| DATA `MEDIA/LISTEN/Warbler/` | User's own skin files and media. Preserve original .wsz and other user files. |
| DATA `MEDIA/CREATE/Kerf/`, `MEDIA/LISTEN/Kerf/` | Kerf's project and sample directory; opaque provider project formats, WAV exports. HOME(kerf) `kerf.cfg` is provider key/value text (bootstrap fields autosave/fullscreen/audio_rate/audio_buffer); `demo` records one-time demo setup. Preserve provider files. |
| DATA `MEDIA/CREATE/LittleGPTracker/lgpt*/`, `samplelib/`, `MEDIA/LISTEN/LittleGPTracker/` | Provider-owned project folders and WAV samples/exports, plus provider unsaved-work companions and last-song state. Keep the whole project, not just a mixdown. The wrapper exports each mixdown under a free name. |
| DATA `MEDIA/CREATE/SunVox/`, `MEDIA/LISTEN/SunVox/` | Opaque SunVox songs, instruments/effects/curves and WAV exports. `.sunvox_prev_session.sunvox` is working session; HOME(sunvox) `session.bak.sunvox` companion, `SunVox/sunvox_config.ini` provider config, `seen` help marker; `started` has transient meaning for export. Preserve session and backup; the wrapper checks a SunVox signature but that is not a full syntax validator. |

Sources: [deck.c](../../apps/warbler-deck/deck.c),
[Kerf wrapper](../../apps/kerf/kerf.sh), [Kerf README](../../apps/kerf/README.md),
[LittleGPTracker wrapper](../../apps/lgpt/lgpt.sh), [tracker README](../../apps/lgpt/README.md),
[SunVox wrapper](../../apps/sunvox/sunvox.sh), [SunVox README](../../apps/sunvox/README.md).
The CREATE/PHOTOS families and these creator-private settings extend
DATA_V1's generic MEDIA/STORAGE entries. Formats of the actual music
projects are provider contracts, not fully established by the wrapper.

## Other small app records and provider-owned state

| App / path | Format / ordinary ownership |
| --- | --- |
| HOME(browser) `pages` | One bookmark per LF line, URL then TAB then display title. Missing file gives built-in defaults, not an unconditional rewrite; empty list is a real selection. Preserve the original and any `pages.damaged` companion. |
| HOME(browser) `settings` | Space-separated `size N` (zoom percent 75–300), `block N`, optional `keep 0/1` (stay signed in selection), `scripts N`, LF per line. Do not treat an older omitted selection as an explicit new choice. Private provider state or caches are not portable bookmarks; `DATA/Downloads` belongs to the user. [Browser records](../../apps/browser/kept.h), [Browser README](../../apps/browser/README.md). |
| HOME(moonlight) `settings` | Three decimal integers separated by spaces, LF: picture (0 normal, 1 sharp, 2 light), controls (0 by label, 1 by position, 2 racing), details selection. Missing file leaves defaults. Paired-PC descriptions, applications and identity form provider-specific private HOME subtrees; keep together without copying account/key material to portable examples. [Settings and identity](../../apps/moonlight/app.c), [PC records](../../apps/moonlight/pc.c). |
| HOME(scraper) `settings`, `auto`, `shots` | Six setting rows (`boxart`, `about`, `replace`, `region`, `system`, `sources`); writer space-delimits, reader also accepts equals sign and first occurrence. Toggles on/off, region choice, system key and ordered source keys (minus prefix off). `auto` and `shots` text on/off; absent auto is unasked; absent shots is off. Retain unknown/private/provider account material as private. Art cache under FILES(scraper) is not authoritative game content. [Settings](../../apps/scraper/settings.h), [app](../../apps/scraper/bird-scraper.c), [Scraper docs](../SCRAPER.md). |
| HOME(terminal) `seen`, `small`; STORAGE `.bash_history` | Empty presence markers for help dismissed and small letters. Provider shell history is private text, not a command list to execute on restore. [Terminal](../../apps/terminal/terminal.c). |
| HOME(achievements) | Account-private records, downloaded set lists, unlocked progress and the pending queue. The app owns synchronization; preserve queue with its account association and companion copies. Not a cross-account or generic save serializer; no service is needed to inspect the contract. [On-card table](../ACHIEVEMENTS.md#on-the-card), [store](../../apps/achievements/store.h). |
| HOME(romm), HOME(cloud), HOME(syncthing), HOME(tailscale), remote access, provider databases | Private per-service state and paired-device identity; preserve for the same authorized owner, exclude sensitive or device-bound records from portable exports. The present project-specific Python/C wrappers and upstream providers are authoritative; unknown versions and per-service serialized files remain opaque here. [ROMM](../../apps/romm/romm_app.py), [Cloud](../../apps/cloud/cloud_app.py), [Syncthing](../../apps/syncthing/syncthing_app.py), [Tailscale](../../apps/tailscale/tailscale_app.py). |

These app-local rows are not separate entries in DATA_V1; they explain
some of its broader STORAGE `.config/`, `.local/` and private network
entries. This audit does not claim to enumerate every upstream
provider leaf, identify private credentials, or establish an installed
firmware ABI. Preserve unrecognized app-owned files and their original
directory identity; perform no conversion without the owner's format
and compatibility evidence.
