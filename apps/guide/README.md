# Game guides

"Download guide" in the in-game menu fetches the guide for the game being
played, and Menu + Y flips between guide and game, each left where it was
(dani, 2026-12-24).

State: **tested on a computer with a stand-in for StrategyWiki. In no build,
on no handheld, and the in-game menu that holds it is not on main yet.** Nothing
was tried against the real site from the handheld's program.

## Where guides come from

| Source | May birdOS fetch it? | |
| --- | --- | --- |
| [StrategyWiki](https://strategywiki.org/wiki/StrategyWiki:Guide/License) | Yes. Text is CC BY-SA 4.0 (3.0 before October 2024); most images are not | Downloaded as text, with its source and license at the top. Its [bot rules](https://strategywiki.org/wiki/StrategyWiki:Guide/Bots) say one request in ten seconds and no bulk downloading: we bring up to 50 pages a request, wait ten seconds between, and fetch one guide when a person asks. Those rules are written for bots that edit |
| The person's own files | Yes | Text, PDF, EPUB, PNG or JPEG |
| GameFAQs and other sites | Not fetched. Their guides belong to their authors and we have no permission | When there is no open guide, a code to scan opens a search on the phone |
| Wikibooks | Would be allowed (CC BY-SA) | Not used yet |

**Which guide** is decided on the handheld from `titles.txt`, the list of
StrategyWiki's guides that `index.py` makes when birdOS is built, with the
scraper's reading of a file name. The site learns nothing until a person picks
a title. The same title comes first, then titles that begin like it. Arcade short
names (`sfa3.zip`) are not looked up yet.

The web browser app is not opened from a game: it would load WebKit beside the
paused game.

## Where files go

| | |
| --- | --- |
| Downloaded | `MEDIA/Read/Guides/<system>/<game> (StrategyWiki).txt` |
| Your own | `MEDIA/Read/Guides/` or its `<system>` folder, named like the game (`(USA)` and such don't matter). Or beside the game under the same name, `.txt`, `.md`, `.pdf` or `.epub`, as ROCKNIX does |
| Places | `/storage/.config/bird-guide/places`, written 0.6 s after a move |

## Buttons

| | Text | PDF, EPUB, pictures |
| --- | --- | --- |
| Up, down, A | A line | Scroll, then the next page |
| Left, right | A screen | A page; when zoomed, sideways |
| L1, R1 | Small or large letters | Zoom out, in |
| L2, R2 | Section | Page |
| X | Contents (or jump by percent) | Its chapters or pages |
| Y, then Select | Search, next | The same, page by page |
| Start | Another guide, or download one | The same |
| B | Back to the menu | |
| Menu, or Menu + Y | Back to the game | |

Text with 80 columns, as most hand-written guides have, is shown in 8x16 letters
(88 columns). Prose without line breaks, as downloaded guides are, in 12x24.

## For the in-game menu

`guide.h` is the whole contract: `guide_has`, `guide_open`, `guide_find`, each
with the game's full path. Compile `guide.c` with `apps/kit` and the
`guide-font.h` that `build.sh` makes. About 80 KB of code and letters.
`bird-page` (PDF, EPUB, pictures), `get.py` and `titles.txt` belong in
`/usr/share/bird/guide`. Nothing runs or is loaded while the menu is closed.

## Licenses

`guide.c`, `get.py`: GPL-2.0-or-later. `page.c` links
[MuPDF](https://mupdf.com), which is **AGPL-3.0**, so `bird-page` is too. It is
a separate program that talks over a pipe, started only for such a file, so the
menu stays GPL. Letters: [Spleen](https://github.com/fcambus/spleen), BSD-2-Clause.

## Test

`./run-host-tests.sh guide`. The page drawer part needs the computer's MuPDF
(`libmupdf-dev`).

## On a handheld

| | Check | Rejects it |
| --- | --- | --- |
| G1 | Menu + Y in an SNES, a PlayStation, a PSP and a DS game with a text guide; flip back and forth twenty times | Over 150 ms to either picture, a lost place, a button reaching the game |
| G2 | Read small and large letters at arm's length | 8x16 too small to follow an 80-column map |
| G3 | Hold Down through a long guide; search a word near its end | Stutter, or a press without an answer |
| G4 | Download a guide over Wi-Fi: time, and the radio afterwards | Wi-Fi stays on, or a game that does not resume |
| G5 | A 20 MB PDF: first page, next page, zoom, and the free memory beside a PlayStation game | Over 1 s a page, or the game is killed |
| G6 | Hold Power while reading; switch on | The place or the game's save is lost |
| G7 | Idle power with a guide open | More than the menu's |
