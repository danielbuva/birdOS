# Familiar

A theme for the menu laid out like the system the handheld is sold with, for someone who comes
from it: a row of four pictures on the main page, the systems as cards, long rows in a list with
the box art at the right, and the button hints along the bottom. It is our own work and holds
nothing of the maker's: no pictures, sounds, code, font, logo or name of theirs.

State: in the source, **on no unit**. Built and filmed on a computer only. The emulated-handheld
check (`tools/frontend/check.py`) has not been run. No time, battery or memory figure is measured
on a handheld. It is a [look](../../docs/FRONTENDS.md#adding-a-look).

```sh
sh tools/look/build.sh familiar /tmp/familiar       # both programs
python3 -B tools/familiar/demo.py /tmp/film         # film the real menu, invented titles and art
python3 -B tools/familiar/generate-assets.py        # pictures and letters; --sheet shows them
```

## What is followed, and how sure

| Screen | Followed from |
| --- | --- |
| Main page: clock in the middle, the chosen name under it, four pictures, a blue bar under one, three hints | Photos of the stock system (Retro Game Corps) |
| Systems: two rows of four cards with a short name, orange when chosen, page count | A screenshot of it (DROIX's RG35XX H review) |
| Lists: rows 40 pixels high, the bar shortened beside the box art, folder and heart marks, edge bar | **The sizes of the pictures in community theme packs only.** No screenshot of a list was seen |
| Search, "Add to", a game's emulator and power | Our own, in the same manner |
| Motion | None seen or verified. It moves at once, as a press should |

## Changed from the original

* The main page holds our roots, more than four, so dots show which four are in sight.
* B is shown only where it goes somewhere.
* The battery has its percentage beside it.
* The systems page names the chosen system in full at the top left.
* The time shows only once the Clock app's zone is read, so it is never a wrong one.

Not there: the colours of the in-game menu (a `look` file), the maker's colour
choices and wallpapers, accented letters in the smooth font (those words use the plain menu's).

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 308 KB (host). About as xmbird's |
| Whole main page | 3.5 million instructions (x86, callgrind) |
| Moving the lit row of a list | 0.5 million instructions, the rows and the hints only |
| At rest | One wake a minute while the screen is lit, for the clock |

For the handheld trial ([`tools/look/trial.py`](../../tools/look/trial.py)):

| Build switch | Default | The other way |
| --- | --- | --- |
| `FAMILIAR_SLIDE_MS` | 0: the bar under the pictures jumps | 100: it slides there (arm `slide`) |
| `FAMILIAR_MINUTE_CLOCK` | 1: the clock stays right | 0: no wake, the time changes with a press |
| `FAMILIAR_ALWAYS_FULL` | 0: a list draws what changed | 1: the whole page on every press |

## Legal

Not legal advice. The risks that are left:

* **Look and layout.** The arrangement is meant to be recognised as Anbernic's. Their name is on
  nothing in the theme and it should not be advertised as theirs.
* **Console drawings.** The cards draw simple shapes that resemble Nintendo, Sega and Sony
  hardware (a twin-grip pad, four coloured face buttons). No logos. The short names (GBA, FC,
  SFC, MD, PS) name the systems whose games are listed; several are trademarks.
* **Reference.** Photos, a screenshot and theme packs were looked at. None of it is in the
  repository.

Letters: M PLUS 1p (SIL Open Font License, [tools/xmbird/MPLUS1p-OFL.txt](../../tools/xmbird/MPLUS1p-OFL.txt)).

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
