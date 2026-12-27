# Amber

A look for the menu in the manner of the stock theme of MustardOS (release 2606, "Andromeda"):
Home is a grid of rounded tiles over a slowly turning disk of dust, the lists are plain with an
amber lit row, and round amber buttons say what each button does.

State: in the source, **on no unit**. Built and filmed on a computer, and it passes the
emulated-handheld check (`tools/frontend/check.py`). It is not for build 20.

It is a [look](../../docs/FRONTENDS.md#adding-a-look): `-DBIRD_LOOK='"amber/look.h"'`.

```sh
sh tools/look/build.sh amber /tmp/amber            # both programs
python3 -B tools/amber/demo.py /tmp/film           # the film: one game has box art, one a long name
```

## Buttons

On Home the four directions walk the grid. Select shows Home as a list, as every
other page is, and back; the choice stays after a game and a restart. Everywhere
else every button does what it does in the plain menu.

## What is theirs and what is ours

Read on 2026-12-24: the license files of [MustardOS/internal](https://github.com/MustardOS/internal)
(which holds the stock theme, `share/theme/MustardOS`), [MustardOS/frontend](https://github.com/MustardOS/frontend)
and [MustardOS/theme](https://github.com/MustardOS/theme) are all GPL version 3. The theme's own
`credits.txt` names Bitter Bizarro (theme), LMarcoMiranda (boot logo), Line Icons (icons), AntiKk
(overlays), Aedilic (sounds) and a wallpaper film from Pixabay. Those terms differ from the
repository's, and Pixabay's don't let a file be passed on by itself.

So **no file of theirs is in birdOS.** Taken from their theme are only its numbers: colors
(its `muOS` color set), places, sizes, and from their frontend the push of a lit row
(4 pixels, 80 ms out, 130 ms back) and the walking long name (after 2 s, 60 pixels a second).

| Part | From |
| --- | --- |
| Code | Ours, GPL-2.0-or-later |
| Icons, wallpaper | Ours, drawn by [`tools/amber/generate-assets.py`](../../tools/amber/generate-assets.py) |
| Letters | Noto Sans SemiBold, their theme's face too, from the Noto project (SIL OFL 1.1, [text](../../tools/amber/NotoSans-OFL.txt)), cut down to Latin-1 |
| Name | Amber. Their name and logo are not used |

Credit in the pack and on the release page: "In the manner of the MustardOS stock theme by
Bitter Bizarro and the MustardOS team."

## Not as theirs

* Their Home has eight fixed tiles. Ours are the person's [Home tiles](../../docs/MENU.md#tiles):
  four across and a centered second row, five across when there are nine.
* Their wallpaper is a film. Ours is a picture of our own with a disk that turns for a minute after
  the last press, then stands still.
* No battery, volume or brightness overlays, no Wi-Fi
  sign in the title bar (the menu doesn't know the state), no section bar over settings pages.
* Add to, Search, and a game's emulator and power are birdOS screens in their colors.

## Ways to compare

| Build switch | Default | The other way |
| --- | --- | --- |
| `AMBER_MOTION` | 1 | 0: nothing turns, pushes or walks |
| `AMBER_FRAME_MS` | 42: 24 frames a second, as their film | 83: 12 a second |
| `AMBER_TURN_MS` | 60000 | how long the disk turns after a press |
| `AMBER_MINUTE_CLOCK` | 1: one wake a minute while the screen is lit | 0: the time only as of the last draw |
| `LOOK_ANIMATE_AFTER_APPS` | the disk turns once the card is open | it waits until applications are ready |

[`trial-variants`](../../tools/amber/trial-variants) puts the still and the 12-frame menus in the joint
trial of looks ([`tools/look/trial.py`](../../tools/look/trial.py)).

## Cost (host counts, not the handheld)

Instructions counted with callgrind on an x86 build of the film runner.

| | Instructions |
| --- | ---: |
| Home drawn whole | 14.6 million |
| One frame of the turning disk | 6.5 million |
| Making ready what lies over the disk, once after a press or a new minute | 25 million, in 15 parts |
| A move on Home, disk still | 15 million |
| A move in a list, with its push | 3.1 million |
| One whole xmbird frame, same method | 12 million |

**The turning disk is still this look's price**, about a third of what it first was (20 million a
frame). Only the pixels the disk shows through are drawn again, straight to the screen; the sky,
the dark middle and the faint outer dust stand, and whatever lies over the disk (tiles, letters,
bars) is kept in the buffer the screen is composed in (`am_keep`), so no second large buffer is
needed. A film of the whole tour showed each such frame within 6 levels of 255 of the screen drawn
whole. At 24 frames a second it is about 160 million instructions a second on Home, perhaps a tenth
of one core of the A53 (estimate) for up to a minute after a press, half that at 12 frames and
nothing when still. A press can wait for one frame of the turn or one part of the making ready, a
few milliseconds (estimate). Lists don't move unless a long name walks. Time, battery and memory
**have not been measured** on a handheld.

Not used: ready-made turned pictures (they cost megabytes of memory) and the display's layers (the
menu draws to the framebuffer only, and they can't turn a picture).

The early program is 318 KB packed (gzip -9); xmbird's is 302 KB, and ours is 220 KB plus a 388 KB
wallpaper that a theme start leaves out. So a start with Amber should load about 290 KB less, about
12 ms sooner at the [measured rate](../../docs/BOOT_STAGES.md#the-initramfs), before what its first
picture costs to draw. An estimate.

## Their themes: a reader later?

Not in the menu. A theme of theirs is pictures, fonts and a list of numbers for each screen size,
and the menu has no picture decoder and reads no settings format, both on purpose. What would work
is a step on the computer (configurator or `tools/`): read a person's own `theme.json`, take its
colors, wallpaper and font, and make an Amber pack from them. It is worth building only if
someone wants their theme. Two things to know first:

* The [community library](https://github.com/MustardOS/theme) has 435 themes and, on 2026-12-24,
  all but one are in the older `scheme/*.txt` format, not the `theme.json` of the current release.
* Its repository license doesn't settle who owns the pictures in each theme. A person converting
  their own download is fine; we would not ship converted ones.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
