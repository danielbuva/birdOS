# Game guides

"Download guide" in the in-game menu fetches the guide for the game being
played, and Menu + Y flips between guide and game, each left where it was
(2026-12-24).

State: **in the system recipe; tested on a computer with a stand-in for both sources, and the ARM
`bird-page` in an emulator. On no handheld.** "Download guide" searches Wikibooks over Wi-Fi
(2026-12-26, not yet run against the real site) and offers a search on the phone as its last
row. StrategyWiki is off until it has been asked (below): `build.sh` ships no `titles.txt`.
Your own files work.

## Where guides come from

| Source | May birdOS fetch it? | |
| --- | --- | --- |
| [StrategyWiki](https://strategywiki.org/wiki/StrategyWiki:Guide/License) | The text's license allows it (CC BY-SA 4.0, 3.0 before October 2024; most images are not free). The site's access rules are not clear: **ask first** | See below |
| The person's own files | Yes | Text, PDF, EPUB, PNG or JPEG |
| GameFAQs and other sites | Not fetched. Their guides belong to their authors and we have no permission | When there is no open guide, a code to scan opens a search on the phone |
| [Wikibooks](https://en.wikibooks.org/wiki/Category:Subject:Strategy_guides/all_books) | Yes: CC BY-SA 4.0, through its API under Wikimedia's [robot policy](https://wikitech.wikimedia.org/wiki/Robot_policy) | About 170 game guides, so most games have none |

### StrategyWiki's rules, looked at 2026-12-24

- [robots.txt](https://strategywiki.org/robots.txt) asks every crawler to stay out of `/w/`, which holds the API,
  and shuts some AI crawlers out altogether.
- The ordinary `/wiki/` pages answer a program with a browser check (403), which we don't try to pass. The API answers.
- The [bot rules](https://strategywiki.org/wiki/StrategyWiki:Guide/Bots) say one request in ten seconds, no bulk
  downloading, dumps on request. They are written for bots that edit, which need an approved account.

A person fetching one guide is not a crawler, but that is our reading, not theirs. `get.py` and `index.py` are
written to the bot rules (10 s between requests, up to 50 pages a request) and have **not** been run against the site.

**Which guide** is decided on the handheld, with the scraper's reading of a file
name, from two lists of titles: Wikibooks' shelf of strategy guides, asked for
when "Download guide" is chosen, and `titles.txt`, the list of StrategyWiki's
guides that `index.py` makes when birdOS is built. The request for the list does
not name the game; a site learns it only when a person picks a title. The same
title comes first, then titles that begin like it. Arcade short names
(`sfa3.zip`) are not looked up yet. Wikimedia asks a program to name a contact
in its User-Agent and gives one without a lower request limit, so requests to
Wikibooks, and only those, carry this project's page address (2026-12-26).

The web browser app is not opened from a game: it would load WebKit beside the
paused game.

## Where files go

| | |
| --- | --- |
| Downloaded | `MEDIA/Read/Guides/<system>/<game> (Wikibooks).txt`, or `(StrategyWiki)` |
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

Text with 80 columns, as most hand-written guides have, is shown in 8x16 letters.
Prose without line breaks, as downloaded guides are, uses 12x24 letters. The reader
uses the screen size chosen at build time:

| Screen | 8x16 columns × rows | 12x24 columns × rows |
| --- | ---: | ---: |
| 720x480 | 88 × 28 | 58 × 18 |
| 640x480 | 80 × 28 | 52 × 18 |
| 720x720 | 88 × 43 | 58 × 28 |

The reader takes up to 8 MiB of text and cleans it in the same buffer. It
only makes room for extra spaces when the text contains tabs. A failed
read or a line index that won't fit brings up the file error.

For PDF, EPUB and pictures, the screen keeps the last view while the
reader frees the old page and asks for the next one. Buttons wait in
line while the page drawer works. B takes effect when the reply arrives.
The drawer has one minute per request, including the picture itself.
Opening a document takes two requests, one for the page count and one
for the first page. Together they can take up to two minutes. If a reply
is late or incomplete, the reader closes the drawer and shows the file
or page error.

## For the in-game menu

`guide.h` is the whole contract: `guide_has`, `guide_open`, `guide_find`, each
with the game's full path. Compile `guide.c` with `apps/kit`; its letters,
`guide-font.h`, are made from Spleen by `apps/terminal/font.py`. About 80 KB.

The menu stops looking as soon as it finds a guide. Only the reader gathers
the full list, up to 16 choices. Each search checks for `bird-page` at most
once, and only if it finds a file that needs it.

**In the system build** (`console.sh`) the reader is part of `bird-game-menu`,
and `page.sh` builds `bird-page` from the MuPDF 1.25.6 that `reader.sources`
pins for KOReader (about 5.5 MB, and about two minutes of image build). `get.py`
is in `/usr/share/bird/guide`. Where `bird-page` is missing, no PDF, EPUB or picture is offered.
`BIRD_GUIDE_PAGES=0 tools/system/build.sh ...` leaves it out, if that step ever stops a build.
`bird-page` (PDF, EPUB, pictures; 5.5 to 7.4 MB, needs only the C library) and
`titles.txt` belong there too. Nothing runs or is loaded while the menu is closed.

## Licenses

`guide.c`, `get.py`: GPL-2.0-or-later. `page.c` links
[MuPDF](https://mupdf.com), which is **AGPL-3.0**, so `bird-page` is too. It is
a separate program that talks over a pipe, started only for such a file, so the
menu stays GPL. Letters: [Spleen](https://github.com/fcambus/spleen), BSD-2-Clause.

## Test

`./run-host-tests.sh guide`. The page drawer part needs the computer's MuPDF
(`libmupdf-dev`).

The [ordinary text test](../../kernel/rocknix/tests/test-guide-text-ordinary.py)
checks both font sizes, exact wrapping, UTF-8 columns, sections and search at all
three screen sizes, on the host and with the optional pinned ARM64 guest tools.
The [text picture budget](../../kernel/rocknix/tests/test-guide-text-first-picture-budgets.py)
measures an isolated text render, not document loading, an actual game session
or handheld timing.

## On a handheld

| | Check | Rejects it |
| --- | --- | --- |
| G1 | Menu + Y in an SNES, a PlayStation, a PSP and a DS game with a text guide; flip back and forth twenty times | Over 150 ms to either picture, a lost place, a button reaching the game |
| G2 | Read small and large letters at arm's length | 8x16 too small to follow an 80-column map |
| G3 | Hold Down through a long guide; search a word near its end | Stutter, or a press without an answer |
| G4 | Download a guide over Wi-Fi: time, and the radio afterward | Wi-Fi stays on, or a game that does not resume |
| G5 | A 20 MB PDF: first page, next page, zoom, and the free memory beside a PlayStation game | Over 1 s a page, or the game is killed |
| G6 | Hold Power while reading; switch on | The place or the game's save is lost |
| G7 | Idle power with a guide open | More than the menu's |
