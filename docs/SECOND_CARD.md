# A second SD card

Put a card with games in the second slot and its games stand in the menu beside those of the first. Nobody prepares the card, and birdOS never writes on it.

State: tested on a computer and in an ARM64 emulator with real exFAT, FAT and ext4 images. On in builds 20 and 21, but not yet tried on a handheld with a real second card.

## What a person sees

| Situation | What happens |
| --- | --- |
| A card from muOS, Knulli, ROCKNIX, MinUI or a computer | Every folder whose name we know (`sfc`, `Game Boy (GB)`, `Nintendo - Game Boy`) shows its games under that system, at the top of the card or in `roms`, `games`, `RetroPie/roms` or `batocera/roms`. Music, films and books the same way. Loose files go by their ending |
| The same game on both cards | Listed once, from the first card |
| Two different games of one name | Both listed, the second with `(CARD 2)` |
| Card pulled in the menu | Its rows go. Favorites and Recent keep their lines, which work again with the card |
| Card pulled during a game | The save is safe on the first card. A game loaded whole plays on, one that reads its disc may stop. The list follows after the game |
| Card put in | Its games appear by themselves, after the game if one is running |
| Handheld started with the card in | The rows are there at once, from the last start. A game chosen before the card is ready waits for it. If it can't be found, or the card doesn't answer for 20 s, the screen says so |
| Switched off with the card in | Both cards are clean. If the second one no longer answers, the first is written and clean all the same, and power off gives up on the other after 30 to 60 s |
| Damaged, or in a format we can't read | The first card is not affected. `Bird/library/report.txt` on the first card says why nothing shows |
| Full | Doesn't matter, nothing is written |

Read: exFAT, FAT32, FAT16 and ext4, on any partition or without partitions. Not NTFS, btrfs or f2fs.

## The row in Settings > System > Storage

The current row is called TF Slot 2.

`CARD 2: 128 FILES`, and under it why nothing shows when nothing does.

| The row says | When |
| --- | --- |
| NONE | No card, or in the first seconds after a start not looked at yet |
| READING | Attached, the list is not through. During a game it waits |
| 128 FILES | That many games, songs, books and films are in the lists. The line under it says when some were left out, and `report.txt` names them |
| SAME GAMES | The first card has them all |
| NO GAMES | No folder we know. A card whose folder table is damaged can look like this too |
| UNREADABLE, DAMAGED | Not a format we read, or reading failed |
| TOO MANY | Both cards together are more than one list holds |

`/run/bird/second-card.txt` holds one word and a number, written by `bird-second-card.py` and the index. The menu reads it only
when the page opens, and from then on hears of a change. Before that it costs the start and the menu nothing.

## Saves

They always go to the first card, so no pulled or full second card can harm one.

- A game's saves go by its name without where the second card had it. `SNES/.sd2/sfc/Zelda.sfc` saves as `SNES/Zelda.sfc`. Moving a game to the other card, or to a bigger one, keeps its saves.
- Another card can bring another game of the same name. The first game played from a second card is therefore written down (`Saves/.games`: its size and eight pieces of it, for a disc also of its first track). A different game gets a place of its own, `Zelda.sfc@04552b55`, and starts with a copy of the battery save, so a newer version of a ROM hack goes on. Nothing is moved or replaced. Each emulator has saves of its own, so each one's are copied at its first start there (`Saves/.games/.emulators`).
- If that can't be settled, the game does not start, and the screen says why ([below](#when-a-game-does-not-start)). Only "no such file" counts as not there: a game, a track or a note that is there and can't be read, or a read that ends early, is no answer. A disc whose list names a missing file takes no name and gets no new place. It keeps the place it has, and starts without one where no save has its name.
- The first file of a disc's list is the name after `FILE` in a `.cue` (a `TITLE` may come before it) and the first line of an `.m3u` up to a `|`, without a byte order mark. Builds up to 22 read the first quoted text and the whole line. Marks and places made that way still count.
- A game on the first card whose file is replaced, by a newer version for example, starts with a copy of the saves of the game last played at that path (the path stands in the note under `.emulators`). Going back to the older file finds the older saves. If a DS game of that name lies in another folder and can't be read, nobody can tell whether it only moved there, and the person is asked. This holds from the first start in a place of its own.
- A game played only from the first card is not written down. Once its file is gone, a second card's game of the same name cannot be told from that game moved there, so it goes on with those saves, and a copy of them is kept as `<name>@was` under `Saves` and `States` (a DS save as `<name>@was.dsv`). The battery save is copied before the game runs, once, and if that fails (a full card) the game does not start. The start does not wait for the states' copy. One that was cut off goes on at a later start, and leaves out what the new game wrote meanwhile. Only a start with another such copy to make waits until the one before it is through. If the first card's game comes back, it starts with its own old saves from `@was`. Otherwise rename the copy over the original to get them back.
- Two DS games of one name in different folders of the first card would share one save. The index lists such names (`Bird/library/same-name`) before the menu shows both, and each game then gets a place of its own with a copy of the save and of DraStic's slots. The old files stay as they are, as nobody can say whose they were. For a DS game without a note this is one more failed lookup at a start. The file in that list says where each of them lies.
- PSP saves go by the disc's code, as always. DS saves go by the file name alone: a different game gets its own the same way, and one that shares its name with a DS game on the first card is left out of the list and reported. They lie in the folder of whoever plays ([PLAYERS](PLAYERS.md)), and so do their copies.
- Save import, sync and backup use the same names. Backup, Cloud and Syncthing take the places of their own along, as `Zelda@04552b55.srm` and `Pair@04552b55.dsv`. RomM has one game of a name, so there they stay on the handheld. `@was` copies always do.
- Renaming or moving a game in Files or over Wi-Fi asks first when saves would stay behind, also if only a place of its own has any.

