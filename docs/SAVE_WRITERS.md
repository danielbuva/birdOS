# Who writes a player's files

Every program of birdOS that writes, renames or deletes a save, a state, a list or the playtime, read in the source on 2026-12-26.
Add a line here with a new one. How a cut is survived is tried in [tools/save-model](../tools/save-model/README.md).

"Beside" means: a new file, synced, then renamed over the old one, so the old or the new one is there after a cut.

## Saves and states

[When a game writes its battery save](../apps/player/README.md) depends on frames played as well as time.
The [retry after a refused write](DATA_V1.md) also covers loading a slot and undoing a load.

| Program | What it does | How | What it waits for |
| --- | --- | --- | --- |
| RetroArch, [bird-save.h](../tools/system/bird-save.h) and [bird-pair.h](../tools/system/bird-pair.h) | the game's save, its states and [what it keeps to go back to](DATA_V1.md#what-a-game-keeps-to-go-back-to) | beside. Load and pause copies have separate places and must sync first. An ordinary play copy is optional | an earlier writer of the same game |
| The writer behind the menu, [bird-save-queue.h](../tools/system/bird-save-queue.h) | what a closing game left in memory | beside, one after the other | the one before. A refused save stays in memory and is tried again |
| Small player, [play-saves.h](../apps/player/play-saves.h) (off) | the same files | beside | the same |
| DraStic, [drastic-save.c](../tools/system/drastic-save.c) | states. The game's own save is a `.dsv` beside the game | beside | |
| PPSSPP, [bird-psp.h](../tools/system/bird-psp.h) | states, and a game's save of several files | beside, with a note that holds the whole save. A damaged note is renamed to `.bird-save-lost`, `.bird-save-lost-2` and so on, which needs no room | the note of a save that was cut |
| DOS, ScummVM, EasyRPG, OpenBOR | their saves | beside, or behind the old end with a note | [details](../tools/save-model/README.md#dos-scummvm-and-rpg-maker) |
| Sega CD, Neo Geo CD and Pocket, Famicom disks, arcade, Cave Story, Doom, Quake, second PlayStation card, Dreamcast, Saturn | their saves | **in place**, synced about a second after the game | [the table](../tools/save-model/README.md#games-that-write-their-own-saves) |
| Ports | their own files under `ROMS/Ports` | **as each one does it** | nothing |
| After an update, [bird-adopt.h](../tools/system/bird-adopt.h) | brings over saves of an older emulator folder. An old one becomes `.bird-N` | copies beside | the lock, and no game open |
| Another emulator, [bird-carry.c](../tools/system/bird-carry.c) | carries a save over, and removes a state that no longer fits after keeping a copy | copies beside | the lock |
| Sync, [sync_engine.py](../tools/apps/sync/sync_engine.py) | puts a newer save in place, keeps the old one in `Bird/sync/kept` and tidies there | copies beside, with a journal | the lock, no game open, no save on its way |
| Second card, [sync_spare.py](../tools/apps/sync/sync_spare.py) | copies on the other card | beside, read back | as sync |
| Play together, [run-content.sh](../kernel/rocknix/stock-root/run-content.sh) and [bird-link.sh](../tools/system/bird-link.sh) | puts the resume point aside and back, and keeps a copy of the save | copies beside, with a note | a save on its way, and an earlier resume point that is still aside |
| File sharing and Files, [bird-files.h](../tools/phone/bird-files.h) | places, replaces, copies and deletes. A replaced save stays as `.bird-N`, also a DS, Dreamcast or port save under `ROMS`. A file of a PSP save is not replaced | copies beside, with a note | the lock, and a save on its way |
| Import saves, [import_os_saves.py](../kernel/rocknix/provision/import_os_saves.py) (hidden) | adds saves of another system, never over one | beside | the lock, and a save on its way |
| Saves from another system's card, [other_saves.py](../kernel/rocknix/provision/other_saves.py) ([rules](SECOND_CARD.md#saves-from-another-system)) | adds the save a game on the second card had there, never over one | beside, read back | no game open, the lock, and a save on its way |
| Players, [bird-players.c](../tools/system/bird-players.c) | removes a guest's folders. The others' never | deletes | everything in memory is on the card |

The lock is `/run/bird/save-adopt.lock`. "A save on its way" is `/run/bird/unsaved-*`.

## Lists, playtime and positions

| File | Who writes it | How |
| --- | --- | --- |
| `favorites.txt`, `collections/*.txt` | the menu | beside. A new name for a collection is taken only when it is free |
| the same, after a game was renamed on a computer | [bird-library-index.py](../bird-library-index.py) | beside, and only while the list is still the one it read |
| the same, from [another system's card](SECOND_CARD.md#favorites-collections-and-box-art-from-another-system) | [other_lists.py](../kernel/rocknix/provision/other_lists.py) adds lines | as above |
| `play-choices` (emulator, power mode, how it opens and where it starts per game) | the menu, and a game's own menu for its [power mode](GAME_MENU.md#power-mode) | beside. A file that can't be read is left alone |
| `recent.txt` | the menu adds a line, and tidies the list beside | [log](RECENT_GAMES.md#the-log) |
| `play-log` | the supervisor (`bird-scope first` for a start's first game) adds a line, `bird-playtime` takes out what it has counted | [PLAYTIME](PLAYTIME.md) |
| `playtime-totals` | `bird-playtime` | beside. A file that can't be opened stops it |
| Position in films, songs and books | MPV's part (beside), KOReader (its own way) | |
| Notes, alarms, stations, channels | their apps | beside |
| Achievements won without Wi-Fi | [achievements.c](../apps/achievements/achievements.c) adds a line, and writes the list beside once some are sent | |

## Not covered

- Whoever writes to the card from outside goes by no rule: a card reader, USB, [SFTP](REMOTE_ACCESS.md).
- A port's save that lies in no `save`, `saves` or `savedata` folder and has no such ending looks like any other file. File sharing's page
  asks before it replaces a port, and no old one stays.
- The kept copy of a port's save, `NAME.bird-N`, lies in the port's own folder. A port that lists every file there could show it as a
  save of its own. None is known. If one is found, its copies belong outside that folder.
- The emulators that write in place can leave one save half new for the time until it is synced. Their states are safe.
- The programs that run on a computer (`relocate.py`, `import_save.py`, the [converter](CONVERTER.md)) work on a card that nobody else uses.
