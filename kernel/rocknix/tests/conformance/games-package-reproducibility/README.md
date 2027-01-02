# Free Games package reproducibility (CF1)

**Host, verified:** the actual `apps/games/build.sh` compiles the
birdOS-owned catalog interface from the repository's text metadata
and generates the catalog header at build time. No games, artwork
or other content were obtained, built or executed; no card or user
data was accessed. GCC 14.2.0 AArch64 cross toolchain. Independent
copied source roots, filesystem timestamps and SOURCE_DATE_EPOCH
of 946684800 and 1577836800.

The first pair of unmodified builds had matching output names and
modes, identical 199,504-byte executable sizes, but a differing
binary (first differing byte 208 in the standalone gate; 640 in a
separate pair of named roots where the GNU build ID differed).
The latter pair contains an absolute qrcodegen.c path in assertion
metadata. Generated header and both notices match. The one-line
application recipe fix maps the checkout root with
`-ffile-prefix-map`; assertion text and checks remain present, the
diagnostic path is relative. No decoder, package runtime or
compiler optimization settings were changed.

Two full builds of the corrected recipe through the existing
extended reproducibility gate produce identical package files,
mode bits and separately generated header. There is no differing
byte. The actual package is 218,832 bytes; the separately generated
catalog header is 336,719 bytes (not an installed file).

| Output | Bytes | Mode | SHA256 |
| --- | ---: | --- | --- |
| bin/games | 199,504 | 755 | 1f745499b2f6bfdbbe2d67a4471309aee5dffab1c23d24e62192f45e997eadd2 |
| LICENSES/GPL-2.0.txt | 18,092 | 644 | 8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643 |
| LICENSES/qrcodegen-MIT.txt | 1,236 | 644 | adf9fc352901c471b16017816d79d509299fd402488964781b01563478ee3834 |
| generated catalog header | 336,719 | comparison only | 6042d0ed6203e1b6f19ffd16fd4e24370e368b3bec88aa27d499f236b53e14fb |

Replay with the same cross toolchain:

```sh
python3 kernel/rocknix/tests/test-conformance-app-reproducibility.py --app games --compiler /path/to/arm64-cc
```

**Remaining:** Guide's MuPDF 1.28.7 pinned source archive/tree was
unavailable in the cloud workspace (Spleen is present), so no
complete Guide package is claimed. Notes has no standalone
application recipe; callers should validate its integrated build
separately. No runtime or device behavior claims follow from these
package comparisons.
