# Translations and hacks

dani, 2026-12-24: fan translations and hacks that just work when the patch is dropped next to the game, a lookup in the
menu inside a game, and one for every game on the card. Patches only, never games.

**State: tested on a computer. In no build, on no unit.** The patching comes with the next build's card files. The lookup
screens show only once the Patches app has been added and started.

## Dropping a patch next to a game

`bird-library-index.py` sees it the next time it runs (8 s after the menu) and calls [bird-patch.py](../bird-patch.py).

| | |
| --- | --- |
| Formats | IPS, BPS, UPS, xdelta/VCDIFF (also LZMA-packed), PPF 1 to 3 |
| The result | A new game beside the original: `Game (Patched).sfc`, or the patch's own name. It has its own saves. The menu shows it at its next start |
| The original | Only read. Never changed |
| The patch | Moves into `patches/` beside the game, or RetroArch would also apply it to the original |
| Which game | BPS and UPS know it by content, so any name works. The others need the game's name at the front of theirs, or a folder with one game |
| Another version of the game | Refused: the patch stays, and `Bird/library/patches.tsv` and the screens say why. It is tried again when the folder changes |
| IPS, and xdelta without checksums | **Can't tell which version they are for.** The copy is made and marked as unproven |
| Zipped games | A zip with one game is read, the copy is not zipped |
| Discs | cue and bin (every track is copied, so the copy stands alone), and ISO. Not CHD ([below](#chd-not-built)), PBP, CSO, RVZ or gdi |
| Not patched | Arcade sets, ports, DOS, ScummVM, EasyRPG, OpenBOR, and the second card, which is never written |
| Switching it off | A file `Bird/library/keep-patches` |

Cost: nothing at start, in the menu or at a game's launch, and nothing for a library without patches (only a folder that
is listed again is looked at). **The price is storage**, a second copy of each patched game, and it is dani's to decide.

### A copy against patching in memory at each launch

RetroArch can patch IPS, BPS and UPS in memory. **The handheld figures are estimates:** RetroArch's own appliers
(pinned source) were timed on a 2.3 GHz PC and taken 5 to 8 times slower; the card reads 23.8 MB/s
([SD_CARD](SD_CARD.md)).

| BPS patch | 1 MB game | 32 MB game |
| --- | --- | --- |
| In memory: applying and checking, PC (measured) | 4 ms | 138 ms |
| The same on the handheld (estimate) | 20 to 30 ms | 0.7 to 1.1 s |
| Plus: with a patch the whole game is read before it starts, which [bird-arrive](../tools/system/bird-arrive.h) otherwise overlaps for mGBA | up to 40 ms | up to 1.3 s |
| **Added to every launch** | **up to 70 ms** | **up to 2.4 s** |
| **A copy: added to every launch** | **0** | **0** |
| **A copy: card space** | **1 MB** | **32 MB** |

In memory also shares the original's saves and does nothing for discs.

A patch already lying beside a game, which RetroArch applied at launch until now, becomes a game of its own too.
Progress made before stays with the original's name.

## A patched copy is a game like any other

| | |
| --- | --- |
| List, Search, box art | In the list and Search under its own name. The scraper drops the `(Patched)` and finds the original's art |
| Saves | Its own, by file name. **PSP is the exception:** its saves go by the disc's code, so the copy shares them with the original |
| Favorites, Recent, collections | Its own entries. Delete an original disc over 64 MB and its favorite may move to the patched copy, if the changes fall between the samples the indexer compares |
| [Backup](../apps/backup/README.md) | Its saves are saves like any other. Games aren't backed up: on a new card drop the patch again and the saves fit |
| [RomM](SYNC.md) | The server has no such game, so its save stays on the handheld and is listed |
| Deleting the patch in `patches/` | Nothing changes. The copy isn't made again |
| Deleting the copy | It is gone, and so is its row. Put the patch beside the game to make it again |
| Deleting the original | The copy still works, discs too. Its saves stay |
| Power cut while it is made | No half game appears. The next run clears what was left and does it again |
| The card fills | Refused before writing when it can tell. If it fills midway, the half file is removed and it is tried again at a later run |

A large disc is made before the list of new games is written, so games added at the same time show only when it is done.

## CHD: not built

Most disc games on a card are CHD. Taking them needs a small program of ours over [libchdr](https://github.com/rtissera/libchdr)
(BSD), which most disc cores already contain, to unpack a disc into its tracks. The patch then goes into those as above.

| For a 600 MB disc, **all estimates** | PPF | xdelta or BPS |
| --- | --- | --- |
| Time, in the background at idle priority | 1.5 to 2 min | 2.5 to 3.5 min |
| Free space while working | about 700 MB | about 1.4 GB |
| Card space afterwards, beside the CHD | about 700 MB | about 700 MB |

From: a 105 MB made-up disc unpacked in 0.9 s on a PC (5 to 8 times slower on the handheld), the card's 23.8 MB/s
reading, and 10 to 20 MB/s writing, which nobody has measured. Packing the copy as CHD again would save space and take
many minutes more. Space and power cuts would be handled as above: sizes are known from the CHD before anything is written.

## Looking up what exists

[apps/patches](../apps/patches): `PATCHES` in the in-game menu for that game, and Manage > Content > Translations for
every game. A game is known by the CRC32 of its content. The list is on the card, so **nothing is sent anywhere**. A row
shows who made it, its page and a code for a phone. The person fetches the patch themselves.

The list is made by [index.py](../apps/patches/index.py) from libretro-database (CC BY-SA 4.0): 153 of its 346
translated or hacked games could be matched to an original, mostly English translations. Most of its pages are on
romhacking.net, which stopped taking new work in 2024, so newer patches are missing.

### Other sources, as read on 2026-12-24

| Source | What it allows | Used |
| --- | --- | --- |
| libretro-database `metadat/hacks` | CC BY-SA 4.0 | Yes |
| [Romhack Plaza](https://community.romhackplaza.org/threads/api-usage.4782/) | An API with each person's own key (one per account, 30 requests a minute, 5 downloads). No scraping without approval, no mirroring. Search is by title only, no checksum search | Not yet: asking first |
| romhacking.net's [archive.org copy](https://archive.org/download/romhacking.net-20240801) | The files are locked | No |
| [RAPatches](https://github.com/BoomEX-UK/RAPatches) | No license stated | No |
| [romhack.ing](https://romhack.ing) | `robots.txt` shuts programs out of everything but the front page | No |

## Tests

`test-bird-patch.py` (formats with every record kind, the real xdelta3, damage, a card), `test-game-patches.py` (the
screen), `test-game-menu.py`. No third-party BPS, UPS or PPF tool was at hand: those encoders are the test's own.

## On a handheld

- **PA1** Copy a real translation beside its game, restart, wait, reload the menu: the new game is there and starts, with its own save.
- **PA2** The same with a large disc or PSP patch: how long it takes, and that a game started meanwhile is not slowed.
- **PA3** Add the Patches app, start it, then open a game's menu: PATCHES is there. Read the code on the screen with a phone.
