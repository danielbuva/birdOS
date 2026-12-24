# Waxbill

A theme for the menu that is soft, light and friendly. It is named for a small finch with a crimson bill.

It is a port of **[GamePal](https://github.com/vacarotti/muOS_GamePal_Theme) by vacarotti**, a theme for muOS. Its
colours, its Home of four icons to a page, its quiet lists and its counter are theirs, and eight of the icons are cut
from the theme's own pictures. GamePal is under CC0 (the license file in its repository, read 2026-12-24; a copy is in
[`tools/waxbill/art/`](../../tools/waxbill/art/LICENSE-CC0.txt)). Its sounds and font are not used: their origin is not
stated.

State: in the source, **on no unit**. Host runs and the emulated handheld's check (`tools/frontend/check.py`, 2026-12-24)
pass.

## What it shows

* **Home:** four icons with faces to a page, a dot for each page. Left and Right go from icon to icon; Up, Down, L1
  and R1 a page.
* **Every other page:** a list of seven rows, the chosen one dark with a crimson mark, a counter when the list is
  longer. Every button does what it does in the plain menu.
* **Our touches:** the chosen icon on Home gives a little hop (150 ms). The press is drawn at once, with the hop
  already begun. A game without a picture gets a card with the handheld's face and its system's name, so a card
  with no art looks as intended. Listen, Watch and Create have icons drawn here to match, as muOS has no such rows.
* **Screen:** our name where muOS has its own, the battery, and what the buttons do along the bottom.

## Cost

Host measurements of 2026-12-24, gzip -9, clang 18. **No time was measured on a handheld.**

| Early program | Packed | |
| --- | ---: | --- |
| Our menu's program | 218 KB | and a 388 KB wallpaper |
| **Waxbill** | **243 KB**, no wallpaper | |

By the [measured rate](../../docs/FRONTENDS.md#size-is-the-start-time) that is about 15 ms sooner than our menu
(estimate). Only the strips of the screen that changed are drawn. Nothing wakes the processor once a hop has ended.

The hop waits for the card (`look_may_animate`). Built with `-DLOOK_ANIMATE_AFTER_APPS` it waits for applications;
`-DWAXBILL_MOTION=0` never hops. Both are there to be compared on a handheld, and nothing is decided.

## Files

| | |
| --- | --- |
| [`launcher/waxbill/`](../../launcher/waxbill) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| `tools/waxbill/` | GamePal's icons (`art/`), the generator for them and the letters (Quicksand Bold, SIL Open Font License), the film's tour and card |
| `apps/waxbill/` | The package, and `look`, the same colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py waxbill /tmp/out        # film the real menu on a computer (needs Pillow)
python3 -B tools/waxbill/generate-assets.py           # icons and letters, after a change
sh apps/waxbill/build.sh FOLDER                       # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY waxbill-1.birdapp BUILD_KEY
sh tools/look/build.sh waxbill /tmp/g -DLOOK_GUEST    # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 laa=22 lada=14 ladda=11
```

## Sounds

Soft button notes, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds));
they play only with menu sounds on, and none has been heard on a unit.
