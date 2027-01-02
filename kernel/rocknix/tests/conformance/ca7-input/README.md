# CA7c — original PC Engine ordinary joypad witness

**Host fixture / external stand-in evidence only.** The ROM is a new,
headerless 32 KiB HuCard. Nothing is copied from a commercial cartridge,
BIOS, firmware or saved game. No CD hardware, backup RAM access, state
operations or device use. The source-local Python emitter reuses the
CA7a instruction/transfer emitter; no external assembler is necessary.

## Independent expected result

Player 1 uses the ordinary two-button digital pad. The program samples the
active-low nibble at I/O address $1000 once per SEL state after a short
CLR-high reset pulse, separated by eight NOPs. It reads SEL high for
Up/Right/Down/Left (bits 0..3) and SEL low for I/II/Select/Run (bits 0..3).
Each sampled bit changes just one 8-pixel-wide background tile pattern:
black when released, white when pressed. All 32 BAT rows use the same
layout; column 17 stays white as a reference. A read of the VDC status
waits for the next vertical blank before sampling.

The independent Python oracle directly maps the scheduled pad names to
the eight columns (7..14), not to the program's arithmetic or decoded
instructions. The tested native frontend delivers a 256×243 raster.
The gate compares every pixel in the fixed central 128 rows [48,176);
those rows are inside the active display and repeat the same vertical
bars, avoiding a vertical active-window positioning assumption. No
vertical crop inferred from reference alignment, horizontal shift,
nearest-neighbor rescale, tolerance or per-frame remapping occurs. The
reference black and white in each frame are simply digital color classes
(not physical or analog RGB). Exact framebuffer borders, scanline phase,
and timing are not asserted.

The 16 normal scheduled states cover each button/direction individually,
neutral after holds, I+II and ordinary direction/action combinations.
No opposite-direction combination or Select+Run reset combination.
Warm-up is 30 frames; each state is held 12 frames and checked at the
end. This does not claim transition latency. Two separate initializations
in distinct disposable work directories are compared.

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca7-input.py --fixture-only
```

Fixture SHA-256:
`2743fe29522d88d0e34fda6531bdc6c4e3ee1eeac642a818e94ebe943aed2ee0`.
Without a native core the test explicitly skips (77) after verifying
the deterministic fixture and 16 independent state pictures.

## Native replay

Legal public GPL Debian **Bullseye amd64 Beetle PCE Fast**
0.9.38.7+git20160609-2, not birdOS's pinned build, is a tested
stand-in. Download only to disposable scratch, no installation:

```sh
curl -fL -o pce.deb 'https://deb.debian.org/debian/pool/main/libr/libretro-beetle-pce-fast/libretro-beetle-pce-fast_0.9.38.7+git20160609-2_amd64.deb'
echo 'e55540eaae919ab99c435fa29d5b409fd3d83243322fdadb2b2538c169b2c8c1  pce.deb' | sha256sum -c
dpkg-deb -x pce.deb pce
python3 -B kernel/rocknix/tests/test-conformance-ca7-input.py \
  --core pce/usr/lib/x86_64-linux-gnu/libretro/mednafen_pce_fast_libretro.so \
  --core-sha256 1ecb8ee0c72aa129f00a425e8f72517ad0a2be49e258c8c9ce8261439ace5655
```

Observed Jan 2 2027 cloud x86_64 host: **32 exact ordinary native
held/changed/released state observations, 1,048,576 logical pixel
placements**. The old core logs an unhandled mouse sensitivity setting
despite the standard joypad run; no mouse is exercised. No file except
the generated HuCard appeared in either run directory. The new opt-in
public frontend contract on shared adapter respects the core's
`need_fullpath=True`, provides explicit isolated directory callbacks,
negotiates AV info and selects the joypad. Existing buffered-core default
path is unchanged. Regression with SHA-pinned Gambatte on the preceding
CA2c fixture also passed all 64 observations (1,474,560 pixel placements).

Not yet represented: second player or multitap, six-button mode, mouse,
turbo, real H700/birdOS-matched core or handheld/device performance.
This doesn't establish a device or CA7 completion.

## Public documentation

- [PCE Controller Info: measured 2-button controller signalling](https://github.com/pce-devel/PCE_Controller_Info)
  supplies SEL/CLR sequencing, active-low bits, and hardware mapping.
- [PC Engine CPU hardware reference](https://www.magicengine.com/mkit/doc_hard_cpu.html)
  and [HuDK programmer VDC documentation](https://blockos.github.io/HuDK/doc/files/docs/vdc-txt.html)
  describe I/O mapping and VDC setup; CA7a README links manufacturer manuals.
- [Beetle PCE Fast public Libretro docs](https://docs.libretro.com/library/beetle_pce_fast/)
  specify joypad frontend mapping and raster options.
- [Official Debian package download and checksum](https://packages.debian.org/bullseye/amd64/libretro-beetle-pce-fast/download)
  and [package license information](https://packages.debian.org/bullseye/libretro-beetle-pce-fast).
