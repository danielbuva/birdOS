# Pictures and chrome of our own menu

This page is about our menu's look, which is fixed when a build is made. A **theme that a person adds, chooses and removes**
is a whole menu of its own in a package, without a separate build: [FRONTENDS](../docs/FRONTENDS.md#choosing-one-and-keeping-it) (dani, 2026-12-23).

Here a theme decides what the menu looks like around its content: the background
picture, any static decoration over it, and the chrome the launcher paints.
Themes are **build-time only**. The launcher has no runtime theme parser, image
decoder or alpha blending; `firmware/generate-launcher-theme.py` compiles one
theme into `launcher/theme.generated.h`, and the build packs its background.

Only `bird-default` ships today.

## `themes/<id>/theme.json` (schema 1)

| Key | Meaning |
| --- | --- |
| `background` | Source PNG (720x480 8-bit RGB) and its SHA-256. A configurator theme overrides it with `BIRD_BACKDROP`. |
| `static_layers` | Images composited over the background **at build time**, in order (for translucent or partial panels, frames, logos). Specified, not implemented yet: the generator refuses a non-empty list. |
| `chrome` | Rectangles the launcher paints at runtime. `opaque: true` means the background under it is never visible. |
| `restore` | Rectangles the launcher repaints from the static base during dirty-rect redraws (today the footer). Each must lie inside one visible region. |

## How occlusion works for any layout

The **static base** is the screen with every static layer already composited,
minus the pixels hidden by opaque chrome. Its layout is derived, not
hand-written:

1. Cut the screen into horizontal bands at every opaque chrome edge.
2. In each band, keep the visible x spans, left to right.
3. Merge vertically adjacent bands with identical spans.
4. Pad each row to an even pixel count (aligned paired loads) and store the
   regions back to back with no header.

The generator emits the region table as fixed operands
(`BIRD_THEME_COPY_STATIC_BASE`) plus a source offset and stride for every
`restore` rectangle, so the launcher's copy loop and footer restore stay
straight-line code. For `bird-default` this reproduces the accepted nine
regions and 852,848-byte file exactly, and the launcher compiles to identical
machine code in both the final-root and early-initramfs variants.

A theme with no big opaque panel simply stores more of the screen (a fully
translucent design stores all 1,382,400 bytes). That's the honest cost: the
first frame copies exactly the visible bytes, and nothing hidden is stored or
drawn. Translucent panels become part of the static base, pre-blended, so the
launcher still never blends at runtime; text and the selection bar are drawn
over them and repaired from the static base through `restore` rectangles.

## What a second theme still needs

* `static_layers` compositing in `launcher_theme.py` (RGBA PNG decode and
  blend at build time).
* Chrome colors and geometry from the theme instead of the launcher's
  compiled palette and `MENU_*` constants, including restore-from-base for
  translucent rows instead of solid fills.
* Selection in the configurator (theme id in `bird-config.json`), and a device
  timing check, since a theme that stores more of the screen copies more bytes
  at first frame.

## Commands

    python3 firmware/generate-launcher-theme.py          # regenerate header and site/themes.json
    python3 firmware/generate-launcher-theme.py --check  # CI freshness check
    python3 kernel/rocknix/tests/test-launcher-theme.py

## Solid color and no background

A flat color doesn't need the 852 KB static base at all. Build with
`BIRD_BACKGROUND_COLOR=rrggbb` (`000000` for "none") and the launcher fills the
visible regions itself, skipping the file open, mmap and copy. The page writes
this line into the download's README for color and none modes.

## Cartridge shelf themes (`kind: "cart-shelf"`)

A slot-style carousel: the systems, games, favourites and media lists show
one cartridge in the centre and its neighbours at 0.78 scale on each side,
over a backdrop and slot front. The main, Play, Tools and Quit menus keep
the list layout. Labels are plain paper with the game's short name (tags in
`(...)`/`[...]` dropped) in the theme's font, laid out exactly as slot's
title cards (fit up to three lines, shrink one pixel at a time).

Nothing about it happens at runtime except copying: `firmware/cart_theme.py`
composites every cart over the backdrop pixels it covers at each position,
paints its label flat paper, and rasterises the font into 4-bit coverage with
a 16-colour ink-on-paper table, all into one `.birdtheme` pack. The launcher
built with `-DBIRD_CART_THEME_PATH="/storage/bird-data/Bird/themes/cart.birdtheme"` maps it on
the first shelf view (never at boot for the main menu), validates every
offset once, and from then on a move copies at most three cells, or only the
label wells when the same shells stay in place. Without the flag, the
launcher's machine code is unchanged; with the flag but no valid pack, the
list layout stays.

