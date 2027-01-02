# Translations and hacks

Decided 2026-12-24: fan translations and hacks that just work when the patch is dropped next to the game, a lookup in the
menu inside a game, and one for every game on the card. Patches only, never games.

**State: tested on a computer. In no build, on no unit.** The patching comes with the next build's card files. The lookup
screens show only once the Patches app has been added and started.

## Dropping a patch next to a game

`bird-library-index.py` sees it the next time it runs (8 s after the menu) and calls [bird-patch.py](../bird-patch.py), which lies in SYSTEM (`/usr/share/bird`): in `bird/` every start would read and hash its 11 KB.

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
| Discs | cue and bin (every track is copied, so the copy stands alone), and ISO. CHD and PSP games [only when asked](#chd-and-psp-only-when-asked). Not PBP, CSO, RVZ, gdi or a Dreamcast CHD |
| Not patched | Arcade sets, ports, DOS, ScummVM, EasyRPG, OpenBOR, and the second card, which is never written |
| Switching it off | A file `Bird/library/keep-patches` |

Cost: nothing at start, in the menu or at a game's launch, and nothing for a library without patches (only a folder that
is listed again is looked at). **The price is storage**, a second copy of each patched game, and it is the owner's to decide.

### A copy against patching in memory at each launch

For large BPS and VCDIFF copies that repeat earlier output, `bird-patch.py` doubles
the written span in place. The same operation fills a long VCDIFF run from its
first byte. The mapped BPS destination or the existing VCDIFF window holds
the result. The decoder still checks the bounds, output size and any checksum.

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
| Saves | Its own, by file name. **PSP is the exception:** its saves go by the disc's code, so the copy shares them with the original, and the screen [says so first](#chd-and-psp-only-when-asked) |
| Favorites, Recent, collections | Its own entries. Delete an original disc over 64 MB and its favorite may move to the patched copy, if the changes fall between the samples the indexer compares |
| [Backup](../apps/backup/README.md) | Its saves are saves like any other. Games aren't backed up: on a new card drop the patch again and the saves fit |
| [RomM](SYNC.md) | The server has no such game, so its save stays on the handheld and is listed |
| Deleting the patch in `patches/` | Nothing changes. The copy isn't made again |
| Deleting the copy | It is gone, and so is its row. Put the patch beside the game to make it again |
| Deleting the original | The copy still works, discs too. Its saves stay |
| Power cut while it is made | No half game appears. The next run clears what was left and does it again |
| The card fills | Refused before writing when it can tell. If it fills midway, the half file is removed and it is tried again at a later run |

A large disc is made before the list of new games is written, so games added at the same time show only when it is done.

## CHD and PSP: only when asked

Nothing is made by itself. Translations shows the patch as `NOT MADE`; A says the time, the space and, for PSP, that
**the copy uses the same saves as the original and a hack that changes how saves work can break them.** PPSSPP names a
save's folder by the disc's code, so the copy can't be given its own place from outside.

| | |
| --- | --- |
| What is made | From a CHD: cue and bin, or iso. Not a CHD again |
| Who makes it | [patches-job](../apps/patches/patches-job), the app's `on waiting` program, at idle priority. [chd-unpack](../apps/patches/chd-unpack.c) (libchdr, BSD) reads the disc |
| Waits | While a game runs, and while the Patches app is open. Asked from the menu inside a game, it starts after that game |
| Stop | The same row. What was half made is removed |
| Power cut | It carries on at the next start from the last piece surely on the card. Nothing half made shows as a game |
| Full card | Refused before writing; the CHD and the patch stay |
| Damaged list of waiting jobs | Every whole line still counts. The file stays as `queue.damaged` when it's written anew |
| Wrong version | Only known after unpacking. Refused with the sentence, and not offered again until the patch file changes |

The time said is size times three (times two for a PSP iso) at 15 MB a second, **not measured on the handheld**: about
3 minutes and 1.4 GB free for a 700 MB disc, which keeps about 700 MB beside the CHD.

**A child CHD** (only what differs from the original) would save most of that space, but none of the six disc cores we
ship opens one: pcsx_rearmed, genesis_plus_gx, picodrive, beetle_pce_fast, neocd and flycast2021 all pass libchdr no
parent (read in their pinned sources). It would take a change in each core.

## Looking up what exists

[apps/patches](../apps/patches): `PATCHES` in the in-game menu for that game, and Settings > Games > Translations for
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

`test-bird-patch.py` (formats with every record kind, the real xdelta3, damage, a card), `test-patches-job.py` (a disc
and a PSP game on request: waiting, stopping, a kill, and with `LIBCHDR` set the real unpacker against chdman's discs),
`test-game-patches.py` (the screens), `test-game-menu.py`. No third-party BPS, UPS or PPF tool was at hand: those encoders are the test's own.

## On a handheld

- **PA1** Copy a real translation beside its game, restart, wait, reload the menu: the new game is there and starts, with its own save.
- **PA2** Ask for a patched CHD: how long it really takes, that a game started meanwhile is not slowed, that it carries
  on afterward and after a restart, and that the made game starts. The same with a PSP game.
- **PA3** Add the Patches app, start it, then open a game's menu: PATCHES is there. Read the code on the screen with a phone.
