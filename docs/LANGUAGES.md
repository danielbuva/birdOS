# Languages

Host-tested, on no unit ([M5](HANDHELD_CHECKS.md)). dani, 2026-12-24: the whole system can follow a language, a
card holds only the chosen ones, and more can be fetched later.

**Manage > System > Language.** The menu changes with the press. Names of games, folders and installed apps stay as
they are.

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
- **A missing or damaged file** leaves English. A press on Language passes over it.
- **After an update** an older file still works: the menu finds each text by a key made of its place and its
  English, and the screens find theirs by the English. A text that changed or is new shows in English until the file
  is replaced. No old text can stand beside a new one.

`Bird/state/language` holds the chosen code, such as `es`; absent or all spaces is English. The configurator
fills a fixed-size file in the image, so trailing spaces don't count.

**Use in games** (the row under Language, on by default): a game whose console has a language setting of its own
follows. `Bird/state/game-language` holds `off` when it is switched off and is absent when on. Which systems
follow is the emulator side's job.

## More languages

**Manage > System > More languages** is a screen of the [app store](APPS.md) (`bird-store languages`): the released
languages, each on the card or with the size to fetch. A adds one over Wi-Fi, X removes it, and removing the chosen
one leaves English. A file that differs from the published one shows NEW and A replaces it. Without Wi-Fi the screen
says so and that a file can be copied to `Bird/languages`.

A published file is signed with the apps key like a package and checked before it takes its name. To publish:
`tools/apps/app.py language es.birdlang KEY out/es.birdlang` for each, beside the packages that
`app.py catalogue` lists. **The row is off (`later` in menu.tsv) until the store is switched on**; it then needs
`open	app:languages`.

## Adding a text

- **A menu row or a word of the menu:** a line in every file of [launcher/menu-text](../launcher/menu-text), or the
  generator refuses. It checks that each one fits. New Chinese, Japanese, Korean or Russian characters:
  `python3 tools/menu-glyphs.py FONT.ttf` ([licence](../LICENSING.md)).
- **A screen or an app:** write English. The [app kit](../apps/kit) translates every text it is given. A format goes
  through `kit_word("%u FILES")`. Translations are lines in `launcher/screen-text/<code>.tsv`; a missing one shows
  English. Names, units and codes that are the same everywhere are listed in `launcher/screen-text/same.txt`.

## Before a release

`python3 tools/words.py` names what each language still lacks and what would be cut off on a screen's help line. It
reads the English out of the files listed in it, so a new app is one line there. `python3 tools/words.py --sheets
FOLDER` writes one CSV for each language, for somebody who reads it and has never seen birdOS: where the text shows,
the English, ours, and a column for a better wording.

## Adding a language

Its `.tsv` files, a line for it under `language` in `menu.tsv`, and any new letter in `ACCENTED` and in the
launcher's font. **A language stays hidden until somebody who reads it has checked it** (dani): without a line in
`menu.tsv` its texts are checked like the others and no card gets a file. Spanish and Brazilian Portuguese are
released; no native speaker has read them. French, German, Italian, Russian, Chinese (simplified), Japanese and
Korean wait for a reader.

Russian letters are five by seven like ours. Chinese, Japanese and Korean are 12 by 12, drawn at two screen dots
each, and take two letter cells, so a row holds nine. For a reader to judge: the wide characters stand apart, the
name down the side lies on its side like the Latin ones, and Japanese uses the Chinese shapes of shared characters.

## In games

Where a console had a language of its own, a game that starts in it starts in the menu's. On `main` for build 20,
compiled and checked on a computer, on no unit.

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

- The More languages row is off until the app store is switched on.
- Screen and app translations for the seven hidden languages. Spanish and Brazilian Portuguese have them, unread.
- Texts a program puts together before drawing them (messages about a game that didn't start, the button test's live
  lines, a few menu status lines) stay English.
- Python apps, and the messages of the start and of rescue.
