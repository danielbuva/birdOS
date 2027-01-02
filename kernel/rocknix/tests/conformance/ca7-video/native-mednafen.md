# CA7a — independent native replay, 2027-01-02

**Corrected capture contract:** the initial failed observation below is retained
for provenance; the source-derived correction and passing digital-class
replay are reported in the final section.

Both unchanged original 32 KiB HuCard fixtures were executed in official
Debian Mednafen 1.32.1+dfsg-2+b1, native x86_64 GPL-2+ stand-in, not the pinned
birdOS core or hardware. Exact package URLs/hashes and extraction procedure
are in [CA5b native host setup](../ca5-audio/README.md#actual-host-stand-in-2027-01-02).
No game, BIOS, third-party ROM or real user data is included.

After acquiring the verified Debian executable and its dependencies in
disposable scratch, run from repository root:

```sh
LD_LIBRARY_PATH="$PWD/md-host/mednafen/usr/lib/x86_64-linux-gnu" python3 -B kernel/rocknix/tests/test-conformance-ca7-video-native.py --mednafen "$PWD/md-host/mednafen/usr/games/mednafen" --mednafen-sha256 f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814 --workers 2 --seconds 4
```

The initial run was a **failed native comparison**, not an emulator bug diagnosis, and
not a passing replacement for the original fixture-only check. Mednafen
uses lossless PNG qtrecord, SDL dummy video/audio and software framebuffer,
an isolated temporary HOME per process, rendered scanlines 0 through 223
inclusive and horizontal overscan off (documented
[Mednafen PCE settings](https://mednafen.github.io/documentation/pce.html)).
The bounded four-second collection ends with ordinary SIGINT. FFmpeg and
ffprobe 7.1.6-0+deb13u1 decode three fixed late frames (indices 60/80/100);
their SHA-256 values are 51ed6e2755d9e0a99607670e0783784be02bde417c933e7fc41ec5693b450983
and 026397cbb06826b42acfaf121526b77b4b08645ef4dd394a43ac0d0b8233f5b1.

The recording geometry was 1024×224 for both scenes; every 4×1 source pixel
replication block exactly agreed internally. The test extracts the first
pixel of each verified identical block, without interpolation, crop,
shift search or pixel permutation. Strict RGB compares all positions
against the unchanged CA7a rounded 3-bit expansion. A separate class gate
requires, for each of R/G/B, a common strictly increasing mapping of all
eight oracle digital intensity levels to observed levels across every
frame and both scenes (zero must map to zero).

| Scene | Frames (two trials) | Exact RGB positions | Unscaled observed RGB SHA-256 |
|---|---:|---:|---|
| map32 | 6 | 0 / 344,064 | 2b42793a4e964751c44c6bd8dc13a588fb28a833f278c8d7030fd42675b1c8e5 |
| map64-scroll | 6 | 0 / 344,064 | 103e05cff9788cfc914b3c48d0cbf0a9ede24ec1ecaeb117d179dbef8aaa65c2 |

All repeated observed pictures were byte-identical within each scene
and all 688,128 native pixel replication blocks were internally exact.
Neither strict RGB nor the separate digital-class placement passed.
For example the map32 expected red level 0 mapped to eight observed
red intensities (0–252), not one. The mismatch therefore cannot be
explained by a simple common per-channel expansion curve alone at these
fixed coordinates. Capture/display positioning, fixture VDC initialization
and oracle assumptions remain unresolved; no inference of a core fault
or handheld behavior. We did not adjust the coordinates after observing
the mismatch, modify fixture/emulator source, or weaken the gate.

The original native entrypoint exited 1 for these recorded differences and
77 if an approved executable or decoder was absent. Generated cartridges
and recordings remained in temporary scratch and were removed.


## Follow-up: independently derived active display origin

**Host, January 2, 2027.** The exact preceding baseline was reproduced with
the same Mednafen, dependency and decoder hashes. Both original frame
hashes and the zero exact RGB/class-failure results matched.

To resolve the coordinate assumption, we inspected the exact Debian
1.32.1+dfsg-2 source release, rather than searching for the offset that
best fit the observed picture. Its public package descriptor
[mednafen_1.32.1+dfsg-2.dsc](https://deb.debian.org/debian/pool/main/m/mednafen/mednafen_1.32.1+dfsg-2.dsc)
lists SHA256
`2d06d665141f7e4f8a93e15d88c903ff47521829c227c1f9b52ebbba14da7969`
for [the original source tarball](https://deb.debian.org/debian/pool/main/m/mednafen/mednafen_1.32.1+dfsg.orig.tar.xz)
and
`92149a31adb4c75c063a3b2ab056cb2bb263a7e1d319f40e804df2ec06e4d495`
for [the Debian packaging tarball](https://deb.debian.org/debian/pool/main/m/mednafen/mednafen_1.32.1+dfsg-2.debian.tar.xz).
Both hashes were checked; the sole Debian patch is a shader spelling
correction, with no change to VCE/VDC code. No source was modified, built,
or included in birdOS.

Source derivation for these fixed fixture register values:

- The two original programs both write VSR (reg 12) = 0x1702 and VDW
  (reg 13) = 223. The VDC source
  `src/hw_video/huc6270/vdc.cpp` counts VSW as 2+1=3 lines and VDS
  as 23+2=25 lines, then enters active display (VDW) for 224 lines.
- In `src/pce/vce.cpp`, the VCE scanline index resets to zero after
  the three-line VSYNC interval (4095 master clocks / 1365 clocks
  per line). This positions the active start at indexed scanline
  3+25−3=25; its frontend capture position is relative to indexed line 14
  (the source adds 14 to the configured `pce.slstart`).
- Therefore the correct native active interval is configured
  `pce.slstart=11`, `pce.slend=234` inclusive. The old 0..223
  interval included pre-active rows and omitted the bottom rows.
  The independently written [PCE hardware programmer notes](https://github.com/asterick/TurboSharp/blob/master/Text/pcetech.txt)
  also describe the corresponding VSW=2/VDS=0x17 display start
  at raster line 25.
- No horizontal offset change is needed: at the fixture's 5 MHz
  setting with horizontal overscan disabled, the source crop origin
  is 32 dot-clock positions and its fixed 1024-wide recording uses
  four copies per 256-wide active pixel. The existing adapter
  checks every replicated block.

The native entrypoint now decodes the literal setup register values
and asserts the exact fixed timing contract before setting the two
capture options. Neither emitter, geometry oracle, exact RGB counter,
nor the all-eight-class monotone-bijection/stability gates changed.
There was no autocrop, shift search, tolerance change or fitted image.

Replayed the unchanged two original cartridges twice each on the
same pinned native release, with the same four-second capture and three
fixed late frame indices per initialization:

| Scene | Frames | Exact digital-color placements | Exact rounded-linear RGB pixels | Unscaled observed RGB SHA-256 |
|---|---:|---:|---:|---|
| map32 | 6 | 344,064 / 344,064 | 32,064 | 2ab20eea98aaca5941af61308be930d5ba0bee8ce1fe6add53b1ef0b0b6e8ec2 |
| map64-scroll | 6 | 344,064 / 344,064 | 32,040 | 1d263cf0e5ceb7d22539dacceb4d81b92f5ea2a5f5d0e5ee3234486243907c0b |

All **688,128 digital-color placements** and all 688,128 replication
blocks passed. Both scenes repeated byte-identically. Across all scenes,
frames and R/G/B channels, each of the eight independent digital classes
maps consistently to the distinct observed levels 0,36,72,108,144,180,
216,252. The rounded-linear RGB visualization yielded only 64,104 exact
pixels because its levels differ; it remains separately reported, not
called analog RGB equivalence. The native gate exits 0. The independent
fixture-only check still passes all 114,688 original color values with
unchanged ROM and oracle hashes.

This resolves the historical class mismatch as an adapter coordinate
error for the tested native release. It is not a change to emulation,
nor validation of the birdOS-selected core, physical console, timing,
different display modes, CD expansion, or analog color.
The downloaded packages/source archives and generated captures remained
disposable and were removed.
