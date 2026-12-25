# Jotter

A look for the menu in the manner of a pocket organizer: black ink on pale green, the roots as
tabs, a ruled list, small sketched icons and a bird where the page has room. Art and code are
our own. Nothing is taken from Palm or Apple. The letters are Departure Mono (SIL Open Font
License, [tools/jotter/departure-mono-OFL.txt](../../tools/jotter/departure-mono-OFL.txt)).

State: in the source, **on no unit**. Built and filmed on a computer only. The emulated-handheld
check (`tools/frontend/check.py`) has not been run.

It is a [look](../../docs/FRONTENDS.md#adding-a-look): `-DBIRD_LOOK='"jotter/look.h"'`.

```sh
sh tools/look/build.sh jotter /tmp/jotter           # both programs
python3 -B tools/look/demo.py jotter /tmp/film      # the film on a plain made-up card
python3 -B tools/jotter/demo.py /tmp/film           # the same with one game's box art, in ink
```

Its words, time and moving between roots are copied from xmbird
([helpers.h](../../launcher/jotter/helpers.h)) until those are shared.

## What it does differently

Nothing moves. A press that only moves the lit row draws the old row, the new row and the hint
line. Nothing wakes up while nobody presses, as with the plain menu.

| Build switch | Default | The other way |
| --- | --- | --- |
| `JOTTER_MINUTE_CLOCK` | 0: the date only | 1: the time in the title bar, one wake a minute while the screen is lit |
| `JOTTER_ALWAYS_FULL` | 0: draw what changed | 1: the whole page on every press, to compare |

## Cost (host counts, not the handheld)

| | Instructions (x86, callgrind) | Bytes written to the screen |
| --- | ---: | ---: |
| Whole page | 1.4 million | 1,382,400 |
| Moving the lit row | 0.45 million | 357,120 |
| One whole xmbird frame, same method | 12 million | 1,382,400 |

Both ways of drawing gave the same picture in all 1,126 filmed frames.

The early program is 240 KB packed (gzip -9); xmbird's is 302 KB and ours is 220 KB plus a
388 KB wallpaper that a theme start leaves out. So a start with Jotter should load about 370 KB
less, about 15 ms sooner at the [measured rate](../../docs/BOOT_STAGES.md#the-initramfs).
An estimate: no unit has run it.

## Battery

The panel is lit from behind, so dark pixels save nothing by themselves, and a pale page saves
nothing either. What can save is a lower backlight, fewer redraws and less work. Jotter does
less work than an animated look and as little waiting as the plain menu. Whether its bright
page reads well at a lower backlight, and what that would save, **has not been measured**.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
