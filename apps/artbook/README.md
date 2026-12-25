# Art Book Next

A look for the menu that follows [Art Book Next](https://github.com/anthonycaccese/art-book-next-es),
Anthony Caccese's theme for EmulationStation and the stock theme of ROCKNIX and Knulli. Its
drawing code is ours (`launcher/artbook/artbook.h`). Its art is the author's, comes in a separate
pack and is not in this repository ([credits and terms](CREDITS.md)).

State: in the source, **on no unit**, not for build 20. Built and filmed on a computer only. The
emulated-handheld check (`tools/frontend/check.py`) has not been run. No pack has been shared.

## Making it

```sh
git clone https://github.com/anthonycaccese/art-book-next-es          # 524 MB
python3 -I tools/artbook/make-pack.py art-book-next-es /tmp/pack      # needs Pillow and cairosvg
sh apps/artbook/build.sh /tmp/artbook /tmp/pack                       # a theme folder, as for any app
sh apps/artbook/build.sh /tmp/artbook /tmp/pack card                  # systems' art on the card instead
python3 -B tools/artbook/demo.py /tmp/pack /tmp/film                  # the film on a made-up card
```

The theme's options are chosen when the pack is made, so no start reads a setting:
`--artwork default|noir|nintendont|circuit` (`outline` falls back to the default here, the
ES-DE repository has it), `--scheme default|light|steam-os|snes|famicom|oled`, and
`--systems GB,GBA,...` for only the card's systems.

## Which version this follows

The author keeps one for Batocera's EmulationStation (ROCKNIX, Knulli), one for ES-DE and one
for RetroPie; the others on GitHub are ports of these to one firmware or screen. The Batocera
one has a layout written for 720x480, so it is the one followed.

| As the theme | Different, and why |
| --- | --- |
| Four angled slices, the lit one bright and the others at half; instant changes, nothing moves | The nine roots are slices too, each with art from the theme's collection sets |
| Logo over the lit system, its name in Changa One where there is none | Pages of the menu are the theme's plain list (logo or name on top, seven lines, centred) |
| Game lists: list at the left, box art at the right, help bar, clock and battery | Left and Right change the system, as there; in other lists they move a page |
| Colour schemes and art sets | Box art only: birdOS's scraper has no screenshots, videos or ratings |
| Release date and players under the picture | Shown where the theme would show a description, because the scraper has none yet. The theme shows them only with its help bar off |
| | Long names are cut with dots instead of scrolling. No Wi-Fi icon, sounds of our own, not the theme's |

## Cost (computer counts, not the handheld)

| Start archive, gzip -9 | Packed | Against our menu's 577 KB |
| --- | ---: | --- |
| Program and first pack (roots, letters, icons) | 369 KB | |
| With ten systems' art in the start | 457 KB | 120 KB less, about 5 ms sooner |
| With all 72 systems' art in the start | 1,018 KB | 441 KB more, about 19 ms later |
| With the systems' art on the card | 369 KB | 208 KB less, about 9 ms sooner; the systems page waits for the card |

The times are estimates at the [measured rate](../../docs/BOOT_STAGES.md#the-initramfs); no unit
has run it. **What the first picture needs** is the program and `first.abn`. The systems' art is
first needed on Play > Systems. Both places for it are built, to be measured on a handheld:
`card`, and `card` with `-DLOOK_ANIMATE_AFTER_APPS`, which holds the read until applications
are ready. After a game the menu reads both packs from the theme's package.

Drawing, x86 instructions (callgrind): the root page 8.2 million, a gamelist 1.0 million, the
rows of a gamelist alone 0.7 million. Every change writes the whole screen (1,382,400 bytes),
except moving within a list without pictures, which writes from the list down. All 1,576 filmed
frames were equal with and without that shortcut. Nothing wakes up while nobody presses, after
the systems' art is in.

Without its pack the program draws the plain menu.

## Owed

`tools/frontend/check.py`, a signed package, times and memory on a handheld, a look at the
colours on the panel, and the [author's answer](CREDITS.md). The configurator does not offer it.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
