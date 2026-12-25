# Pigeonholes

A theme for the menu: a wall of twelve compartments a page on paper white, in the manner of the
Wii's channel menu. It is our own work and takes nothing from Nintendo: no icons, pictures,
sounds, font, code or names of theirs.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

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

The time and date below a perch with a small bird on it and the battery. Every compartment is a
little scene of our own: one for each part of the menu, and a world for each kind of game system,
whose colours change from game to game. A game's picture takes the scene's place if the card has
one. The chosen scene plays for 10 seconds after the last press. Search, "Add to" and a game's
emulator and power have their own screens in the same look.

**Not there:** game clips, pictures in rows or behind, accented letters in Spanish and Portuguese.

## Two ways, to measure

| Build flag | Default | Other |
| --- | --- | --- |
| `-DPIGEON_PREVIEW` | 1: A fills the screen, a second A starts | 0: A starts at once, as in our menu |
| `-DPIGEON_ZOOM_MS` | 260: what opens grows | 0: it is simply there |
| `-DPIGEON_SCENE_MS` | 10000: how long the chosen scene plays after a press | 0: still |

Once the scene has stopped nothing moves. A lit, idle screen wakes once a minute for the clock,
which [the frontend contract](../../docs/FRONTENDS.md) does not ask for; dimmed, it never wakes.

Back from a game its compartment is still open, so one A plays it again. For the same reason the
contract check's "one press repeats it" holds for games but not for Sleep, which opens first.

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 326 KB (xmbird 302 KB). Ours is 220 KB plus a 388 KB wallpaper that a theme start leaves out, so about 280 KB less to load (estimate, never measured) |
| Memory | Two screens' worth of buffers, 2.7 MB, and the letters |
| A playing scene | 30 frames a second of one compartment, or of most of the screen when it is open. **Processor time and battery not measured** |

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
| [`tools/pigeonholes/`](../../tools/pigeonholes) | Icons, letters and sine table (generator), the font and its license, the film's tour |
| [`launcher/pigeonholes/scenes.h`](../../launcher/pigeonholes/scenes.h) | The scenes, drawn from plain shapes |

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

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
