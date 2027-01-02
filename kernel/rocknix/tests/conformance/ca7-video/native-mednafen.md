# CA7a — independent native replay, 2027-01-02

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

This is a **failed native comparison**, not an emulator bug diagnosis, and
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

The native entrypoint exits 1 for these recorded differences and exits
77 if an approved executable or decoder is absent. Generated cartridges
and recordings remained in temporary scratch and were removed.
