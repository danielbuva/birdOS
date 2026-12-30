# xmbird

A theme for the menu: a row of categories crosses a column of items over a slow wave, in the
manner of the menu of the PS3 and PSP. It is our own work and takes nothing from Sony: no icons,
sounds, font, wave code, pictures or names of theirs.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

## Buttons

| At the top | |
| --- | --- |
| Left, Right | The category. Each remembers its row |
| Up, Down | The item |
| A | Open |

Inside a folder, Left and B go back and the folder stands at the left as small icons. On a
setting Left and Right change the value. Y, X, Start, Menu, L1, R1, L2 and R2 do what they do
in the plain menu. The categories are the person's [Home tiles](../../docs/MENU.md#tiles).

The columns stand in the PS3's order (its manual and
[Wikipedia](https://en.wikipedia.org/wiki/XrossMediaBar): Users, Settings, Photo, Music, Video, TV,
Game, Network, then online ones): Quit, Settings, Read, Listen, Watch, Create, Play, then
Favorites, Collections, Recent and Tools. Quit holds what the PS3 keeps under Users, Read is its
Photo and Tools its Network. A system or game on Home stands beside Play, as does the column of
games or consoles of the [Home style](../../docs/MENU.md#home-style). Once the person moves
something on Home, the columns follow their order instead. Taking a tile off or adding one is not
moving.

## What it shows

One color for each month, darker at night, the date and the Clock app's time and zone, the
battery, the setting's value at the right, a game's picture at the lower right. Search, "Add
to" and a game's emulator and power have their own screens in the same look.

**Not there yet:** game clips,
pictures in rows or behind, the colors of the in-game menu (a `look` file), accented letters in
Spanish and Portuguese (those words use the plain menu's letters).

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 307 KB. Ours is 220 KB plus a 388 KB wallpaper that a theme start leaves out, so about 300 KB less to load: about 13 ms sooner (estimate, never measured) |
| One whole frame | 7.2 million instructions (qemu, host), about 5 ms on an A53 at full clock plus the copy (estimate) |
| One frame of the wave | 5.1 million, 30 a second: about a tenth of one core (estimate). **Battery cost not measured** |
| Memory | About 2 MB more than the plain menu (two screens' worth of buffer and the letters) |

Built with `-DLOOK_ANIMATE_AFTER_APPS` the wave stands still and the clock's zone stays unread until applications
are ready. Both ways are to be measured; the owner decides. xmbird is a [look](../../docs/FRONTENDS.md#adding-a-look).

### On a handheld

No time, battery or memory figure of xmbird is measured on a handheld yet. On a computer (gzip -9 of the early
program, 2026-12-24) it is 302 KB against our menu's 217 KB, and ours also reads a 388 KB wallpaper that xmbird
does not need. So its early archive is about 300 KB smaller, which by the [measured rate](../../docs/BOOT_STAGES.md#the-initramfs)
would start it about 13 ms sooner (estimate, not counting what drawing costs).

**Start times** (A or B, no hands, the card untouched): [`tools/look/trial.py`](../../tools/look/trial.py) starts our
menu, xmbird and xmbird with the wave after applications ready from memory, eight times each in turns, and writes
a table of the medians, memory among them. It needs a build made from the same source as these programs.

```sh
BIRDJUMP_KO=... python3 -B tools/look/trial.py BOOT PAYLOAD OUT xmbird      # without a name: every look
```

**Onto a handheld** as a theme, once a build holds an apps key (`apps.pub` beside the build's key,
[release.sh](../../tools/system/release.sh)):

```sh
sh apps/xmbird/build.sh build/xmbird
python3 -B tools/apps/app.py pack build/xmbird APPS_KEY xmbird-1.birdapp BUILD_KEY
# copy the package to the unit, then on it:
bird-store add PATH/xmbird-1.birdapp                                        # then Settings > Appearance > Layout
```

Battery: the wave draws for a minute after the last press. Its cost needs an unplugged run by hand.

The wave runs for a minute after the last press and only once the card is there, then the
screen is still and nothing wakes up. [The frontend contract](../../docs/FRONTENDS.md) asks for no
periodic wake-ups while idle: `check.py` sees the wave as such until the minute is over.
`-DXMB_WAVE_MS=0` builds a still one.

## Legal

This is the owner's decision (2026-12-24) and not legal advice. What remains:

* **Look and layout.** The arrangement is recognizably Sony's menu.
* **Patents.** [US7681128](https://patents.google.com/patent/US7681128) is listed as expired.
  [US9678625](https://patents.google.com/patent/US9678625), folder icons that preview their
  contents, is listed as active: xmbird has no such effect and should not get one. The rest of
  Sony's patents on this menu have not been searched.
* **Name.** XMB is a [US trademark](https://trademark.justia.com/766/09/xmb-76609277.html) for menu
  software. "xmbird" contains it.

## Files

| | |
| --- | --- |
| [`launcher/xmbird/xmbird.h`](../../launcher/xmbird/xmbird.h) | The look and what Left, Right and B mean. Everything else is the launcher, built with `-DXMBIRD`. Without it the launcher's programs are byte for byte the same |
| [`tools/xmbird/`](../../tools/xmbird) | Icons, letters and time zones (generators), the build, and the film |

```sh
python3 -B tools/look/demo.py xmbird /tmp/out       # film the real menu on a computer, invented titles
sh tools/xmbird/build.sh /tmp/xm                    # both programs
sh apps/xmbird/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY xmbird-1.birdapp BUILD_KEY
# the frontend check (docs/FRONTENDS.md), in an emulated handheld:
sh tools/xmbird/build.sh /tmp/xmg -DLOOK_GUEST -DXMB_WAVE_MS=1000U
tools/frontend/check.py KERNEL MODULES /tmp/xmg/bird-launcher-early /tmp/xmg/bird-launcher OUT daaa=10 rrrrrrrra=22 rrrrrrrrdda=11
```

A theme's early program needs a signature of a key of the build, so a release of it is made
where that key is.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
