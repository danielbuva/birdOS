# Lorikeet

A theme for the menu as a clean list with one strong colour for each console, the game's box art beside it and a page
of details. It is named for a small parrot of many colours.

State: in the source, **on no unit**. Host runs and the emulated handheld (`tools/frontend/check.py`, all pass).

**Credit:** the idea comes from [Sleipnir](https://github.com/y-muller/retromega-sleipnir) by y-muller, after Retro Mega
by David Fumberger (CC BY-NC-SA 4.0). No file, colour table, code or artwork of theirs is here: the drawing, the colours
and the layout are our own.

## What it shows

| Screen | What is there |
| --- | --- |
| Home and pages | The list on the colour of the root the chosen row belongs to |
| Consoles | The screen takes the chosen console's colour, with its short name large beside the list |
| Games, Recent, Favorites, collections | The list, the box art and under it year, maker, genre and players. In a mixed list the colour follows each game's console |
| A game's page | **Right** on a game: large art, the whole name, console, year, developer, publisher, genre, players. Up and Down go to the next game, **B** or **Left** close it, **A** plays |
| Settings, search, "Add to", emulator and power | The same list and colours |

Art and facts are the [scraper](../../docs/SCRAPER.md)'s. A game without them shows its console's short name, so the
theme is whole without the scraper. In lists of games Left and Right open and close the page instead of repeating Up and
Down; everywhere else every button does what it does in the plain menu.

**Readable on every colour:** the ink is white on deep colours and near black on bright ones. The test holds every
console's and root's colour to a contrast of at least 4.5 to 1 with the ink drawn on it. Rows that can't be used are
fainter.

**Words:** "INFO" in the hint and the facts from the scraper are in English in every language.

## Movement

| What | How long | When |
| --- | --- | --- |
| A new place or colour is uncovered from the side it comes from | 112 ms | Entering and leaving, and each move between consoles |
| The highlight glides one row | 80 ms | A list that does not scroll |

A press is drawn at once: the first step is on screen before the movement goes on, and a second press finishes it.
At rest nothing wakes the processor. A list being scrolled reads no art; it is read 120 ms after the highlight rests.

Two builds differ in when movement starts, for measuring on a handheld: the one above moves once the card is open,
`-DLOOK_ANIMATE_AFTER_APPS` only once applications are ready. Until then each press cuts. The first also reads art in
that stretch if someone rests on a game. **Neither has been timed on a handheld.**

## Cost

Host measurements of 2026-12-24, gzip -9. Times are estimates, and drawing was not counted.

| Early program | Loaded at a start | Against our menu (4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| **Lorikeet** | **254 KB**, no wallpaper | about 15 ms sooner |
| Lorikeet, after apps | 254 KB, 0.2 KB more | the same |

The screen is composed in a canvas of 1.4 MB and only the parts that changed are copied. A movement between screens
composes once and copies one screen in all, the same as a cut. A step of the gliding highlight copies the two rows it
touches.

## Files

| | |
| --- | --- |
| [`launcher/lorikeet/`](../../launcher/lorikeet) | The look. `colours.h` holds the colour and short name of each console |
| `tools/lorikeet/` | The film's tour, its card with invented games, art and facts, and the letters: Barlow Condensed, SIL Open Font License |
| `apps/lorikeet/` | The package, and `look`, the colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py lorikeet /tmp/out        # film the real menu on a computer, invented titles
python3 -B tools/lorikeet/generate-assets.py           # the letters, after a change (needs Pillow)
sh apps/lorikeet/build.sh FOLDER                       # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY lorikeet-1.birdapp BUILD_KEY
sh tools/look/build.sh lorikeet /tmp/g -DLOOK_GUEST    # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