With `BIRD_CART_THEME=<id>[-<variant>]` (e.g. `cart-bird`, `cart-bird-gb` or
`cart-original-gba`), a dev deploy installs the shared pack at
`BIRD-DATA/Bird/themes/cart.birdtheme`, which survives rollback and cleanup.
A canonical deploy only enables the launcher. Use a dev deploy or the
configurator to install the pack.
`1` enables launcher support alone, and `0` or unset keeps the default lists.

Systems map to shells by catalogue folder in `theme.json` `systems`; any
folder not listed (a new emulator pack, ports) gets `fallback`, and media
sections use `media`. `cart-original` is slot's own art (GPL-3.0, a separate
pack; see `cart-original/art/NOTICE.md`), about 21 MB of pre-composited
pixels. `cart-bird` is the birdOS edition (GPL-2.0-or-later): flat carts drawn from shapes
by `cart-bird/draw_shells.py` and stored as colour runs (`"encoding":
"runs"`), about 1.2 MB with the font. A run image keeps a row table, so any
rectangle of it (the backdrop under a moved cart, a label well) is painted
straight from the runs with paired fills; no pixel buffer is ever expanded.

`cart-3d` (GPL-2.0-or-later) models nine original shells as height fields in
`cart-3d/draw_shells.py`. Python lights the bevels, grips and recessed label
wells at build time and stores the finished shelf as colour runs (about
4.7 MB including the font). It uses the same folder mappings and label
sizes as `cart-bird`, including in the pocket (`gb`) and slim (`gba`) variants.
The launcher does no 3D rendering.

Game label images: `firmware/generate-cart-labels.py` turns one PNG per game
(`Bird/labels/<FOLDER>/<rom stem>.png`, fetched on the user's machine, never
shipped) into `Bird/themes/cart.birdlabels` next to the pack: each label
cover-fitted to every well size the pack uses, on the paper colour, dithered
to RGB565, indexed by FNV-1a of the game's path below the ROM root
(`firmware/cart_labels.py` documents the format). The launcher maps it with
the pack (lazily: only labels drawn are read), binary-searches (hash, width,
height) per drawn cart and copies the visible rows, expanding 565 to XRGB.
A game without an entry, a size mismatch (after switching packs) or a damaged
file keeps paper and name.

Label font: all three themes use `cart-bird/pixel_font.py` (GPL-2.0-or-later), a chunky 5x7
handheld-style pixel face that the build scales by whole pixels, so labels
stay crisp with no anti-aliasing at any size. `"font"` may name such a `.py`
(it returns the same per-size atlas) or a rasterised `.atlas.gz`; slot's own
Open Sans atlas stays at `cart-original/art/label-font.atlas.gz` for anyone
who wants the exact original lettering back.

For game label scans, mount BIRD-DATA in card mode and run
`python3 tools/fetch-cart-labels.py --data /Volumes/BIRD-DATA` on your computer.
The tool runs the pinned GPL-3 [slot-nes-snes](https://github.com/felipecpaiva/slot-nes-snes)
fetcher only as a separate process. It saves PNGs in `Bird/labels` and builds
`Bird/themes/cart.birdlabels` when the cart theme and library inventory are
present. Label art stays on your computer and card and is never shipped with birdOS.

`"variants"` put every system on one cartridge: `{"shell": ..., "keep":
{folder: shell}}` maps every catalogue folder (and the fallback) to `shell`
except the ones in `keep`; media keep their own shells. `cart-original` has
`gb` (GB and GBC keep the Game Boy logo, everything else gets `gb-plain`) and
`gba` (only GBA keeps the logo). The logo-free shells are `"derived_faces"`:
the build paints the moulded logo out of the source face (`erase` boxes,
blended from the plastic around them plus the grain of a plain `grain`
patch). Each variant is its own, smaller pack (`cart-original-gb` 6.4 MB,
`cart-bird-gb` 0.8 MB), so the launcher needs no setting: the configurator's
"Cartridge shape" choice decides which pack lands on the card.

    python3 -c 'import sys; sys.path.insert(0, "firmware"); import cart_theme, pathlib; pathlib.Path("out.birdtheme").write_bytes(cart_theme.build("cart-original", "gb")[0])'

    python3 firmware/generate-cart-theme.py cart-original -o out/cart.birdtheme --preview-dir /tmp/p
    python3 kernel/rocknix/tests/test-cart-theme.py

`test-cart-theme.py` runs the launcher's shelf code on the host
(`cart-theme-host.c`) and requires every frame, full redraws and dirty moves,
to equal the Python reference renderer pixel for pixel.