### When a game does not start

Each case has its own notice, so nobody deletes a healthy game (`tell()` in [bird-owner.h](../tools/system/bird-owner.h)). The runner's own words about a damaged file or a full card stay away then (exit 76). No save is changed by a "no".

| The screen says | Why | A way on |
| --- | --- | --- |
| NO ROOM FOR A COPY | The card is full | Make room |
| THE CARD CAN'T BE WRITTEN | Any other error while writing | |
| THE GAME CAN'T BE READ | The game's own file gives an error or ends early | |
| A FILE OF THIS GAME IS MISSING | Its list names a file that is not there, and its name is another game's or has saves | Add the file |
| TWO SAVES OF THIS GAME | An old card has one in `ROMS/NDS` and one in DraStic's folder | Move one away |
| WHO IS PLAYING? | The note of who plays can't be read | Settings > Profiles |
| THE NAME IS TOO LONG | No room for the mark | A shorter name |
| COULDN'T CHECK YOUR SAVES | The game ran with another emulator last, and `bird-carry` ended without an answer ([SAVE_CARRY](SAVE_CARRY.md)) | Try again, or the other emulator |
| OLD SAVES CAN'T BE READ | The copy fails at the old save, not at the card's room | Asks: start without them |
| WHOSE SAVES ARE THESE? | The note of a name's owner, or the first card's game, can't be read | Asks: start with a copy |
| OLDER SAVES CAN'T BE READ | The same for saves of a build before 2026-12 ([DATA_V1](DATA_V1.md)) | Asks: start without them |
| A NEW VERSION OF THE GAME? | See above | Asks: yes or no |

After a yes the copy is tried once more first, and what can be read comes along. The game then gets a place of its own and nothing writes under the old name again. Only where the name is already this game's and another emulator's old save is the one that can't be read, that one file gets another name beside it (`.bird-1`). What can be read, the save states and anything newer than the note `@was` stay where they are. A yes answers only its own question.

## Saves from another system

Written, in no build yet. Tried on a computer and in the ARM64 emulator, not on a handheld.

A game on the second card that has no save here goes on where the card's old system left it. birdOS copies the save to the first card when the card is put in, and the menu says once "Copied your saves from KNULLI" (or MUOS, ROCKNIX, MINUI, or CARD 2 where the card doesn't tell). `Bird/library/other-saves.txt` names every file: taken over, or why not.

