# Launcher themes

A theme decides what the menu looks like around its content: the background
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
