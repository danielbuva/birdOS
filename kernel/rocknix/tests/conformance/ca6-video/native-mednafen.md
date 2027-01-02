# CA6a — independent native replay, 2027-01-02

The four unchanged original CA6a cartridges were executed in official Debian
Mednafen 1.32.1+dfsg-2+b1 native x86_64 (not birdOS's pinned core). The exact
package and three dependency pins and rootless extraction commands are in
[CA6b native host setup](../ca6-audio/README.md#verified-independent-native-replay-2027-01-02).
The executable SHA-256 is
`f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814`.

From the repository root, after that disposable extraction (adjust scratch):

```sh
LD_LIBRARY_PATH="$scratch/pkg/usr/lib/x86_64-linux-gnu" python3 -B kernel/rocknix/tests/test-conformance-ca6-video-native.py --mednafen "$scratch/pkg/usr/games/mednafen" --mednafen-sha256 f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814 --workers 3 --seconds 4
```

The documented [Mednafen lossless qtrecord facility](https://mednafen.github.io/documentation/mednafen.html)
uses PNG RGB24, via headless SDL dummy output and a fresh temporary HOME.
Host ffmpeg/ffprobe 7.1.6-0+deb13u1 SHA-256:
`51ed6e2755d9e0a99607670e0783784be02bde417c933e7fc41ec5693b450983`
and `026397cbb06826b42acfaf121526b77b4b08645ef4dd394a43ac0d0b8233f5b1`.
The four-second collection interval is bounded wall time, not console timing
or performance. Each capture is finalized with SIGINT; three deterministic
late frames (zero-based 60, 80, 100) from each of two fresh processes per
cartridge are decoded without color transformations.

## Active area

An initial default SMS capture was 256×240: the top and bottom 24 rows were
uniform white backdrop, and all 192 interior rows had eight palette colors.
This was determined from the observed frame alone, before comparison with
the oracle. The published [SMS scanline settings](https://mednafen.github.io/documentation/sms.html)
select the symmetric active area with `-sms.slstart 24 -sms.slend 215`. This
setting was used for both SMS fixtures; GG has the built-in 160×144 active
viewport. Final captured geometries are 256×192 SMS and 160×144 GG. No
shift search, post-capture crop, scaling interpolation or palette correction
is performed; every active pixel is compared. Any replicated capture pixels
would have to agree throughout the complete integer rectangle.

## Results

Both strict RGB888 and independent channel-extreme placements matched every
pixel. Native SHA-256s equal the previously committed independent oracle
hashes (every one of six frames for each scene). Common digital-extreme map
is exactly 0→0 and 255→255 for both devices.

| Original scene | Pixels per frame | Exact RGB across 6 frames |
|---|---:|---:|
| SMS 8×8 | 49,152 | 294,912 |
| SMS 8×16 | 49,152 | 294,912 |
| GG 8×8 | 23,040 | 138,240 |
| GG 8×16 | 23,040 | 138,240 |
| Total | 144,384 | 866,304 |

All 866,304 comparisons passed with zero mismatches, exact repeated native
frame hashes and matching active geometry. These are the original tests for
background scroll, palette and foreground priority, tile flips, overlapping
sprites, 8×8/8×16 sprites, border mask and handheld viewport. No emulator or
original fixture implementation changed. Absolute intermediate DAC values,
dynamic raster changes, other video modes, exact birdOS provider and hardware
remain open. No real ROM, saves, BIOS or device. Generated cartridges and
recordings removed; default native entrypoint skips 77 without a pinned
executable, and strict RGB failure is reported separately from digital
placement differences.
