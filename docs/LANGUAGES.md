# Languages

Host-tested, and in build 20 and later. The check on a handheld is still owed (M5). Decided 2026-12-24: the whole system can follow a language, a
card holds only the chosen ones, and more can be fetched later.

**Settings > System > Language.** Left and right go through the languages the card has, and the menu changes with the
press. A opens [the screen](#the-language-screen) where one is chosen, added or removed. Names of games, folders and
installed apps stay as they are.

## One file for a language

`Bird/languages/<code>.birdlang` on the games drive. English is in the programs and has no file. A card holds what
was chosen for it; nothing of another language is in SYSTEM.

| Part | What |
| --- | --- |
| `BIRDLANG`, three lengths (4 bytes each, little-endian) | |
| The menu | A count, that many keys in rising order, their texts, then glyphs for letters the menu's font lacks |
| Screens and apps | Lines of English, a tab, the translation, then a 0 |
| Their glyphs | Rows as in [glyphs.txt](../launcher/menu-text/glyphs.txt), then a 0 |

The menu reads only the front part. `python3 generate-launcher-menu.py --languages FOLDER` writes the released
languages' files.

- **English costs nothing.** The menu after a game knows the language from the menu before it: in English it reads
  nothing, in another language one small file before its first picture.
- **A cold start draws its first picture in English**, because the card can't be read yet, and changes when it is
  there (about 0.3 s later on A, estimate).
- **A missing or damaged file** leaves English. Left and right on Language pass over it. A single text that is longer
  than its place allows stays English too.
- **An update brings the card's languages** [with it](ONE_BUILD_UPDATE.md#looks-and-languages-that-come-along). Without that
  an older file still works: the menu finds each text by a key made of its place and its
  English, and the screens find theirs by the English. A text that changed or is new shows in English until the file
  is replaced. No old text can stand beside a new one.

The generator sorts the screen and app texts by the English key. A screen
can then find a line by binary search in the file it already holds in memory.
It checks the order while reading and uses a linear search for older files
in any other order. The file format and the menu's own table stay the same.

`Bird/state/language` holds the chosen code, such as `es`; absent or all spaces is English. The configurator
fills a fixed-size file in the image, so trailing spaces don't count.

**Settings > Games > Game language** (on by default): a game whose console has a language setting of its own
follows. `Bird/state/game-language` holds `off` when it is switched off and is absent when on. Which systems
follow is the emulator side's job.

## AC1: avoiding the menu portion in native apps

**Guest and host experiment, rejected for now (2027-01-01).** Native apps
only consume the screen and screen-glyph portions. A candidate read the
existing header and these two portions using positioned reads, then called
the same parser on the compact in-memory file. On all nine generated
languages, every word and glyph matched; a generated older unordered
file and retained previous-language pointers also matched. The candidate
omitted 9,114–18,101 explicit read/allocation bytes (depending on language).
A matched static ARM64 first-word fixture recorded 2,203 fewer guest
dispatches per non-English language and 736 fewer on the English path
with no language file. Output matched and fixture ELF size fell from
662,504 to 660,384 bytes. This is not a physical card-read or timing claim.

The existing independent V4 memory lane did not clear its ceilings:
14 suites passed and 12 failed despite matching frame hashes at the
reported failures. Three restored baseline suites repeated on the same
tools and fixtures, all passed:

| First picture | Original peak KiB | Candidate peak KiB |
| --- | ---: | ---: |
| Clock 720x480 | 2004 | 2008 |
| Files 720x480 | 1976 | 2024 |
| Games 640x480 | 1740 | 1744 |

The nine native positive suites passed. The broader user/redraw runs were
stopped once the memory gate had already rejected the candidate; no claim
of full passes. The candidate was removed without changing any threshold,
shared language format, parser or installed files. Avoid assuming fewer
explicit bytes means lower process peak RSS; a subsequent approach needs
matched non-increasing memory and dispatches across all three shapes.

## The Language screen

Decided 2026-12-24: a language is not an app, so it is downloaded from the setting itself. Nothing of the screen
depends on the app store or names it. (It is built into the store's program, `bird-store languages`, for the Wi-Fi
and download code.)

It lists English and the released languages: in use, on the card, or the size to fetch. A chooses one, and fetches
it first where the card lacks it; the menu comes back in that language. X removes one, and removing the chosen one
leaves English. A file that differs from the published one shows NEW and A replaces it. Where there is nothing to
fetch, the screen says that a file can be copied to `Bird/languages`.

**Where downloads come from.** As for [updates over Wi-Fi](ONE_BUILD_UPDATE.md#over-wi-fi): only a release build
names a place (`update/newest`), and the list is the file `languages` beside it. The list names each file's size,
hash and address, and is signed with the key the build's updates are signed with (`update/trust.pubs`), not the apps
key. A development build asks nowhere.

**To publish**, nothing by hand beyond the release itself: with release keys `tools/system/release.sh` writes
`OUT/languages` and each language's `OUT/<code>.birdlang`. They go into the same GitHub release as the update file
and `newest`, and the release page's workflow puts the list beside `newest`. **Until a release is published that
way, no handheld can download a language**; choosing and removing work from the card alone.

## Adding a text

- **A menu row or a word of the menu:** a line in every file of [launcher/menu-text](../launcher/menu-text), or the
  generator refuses. It checks that each one fits. New Chinese, Japanese, Korean or Russian characters:
  `python3 tools/menu-glyphs.py FONT.ttf` ([license](../LICENSING.md)).
- **A screen or an app:** write English. The [app kit](../apps/kit) translates every text it is given. A format goes
  through `kit_word("%u FILES")`. A program that fills a page of the menu translates its own words the same way, and
  `launcher/screen-text/pages.txt` lists them: each needs a line in every language, with letters the menu's font has. Translations are lines in `launcher/screen-text/<code>.tsv`; a missing one shows
  English. Names, units and codes that are the same everywhere are listed in `launcher/screen-text/same.txt`.

## Before a release

`python3 tools/words.py` names what each language still lacks and what would be cut off on a screen's help line. It
reads the English out of the files listed in it, so a new app is one line there. `python3 tools/words.py --sheets
FOLDER` writes one CSV for each language, for somebody who reads it and has never seen birdOS: where the text shows,
the English, ours, and a column for a better wording.

## Adding a language

Its `.tsv` files, a line for it under `language` in `menu.tsv`, and any new letter in `ACCENTED` and in the
launcher's font. Without a line in
`menu.tsv` its texts are checked like the others and no card gets a file. **One that nobody who reads it has checked
is marked so** (2026-12-26): French, German, Italian, Russian, Chinese (simplified), Japanese and Korean say
`NOT CHECKED BY A NATIVE SPEAKER YET` under the menu's row. The Language screen also marks these languages. Spanish and Brazilian Portuguese carry
no mark, though no native speaker has read them either. The names of the four that don't use our letters are written
in English, because a language's glyphs are only there once it is in use. The Language screen shows their own name
beside it as well, as a small picture built into that program (`tools/language-names.py`), so nothing is loaded and
the start reads nothing.

Russian letters are five by seven like ours. Chinese, Japanese and Korean are 12 by 12, drawn at two screen dots
each, and take two letter cells, so a row holds nine. For a reader to judge: the wide characters stand apart, the
name down the side lies on its side like the Latin ones, and Japanese uses the Chinese shapes of shared characters.
A wrapped line may break between any two Chinese or Japanese characters, though not before a comma or full stop.
Korean breaks at spaces.

The line under the list has no room above a capital for its dots or accent, so a word there is chosen or spelled
without: German says ZURUECK. `test-setting-values.py` checks that word against the screens' and that each setting
says its value in every language.

## In games

Where a console had a language of its own, a game that starts in it starts in the menu's. In build 20 and later,
checked on a computer and not yet on a handheld.

| Console | Languages | A choice that stays |
| --- | --- | --- |
| PSP | All of the menu's | A game or program language changed in PPSSPP |
| DS | Spanish, French, German, Italian | A language picked in DraStic |
| Dreamcast | Spanish, French, German, Italian | Any value but Auto of the core's language option |
| RetroArch's messages and menu | Those four and Brazilian Portuguese | A language saved in RetroArch |

Each program reads the first word of `state/language` itself as a game starts. In English there is none, which costs one
open. With a language set it reads `state/game-language` too: `off` starts every game as if no language were set, and
RetroArch's menu with it. Where the console lacks the language, games start in English as before. Saves and regions are not touched, and
a saved position keeps the language it was made in.

## Not yet

- No release is published, so there is nothing to download yet.
- The seven marked languages' screens have not been looked at on a screen or by a reader.
- Texts a program puts together before drawing them (messages about a game that didn't start, the button test's live
  lines, a few menu status lines) stay English.
- Python apps, and the messages of the start and of rescue.
