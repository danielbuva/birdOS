# CA10c — original Atari Lynx display-buffer and palette diagnostic

Four original 65C02 RAM-loaded homebrew objects exercise ordinary Mikey
4-bit-color display setup. No commercial ROM, firmware, BIOS, signature, save
data, boot code, or third-party images are included. The 206-byte objects are
in the documented BLL/BS93 direct-RAM load format, not physical cartridges.
No cartridge bootstrap or authentication is claimed.

The program independently paints two non-overlapping 8,160-byte framebuffers
($8000 and $A000) with distinct position-dependent high and low nibble pen
indices. It programs all 16 colors and chooses the displayed buffer.

| Case | Display base | Palette |
|---|---|---|
| page0-palette0 | $8000 | original |
| page1-palette0 | $A000 | original |
| page0-palette3 | $8000 | changed |
| page1-palette3 | $A000 | changed |

The reference picture is independently calculated by pixel coordinate and
numerical palette components in `oracle.py`. The program paints by successive
RAM addresses and CPU arithmetic. Distinct even/odd values expose incorrect
nibble order; every color appears, the second buffer differs from the first,
and changing the palette changes the expected picture without changing pen
indices. RGB output means digital RGB444 components expanded to 8-bit PPM,
not measured LCD color.

The separate optional BSD-licensed py65 65C02 CPU executes the original
assembled program directly from its RAM entry address. A bounded plain
register/RAM adapter records completed writes; every byte of each buffer
must be written once in ascending order. The decoder reads the selected
display-base register, 4-bit indices and separate green / packed blue-red
registers, then compares the actual written data against the independent
raster and packed-byte oracle. The ordinary 60 Hz timer configuration and
DMA disable/enable sequence are checked as written register values only.
This is actual CPU execution with a reference decoder, **not a complete
Mikey/Suzy renderer, DMA/timing model or console emulator**.

## Reproduction

Freely licensed cc65 2.19-2 tools from the already verified Debian package
index; PyPI py65 1.2.0 BSD CPU core. In named disposable scratch (no install):

```sh
curl --fail --location --output cc65.deb 'https://deb.debian.org/debian/pool/main/c/cc65/cc65_2.19-2_amd64.deb'
echo 'b3923a7a4a434e3cefc9a1e444b3b799893341b006c708a2ec3eb1ff91ef8b0f  cc65.deb' | sha256sum -c
dpkg-deb -x cc65.deb cc65
curl --fail --location --output py65-1.2.0-py2.py3-none-any.whl 'https://files.pythonhosted.org/packages/f6/3d/7171f8401bb3cf058d233af314d3e314a348488bd22b2143b3591566a172/py65-1.2.0-py2.py3-none-any.whl'
echo '8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7  py65-1.2.0-py2.py3-none-any.whl' | sha256sum -c
python3 -B kernel/rocknix/tests/test-conformance-atari-lynx-video.py --ca65 /path/cc65/usr/bin/ca65 --ld65 /path/cc65/usr/bin/ld65 --py65-wheel /path/py65-1.2.0-py2.py3-none-any.whl
```

The exact binaries identify themselves as ca65/ld65 V2.18 (Debian 2.19-2).
Their SHA256 are checked by the entry point:
- ca65: 5a0069522114382df37845e1aa4ea5e5c5f41587884a4766930514bb6aa093de
- ld65: 1515ac684f2dc271d645e5a8915838c917a7cf0ecce9a89e460e1d3aab07d6fa

Use `--fixture-only` with the pinned assemblers for byte-identical builds
and independent images alone. Missing pinned tools returns 77; without
the optional CPU wheel the default also returns 77 after building. An
explicit `--out` creates a new disposable directory with generated objects
and expected PPMs only. These are not stored in Git.

Jan 2, 2027 host: four separate two-directory build pairs of 206 bytes were
byte-identical; 65,280 logical displayed pixels independently calculated.
Eight separate py65 initializations (two per case) checked 261,120 decoded
pixels across both buffers, with 396,024 total ordinary CPU writes.
All selected display rasters and both buffer payloads agreed. Source-only
assembly, no device access or project emulator changes.

Full console replay remains held: the documented Mednafen and Beetle Lynx
runtimes require the proprietary boot ROM; none was acquired, supplied or
substituted. No exact project Lynx core was available. Suzy hardware sprites
including mode-specific transparency/collision/scaling, real display
buffer swap timing, raster palette changes, flip and audio/controls/save/
state-round-trip/interrupt tests remain open.

## Public specifications

- Atari Lynx [Display](https://www.monlynx.de/lynx/lynx5.html), normal timer
  setup, buffer size and base address.
- Atari Lynx [Hardware addresses](https://www.monlynx.de/lynx/hardware.html),
  timers, DISPCTL, DISPADR, and the two palette-register banks.
- Atari Lynx [Sprite/collision](https://www.monlynx.de/lynx/lynx6.html),
  section “Bits in Bytes” specifies upper nibble first in unflipped display.
- cc65 [Lynx documentation](https://cc65.github.io/doc/lynx.html) and the
  source [BLL header](https://github.com/cc65/cc65/blob/master/libsrc/lynx/bllhdr.s).
- [cc65 project](https://github.com/cc65/cc65), [Debian package](https://packages.debian.org/trixie/amd64/cc65/download);
  [py65 project](https://github.com/mnaberez/py65), [release metadata](https://pypi.org/pypi/py65/1.2.0/json).
- [Mednafen](https://mednafen.github.io/documentation/lynx.html) and
  [Beetle Lynx](https://docs.libretro.com/library/beetle_lynx/) BIOS requirements.
