# Screen Colors package reproducibility (CF1)

**Host, verified:** the unmodified `apps/screen/build.sh` recipe
built twice with copied independent source roots, file mtimes and
SOURCE_DATE_EPOCH set to 946684800 and 1577836800. A second pair
through the existing package reproducibility test passed the same
check. Debian GCC 14.2.0 AArch64 cross toolchain; the dynamic app and
static helper were linked. Neither executable was run, and no screen
settings, device or installed state was touched.

All four regular files, modes and 751,152 package bytes match exactly.
No first differing byte, so no production recipe correction is needed.

| Output | Bytes | Mode | SHA256 |
| --- | ---: | --- | --- |
| bin/screen | 68,272 | 755 | 5d88a8bdee20c6e0e52cb7ed15e583e734a41fcb3fe48716b58606e78cf0757d |
| bin/screen-apply | 663,552 | 755 | 39b5663995252ec0a9b584a388ae1442267b3b81ba33288c9f83302bef275b42 |
| LICENSES/birdOS-GPL-2.0.txt | 18,092 | 644 | 8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643 |
| LICENSES/qrcodegen-MIT.txt | 1,236 | 644 | adf9fc352901c471b16017816d79d509299fd402488964781b01563478ee3834 |

The existing gate now includes the actual Screen Colors recipe. Replay
with an AArch64 compiler and complete cross sysroot:

```sh
python3 kernel/rocknix/tests/test-conformance-app-reproducibility.py --app screen --compiler /path/to/arm64-cc
```

This is package construction reproducibility with a shared pinned
toolchain, not independent compiler/toolchain provenance or runtime
display behavior.
