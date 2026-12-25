# bladebird

A theme for the menu in the manner of the first Xbox 360 dashboard: each of Home's categories is a
blade whose tab stands at a side of the screen and sweeps across, and lists open on a silver sheet.
It is our own work and takes nothing from Microsoft: no icons, sounds, font, pictures, logos or
names of theirs.

State: in the source, **on no unit**. Host runs and the emulated handheld only. The owner has seen a film.

## Buttons

| At the top | |
| --- | --- |
| Left, Right | The blade. Each remembers its row |
| Up, Down | The item |
| A | Open |

Inside a folder Left and B go back. On a setting Left and Right change the value. Y, X, Start,
Menu, L1, R1, L2 and R2 do what they do in the plain menu.

## Matched against the original

Read off a capture of dashboard 2.0.1888 (2005), in a browser: a blade crosses the screen in about
7 frames of 30 a second, the page under it is blank until it has landed and then fades in, the
edges of the blades bow in, and the capture's screen holds still between presses. Ours: sweep
233 ms, fade 200 ms, lists slide in as a silver sheet in 200 ms. No film of the two side by side.

Different on purpose: nine blades instead of four, so blades far from the open one are slivers;
the right half of a short menu shows the lit row; a long lit name takes two small lines instead
of running by.

**Not there:** game clips, the in-game menu's colours (a `look` file), accented letters in the smooth font
(Spanish and Portuguese use the plain menu's letters, and their tabs have no names).

## The two ways to start

Nothing moves unless a button was pressed, so an idle screen never wakes and nothing animates while
the handheld starts. To measure what a sweep costs while applications are getting ready, build
with `-DLOOK_ANIMATE_AFTER_APPS`: until they are ready every press cuts straight to its end.

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 311 KB, no wallpaper. Ours is 220 KB plus a 388 KB wallpaper a theme start leaves out (xmbird's measure), so about 300 KB less to load: about 13 ms sooner (estimate) |
| A press that moves the lit row | 2.7 million x86 instructions (host): the kept picture is copied and the words drawn |
| A whole new frame | 6.7 million x86 instructions (host), about what each frame of a sweep costs. On an A53 perhaps 5 ms plus the copy (estimate, never measured) |
| Memory | About 3 MB more than the plain menu (two screens of pixels, the pattern, the letters) |
| Battery at rest | No timer of its own |

**Owed on a handheld:** time to a usable menu and to ready games, both builds; frames per sweep and
tearing; the look on the real screen.

## Legal

This is the owner's decision (2026-12-24) and not legal advice. What remains:

* **Look and layout.** The arrangement, motion and colours are recognisably Microsoft's dashboard,
  as was asked for. Copyright in the look, or trade dress, could be claimed.
* **Patents.** Not searched properly. Microsoft filed on the console's interface around 2005, for
  example [US20060205517](https://patents.google.com/patent/US20060205517A1/en) (its status was not
  read). Design patents on the screens were not searched.
* **Name.** "bladebird" uses no mark we know of; Xbox is not used anywhere in the theme. No
  trademark register was searched properly.

## Files

| | |
| --- | --- |
| [`launcher/bladebird/`](../../launcher/bladebird) | The [look](../../docs/FRONTENDS.md#adding-a-look). Everything else is the launcher. Its letters, icons and time zones are [xmbird's](../xmbird/README.md) generated tables |
| [`tools/bladebird/tour.txt`](../../tools/bladebird/tour.txt) | The film's buttons |

```sh
sh tools/look/build.sh bladebird /tmp/out               # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py bladebird /tmp/out        # film the real menu, invented titles
sh apps/bladebird/build.sh FOLDER                       # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY bladebird-1.birdapp BUILD_KEY
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
