# CA12a: original Virtual Boy stereo static video witness

A source-local Python emitter constructs a normal power-of-two 128 KiB Virtual
Boy cartridge, including its original title and V810 reset code. It uploads
original rectangles into both pages of each independently packed framebuffer,
initializes brightness and a uniform column table, and displays the static
picture with the VIP pixel processor disabled. No firmware, BIOS, commercial
content, third-party font or other asset is needed. The source is original;
the generated cartridge and PGM files stay outside Git.

The four logical shades include a stripe ladder, non-symmetric edge markers,
unique vertical stripes per eye, and a central nested rectangle with opposite
horizontal eye offsets. The right eye has a distinct vertical offset for a
second marker. The visible image is 384×224 per eye. The independent oracle is a
row-major, per-pixel geometric equation rather than the emitter's rectangle
writes; a separate host check decodes all visible pixels from each packed ROM
framebuffer and checks the eight padding bytes per column. This catches packing
errors, 64-byte column stride and basic bit significance mistakes independently
of the emulator. The external core test drives the normal cartridge reset and
observes final video through libretro. It does not inspect core internals.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-video.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-video.py --fixture-only --out /tmp/original-vb-fixtures
```

Without `--fixture-only`, the test runs both host fixture and optional core
replay; it explicitly exits 77 after host checks when no core is supplied.
`--core` identifies an already authorized local native libretro core, and
`--core-sha256` must match that exact binary before loading. The public adapter
uses the Beetle VB red/blue anaglyph preset and expects an uncropped 384×224
video callback. It separately compares each channel's level placements to the
left/right logical shade planes. A strictly increasing common-to-that-eye
level mapping, black zero and all four distinct shades are required. This
avoids pretending that emulated gamma and DAC transfer curves are physical
brightness measurements. The exact raw frame must repeat across two separate
retro_init/load/run/unload/deinit sequences in the same host process. The
legacy core's variadic logging callback is accepted as a no-op through the
native x86_64 Linux ABI. Other architectures or API implementations may need a
new thin adapter.

## Host verification, January 2, 2027

- Two separate temporary output directories contain byte-identical generated
  ROMs (131,072 bytes, SHA256 `e85cbe0d4c584613b3f0b47655c08442624d94287a466f1f3680373b4204411a`).
- 172,032 fixture pixels matched the independent logical oracle (86,016 per
  eye); the left and right SHA256 values are
  `c3cae810fb77014901eb48a2e7bc0230ebf42a64d3879b4ac6faed06233ec434`
  and `5eb4abbdf4ba567fdc93998194a71523b3c754029a5ccf782da8449c56890049`.
- An actual native Debian x86_64 Beetle/Mednafen VB stand-in ran the original
  V810 cartridge through 24 frame calls per initialization. All 344,064
  per-eye logical shade placements matched (two game initializations, both
  eyes). The four observed XRGB8888 levels were `[0,118,162,231]` in each
  channel, with identical native image bytes on both runs (SHA256
  `3ac17901777efad94e10e9eb6d85b750d3fa13be080842a308c70c55b0165a13`).
  Core options outside the selected preset are left to the stand-in, which
  emits several informational messages about old unsupported settings.

Stand-in is **not** the birdOS-pinned emulator build. It is the official Debian
[libretro-beetle-vb source package](https://packages.debian.org/source/trixie/libretro-beetle-vb)
with GPL-2-or-later main implementation (see installed copyright file),
version `0.9.36.1+git20160623-2+b2`, kept outside Git. The exact package hash
was read from the existing signed Debian toolbox package index. To reproduce
in disposable scratch, with permission to download the package:

```sh
curl --fail --location --output beetle.deb 'https://deb.debian.org/debian/pool/main/libr/libretro-beetle-vb/libretro-beetle-vb_0.9.36.1+git20160623-2+b2_amd64.deb'
echo '57ec11adc60878f24342e47e97c67a8ee50cc72643fb82be6cc54e6af9af59c6  beetle.deb' | sha256sum -c
dpkg-deb -x beetle.deb beetle
```

Pass the extracted `beetle/usr/lib/x86_64-linux-gnu/libretro/mednafen_vb_libretro.so`
(with the appropriate absolute path) and `--core-sha256
7d2ef63880fafad975be29dc06253e7cce30490ffa125160af19a69318c39d41` to the entrypoint.

## Public technical references

- NEC's [V810 Family Architecture User's Manual](https://files.virtual-boy.com/download/978644/u10082ej1v0um00.pdf),
  chapter 5 and Appendix B, for instruction encoding, register operations,
  memory stores, branch displacement and reset vector.
- [VIP timing reverse-engineering document](https://skyfloogle.github.io/vip-timing/),
  384×224 image geometry and separate simultaneous left and right framebuffers.
- [Shrooms VB author's display-processing implementation](https://git.virtual-boy.com/PVB/shrooms-vb-core/commit/448658430c7f77a92eecfc53123850339f85a973),
  reference for framebuffer bases, 64-byte column layout and 2-bit shade ordering,
  DPCTRL/XPCTRL and brightness registers. No source from the emulator is copied
  or linked into the diagnostic.
- [Virtual Boy column table hardware experiment](https://www.virtual-boy.com/forums/t/help-with-brightness/),
  underlying per-eye column-table address range; [DPRST hardware experiments](https://www.virtual-boy.com/forums/t/dprst-demystified/),
  caution that brightness/column timing on the physical mirror/LED apparatus is
  distinct from a logical host raster.
- [Libretro API](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h),
  public video callback and RGB format contract.

The direct CPU framebuffer path does **not** validate VIP world, tile, object,
H-bias or affine rendering, dynamic raster timing, physical mirror correction,
analog brightness, controller/audio/save/state behavior, or the Intellivision
portion of CA12. The uniform column table is adequate for the tested logical
emulator observation, not a calibrated optical table for physical hardware. An
actual birdOS core replay and handheld validation are still separate gates.
