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

## The row in Manage > Storage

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
- If that can't be settled, the game does not start. That includes a game of that name on the first card, or a disc's track, that is there but can't be read, a note that can't be read, and a read that ends early. Only "no such file" counts as not there. A disc whose list names a missing file keeps the place it has, and a notice says so if it would need a new one.
- A game played only from the first card is not written down. Once its file is gone, a second card's game of the same name cannot be told from that game moved there, so it goes on with those saves, and a copy of them is kept as `<name>@was` under `Saves` and `States` (a DS save as `<name>@was.dsv`). The battery save is copied before the game runs, once, and if that fails (a full card) the game does not start and a notice says why. The start does not wait for the states' copy. One that was cut off goes on at a later start, and leaves out what the new game wrote meanwhile. Only a start with another such copy to make waits until the one before it is through. If the first card's game comes back, it starts with its own old saves from `@was`. Otherwise rename the copy over the original to get them back.
- Two DS games of one name in different folders of the first card would share one save. The index lists such names (`Bird/library/same-name`) before the menu shows both, and each game then gets a place of its own with a copy of the save and of DraStic's slots. The old files stay as they are, as nobody can say whose they were. For a DS game without a note this is one more failed lookup at a start. If the ROM file is replaced later, by a new version for example, the game starts again from that old save. Its newer one is still there, under the other `@` name.
- PSP saves go by the disc's code, as always. DS saves go by the file name alone: a different game gets its own the same way, and one that shares its name with a DS game on the first card is left out of the list and reported. They lie in the folder of whoever plays ([PLAYERS](PLAYERS.md)), and so do their copies.
- Save import, sync and backup use the same names. They leave the places of their own (`@...`) alone, so those are not backed up yet.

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
./run-host-tests.sh second-card library-index bird-dev bird-init
python3 tools/cloud/check-second-card-guest.py ROOT   # about 90 seconds, see its head
```

## On a handheld

- **C1** Start to menu and to applications ready, without a card and with one: no difference to the build before.
- **C2** An exFAT card from a computer and a muOS card: seconds from putting it in to the rows, and the row in Manage > Storage meanwhile. Start one game of each emulator.
- **C3** Pull it in the menu, ten times, and swap it for another card ten times: in the emulator everything once stood still after a swap, probably the emulator's own [fault](ONE_BUILD_UPDATE.md), not proven. Pull it in a SNES and a PlayStation game, then load the save with the card back.
- **C4** Backup with the card in, then choose a game from it.
- **C5** Sleep with a card in, change the card while asleep, wake.

## Next

- Backing up the saves of games that share a name.