- **The old card is only read.** Later progress stays on the first card. If the old system is played again, its newer save is not taken over.
- **Nothing here is replaced.** A game that has a save of any emulator, a save state or a DS slot here keeps it. Only a save of nothing but 00 or FF counts as none. A copy that was deleted here doesn't come back (`Bird/state/other-saves.json`).
- **Only what is certain.** The save must have the game's name, and only one game on the card may fit. Its emulator must be ours, by the folder or the old system's settings for that folder or game, or [the file must prove itself](DATA_V1.md#when-nobody-says-which-emulator-it-was). Of two different saves for one game, our own emulator's is taken, else neither. So is the save of a game whose name belongs to another game here ([whose save it is](#saves)): `bird-scope claim` writes down whose it is before the copy.
- **Where it looks:** muOS `MUOS/save/file/<emulator>` and its DraStic folders. Knulli, Batocera and MinUI `saves/<console>`. Anbernic `saves_RA/Roms/<console>`. ROCKNIX, ArkOS and others beside the game.
- **Which games:** those of the second card, also when the first card has the same one. RetroArch's battery saves and DraStic's. Not PSP, Dreamcast, Sega CD, arcade and ports. Save states need the exact same emulator build and are never taken.
- **Whose:** the first player's. While anybody else plays, nothing is copied.
- **When:** [other_saves.py](../kernel/rocknix/provision/other_saves.py) runs in the library index, after the menu and applications are ready and never during a game. Copies made in the first two seconds are there before the games are listed. Before that it only lists the folders of saves, and opens none. The rest follows, so a card with very many saves can't hold up its list. A game started before its save is there keeps what it makes itself. A card whose saves and games have not changed is not gone through again. One pulled out partway is, once it is back. A start of the handheld or of a game does nothing new. It can wait for one copy at most, as with a sync.

## Favorites, collections and box art from another system

Written, in no build yet. Tried on a computer and in the ARM64 emulator, not on a handheld.

- **Favorites and collections** of the second card's old system come into Favorites and Play > Collections when the card is put in. A collection of the same name grows. Each game is added to a list once: taken out here, or deleted with its collection, it stays out. A game on both cards is the first card's. Without the card its rows stay and work again with it.
- **From:** muOS (its favorites and collections, one that lies outside a collection is a favorite), Knulli, Batocera, ROCKNIX and ArkOS (`gamelist.xml` in the system's folder or beside the games, and `custom-*.cfg`), MinUI (`Collections`). Not RetroArch's own favorites list.
- **Left out and named** in `Bird/library/other-lists.txt`: games the menu doesn't list, and collections past the 32 the menu reads. Letters a file name can't hold become `_`.
- **Box art** beside the games (`images`, `media/images`, `.media` and the [scraper's other names](SCRAPER.md#pictures-on-the-card-come-first)) and in muOS's catalog is used by the Scraper, so nothing has to be downloaded for those games. The menu shows only pictures the Scraper has prepared, so they appear after its next run with the card in, and stay on the first card in that small form (about 40 KB a game). muOS calls its picture folders by a list of its own. The one that fits most games of a system is taken for it (`Bird/library/card-art`).
- **When and whose:** as with [saves](#saves-from-another-system): [other_lists.py](../kernel/rocknix/provision/other_lists.py), in the library index, only when something on the card changed, for the first player. The old card is only read.
- **Not read:** recent games, playtime and save states.

## Not from the second card

| What | Why |
| --- | --- |
| Ports | They are programs that write beside themselves, with fixed paths. On a card that may be pulled that loses progress |
| BIOS files | They stay in `ROMS/bios` of the first card, so a game never depends on two cards for one answer |
| Changes a game makes to its own disk image (Amiga, C64, MSX) | The disk is write-protected. Save states work |
| OpenBOR: two different PAKs of one name on cards that take turns | They share one save. The engine knows only the name. The same goes for two in different folders of the first card |
| `arcade` folders | Shown as FBNeo. Games that need MAME belong in `mame` |

RetroArch, PPSSPP, DraStic, OpenBOR, mpv and KOReader all read from the card.

## How it works

1. `bird-second-card` (bird-init) starts after `bird-coldplug`, so after the menu and applications are ready. A disk stands there a moment before its partitions, so a card counts as attached only while its partitions are the same ones. Without a card it is one shell that looks and ends. Nothing polls: `bird-dev watch` hears the kernel report a card and runs the service again.
2. [bird-second-card.py](../bird-second-card.py) mounts each partition read-only (ext4 without replaying its journal) and keeps those with games. Each folder appears as `ROMS/SNES/.sd2/sfc`, a read-only view in memory over an empty folder on the first card. All launch rules see an ordinary path.
3. [bird-library-index.py](../bird-library-index.py) lists both cards. It reads the second card's folders each time, because Windows leaves a folder's time alone when a file is added. The menu takes the new list by itself.
4. [bird-owner.h](../tools/system/bird-owner.h) in `bird-scope` settles whose save it is, just before a start. A game on the first card pays one failed lookup.

**The three users of the slot** agree without a lock. The menu's view and the save import are read-only. The backup app writes through a mount of its own, and the view stays read-only beside it. When it is done it makes the card read-only again, so it can be pulled.

Compared with others: ROCKNIX merges cards only on ext4 and btrfs, and checks and repairs a card without asking. muOS creates and deletes folders on it. Knulli moves everything, saves too, to the second card. Their folder names are read here, their designs were not taken.

## Checks

```sh
./run-host-tests.sh second-card other-saves other-lists scraper library-index bird-dev bird-init
python3 tools/cloud/check-second-card-guest.py ROOT   # about 90 seconds, see its head
```

## On a handheld

- **C1** Start to menu and to applications ready, without a card and with one: no difference to the build before.
- **C2** An exFAT card from a computer and a muOS card: seconds from putting it in to the rows, and the row in Settings > System > Storage meanwhile. Start one game of each emulator.
- **C3** Pull it in the menu, ten times, and swap it for another card ten times: in the emulator everything once stood still after a swap, probably the emulator's own [fault](ONE_BUILD_UPDATE.md), not proven. Pull it in a SNES and a PlayStation game, then load the save with the card back.
- **C4** Backup with the card in, then choose a game from it.
- **C5** Sleep with a card in, change the card while asleep, wake.
- **C6** A copy of a real card of muOS, and of Knulli or ROCKNIX: the line in the menu, seconds until the rows appear, and one save each of Game Boy, GBA, SNES, PlayStation and DS loaded in its game.
- **C7** The same cards: their favorites and collections are there, one taken out stays out after pulling the card and putting it back, and the Scraper shows their pictures with Wi-Fi off.

## Next

- Backing up the saves of games that share a name.
