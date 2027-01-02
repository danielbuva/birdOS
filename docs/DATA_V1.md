# Library and state ownership v1

This page says where birdOS keeps your games, saves and settings on the card, and what an update or a change of
emulator must never touch.

ROCKNIX previously put SRAM next to a ROM and tried to put states
under ROMS/savestates/<platform>. When the parent was absent, our first
fresh-card launch wrote Test.state.auto to the small ext4 volume. This
also makes unrelated games with the same stem share a state. The new
profile declares ownership at provisioning. No startup scan or launcher
configuration parser is involved.

| Location | Owner and compatibility |
| --- | --- |
| ROMS/<system>/, ROMS/bios/, ROMS/Ports/ | User content. Preserve exact filenames and sidecars. Use the existing [library aliases](LIBRARY_INDEX.md) only on import. No MUOS folder required on new media. |
| DraStic/ | The person's own copy of DraStic, if they added one. Never written, replaced or removed. |
| MEDIA/LISTEN, MEDIA/READ, MEDIA/WATCH | User music, books and video. Keep book sidecars with the book, KOReader settings under STORAGE .config/koreader, both MPV watch_later trees and the private bird-positions tree. |
| Saves/[owner/]<ROM-relative path>/ | User SRAM and related files. The final directory includes the ROM extension. Share only across providers with a compatible format. |
| States/<owner or legacy core>/<ROM-relative path>/ | User snapshots. Never implicitly import into another core or an incompatible serialization version. Keep old files on core removal. |
| ROMS/screenshots/ | User captures. The fixed RetroArch default points here. |
| Bird/state/save-profile | The bird-saves-v1 line on new media opts RetroArch into Saves and States. Absent means preserve the legacy path, unknown version stops that launch. |
| Bird/state/favorites.txt and recent.txt | UTF-8 absolute application paths, one per line. Recent is a [log of launches](RECENT_GAMES.md#the-log), newest last, with blank lines. Match the full path. Preserve unavailable paths when editing. |
| Bird/state/collections/NAME.txt | A collection, in the form of favorites.txt. Written by the menu and the [converter](CONVERTER.md). Preserve it. |
| Bird/state/other-saves.json | Which saves were [taken from another system's card](SECOND_CARD.md#saves-from-another-system). Without it, one deleted here on purpose could come back. |
| Bird/state/other-lists.json | Which games were added to which list from [another system's card](SECOND_CARD.md#favorites-collections-and-box-art-from-another-system). Without it, one taken out of a list could come back. |
| Bird/state/perf-look | Which games show the [performance display](PERFORMANCE_DISPLAY.md), one `<size> <scope>` line each. Absent means off. |
| Bird/state/last-time, Bird/state/keep-song | `on` turns on [Last time](LAST_TIME.md) and [Keep this song](KEEP_SONG.md). Absent means off. A film lies beside its state as `.auto.film` and may always be deleted. |
| Bird/room-for-saves | 64 MB held back on a card that gets full. No data: anyone may delete it, and it comes back. [Room for saves](#room-for-saves) |
| Bird/notes/FOLDER/GAME.txt | A person's [notes](../apps/notes/README.md) for a game, one a line. User data: preserve it. |
| Bird/state/player, Bird/players/ | Who plays, and the saves and lists of everyone but the first person: [players](PLAYERS.md#how-it-works). Absent means the first person. Preserve both |
| Bird/state/recent-games | How many [recent games](RECENT_GAMES.md#the-setting) show, 0 to 36 in plain text. Absent means 9. |
| Bird/state/battery-policy | User power preferences in their existing provider format. Keep separate from live capacity and unit calibration. |
| Bird/state/library.catalog and Bird/library/ | Derived catalog v1 and index-state.json v1. A schema, generator or identity mismatch triggers rebuild in the background. Preserve moves.tsv. |
| Bird/runtime/<release>/ | Immutable per release. Signed components.json, when present, records the installed option closure. Replace SYSTEM and packs as a set; retire only verified, accepted predecessors. The sibling storage.ext4 on A is irreplaceable. |
| Bird/Themes/ and Bird/Config/ | Reserved user assets and exports, including personal presets. Preserve them independently of installed selections. Runtime themes remain built in; no dynamic theme or config loading. |
| STORAGE .config/, remappings/, playlists/, .local/ | User preferences, accessibility, core options, controller overrides, play history, application data, system.cfg and its backup. Keep unknown keys and files. Fixed suspend and swap policy is managed. |
| STORAGE .config/ppsspp/assets | PPSSPP reads its assets from SYSTEM, because they must match the program. Cards set up before build 18 hold a copy here, which nothing updates or deletes. Only a file that SYSTEM lacks is still found in it, such as an extra translation. |
| STORAGE .config/drastic/ | Keep settings, custom files, old executables and real or linked backup and savestates directories. The starter runs the person's own DraStic from DATA `DraStic/`, which it only reads, and copies its game database, logos, cheat list and BIOS stand-ins here when missing. It links missing stores to ROMS/nds (or the only NDS directory) and ROMS/savestates/nds. Keep both stores on conflict. Cartridge and slot names use the outer filename stem. Never merge by stem or assume compatibility with another DS provider. |
| STORAGE .cache/ | Regenerate incompatible shader and tuple caches only. Preserve private network profiles (including iwd), Bluetooth bonds (bluetooth) and USB host identity (bird-usb). Exclude sensitive and device-bound state from portable exports. |
| Bird/dev/, Bird/log/, /run/bird/ | Owner-authorized development access, diagnostics and temporary launch state respectively. UI and frame resume are session-only and rejected on mismatch. |
| Raw SPL and unit calibration | Device-owned. Keep out of user exports. Check SID and record version before use. Run full detection on a miss or transfer. |

The layout marker and seed .bird-storage are independent revision 1
contracts. The signed update binds the writable schema and pack epoch.
Provider files without an internal schema retain their existing syntax
under that epoch. An incompatible release needs a copy-based migration,
verified free space and a separately tested rollback before activation.
Keep controller mappings portable by input identity. Bind any analog
calibration to its specific controller. Never use a card serial or an
SD speed result as a handheld identity.

### Room for saves

People fill a card to the last byte. Without room no game can store a save, and what is in memory is all there is.
`Bird/room-for-saves` keeps 64 MB from games and pictures ([bird-room.h](../tools/system/bird-room.h)). exFAT gives a file its room
at once, so nothing is written into it. For the build after 26. What concerns games passed on a handheld with a full card on
2026-12-27, but for a battery save that was refused alone. Updates, repair and power cuts passed in an emulator with real exFAT.

- **Looked at** once a start by `bird-crashlog`, behind the menu, and after each game and app. It costs one question to Linux, and nobody waits.
- **Less than 32 MB left:** the file goes, so the next game has at least 64 MB for its saves, and the menu says "Card almost full. Make room".
- **The card was filled from the menu:** `bird-scope` looks once more, three seconds after a game or an app was started. Before the first start of a
  game it looks at once: a card without any room can't even hold the folders for its saves, and then the game doesn't start.
- **A save finds no room in the middle of a game**, for example because files come in over Wi-Fi: RetroArch, PPSSPP, DraStic and whatever else
  saves with [bird-save.h](../tools/system/bird-save.h) takes the file and goes on writing, DOS games of any size included. Two saves in the same
  moment, such as a battery save and a state, both get their room. The person notices nothing, and the menu says the same words after the game.
- **A save finds no room behind the menu:** the file goes at once and the save is tried again. A power off that has to keep a save does the same.
- **An update or a repair lacks just that much:** Updates and the rescue mode give the file up instead of asking the person to make room
  (`give_room` in offline.py, `room_for` in bird-rescue.c). Each leaves a margin of its own.
- **256 MB free again:** the room is held again.
- **A power cut:** the file's blocks are marked used on the card before its name leads to them, and freed after the name is gone, as for every synced file
  ([check](../tools/cloud/README.md#room-for-saves-check)). If a fault is found all the same, `card_map.py` moves the file aside and nothing deletes it.
- **The card refuses a battery save in the middle of a game:** the game says so at once, tries again every few seconds without repeating
  itself, and says it once more when the save got there (`bird_ram_told` in bird-pair.patch, `battery_tell` in the small player's play-saves.h).
  Before, only the log knew, until the game was left.
- **Not covered:** a card that a person fills again after that. Then a refused save waits in memory, as before. A battery save or a DS save that
  waits there is not tried again by itself, and a DS game that is started again reads the card's older one: a power off copies it to `Bird/unsaved`.
  After a game the screen "A save is not on the card" names it once. For a battery save alone the card is asked first: nothing is said if the same
  bytes are there, and only a small message in the menu if a newer save is. A card that doesn't answer within three seconds isn't asked again.

### What a game keeps to go back to

Written 2026-12-28 for RetroArch and the small player, in no build yet. Host tests and the real frontend on a computer; no handheld so far.
The rules are in [bird-pair.h](../tools/system/bird-pair.h), what others may ask in [bird-kept.h](../tools/system/bird-kept.h).

| File beside the save or the states | What is in it | When it is written | How many |
| --- | --- | --- | --- |
| `NAME.srm.before-1` to `-6` | The in-game save before a loaded state, a rewind or a chosen save | After a load in the background, always synced before replacement | 6, two a session at most |
| `NAME.srm.paused-1` and `-2` | The cartridge file before a paused snapshot | Synced before publication, separate from load and rewind history | 2 |
| `NAME.srm.was-1` to `-4` | The in-game save a session began with, then at most one every ten minutes of play | With the write that replaces it. Not synced by itself | 4, two a session at most |
| `NAME.state.unload` | The game and its in-game save from before the last load: Undo load | After a load, in the background. Of several loads in a row, the last | 1 |
| `NAME.state.left` | The resume point that a start at the title screen didn't use | When a new resume point takes its place | 1 |

- **All of them are the game's own data.** A player's copy, sync, a second card and the converter pass over them or copy the folder whole.
  They may be deleted: then there is less to go back to, nothing else. A copy's date is the time the game wrote that save.
- **In a session the first copy of a kind stays** and later ones share a second place. So loading many states in one evening doesn't push
  out what was there before it.
- **An in-game save has no moment of its own.** Many games write their save memory all the time, and nothing says when somebody pressed Save.
  So a copy is an earlier version with its time.
- **The menu can stop a game between sectors.** RetroArch normally checks changed save memory again after at least 45 game frames.
  With the default ten-second interval, it checks once a second while a change is pending. Eight consecutive checks without a frame
  trigger a snapshot of the latest bytes, even if the menu stays open. The prior file goes to a synced `.paused-N` first.
  The earlier copy keeps the time the game saved. Its writer closes the encoder and sets the time before publishing the name.
  A pending load still requires its own `.before-N` protection. A pause alone never rotates the six load copies.
  A failed copy leaves the original in place and the writer retries.
  After play resumes, the ordinary confirmation interval can establish that a copy is no longer needed.
  If the game was still saving when it stopped, the snapshot
  may be partial. Resume to let the game finish or choose the earlier save. A power cut before publication can still lose progress.
- **Undo load goes back in both:** the game and the in-game save, which is then on the card at once. What it replaces is kept like
  any other. If the save on the card had been held back at that moment as well, it stays held back.
- **A start at the title screen** ([setting](MENU.md#where-a-game-starts)) leaves the resume point unread, and the in-game menu can load it. A look of under a
  minute in which nothing was saved or loaded keeps it as it is.
- **A card with less than 32 MB left** gets no `was` and no `unload`. `before` is still written, from the [room for saves](#room-for-saves) if it has to.
- **Cost, counted on a computer with a small Game Boy state:** opening, two files asked for. A load, 12,500 instructions more on the game's
  thread and none of them waits for the card; one thread at low priority writes. Leaving, nothing when the save didn't change, else at most one
  copy of it that isn't synced. Leaving within a moment of a load waits for that thread. On the card: up to ten times the in-game save and two states.
- **Not covered:** cores that write save files of their own (DeSmuME, Flycast, FinalBurn Neo, MAME 2003-Plus, Nestopia's disks, fake-08), PSP, DraStic, DSperate, DOS and ports.

### Standalone DS

DraStic owns its cartridge and numbered slots independently of RetroArch.
The full source provider uses [drastic-save.c](../tools/system/drastic-save.c)
in the touch shim to publish a complete changed .dsv through the same
checked replacement as birdArch. Unchanged sectors need no replacement.
Keep the previous file through a failed update. A complete failed save
can be retried with the next flush in the same process. Never replace a
failed read, broken link or concurrently replaced file. The shim can only
protect writes the emulator submits. A `.dsv` without the end that DraStic writes, as a power cut can leave it, or of
a length no cartridge has, stays as `NAME.dsv.damaged` before the first new save, a later one as `.damaged2` and so on.
After nine kept copies the next is replaced without one. A file that ends before the cartridge does is read as what is
left of it with the rest of the chip empty, so the game can save again; a read error still refuses every save. The menu
says when a copy was kept, and putting it back is the player's choice. A complete save that the card refused
is also kept in RAM, as any other game's, so it outlives DraStic: the menu
says so after the game, and a power off copies it to `Bird/unsaved`.
Use disposable copies until the handheld checks.

A numbered state gets its slot's name about half a minute before Linux
writes its data (C, 2026-12-26), so a power cut could take the new state
and the one it replaced. From build 24 on
[drastic-slot.c](../tools/system/drastic-slot.c) puts the data on the card
first, then the name. On B (2026-12-27, DraStic itself, 0.9 MB) all of it was on
the card before the slot had its name, 60 to 85 ms after the last byte.
If the card refuses the data, the old slot stays. In build 24 it didn't: DraStic
deletes the slot and asks for the name again, and Linux tells of refused data only
once. The library now remembers what was refused (tried on B on a disk in memory).
DraStic itself says nothing on the screen then.
DraStic also packs and writes a slot on the side and doesn't wait for it when it
ends. On C with build 24 a state saved with Menu + R1 was lost, 6 of 6, when the
game was left within that second. Since 25 the request to end waits until the
slot has its name, for three seconds at most (2026-12-27, C): 10 of 10 kept, left
at once and up to half a second later, and the menu is there 0.4 to 1.2 seconds
after the buttons. Without a save it takes 118 ms, as before.

Loading a numbered state may also replace the cartridge in memory. For
the pinned 2.5.2.2 v14 layout, keep those bytes private until the game
changes them. A later state without a cartridge leaves that choice alone.
A subsequent real change starts from the restored cartridge, including
pages the game did not rewrite. Leave the player's backup-in-state option
alone. This guard covers recognized full reads and matching cartridge
sizes. It does not interpret other versions or external NAND.

### Managed core ownership

One folder per core, whatever binary is installed. An update, another
update and going back all find the same files:

| Progress | Folder | Changes when |
| --- | --- | --- |
| Battery files | `Saves/<core>_p2/<title>/` | Never, for the same core |
| States and the resume point | `States/<core>_p2_s<N>/<title>/` | N goes up when a new build of the core can misread older states |

Until 2026-12-22 the component was `<core>_p1_<binary-sha256>_<info-sha256>`
in both. The digests kept a state from ever meeting another serializer, but
every rebuilt core also hid the person's saves. The digests now only name the
writer inside each state. The frontend already uses that name:

- It checks a state from another writer against the battery file on the card.
  A newer battery wins, and the state moves to a numbered slot.
- A state the core refuses also moves to a slot. The core starts again from
  the battery file (mixed generations).
- The first new resume point after an update or going back leaves the other
  build's one in a slot.
- A battery file or a state counts as missing only when the card says so. After
  any other answer the game tries to read it, and what can't be read is kept
  and never replaced by an empty one. A battery file that is shorter than the
  core's memory, because it was cut or comes from elsewhere, stays as `.bird-N`.
- A new state with an automatic number takes the place after the newest one
  ([bird-slots.h](../tools/system/bird-slots.h)), whichever slot is chosen for
  loading. A state asked for while another one or its picture is still being
  written waits for it. If the folder can't be read to its end, nothing is
  saved and the game says so.

The remaining risk is a core that accepts an incompatible state without
noticing. [state-formats.tsv](../tools/system/state-formats.tsv) lists each
core's N beside a digest of its pinned sources and our patches.
`test-state-formats.py` fails when those change, until someone decides
whether old and new builds can each load or refuse the other's states. If
not, raise N there and in `retroarch_save_profile`. The old resume points
then stay on the card for the old build, and the game starts from its battery
file. N = 1 is only the starting point, not a tested result. Two tools test it:
[check-positions-kept.py](../tools/system/check-positions-kept.py) keeps
positions made by one build and opens them with a later build's emulators,
picture by picture, and [check-positions.py](../tools/system/check-positions.py)
plays by turns with two builds' RetroArch: resume points, slots, a newer
in-game save, a position that is refused.
[check-positions-games.py](../tools/system/check-positions-games.py) makes test
programs of our own for both.
`content-tuples.sh` copies both folder names into `bird-scope` at build time,
so a launch works out nothing.

**Cards with the older folders.** [bird-adopt.h](../tools/system/bird-adopt.h)
copies them, and only reads the originals. `supervisor.sh` starts it once in
the idle menu at idle priority. It steps aside for a game or an unfinished
save, then leaves `Bird/state/saves-p2`. For each game:

- The build whose battery files changed last wins. All-00 or all-FF files and
  a clock alone don't count, because opening a game once without its save
  leaves those behind.
- The resume point comes from that same build. Numbered slots and games
  without a battery take the newest of each name.
- A different file already in place is kept as `.bird-N`. One that is newer
  than every older folder stays.
- Each copy is synced under a scratch name, renamed, and keeps its time. A
  cut leaves nothing half-written under a save's name, and a repeat finishes.
- `Bird/state/saves-brought` records what each game's older folders held. Until
  an older build changes them, the game is never compared again, so a clock that
  was wrong and then corrected can't put the old save back over newer play.
- Games no longer in the library are brought over too.

`Saves/.cores/TITLE` names the core that ran a game last, once somebody [switched its emulator](SAVE_CARRY.md).

A game chosen before that pass ends first brings over its own files. After
it, a launch pays one name lookup beside the save profile. If the copy fails,
for example on a full card, the game does not start without its save. The log
says why. `offline.py` removes the marker at every switch of build, so
progress made in an older folder after going back is found again.

"Newest" is the file time, not the amount of play. A new game started on a
newer older build without its save counts as newest once it has saved. The
others stay in their `_p1_` folders, where no menu shows them. Don't offer
their resume points as numbered slots: with automatic slot numbers RetroArch
selects the highest one, so a quick load would open the older session in every
game played on two builds. A save made with the shared folders does not
appear in a build from before them. That affects only cards A, B and C, when
they go back to a build older than this change.

Legacy v1 paths stay in place. A fixed image without a save-profile keeps
the legacy launch. A split selection requires v1. Use an explicit reviewed
copy before switching to managed paths when retaining progress. An empty
managed directory is never permission to delete an older one. A return
to a reader which ignores these namespaces can fork progress. Keep such
transitions outside the automatic recovery window.

Preserve core-owned files too. The independent build now patches both known
losses (106c8d5). Beetle NGP keeps the larger page range, refuses short
snapshots, replaces its file atomically and keeps damaged ones. mGBA keeps
the selected flash bank when a state load replaces the backing. Both run
their checks against the real core objects during the build.
A further pair of patches covers states. In Beetle NGP a chosen older state
no longer replaces the newer `.flash` file until the game writes again, an
automatic state older than that file is refused, and damaged states report
failure. mGBA delivers a save the game just made before a quit or another
load, and a state from another game no longer replaces the battery. The
[check-migrate.py](../tools/system/check-migrate.py) gave rebuilt cores
authored saves and states from two older builds each of these cores,
PokeMini and Handy. They resumed, and every original was kept.
Mixed pairs started from the newer save. That ran in the arm64 container, not on a handheld. Build 12
has the new cores, and made-up saves came over on C and B.
No real in-game save has been tested there. Unpatched, the pinned Beetle NGP
[commits cartridge flash on unload](https://github.com/libretro/beetle-ngp-libretro/blob/139fe34c8dfc5585d6ee1793a7902bca79d544de/mednafen/ngp/rom.c#L78-L89).
Its [`.flash` writer](https://github.com/libretro/beetle-ngp-libretro/blob/139fe34c8dfc5585d6ee1793a7902bca79d544de/mednafen/ngp/system.c#L35-L51)
ignores short writes and close errors. Frontend SRAM checks alone miss
this file. Test unchanged exit, a changed page, failed publication and
reopen on disposable copies. Check the actual VFS, short writes and close,
skip identical commits and report failure independently. Also write three
adjacent pages, unload, reopen, change only the middle page and reopen
again without calling any state API. Verify the last page survives.
A checked rename cannot repair an incomplete encoded range.
Keep unknown sidecars out of automatic conversion.

birdOS no longer builds DeSmuME, gpSP or the 32-bit PCSX-ReARMed. No menu
entry started them. Any `.dsv`, save or state files they wrote stay where
they are: nothing copies, converts or deletes them.

## Removal, restore and migration boundaries

Removing a component is not a request to delete its data. Preserve
unknown files, including old layouts and downloaded ports. Re-select
the provider in a compatible signed set. Repair only the managed OS;
never reinstall the [fresh STORAGE seed](STORAGE.md) over a profile.

On legacy Stage 6 media, stop other writers. Retry the interrupted
`prepare` or `commit` in [the host migration](../firmware/migrate-bird-namespace.py).
Changed favorites, recents, BIOS or sealed copies require reconciliation.
Preserve both trees and do not deploy on a mismatch. If status shows
`rolling-back-…`, retry `rollback` with the current host tool. It checks the
named archive and remaining files against one sealed inventory. An older
split without an intent requires manual reconciliation, not a guessed archive.

At 2a3d73c, interrupting the host tool before and after replacements,
directory removal and flushes covered 22 prepare, 28 commit and 34 rollback
boundaries, each by process exit and I/O error. All 168 cases recovered
or recognized completion. Eleven separate exFAT guest stops (five commit,
six rollback) retained originals and the expected user edits. This did not
exercise macOS disk discovery, actual media or simultaneous writers.

Run `./run-host-tests.sh data-preservation relocate canonical-namespace`. The layout A
test uses disposable signed transitions and synthetic provider triples.
It checks 21 DATA files across missing storage, interrupted installs
with a changing reading position, rollback, same-release repair, removal
of all packs and restoration. With e2fsprogs it also migrates a synthetic
256 MiB ext4 profile, compares the entire image and reads back 14
settings and application files. Otherwise only the sparse STORAGE
sentinel runs.

In a disk-image guest, exFAT and FAT32 each passed 17 migration cases,
read-only remount, case collision, actual space exhaustion and retry.
Neither supported the host-only symlink test. Six exFAT VM stops covered
both directory publications, both list replacements and either side of
import publication. Renaming the staged item itself removed stale wrapper
directories. Only the unpublished import left a scratch copy. Each case
passed read-only filesystem checks and replay. This is not evidence of
physical SD durability, application compatibility or successful boot.

### Playback positions

The old first-play migration tried to prevent saved track choices from
silencing unrelated playback. It could replace user controls, modify
profiles and rewrite unrelated files. Even a filtered migration leaves
MPV free to execute and delete unrecognized records. Keep the explicit
`--input-conf` on the player. Never copy it into an existing configuration.

Preserve `.config/mpv` and `.local/state/mpv` on STORAGE across media
removal, updates and recovery. Neither `watch_later` directory is scratch.
The player looks up the selected MPV key in `.local/state/mpv/bird-positions`
first. In its absence it reads a single decimal `start` from the state or
older config tree, in that order. Other options never enter the parser.
No directory walk, migration marker, original-file replacement or deletion
is needed.

The private record is one ASCII line, `bird-mpv-1 SECONDS MTIME`, with six
fractional digits, integer media mtime (zero when unchecked) and LF. The
filename is MPV's uppercase path MD5, a lookup key only. A zero position
prevents stale legacy data from resuming a completed or skipped title.
Preserve unfamiliar entries and interrupted temporary files. Only the
foreground player publishes a new position, with a synced temporary file,
rename and directory sync. Readers must leave the last durable position
intact until successful playback and a deliberate save or completion.

The old destructive reader cannot safely share a trial or rollback with
this writer. Require review in both directions, including the media
wrapper and the actual player in the selected SYSTEM or pack. Existing
installations remain unchanged.

### Trial writes and automatic recovery (experiment only)

Rollback changes the OS selection, not the owner's progress. Both releases
share the **current** DATA and STORAGE. Do not replace them with a snapshot.
Before a trial, review *both* readers and writers for the exact base and
target, including selected packs, core versions and options, overrides,
databases, save states and settings. They must accept each other's edits
without discarding unfamiliar fields. A matching state epoch is not enough.
If the review fails or is missing, do not arm the trial.

Include the mixed save counterexample.
Preserve independent battery saves, manual slots and the last recoverable
set. A successful core load cannot establish that the state belongs with
the current battery file. Never choose or discard progress by timestamp.
Bind input, required drivers, writable mounts and real provider startup
to the same supervisor invocation before accepting a trial. Quiesce
database owners and recheck the latest edits before any conversion.

[trial_data.py](../kernel/rocknix/provision/trial_data.py) binds that decision
to the full verified transition and writer policy. Provision the expected
pin independently, never from an update or a card. The hash identifies what
was reviewed; it cannot prove compatibility. Preflight checks the committed
layout A namespace, save profile and STORAGE image without traversing the
library. Before acknowledgement, require writable exFAT and ext4 mounts,
the expected loop backing file (not just a matching seed UUID), profile
markers, settings, free blocks and inodes. This is one health gate, not a
replacement for application checks. It never blocks returning to the base.

Keep incompatible writes out of the rollback window. Only after explicit
success and retirement of the old trees, use a separately versioned copy
with sufficient space, verify it and keep the source intact. On interruption,
reconcile the copy with the latest source; never overwrite newer edits.

The host data-preservation test follows two signed fixture transitions,
keeping the same Gambatte pack across the second edge. It exercises the
actual save-path and settings checkpoint helpers, a shared SQLite schema,
edits before and after rollback, a low-space refusal and interrupted cleanup.
The save bytes are sentinels, not emulator interoperability evidence. No
production loader, application or ordinary boot path enables this experiment.

## Offline rename repair

Use the exact old and new relative paths on an exclusively mounted DATA
volume with a verified backup. Confirm the actual move first. The tool
does not identify games by basename or guess whether a missing title
has been replaced. For example, after moving a file into a subfolder:

```sh
python3 kernel/rocknix/provision/relocate.py "$DATA" GB/Old.gb GB/Folder/New.gb
python3 kernel/rocknix/provision/relocate.py "$DATA" GB/Old.gb GB/Folder/New.gb --apply
python3 bird-library-index.py --no-normalize --force "$DATA"
```

The first invocation previews changes. Both tools require the v1 marker
and the provisioned Saves and States roots. A missing root is not an
empty library. Restore availability before retrying. Never infer a move
from an absent second card.

Repair keeps the old files. It copies only nonempty .srm and .rtc files
in Saves and manual, numbered and .state.auto snapshots under their
original core. Unknown sidecars, a target-only save, differing copies,
both ROM paths present or a cross-system move stop the repair. Resolve
conflicts from verified backups; never discard the newer progress.

After copying, repair compares this title’s source and destination
hashes again, then checks each list against its original bytes before
replacement. Previously an edit made during copying could be lost.
On a fresh move this doubles the save bytes hashed (2× to 4×), only
during offline repair. The ROM check detects file identity, size and
timestamp changes, not content equivalence. Keep other writers stopped:
these checks are not a lock. Publication is atomic per list, not across
the whole move. Repeat after interruption or a flush error; matching
copies are reused and directories flushed again. A killed process can
leave .bird-import-, .bird-rename- or .bird-reference- scratch names.
Do not delete by prefix. Verify ownership and recover from backup after
filesystem damage. Keep originals until load and save are proven.

### Importing an existing save

The former shared state directories cannot establish which duplicate
game originally wrote a file. Confirm ownership on the source before
copying. Preserve the original and record SHA-256 for the exact game,
save and, for a snapshot, the exact core binary that wrote it. A file
copied with different provider options may still be incompatible.

Use an exclusive v1 destination before the game's first launch. Supply
one verified backup file with the original basename. Preview first,
then repeat with `--apply` after checking the destination. For example:

```sh
python3 kernel/rocknix/provision/import_save.py "$DATA" GB/Test.gb \
  "$BACKUP/Test.state.auto" "$GAME_SHA" "$STATE_SHA" \
  --core-file "$CORES/gambatte_libretro.so" --core-sha "$CORE_SHA"
```

The helper takes .srm and .rtc files, the private .flash (Beetle NGP),
.eep (PokeMini), .eeprom (Handy) and .dsv (DeSmuME) files, and states.
For an unmanaged .srm or .rtc omit the core arguments. For a **managed**
destination give both core arguments and `--info-sha "$INFO_SHA"` for
the reviewed sibling .info, plus `--state-format` if the core's N is not 1. Supply the regular pair from verified storage.
For battery files explicitly establish format compatibility first. The
hashes choose a destination and cannot prove the game can use the data.
Import numbered, manual or automatic
states only with the matching core. The helper rechecks the game, backup
and any core against their hashes before publishing the verified copy.
An identical destination is reusable on retry; a conflict stops import.
The helper never enables a profile, deletes a source or guesses a mapping.
Keep the backup until successful load, play, save and reload.

On the spare the full-build control wrote ROMS/savestates/gb/Test.state.auto.
The 3,471-byte backup matched the mounted card after eject. The import
verified both the GB game and Gambatte core before copying to
States/gambatte/GB/Test.gb/Test.state.auto. On fresh A the direct
launcher loaded the state, saved and reloaded after 20 warm boots.
An empty bezels directory then triggered the full wrapper. It loaded
and saved the same path and used Saves/GB/Test.gb for SRAM. The empty
directory was removed. This proves the state path for that title.
Actual SRAM writes and other provider formats need separate coverage.

### Saves from muOS, Knulli or ROCKNIX

[import_os_saves.py](../kernel/rocknix/provision/import_os_saves.py)
brings battery saves over when someone switches to birdOS. It only reads
the old card and only adds files to the birdOS card. Where each system
keeps them:

| Old system | Battery saves | Which core wrote it | States |
| --- | --- | --- | --- |
| muOS | `MUOS/save/file/<core name>/` on SD1 or SD2 (its storage setting) | the folder name (RetroArch's core name, such as `Gambatte`, `mGBA`, `gpSP`) | `MUOS/save/state/<core name>/` |
| Knulli | `saves/<system>/` on the SHARE partition | `<system>.core=` or `<system>["file"].core=` in `system/batocera.conf`, when set | same folder, `.state<N>` and `.state.auto` |
| ROCKNIX | beside the game, `roms/<system>/` | `<system>.core=` in STORAGE `.config/system/configs/system.cfg`, when given | `roms/savestates/<system>/` |

A file goes to `Saves/<core>_p2/<title>/` from the installed
release's launch table, renamed after the birdOS game. It is
copied only when all of these hold:

- It is a battery file (`.srm`, `.rtc`, `.flash`, `.eep`, `.eeprom`) and not empty.
- Exactly one game on the birdOS card has its name, in a folder birdOS runs
  with a RetroArch core. A ROCKNIX save beside a game in a subfolder picks
  the game in the same subfolder. Names compare after Unicode NFC.
- The old card used the same core. muOS names it. Knulli and ROCKNIX record
  it only when someone changed the default, so otherwise the owner states it
  once per system (`--source-core gba=mgba`). A different core, a different
  build of one (stella2014, puae, flycast) or an unknown one counts only when
  [the file proves itself](#when-nobody-says-which-emulator-it-was). Otherwise it is
  listed for review. Nothing is ever converted.
- No different file is already there, in that folder, under another build
  of the core, or at the legacy `Saves/<title>/` path. A file of only 00 or FF,
  left by a game that was opened and never saved, doesn't count. Of two
  different saves for one game, the one of our own emulator is taken and the other
  listed as a conflict. If that doesn't decide it, both are listed.

An identical destination counts as done, so running it again resumes an
interrupted import. Each copy is staged beside the title as
`.bird-import-*`, synced, checked against the source hash, published and
read back. A cut-off copy never appears as a save; its scratch file is left
alone (do not delete by prefix). The tool checks for a new save again
right before each publication, while no game or sync can write one, and refuses to start without enough space.
Save states stay on the old card: they need the exact same emulator build.
DraStic, PPSSPP, OpenBOR and ports keep their own layouts and are not
imported yet.

#### When nobody says which emulator it was

Most battery saves are the cartridge's memory and nothing else, so every emulator reads them. `readable()` accepts:

| Console | The file | Not |
| --- | --- | --- |
| Game Boy, Color, Super Game Boy | 2, 8, 32, 64 or 128 KB | One with a clock after it (a few bytes more). A clock file |
| Game Boy Advance | 512 bytes, 8, 32, 64 or 128 KB | |
| Super Nintendo | 2 to 128 KB, a power of two | |
| NES | 8 KB | Disk system |
| Master System, Game Gear | 8, 16 or 32 KB | |
| Mega Drive | Up to 64 KB, and the game's own header says plain battery memory | Memory chips (EEPROM), or a game that can't be read |
| Nintendo 64 | 290 KB, RetroArch's one file for all kinds | |
| PlayStation | 128 KB that begins with `MC` | |
| PC Engine | 2 KB that begins with `HUBM` | |
| Neo Geo Pocket, WonderSwan, Virtual Boy, Pokémon Mini, 32X | RetroArch has one emulator each | |

The sizes and beginnings come from reading the emulators' source and from the pairs tried in
[SAVE_CARRY](SAVE_CARRY.md). They were not all loaded with real games. The import, the
[second card](SECOND_CARD.md#saves-from-another-system) and, through `names.tsv`, the [converter](CONVERTER.md)
go by the same table.

On the handheld, **Settings > Games > Saves > Import saves** (launcher action 19) runs
[import_screen.py](../kernel/rocknix/provision/import_screen.py) from the
menu with no game running. It takes the library index lock, mounts each
partition of the TF2 card read-only (`ro,noexec`, and `noload` for ext4
so no journal is replayed), shows the counts and copies on A. When Knulli
or ROCKNIX doesn't record a core, it asks once per system whether the old
card used birdOS's core; B or no answer leaves those saves for review. The
full list goes to `Bird/log/save-import.txt`, and both cards are unmounted
on the way out. Put the old card in the second slot first. If muOS kept
its saves on SD1, that is the card to insert. The configurator offers it
as **Import saves** (pack `save-import`, `usr/lib/bird-import`). It is
its own [optional part](CHOICES.md), so a card made without it has no
**Import saves** row. The option stays hidden until it is tried on a console.

On a computer, with the birdOS card's data volume and BIRD partition
mounted (read BIRD only) and the old card mounted:

```sh
python3 kernel/rocknix/provision/import_os_saves.py "$DATA" \
  "$BIRD/bird-releases/$RELEASE/bird/run-content.sh" "$OLD_CARD"
# check the list, then
python3 kernel/rocknix/provision/import_os_saves.py "$DATA" \
  "$BIRD/bird-releases/$RELEASE/bird/run-content.sh" "$OLD_CARD" --apply
```

The launch table is `rocknix_tuple` in `/flash/bird/run-content.sh`, or
`core-routes.tsv` beside it in a split build. Up to build 12 the tool knew only the
second, so it stopped with "ERRNO 2" on every one-piece build (seen on C).
It exits 3 when something is left for review. `--json` gives the same
list for a program. Run `./run-host-tests.sh import` for the host
checks: per-system layouts, matching, conflicts across core builds and two
old cards, a cut during copy, a source change, a save appearing after the
preview, low space, and on the screen the core question, B, finding TF2
and read-only mounts. Host only. No real muOS, Knulli or ROCKNIX card or
handheld has been tried.

Per-game settings can route a title through the full ROCKNIX wrapper.
On fresh trial builds, both direct and wrapper RetroArch launches use
the same function to set title paths after provider settings. The
builder pins the original wrapper (9d654a46), retains its settings
and controller logic, omits the deletion of adjacent NVRAM, and adds
the derived copy to the verified release inventory. The function edits
the temporary launch config only. Standalone providers and external
scripts that bypass RetroArch still own their native paths. Keep
ROMS/savestates for legacy cards. Do not opt existing cards into
this profile by writing a marker. Import former ext4 and adjacent
saves only with confirmed ownership, a backup and provider testing.
Per-core serialization compatibility, standalone providers and theme
export remain open.

Games on a card in the second slot, and whose save it is when two games
share a name: [SECOND_CARD](SECOND_CARD.md).
