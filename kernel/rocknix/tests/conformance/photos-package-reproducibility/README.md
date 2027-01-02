# Photos package reproducibility (CF1)

**Host, verified input/source and baseline package builds.** The actual
`apps/photos/build.sh` ran twice with independent copied checkouts, source
trees and scratch directories, and SOURCE_DATE_EPOCH values 946684800 and
1577836800. Existing extracted source trees matched the seven repository
`apps/photos/upstream.tsv` pins and the explicit extracted tree SHA256s in
the test. Toolchain: Debian Clang 19.1.7 targeting AArch64, LLD, Debian
cross glibc/C++ headers, CMake 3.31.6. The existing cloud compiler wrapper
disables build IDs; this is not a cross-toolchain identity claim.
No game/media/user data or device was used. No release package or signature.

| Unmodified package | First build | Second build | First differing byte (zero-based) |
| --- | ---: | ---: | --- |
| bin/photos | 942,672 | 942,672 | 4,864 |
| bin/photos-heic | 2,090,896 | 2,090,896 | identical |
| 10 notices | identical | identical | identical |

All 12 regular-file names and modes matched. The two original recipe
builds finished in 4m14s / 4m18s (concurrent, two jobs each, cloud build
time not handheld performance). The differing executable embeds an
absolute path to the pinned stb_image.h in assertion metadata; the
decode object also differs at byte 40. The fix preserves the assertions
and maps only checkout/source path prefixes during final application
compilation. With this change the separate decode objects are identical
(70,320 bytes), and final-link replays against the two independently
built static library closures produce identical Photos executables of
942,608 bytes (SHA256:
`c3bc6e1c8ed1ff6880197cd0fda432d8eee1826403a8ba104f23bb2ca07ea476`).
No decoder or linker optimization settings were changed.

The standalone test exercises the complete package recipe, comparing
all regular-file names, modes, bytes and first differing offsets. It
uses local pinned source trees (never fetches automatically), checks
their content hashes and the recipe revisions, and accepts explicit
AArch64 compiler wrappers:

```sh
python3 kernel/rocknix/tests/test-conformance-photos-package-reproducibility.py \
  --inputs /path/to/extracted-pinned-photos-sources \
  --cc /path/to/arm64-cc --cxx /path/to/arm64-cxx --jobs 4
```

The input directory must contain libjpeg-turbo, zlib, libpng,
libwebp, stb, libde265 and libheif. The tree hashes are not tar archive
hashes. The test returns 77 when build facilities or source directory
are unavailable; identity mismatches are errors.

**Host, verified changed recipe:** the standalone gate completed two
fresh builds in 149.2s and 137.4s (sequential, four jobs each). Both
produced exactly 12 regular files: 3,193,194 total bytes, identical
relative names, mode bits and bytes. Both Photos executables match the
above SHA256; the 2,090,896-byte unchanged HEIC helper SHA256 is
`bc0bdf14c2183d4fd8a30a33a3d08329bd89d0e3312d7572114d437f08ee0524`.
All ten notices still match the original packages. There is no first
differing byte after the correction. This evidence covers host
package construction, not real image execution or hardware
performance.
