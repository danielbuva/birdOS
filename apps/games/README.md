# Free Games

Settings > Games > FREE GAMES. Pick a system, then a game, and A puts it on the card. X gets every game
of that system. The game is then in Play like any other.

`pack.py` turns `catalog.tsv` into a temporary C header when the package is
built. The first screen reads the system names and counts from that table.
The game details stay in the program file until you open a system. Only the
marks for games already on the card need room to change, one byte per game
in the largest list.

330 games on 2026-12-24, from collections whose terms allow handing them out:

| System | Games | From | Terms |
| --- | ---: | --- | --- |
| CHIP-8 | 104 | [chip8Archive](https://github.com/JohnEarnest/chip8Archive) | CC0 |
| Doom | 2 | [Freedoom](https://github.com/freedoom/freedoom) 0.13.0 | BSD-3-Clause |
| Game Boy, Color | 76 | [Homebrew Hub](https://github.com/gbdev/database), games and demos whose entry names a license | per game, shown on screen |
| WASM-4 | 148 | [WASM-4's cart archive](https://github.com/aduros/wasm4/tree/main/site/static/carts) | CC BY-NC-SA 4.0 |

birdOS holds and hosts none of them. [catalog.tsv](catalog.tsv) names each file at a pinned address
with its SHA-256, and a file that differs is not kept. A newer list is a new pin in
[catalog.py](catalog.py) and a new version of the app. CHIP-8, WASM-4 and Doom need the cores added on
2026-12-24.

It is an app like any other: nothing of it is in a build or runs unless a person adds it, and Wi-Fi is on
only while it is open ([bird-phone](../../docs/TRANSFER.md#wi-fi-for-a-job)). Free Games is in the
[app store build list](../../tools/apps/list.tsv), but the store itself is
[still switched off](../../docs/APPS.md); being listed is not a published release.

## License check

2026-12-24, not by a lawyer. Four entries that carry someone else's work are left out, and a few names and
license labels are corrected (`tidy` in [catalog.py](catalog.py)). Not checked: Homebrew Hub's licenses are
the database's statement and were not compared with each author's repository. "Miku 15", "Touhou Spirits"
and "8CE Attourny" are fan works, and the origin of the songs in "jub8 Song 1-6" is unknown. The WASM-4
carts are non-commercial.

## Tests on a computer

The [first-picture test](../../kernel/rocknix/tests/test-games-first-picture.py) uses only
original catalogue metadata. The [screen-size test](../../kernel/rocknix/tests/test-free-games-screen-size.py)
checks the default, narrow and square list layouts in all ten languages. These
fixtures do not fetch game files, test the store or demonstrate Wi-Fi on a handheld.

## Owed on a handheld

- G1. Get one Game Boy game and Freedoom Phase 1 over Wi-Fi. Both appear in Play after leaving, and start.
- G2. B during a download leaves no file behind.
- G3. Without a saved network the screen says where to set up Wi-Fi.
