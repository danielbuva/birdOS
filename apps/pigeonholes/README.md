# Pigeonholes

A theme for the menu: a wall of twelve compartments a page on paper white, in the manner of the
Wii's channel menu. It is our own work and takes nothing from Nintendo: no icons, pictures,
sounds, font, code or names of theirs.

State: in the source, **on no unit**. Host runs only.

## Buttons

| On the wall | |
| --- | --- |
| D-pad | Move. Left and right go on to the page beside |
| L1, R1 | A page back or on |
| A | A folder opens. A game, a setting or Sleep, Restart and Shutdown first fill the screen |
| B | Back |

On a compartment that fills the screen, A starts it (or changes the setting), B closes it, and
left and right change a setting. Y, X, Start, Menu and L2+R2 do what they do in the plain menu.

## What it shows

The time and date below a perch with a small bird on it, the battery, a colour and picture for
each part of the menu, a game's picture if the card has one. Search, "Add to" and a game's
emulator and power have their own screens in the same look.

**Not there:** sounds of its own (a theme can't bring a sound program; the menu's own sounds
play), game clips, pictures in rows or behind, accented letters in Spanish and Portuguese.

## Two ways, to measure

| Build flag | Default | Other |
| --- | --- | --- |
| `-DPIGEON_PREVIEW` | 1: A fills the screen, a second A starts | 0: A starts at once, as in our menu |
| `-DPIGEON_ZOOM_MS` | 260: what opens grows | 0: it is simply there |

Nothing moves after a movement has ended. A lit, idle screen wakes once a minute for the clock,
which [the frontend contract](../../docs/FRONTENDS.md) does not ask for; dimmed, it never wakes.

## Legal

Not legal advice. What remains:

* **Look and layout.** A grid of rounded tiles that zoom open, on white, with a clock below, is
  recognisably the Wii Menu. The tiles, the perch, the bird, the colours and the icons are ours,
  and there is no pointer, no curved bottom bar and no round corner buttons.
* **Patents.** Nobody has searched Nintendo's patents on this menu.
  [Nintendo's patent marking page](https://www.nintendo.com/us/patents/) is the place to start.
* **Trademarks.** Neither "Wii" nor "channel" is used. "Pigeonhole" is a common word that others
  hold as a mark for other software (for one, a [live question tool](https://help.pigeonholelive.com/hc/en-us/articles/360000299702-Applying-Themes-to-your-Pigeonhole)).

## Files

| | |
| --- | --- |
| [`launcher/pigeonholes/pigeonholes.h`](../../launcher/pigeonholes/pigeonholes.h) | The look and what the D-pad, A and B mean |
| [`tools/pigeonholes/`](../../tools/pigeonholes) | Icons and letters (generator), the font and its license |

```sh
python3 -B tools/look/demo.py pigeonholes /tmp/out  # film the real menu on a computer, invented titles
sh tools/look/build.sh pigeonholes /tmp/pg          # both programs
sh apps/pigeonholes/build.sh FOLDER                 # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY pigeonholes-1.birdapp BUILD_KEY
# the frontend check (docs/FRONTENDS.md), in an emulated handheld:
sh tools/look/build.sh pigeonholes /tmp/pgg -DLOOK_GUEST
```

`-DLOOK_ANIMATE_AFTER_APPS` also holds every movement until applications are ready
([the shared switch](../../docs/FRONTENDS.md#adding-a-look)).
