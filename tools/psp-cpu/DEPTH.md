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

| Batch | Control | With `--depth` | Memory off | Memory on |
|---|---:|---:|---:|---:|
| Small and degenerate | 401,708 | 440,238 | 45,135 | 46,111 |
| Dense from left edge | 200,887,719 | 202,273,166 | 21,765,001 | 21,766,537 |
| Diagonal strips | 130,308,778 | 61,222,936 | 1,371,222 | 1,372,758 |
| Mixed clipping and winding | 46,927,213 | 36,121,369 | 2,989,940 | 2,990,572 |
| Widths near group boundaries | 20,614,982 | 18,697,019 | 289,866 | 291,388 |
| Large positive and negative slopes | 233,138,046 | 208,690,765 | 18,155,704 | 18,157,222 |

## Skipping the empty left side

The original loop tests coverage in four lanes and crosses to scalar
registers for each group, even before a triangle starts. The optional
[`--depth` patch](patches/depth.patch) tests eight groups at once before
the first covered group. For **each lane**, at least one edge must be
negative both here and 32 pixels to the right. Different lanes can use
different edges. With a signed 16-bit slope, 32 times the slope has
magnitude at most 1,048,576. In this interval a linear edge with negative
endpoints cannot have crossed into the nonnegative half of the 32-bit
range and back, even with wrapping arithmetic. Wider slopes use the
original loop. All eight depth additions still execute in sequence to
keep the same rounding. The test leaves the last group to the old loop.

Both binaries produced the SHA-256 above and `cmp` found no difference.
The comparison caught the one-bit fault. A variant that also tested for
skips inside the normal loop needed 223,882,996 instructions on dense
input. Duplicating the entire loop for narrow bounds raised memory
instructions on the small case to 58,311. The retained patch still adds
9.6% to the small case and 0.7% to dense input. The gain depends on the
amount of empty space to the left and on the cost of the eight dependent
floating-point additions.
