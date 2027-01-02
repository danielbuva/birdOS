# CA5a — independent native replay witness, 2027-01-02

The six unchanged original CA5a cartridge fixtures were run by the official
Debian Mednafen 1.32.1+dfsg-2+b1 native x86_64 emulator (GPL-2+), not birdOS's
pinned core, physical hardware, or an updated implementation. See
[CA5b native host setup](../ca5-audio/README.md#actual-host-stand-in-2027-01-02)
for the exact package URL and all four verified package/dependency hashes.

From the repository root, after that disposable extraction:

```sh
LD_LIBRARY_PATH="$PWD/md-host/mednafen/usr/lib/x86_64-linux-gnu" python3 -B kernel/rocknix/tests/test-conformance-ca5-vdp-native.py --mednafen "$PWD/md-host/mednafen/usr/games/mednafen" --mednafen-sha256 f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814 --workers 3 --seconds 4
```

Host ffmpeg/ffprobe 7.1.6-0+deb13u1 were used to decode the lossless PNG
video recording. Their SHA256 values were respectively
`51ed6e2755d9e0a99607670e0783784be02bde417c933e7fc41ec5693b450983`
and `026397cbb06826b42acfaf121526b77b4b08645ef4dd394a43ac0d0b8233f5b1`.
The script reports the versions/hashes in each invocation. The decoder is not
used to interpolate or correct any colors.

The [Mednafen documented `-qtrecord` facility](https://mednafen.github.io/documentation/mednafen.html)
records the emulator's RGB output with its PNG codec, via normal headless SDL
dummy video/audio and isolated temporary HOME. An elapsed four seconds is a
bounded collection interval, not an emulated timing/performance claim.
SIGINT finalizes the normal recording. Decode three predetermined late
frames (zero-based 60, 80 and 100), in two independent processes per scene.

Both H32 and H40 were recorded as 1280×448 RGB888. A native H32 256×224 pixel
therefore occupies a 5×2 rectangle; H40 320×224 occupies a 4×2 rectangle.
Every replicated pixel in each such rectangle must be byte-identical; the
test never interpolates, searches shifts, or crops. The resulting unscaled
pixels are compared position by position to the original independent oracle.

The strict RGB gate from CA5a remains unchanged. This stand-in uses 238 for
the oracle's 255 maximum, with zero exactly matching, **so strict RGB did
not pass**. The separate digital-class gate requires a consistent common
mapping from each oracle digital channel extreme (0/255) to zero or a single
nonzero observed intensity at every pixel across all scenes, both trials and
all three late frames. No arbitrary per-scene or per-color permutation is
allowed; no location of an observed color can change. This gate verifies
placement, not absolute DAC calibration.

| Scene | Native pixels per frame | Exact RGB matches per frame | SHA-256 of unscaled observed RGB |
|---|---:|---:|---|
| h32-full | 57,344 | 4,878 | 455b6a886b912ae1377b4173d4a322de061ff47d85346e3b3d95fc8a7c7ca9db |
| h40-full | 71,680 | 5,902 | 787f21b4df448ccaccad6d07a3639daf2f7b8f1cebc4fa14a318e284c5bbb0ad |
| h32-cell | 57,344 | 4,858 | c3263a6b2452bf898e32c14dfc6d881e44334cf9b3a684135e44973f93955765 |
| h40-line | 71,680 | 5,886 | 8eceb65b2624ad2195611d59bf6ac6bcbe51643cda8986a51720425adb4d5fa6 |
| h32-columns | 57,344 | 4,883 | 9d8712998edb64fce3cbd3af6f43002ddc47bd73fc63ad3986d8dd5e24b23c69 |
| h40-columns | 71,680 | 5,907 | 192b1f2cb61bd3426ed8058bb6c8015130bd898c41bff994d68689825104245a |

Across all 36 observed frames, 2,322,432 native pixel positions matched
digital classes with one global 0→0, 255→238 mapping; 193,884 were strictly
identical RGB. Every repeated recording block was internally identical, and
all six per-scene hashes were identical across all six sampled frames.
No changes to emulator, original fixtures, or the existing exact pixel gate.
This does not establish absolute color fidelity, dynamic raster changes,
uncovered display modes, physical device behavior, or the exact birdOS core.
All generated cartridges and recordings were deleted; only source and
evidence are retained. The native entrypoint reports skip77 when the approved
executable or decoder facility is not supplied.
