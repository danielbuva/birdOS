# Cartridge theme art (GPL-3.0-or-later)

Everything in this `art/` folder is licensed under the GNU GPL version 3 or
later (`LICENSE-GPL-3.0.txt`), except the label font data, which is derived
from Open Sans under the SIL Open Font License 1.1 (`label-font-OFL.txt`).
The rest of birdOS's own code is GPL-2.0-or-later
(`LICENSING.md`). birdOS never compiles these files into its
programs: the build converts them into a separate theme pack
(`bird-cart-original.birdtheme`) that the launcher reads as raw pixels at
runtime, and that pack ships with this folder as its corresponding source.

## Credits

- [slot](https://github.com/BrandonKowalski/slot) by Brandon Kowalski
  (GPL-3.0): the cartridge shelf design, the Game Boy family shells, the wood
  backdrop (`background.png`) and the slot front (`slot-front.png`). The
  skeuomorphic art is by Markus ([@MarkusMaribu](https://github.com/MarkusMaribu)).
- [slot-nes-snes](https://github.com/felipecpaiva/slot-nes-snes) by Felipe
  Paiva (GPL-3.0-or-later): every other system's shell (NES, SNES, Sega,
  PlayStation, Atari, Neo Geo, arcade boards, and so on).
- Open Sans (label font): The Open Sans Project Authors, OFL 1.1.

## Exact source

- slot tag `v1.16.0`, commit `8fbc6084ece5bc9b4b18a0fb6ef423df21606f49`
- slot-nes-snes commit `698929787fac68cef8c20be0ef760f76ab39e1ef`, all of
  `patches/` applied in order on top of that slot commit.

`faces/<shell>.art.png` are slot's own CPU cart faces (`retro_cart_face`,
`cart_face_with`) with a solid magenta label, so birdOS can find the label
well. `faces.json` gives each face's size and label rectangle.
`label-font.atlas.gz` is slot's label font rasterised by fontdue at 8 to 64
px, exactly as `slot_ui::text` draws it. Both come from
`exporter/bird_export.rs`, a small example that calls slot's code. To
regenerate:

```sh
git clone https://github.com/BrandonKowalski/slot && cd slot
git checkout 8fbc6084ece5bc9b4b18a0fb6ef423df21606f49
for p in /path/to/slot-nes-snes/patches/*.patch; do git apply "$p"; done
cp /path/to/birdOS/themes/cart-original/art/exporter/bird_export.rs crates/slot-ui/examples/
cargo run --release -p slot-ui --example bird_export -- /tmp/out
gzip -9 /tmp/out/label-font.atlas
```

The pack birdOS builds uses birdOS's own pixel font
(`../../cart-bird/pixel_font.py`) by default; `label-font.atlas.gz` is kept so
`theme.json` `"font"` can point back to slot's lettering. The `gb-plain` and
`gba-plain` shells are `gb` and `gba` with the moulded logo painted out at
build time (`derived_faces` in `theme.json`).

`background.png` is slot's `assets/background_default.png` and
`slot-front.png` its `assets/slot_front_dark.png`, unchanged.
