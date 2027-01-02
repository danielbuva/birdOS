# CA1a: original NES video conformance scenes (host)

The program is a generator for five small, original mapper-0 NES cartridges. No
commercial program, game assets, BIOS, external assembler, emulator source, or
third-party data is embedded. Python's standard library emits documented 6502
instructions and resolves a short list of labels; an independent algebraic
picture oracle does not read the generated cartridge. A separate artifact
cross-check decodes the generated tile, nametable, attribute and OAM data.
Neither host-side check executes the NES instructions.

| Scene | Intended witness |
| --- | --- |
| 8x8 | Background + sprite layer, all four palettes for each, both horizontal/vertical flips, transparent color, overlap/OAM order and priority behind the background; sprite bank 1 |
| 8x16-scroll | Both 8x16 sprite banks and flips, crossed horizontal nametable seam and vertical wrap, fine and coarse scroll |
| 8x8-mask | Sprite bank 0, left eight-pixel mask for both layers, fine scroll |
| background-bank1 | Background pattern bank 1, independent of sprite bank |
| raster-mask | Sprite-zero hit, followed by disabling background for the lower portion of the frame; sprites stay enabled |

In the raster test, the CPU polls sprite-zero hit; the exact horizontal point
where the subsequent PPUMASK write takes effect depends on CPU/PPU phase. Row
48 alone is intentionally unscored for a native-core frame (the reference
PGM depicts that row with both layers on; the artifact self-check includes
it). Every other pixel is checked, including the first and last rows, against
the independent expected picture. Timing inside that one scanline remains a
later test. No assertion about analog display colors is made. The optional
external core check uses a bijection from NES palette indices to native pixel
values, held constant across every scene and both cold starts: equal colors
must match, distinct colors must remain distinct, and exact expected pixel
placement must agree. It cannot detect a global permutation of the RGB
palette, so a fixed-RGB DAC test is separate.

## Run

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-nes-video.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-nes-video.py --fixture-only --out /tmp/nes-original-fixtures
```

The second command creates a new directory with five ROMs and their 256×240
palette-index reference PGMs, not screenshots or user files. It prints SHA-256
of the whole ROM and palette indices (not PGM header). With no explicit
`--fixture-only` or `--core` the host artifact checks run, then exit 77 to make
missing core execution visible. The optional standard libretro adapter loads
only the generated cartridges into a user-supplied local native NES core.
It runs each from reset for 24 frame calls, twice, checks the uncropped 256×240
video callback, and uses an isolated temporary system/assets/save directory.
No source or binary changes to any emulator.

## Verified host stand-in

A separate Debian x86_64 Nestopia package (not the birdOS pinned build) was
downloaded by exact URL and verified using the SHA-256 on the
[Debian official package download page](https://packages.debian.org/trixie/amd64/libretro-nestopia/download).
Its packaged source identity is 1.53.0+20250119.git5b56b6b-1, upstream
[libretro/nestopia](https://github.com/libretro/nestopia); its installed
copyright declares GPL-2+ for the main implementation. The package remained
outside Git. Reproduction of this host stand-in, in disposable scratch:

```sh
curl --fail --location --output nestopia.deb 'https://deb.debian.org/debian/pool/main/libr/libretro-nestopia/libretro-nestopia_1.53.0+20250119.git5b56b6b-1_amd64.deb'
echo 'ce1c9c85bc3c46c8547ece3bb988c53059e72ab3458bbecfaa87474070987fd4  nestopia.deb' | sha256sum -c
dpkg-deb -x nestopia.deb nestopia
```

Point `--core` to the extracted `usr/lib/x86_64-linux-gnu/libretro/nestopia_libretro.so`
inside that disposable directory, with `--option nestopia_overscan_v=disabled
--option nestopia_overscan_h=disabled`, when running the Python entrypoint.

Observed January 2, 2027: 307,200 generated index bytes agreed with the
independently decoded artifact; five scenes and ten cold starts agreed with the
external core at 613,888 checked pixels (122,880 for each static scene,
122,368 for raster-mask), 25 distinct palette classes throughout. Output
checksums, identical on repeated generation:

| Scene | ROM SHA-256 | Expected indices SHA-256 |
|---|---|---|
| 8x8 | af7c8f27936fda0962e898a3412bc043a4ac8d900383d22cf75fe2b2b39b31e6 | 3bc572ad5cc1bb4975d6b96a5715ae3c7f588256d7858a827a5154498f297c52 |
| 8x16-scroll | 42c576bc3818171a61e3969237adaadaf3d4b24ded54e5645d06c3a17de199d4 | 1874c4fa495e6a4388d47842664feb9294621a7e93076d2fbcddf465c39a0323 |
| 8x8-mask | 8edcea29df1bbdc2cce82aff5eda6810d5cfb8bce4bfa2b10b9f68ffd444a82b | caf2dc8cb11637b4cba6d56fbabbd19ef85da9381456656401688418678390e5 |
| background-bank1 | b0209efa4536c5ed326c288fa8e688f0e40f9c649698fcbf093061622a28df80 | f00012a8043f72952a819bbdf00d7cff07102deba32ec61e97952ed5c8410657 |
| raster-mask | 96c2edbffc3dc3042e0aafa33ba8859f83c70fe04ece09ce01723f385801f40e | 7f11ee6b398df1962e11df52c955666589d68ad3789290339515dfd0ea997ac1 |

Not verified: actual birdOS core build/handheld, PAL timing, exact raster
transition dot, emphasis/greyscale, sprite overflow or mapper extensions.
No handheld performance claim. Sound, controls, save RAM, state round trip
and broader timing remain separate CA1 work.

## Public hardware references

- [NESdev PPU register meanings](https://www.nesdev.org/wiki/PPU_registers),
  power-on waits, two-write latch, palette/VRAM uploads and OAM DMA.
- [NESdev PPU power-up state](https://www.nesdev.org/wiki/PPU_power_up_state).
- [NESdev PPU programmer reference](https://www.nesdev.org/wiki/PPU_programmer_reference),
  two bitplanes and 8×8 tile pixel indices.
- [NESdev nametables](https://www.nesdev.org/wiki/PPU_nametables) and
  [attribute tables](https://www.nesdev.org/wiki/PPU_attribute_tables).
- [NESdev OAM](https://www.nesdev.org/wiki/PPU_OAM),
  8×8 and 8×16 patterns, flips and sprite coordinate ordering.
- [NESdev sprite priority](https://www.nesdev.org/wiki/PPU_sprite_priority),
  [scrolling](https://www.nesdev.org/wiki/PPU_scrolling),
  and [rendering](https://www.nesdev.org/wiki/PPU_rendering).
- [NESdev iNES header](https://www.nesdev.org/wiki/INES),
  [NROM address map](https://www.nesdev.org/wiki/Programming_NROM).
