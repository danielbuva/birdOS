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
| Discs | cue and bin (the new `.cue` names the new track, the other tracks stay shared), and ISO. Not CHD, PBP, CSO, RVZ or gdi |
| Not patched | Arcade sets, ports, DOS, ScummVM, EasyRPG, OpenBOR, and the second card, which is never written |
| Switching it off | A file `Bird/library/keep-patches` |

Cost: nothing at start, in the menu or at a game's launch, and nothing for a library without patches (only a folder that
is listed again is looked at). **The price is storage**: a patched game is a second copy. The other way, RetroArch patching
in memory at each launch, costs time at every launch, shares the original's saves and doesn't work for discs.

A patch already lying beside a game, which RetroArch applied at launch until now, becomes a game of its own too.
Progress made before stays with the original's name.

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
| romhack.ing | Terms not read | No |

## Tests

`test-bird-patch.py` (formats with every record kind, the real xdelta3, damage, a card), `test-game-patches.py` (the
screen), `test-game-menu.py`. No third-party BPS, UPS or PPF tool was at hand: those encoders are the test's own.

## On a handheld

- **PA1** Copy a real translation beside its game, restart, wait, reload the menu: the new game is there and starts, with its own save.
- **PA2** The same with a large disc or PSP patch: how long it takes, and that a game started meanwhile is not slowed.
- **PA3** Add the Patches app, start it, then open a game's menu: PATCHES is there. Read the code on the screen with a phone.
