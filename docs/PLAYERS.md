# Players: several people, one handheld

**Settings > Profiles** ([a page of the menu](MENU.md#pages-with-a-program-behind-them) that `/usr/bin/bird-players page` fills; the same program is a screen
of its own for action 27 and for typing a name). Everyone has their own saves and
lists. A **guest** is for lending the handheld: a friend can play anything but ports, and none of
your saves can change. The owner asked for it on 2026-12-24.

State, 2026-12-24: host-tested, with real mounts in a small root of its own. In no build, on no
unit ([what a unit must check](#on-a-handheld)).

## What is whose

| Each player's own | One for everybody |
| --- | --- |
| Saves in games, of every system, with DS, PSP, the Dreamcast memory card and OpenBOR | Games, music, books, films and where each was left off |
| Save states, and going on where a game was left | **Ports: one set of saves.** A guest can't start them or PortMaster |
| Recent, Favorites, [collections](COLLECTIONS.md) | Settings, emulator choices, buttons, themes, Wi-Fi |
| Play time, in the [journal](PLAYTIME.md) | Screen time and its limit |
| DraStic's settings, copied from the first player once | Screenshots, apps and their data |

- **The first player** is whoever used the handheld before. Their files are where they always were:
  nothing is moved, copied or renamed. With nobody else added, the handheld works as before.
- **Up to seven players and a guest.** Every one has a number that is never used again.
- **Removing** someone takes the name off the list. The saves stay on the card, and RESTORE with their name
  brings both back. Only the guest's saves can be deleted, by Start fresh, after a question.
- **A kid:** X on a name marks it. Choosing that player turns the [Kids lock](MENU.md#locking-the-menu)
  on first. Choosing somebody never turns a lock off: that takes the buttons, and the code if there is one.
  If the card reports a write error after the choice changes, the menu uses the player
  it can read back. The Kids lock stays on unless the old player is back in place.
- **[Backup](../apps/backup/README.md#several-players) covers everybody**, the guest and removed players too, each in a folder of
  their own on the second card.
- **Sync with a server and achievements belong to the first player.** The sync apps read and write the card itself,
  so they see the first player's saves whoever plays. Unlocks are off for everyone else.
- A few games that write into their own file have one save for all, as the file is shared.
- [File transfer and Files](TRANSFER.md) show the saves of whoever is playing.
- The PortMaster and [second card](SECOND_CARD.md) rules stay. The tag for another game of the same name is shared.

## How it works

Another player's folders are mounted over the usual ones. No emulator, save writer or script
has to know who plays, and a new emulator that saves in these places is covered without a change.

| Shown at | For player `ID` it is |
| --- | --- |
| `/storage/bird-data/Saves`, `States` | `Bird/players/ID/Saves`, `States` |
| `/storage/roms/savestates` (PPSSPP, DraStic) | `Bird/players/ID/savestates` |
| `/storage/roms/PSP/PSP/SAVEDATA` | `Bird/players/ID/SAVEDATA` |
| `/storage/roms/bios/dc` | `Bird/players/ID/dc`, with each BIOS file of the card mounted back into it. The memory cards (`vmu_save_*`) and the console's memory (`*nvmem*`) are the player's own |
| `/storage/openbor/Saves` | `/storage/.config/bird-players/ID/openbor` (it holds links, which exFAT can't) |

DraStic follows links instead: `start_drastic.sh` uses `/storage/.config/bird-players/ID/drastic`,
with its saves in `Bird/players/ID/nds`. `/run/bird-data` is never covered: it always shows the
first player's files, and it is what sync and backup use.

| File | What it says |
| --- | --- |
| `Bird/state/player` | The ID who plays, with a line end. No file, or `1`: the first player |
| `Bird/players/names` | `ID<tab>NAME<tab>KIND` lines. Kind is `player`, `kid`, `guest` or `removed`. Ignore fields after it. Lost or damaged, the players return as PLAYER 2 and so on, from their folders |
| `Bird/players/ID/` | `favorites.txt`, `recent.txt`, `collections/` and the folders above |
| `Bird/players/ID/key` | Written by the first backup. Says who this is on any card, as a number is only good on one. It goes with a guest's saves, so the next guest never gets the last one's back |
| `Bird/players/ID/sync/` | Saves a backup replaced, 20 for each game |
| `/run/bird/player` | Exists while somebody else plays. Their ID, or `-` while the folders are being changed and when nobody's could be put in place |

An ID is up to 16 of `a-z0-9`: a number, or `guest`. A C program reads its lists through
[bird-player.h](../tools/system/bird-player.h), the menus through [bird-person.h](../launcher/bird-person.h).

## Rules that keep saves apart

1. **Nobody changes while a save is only in RAM.** Such a save is known by its path, so the next game
   at that path would take it, or write it into someone else's folder. The screen writes it first, also one
   the card refused before (`bird-scope save-again`), and refuses while the card is full. Make room and choose again.
   Only the latest state of a game is tried again: an older one could replace a later one that a killed game left on the card.
   A refused save whose later one is on the card (`superseded`) is only kept for rescue: it gets its owner's ID
   in a file `player` and holds nobody up. With nobody's folders in place nothing is written at all.
2. **The choice is written last.** A power cut in between leaves the player from before.
3. **Not in place means nothing starts.** A file nobody can read, a missing folder or a failed mount:
   a game, a port and PortMaster only show WHO IS PLAYING?, and Settings > Profiles puts it right.
   It never falls back to the first player's saves. A save still in RAM isn't written either, as its path shows
   the first player's folder then: a power off keeps it in `Bird/unsaved`, marked `-`.
4. **A supervisor that starts again** finds the ID or the `-` in `/run/bird/player` and does the folders again.
   It waits up to 100 s for a save still being written. After that, or when it can't ask whether one is, nothing starts, and the
   folders stay for the writer. Choosing the name in Players puts it right without a restart, once no save waits.
5. **Older saves are brought over** (`bird-scope adopt`) for the first player only. The screen stops that work and it goes on after.
6. **An older build** knows none of this and shows the first player's saves. The others' wait on the card.

[players.py](../tools/save-model/players.py) walks every order of playing, leaving, writing, a full card,
a change step by step, a supervisor that dies and power cuts. No save reaches the wrong person, and leaving out
any one of rules 1, 3 or 4 is found.
[test-players.py](../kernel/rocknix/tests/test-players.py) runs it, and the real program with real mounts.

## What it costs

- **Before the menu: nothing.** The menu tries to open one more file once the card is there, at the same point as the lock.
- With only the first player: three lookups in the supervisor, behind the menu. No program runs. Each start of RetroArch
  or PPSSPP with achievements on, and each game switch, tries one file.
- With somebody else: `bird-players enter` once, behind the menu, before the first game can start. Six mounts and one for
  each Dreamcast BIOS file. Its time on a unit is not known. A game chosen before that waits for it.

## Left for later

- Sync with a server for each player, and their own ports' saves.
- Saves that a power off had to keep in `Bird/unsaved` name their player in a file `player`, also after a request over USB.
  No file is the first player, `-` is not known. Nothing reads it back yet.

## On a handheld

- **PL1 Nobody else:** first picture, first game and a return from a game against the build before: no change. Settings > Profiles
  shows PLAYER 1 alone, and no folder `Bird/players` appears by looking.
- **PL2 A second player:** add one, choose them. Home shows, Recent and Favorites are empty. Save in one game each of Game Boy,
  PlayStation, N64, Dreamcast, PSP, DS and OpenBOR, in the game and as a state. Go back to PLAYER 1: every one has the old save, and each
  goes on where it was left. Then the second player's again.
  **Ran on C with build 20** (2026-12-25, buttons over USB, saves in memory): 28 games in four turns, Game Boy, SNES, GBA, N64,
  Dreamcast, PSP and DS. No file in the wrong place, none of the other player's changed, a change took 1.4 s. In Game Boy, SNES
  and GBA each player's own counter went on, N64 and Dreamcast opened each one's position. Owed: PlayStation, OpenBOR, and a PSP and
  a DS game played far enough to see that it goes on, as only their files were compared.
- **PL3 Restart** as the second player, cold, with a game chosen as soon as the menu is up: whose save, and how long did it wait
  (`bird player=` in the supervisor's log)? Also Power held in a game, and a pulled battery or a 6 second hold in one.
- **PL4 Change right after leaving** a PSP or a Dreamcast game: SAVING THE LAST GAME, then the change. With a full card: refused, and after making room the same choice works without a restart.
- **PL5 Guest:** a port and PortMaster refuse with a sentence. Start fresh empties the guest's saves only. PLAYER 1's are the same
  bytes before and after (compare a copy on the computer).
- **PL6 Kid:** choosing locks the menu with only that player's Favorites. The buttons unlock it.
- **PL7 Switch off** as another player: as fast as before, and the card is clean on a computer (`fsck.exfat`).
- **PL8 The build before** started on the same card: PLAYER 1's saves and lists.
- **PL9 Screen:** the names, the notes and the keyboard are readable, and the row fits in each language.
- **PL10 Backup with two players and a guest:** BACK UP NOW, delete one save of each on the computer, back up again: each comes back to its
  owner. Start fresh as a guest and back up: the last guest's saves stay away. Then RESTORE PROFILE on a fresh birdOS card.
