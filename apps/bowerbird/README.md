# Bowerbird

The menu as an early-1990s desktop: a teal ground with the nine roots as pixel icons, platinum windows that open
from their icon in stepped outlines, a menu bar with the path, battery and clock, and our button hints along the
bottom. The bowerbird is the bird that collects things and sets them out.

It opens on your games: the desktop's icons are their covers (Settings > Appearance > Home brings the places back). Covers are read one at a time, when no button waits.

The idea comes from [Linux Retroism](https://github.com/diinki/linux-retroism) (MIT). **No code, icon or picture of
theirs is used**, nor its Tux and rainbow logo or its wallpapers. The icons and the bird are our own drawings
(`tools/bowerbird/icons.py`); the letters are the launcher's own.

State: in the source, **on no unit, in no build**. Host runs and the emulated handheld only.

## What it does

It is the plain menu drawn another way: tree, lists, settings, search, "Add to", a game's emulator and power,
pictures and languages with accents are all the launcher's.

| Button | Here |
| --- | --- |
| D-pad on the desktop | Left and right go round the icons, up and down go round a column |
| A | Opens: the window is there at once, and outlines run out to it from the icon |
| B | Closes: the page underneath is there at once, and outlines run back to the icon |
| The rest | As in the plain menu |

A game's picture stands at the right of its list. "Behind" and "In rows" (Settings > Appearance > Pictures) are not
drawn their own way, and its menu sounds are at the end of this page.

## Outlines

Six steps of 22 ms, drawn over the finished page, so no press waits for them; any change takes them off at once.
To compare on a handheld (2026-12-24: build both, decide afterward):

| Build | Outlines run |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DBW_STEP_MS=0` | Never |

Both variants build. They differ only between the card opening and applications ready, for someone who presses A
or B in that time. **Which of them costs what is not measured**: it needs a handheld.

## Cost

Host measurements of 2026-12-24, gzip -9. **No time was measured on a handheld.**

| Early program | Loaded at a start |
| --- | ---: |
| Our menu | 217 KB and a 388 KB wallpaper |
| Birdtext | 226 KB, no wallpaper |
| **Bowerbird** | **258 KB**, no wallpaper |

By the 4.2 ms per 100 KB in [Frontends](../../docs/FRONTENDS.md#size-is-the-start-time) that is about 15 ms
sooner than our menu (estimate).

The screen is composed 16 lines at a time in a 46 KB buffer, and only the bands whose contents changed are
composed and written. Of 30 bands (filmed on a computer): a press left or right on the desktop writes 6, up or
down 13, the next row of a list 7 to 9, a new window all 30. At rest nothing wakes up.

## Files

| | |
| --- | --- |
| [`launcher/bowerbird/`](../../launcher/bowerbird) | The look and its generated icons. The clock's time zones are xmbird's |
| `tools/bowerbird/` | `icons.py`, the film's tour and card, and the variant for the joint handheld trial |
| `apps/bowerbird/` | The package, and `look`, the same colors for the in-game menu and our app screens |

```sh
python3 -B tools/bowerbird/icons.py /tmp/sheet.png     # after changing an icon (needs Pillow)
python3 -B tools/look/demo.py bowerbird /tmp/out       # film the real menu on a computer, invented titles
sh apps/bowerbird/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY bowerbird-1.birdapp BUILD_KEY
sh tools/look/build.sh bowerbird /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
