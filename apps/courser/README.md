# Courser

A theme for the menu as a subway map. Each of Home's roots is a line. Home is the map of all of
them; on a line, its rows are stops on a track, and the marker rides from stop to stop. The name is
a bird that runs rather than flies. The map, the lines, the signs and the sounds are our own: no
city's map, logo or typeface is copied. The letters are [Overpass](https://overpassfont.org/) (SIL
Open Font License).

State: in the source, **on no unit**. Host runs and the emulated handheld only. Not meant for build 20.

## Home

Each console is a line of the map ([Home style](../../docs/MENU.md#home-style)), in
its own color and stripe with a letter on a pointed badge, and A rides it to its games. Play,
Settings and the other roots are lines too, on the pages after the consoles. Settings > Appearance >
Home changes it: Games gives a station for each game, Everything the nine roots.

## Buttons

| On the map (Home) | |
| --- | --- |
| D-pad | The station in that direction, round at the edges |
| A | Ride that line |

| On a line | |
| --- | --- |
| Up, Down | The stop before or after |
| L1, R1, L2, R2 | What they do in the plain menu: a page of stops, the next first letter |
| Left, Right | Change to the line beside, on the stop last used there. The hints show which two |
| A | Open the stop. A folder is an interchange: the track branches |
| B | Back along the way you came, to the map at last |

On a setting Left and Right change the value. Y, X, Start, Menu and Select do what they do in the
plain menu.

## Telling the lines apart

Color is never the only sign. Each line has a number (Favorites is F, Collections is C), a badge
shape (odd numbers round, even square, letters pointed) and its own stripe inside the track: solid,
a light core, dashes, dots, two rails, ties, a dark core, blocks, hollow, beads or slants. The line
shown on the map is also wider and on top, and its station's sign is black. A stop's shape says what
it is: a dot for a game, a ring for an interchange, a square for a setting. A favorite carries the F
badge, being a stop of that line too.

## How a frame is drawn

The screen is built in one of two pages in memory, a band at a time: a stop, the small map, the
panel. A band that hasn't changed is left or copied, not drawn, and only changed bands reach the
screen, so a step down a list of 300 draws two stops and the panel. The map with no line picked out
is drawn once and kept. A frame of a glide only copies.

| AArch64 instructions for one press, glide included (qemu, built with clang, one run each) | |
| --- | --- |
| Down a list of 300, the marker rides | 1.3 million |
| Down a list of 300, the list moves one stop | 3.7 million |
| Station to station on the map | 3.4 million |
| Change line (a slide across) | 6.6 million |

Estimates, never measured on the handheld: a few milliseconds of processor time a press, inside the
16.7 ms between two refreshes. Three buffers of the body and the signs take about 3.5 MB of memory.

## The two ways to start

Nothing moves unless a button was pressed, and nothing wakes while the menu is still. Built as it
is, a press glides for up to 0.17 s from the start. Built with `-DLOOK_ANIMATE_AFTER_APPS`, until
applications are ready a press cuts straight to its end (and the menu looks every 0.1 s whether they
are, for at most 10 s). The program differs by under 200 bytes packed (host). With no press the two
do the same drawing.

The early program is 311 KB with gzip -9 and needs no wallpaper, against about 577 KB for our menu
and its wallpaper: about 11 ms sooner to load (estimate, 4.2 ms per 100 KB).

**Owed on a handheld:** time to a usable menu and to ready games in both builds (the joint trial,
[`tools/look/trial.py`](../../tools/look/trial.py), also has a variant without any glide), tearing
during a glide, the sounds, and the colors and small letters on the real screen.

**Not there:** game clips and the in-game menu's colors (a `look` file). Russian, Japanese, Korean
and Chinese use the plain menu's letters. Those need the card, so they were not filmed here.

## Files

| | |
| --- | --- |
| [`launcher/courser/`](../../launcher/courser) | The [look](../../docs/FRONTENDS.md#adding-a-look). Everything else is the launcher |
| [`tools/courser/`](../../tools/courser) | The letters' generator, the film's card and buttons, the trial's variant |
| [`test-courser.sh`](../../kernel/rocknix/tests/test-courser.sh) | Both builds, the tour, and that partial redraws equal whole ones in every frame |

```sh
sh tools/look/build.sh courser /tmp/out             # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py courser /tmp/out      # film the real menu, invented titles
sh apps/courser/build.sh FOLDER                     # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY courser-1.birdapp BUILD_KEY
```

Contract check on the emulated handheld (2026-12-24, passed): `tools/frontend/check.py ... adaaa=10 luaa=22`.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py)
([how](../../docs/FRONTENDS.md#a-looks-sounds)): a ticking stop, two door notes and, on a change of
line, a train drawing out. They play only with menu sounds on, and none has been heard on a unit.
