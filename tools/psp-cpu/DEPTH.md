# Checking the depth worker

The [handheld profile](PROFILE.md) found a separate depth thread busy in
one scene. Only titles with the compatibility flag use that path. None of
the ten homebrew loads exercised it on GLES. Their picture totals exclude
this worker. The native DepthRaster test exercises constant depth. The
additional [driver](profile/depth.cpp) checks changing depth directly.

Run from the directory containing `count.so`. Use AArch64 builds with
`--probe --work` on both sides. The driver links the release build's actual
DepthRaster object. Each run writes about 309 MiB of local comparison data.

```sh
"$lab/profile/check-depth.sh" base build depth-control
"$lab/profile/check-depth.sh" other other-build depth-candidate depth-control
```

Six sets of 192 calls cover 4,608 triangles in groups of four. Each set
uses all three depth comparisons and both vertical resolutions. The
initial buffer varies and the gradients include values close to rounding
boundaries. Each call writes out all three triangle counters and the
whole 512×274 depth buffer including row padding and two guard rows.
Compare all 323,237,376 bytes, including untouched pixels. A separate
copy flips one depth bit at (240, 136) in the first record. The comparison
must find the difference at byte 139,757 (one-based).

The control SHA-256 was
`2aa0dd25fcbbbcece8b24aab66273f1e335c4e0b23f64c60d286e321525d019d`.
Counts are AArch64 instructions inside DepthRaster4Triangles under QEMU,
excluding the test driver and file writes. Each row is a batch of calls.
Measure time and power on the device separately from the emulation thread.

| Batch | Control | Memory instructions |
|---|---:|---:|
| Small and degenerate | 401,708 | 45,135 |
| Dense from left edge | 200,887,719 | 21,765,001 |
| Diagonal strips | 130,308,778 | 1,371,222 |
| Mixed clipping and winding | 46,927,213 | 2,989,940 |
| Widths near group boundaries | 20,614,982 | 289,866 |
| Large positive and negative slopes | 233,138,046 | 18,155,704 |
