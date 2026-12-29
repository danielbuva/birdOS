# Project clipped triangles into the GLES vertex buffer

On the homebrew `geometry` load, [`--project`](patches/project.patch)
removed **336 calls to memcpy totaling 1,906,560 bytes**. The
emulation thread saved 39,052 instructions over pictures 2–16,
about 0.2%. The cost of filling the output is still there.
The [handheld recording](COPIES.md#scene-1-on-the-handheld) identifies
the caller in `DrawEngineGLES::Flush`. It does not identify the mix
of guest primitives. This test closes one more route through that
caller, without predicting how often it occurs on a device.

## What moves

In the software transform path, triangles can be culled or clipped.
Clipping can append vertices. Keep the original scratch space for
that work. On non-through triangles outside clear mode, defer the
last projection until the result and its vertex count are known.
For a positive indexed result, reserve exactly that many 40-byte
vertices before applying any further state. Read the scratch array
and write the final buffer in order. Keep the viewport operation
order and original W. Copy UV, fog and both colors bit for bit.
The arrays must be disjoint. No load from the destination is needed.

The switch is off by default. Alone it targets PPSSPP's local GLES
push buffer. With [`--mapped`](STREAMS.md#write-to-a-mapped-vertex-buffer)
it can write to GL storage. Keep the normal path for indices and
the original projection for other backends. [`--rects`](RECTANGLES.md)
also reserves a vertex range before the final push. When both are
requested, [enable.sh](enable.sh) first applies the rectangle change,
[shares its final guard](patches/combined/rects-project.patch) with
the triangle path and applies `--project` in the same patch set.
The two primitive tests are mutually exclusive.

## Cost on the geometry load

The [libc entry trace](COPIES.md#counting-calls-at-the-loaded-libc-entry)
on the emulation thread found four copy sites in `DrawEngineGLES::Flush`.
The other three retained their call counts and byte totals. The largest
copy at the projected site was 5,760 bytes.

| Pictures | Calls off → on | Bytes copied off → on | Instructions in libc off → on |
|---|---:|---:|---:|
| 1 | 21 → 0 | 120,960 → 0 | 15,246 → 0 |
| 2–16 | 315 → 0 | 1,785,600 → 0 | 225,170 → 0 |

Use the [single-switch procedure](EXPERIMENTS.md#comparing-one-switch)
with `geometry` and GLES. The final loop moves out of
`ProjectClipAndExpand`, so add its exclusive count to the exclusive
flush count on both sides. The next two columns are whole
emulation-thread totals in the interval. Mean and peak instructions
are per picture. CPU is the host mean / slowest sample in ms over
three passes under QEMU on a shared computer. Picture numbers
are in parentheses. These runs exclude the softpipe drawing thread.
Neither the counts nor these noisy clock samples measure A53 time.

| Build | Pictures | Project + flush | Instructions | Memory ops | Mean instructions | Peak instructions | CPU |
|---|---|---:|---:|---:|---:|---:|---:|
| Off | 1 | 286,911 | 4,994,571 | 1,464,253 | 4,994,571 | 4,994,571 (#1) | 84.92 / 98.94 (#1) |
| Off | 2–16 | 2,224,422 | 19,283,661 | 6,191,133 | 1,285,577 | 2,356,025 (#2) | 18.23 / 42.61 (#2) |
| Unrolled trial | 1 | 285,851 | 4,993,610 | 1,468,938 | 4,993,610 | 4,993,610 (#1) | 257.68 / 312.23 (#1) |
| Unrolled trial | 2–16 | 2,211,523 | 19,272,940 | 6,260,876 | 1,284,863 | 2,354,931 (#2) | 27.74 / 70.88 (#6) |
| Project | 1 | 284,213 | 4,991,972 | 1,462,890 | 4,991,972 | 4,991,972 (#1) | 182.37 / 259.79 (#1) |
| Project | 2–16 | 2,184,925 | 19,244,609 | 6,170,811 | 1,282,974 | 2,353,254 (#2) | 24.81 / 79.62 (#2) |
| Project + mapped | 1 | 284,213 | 4,991,777 | 1,462,822 | 4,991,777 | 4,991,777 (#1) | 152.26 / 201.83 (#1) |
| Project + mapped | 2–16 | 2,185,848 | 19,245,014 | 6,170,612 | 1,283,001 | 2,353,157 (#2) | 21.83 / 39.88 (#2) |

An earlier four-vertex unrolled loop saved just 10,721 instructions
on pictures 2–16 and added 69,743 memory operations. It was dropped.
With GCC 14.2 at `-O2` the simpler loop with disjoint pointers took
108 bytes of code instead of 512. It removed 20,322 memory operations
in the same interval. CPU peaks rose on the shared host. There is no
basis for assuming the saved copy translates directly into saved time.

## Check both outputs and bounds

Build the [control and candidate](README.md#measurement) one at a
time with `--vertices`, adding `--project` only to the candidate.
Use absolute paths and run beside `count.so`. The last command
compiles a standalone AArch64 check with the matching cross compiler.

```sh
"$lab/profile/compare-vertices.sh" --count "$control_build" "$candidate_build"
"$lab/profile/compare-rectangles.sh" "$control_build" "$candidate_build"
"$lab/profile/check-project.sh" "$candidate_source" "$PWD/project-check"
```

* The triangle check includes the deferred projection and checks
  guards before and after the actual output. All 9,060,538 bytes
  matched across 6,144 draws, 216,154 vertices and 6,701 clipped
  triangles. It detected the planted change at byte 37. The
  rectangle control caught all three planted changes. The triangle
  unit alone goes from 91,898,499 to 92,874,821 instructions because
  the control ends before its GLES copy. Use the next test for
  the full operation.
* [The guarded comparison](profile/project.cpp) extracts both
  functions from the patched source. It runs the original projection
  plus memcpy against the new loop with read-only input. It places
  the arrays by both page boundaries at offsets 0, 4, 8 and 12
  bytes. Cases include signed zero, subnormal values, infinities,
  distinct NaNs, arbitrary attribute bytes and counts up to 65,536.
  All 5,880 trials matched, including the guards around 3,434,304
  vertices (137,372,160 payload bytes). A one-bit change to the
  last byte of a 144-vertex output failed exactly one trial.

Only ordinary finite inputs at zero offset contribute to these
paired, out-of-line counts. The larger bucket includes 65,535
and 65,536 vertices. Use this bucket only to assess boundary cases.

| Vertices per call | Cases | Instructions off → on | Memory operations off → on |
|---|---:|---:|---:|
| 1–15 | 312 | 43,128 → 36,552 | 14,952 → 12,408 |
| 16–99 | 144 | 77,712 → 70,992 | 28,128 → 25,056 |
| 100–65,536 | 34 | 4,186,970 → 3,907,474 | 1,535,136 → 1,395,456 |

## Check the driver buffer

Use [the access probe](STREAMS.md#count-producer-reads-and-writes)
with `--only geometry` on the default ELF set. Add `--project`
and `--mapped` to the candidate and pass `--mapped --routes --access`
with the plugin path to `streams.py`. Leave `--decode` off.
The candidate and the control submitted 2,505,312 vertex bytes,
including 598,752 already coming directly from the hardware transform
decoder. The other 1,906,560 now came straight from projection.

| Trial | Vertex bytes mapped | Producer store bytes to vertex buffer | Index bytes mapped |
|---|---:|---:|---:|
| Control | 0 | 2,710,912 | 0 |
| Both switches | 2,505,312 | 2,704,896 | 0 |
| All maps fail | 0 | 2,704,896 | 0 |
| Alternate failures | 1,255,872 | 2,704,896 | 0 |

All four trials matched 16 vertex and 16 index chunks apiece,
including all 142,848 index bytes. The reader rejected a planted
bit change in each stream in each trial. There were no reads of
the mapped destination by the producer. Store widths can overlap,
so the store count can exceed submitted bytes. The [mapping
limitations](STREAMS.md#write-to-a-mapped-vertex-buffer) still apply.

Independent of the stream probes, `--project` and `--project --mapped`
each matched 1,116,025,728 bytes across 16 pictures in the ten
fields. The marker-free executables caught all 20 injected field
errors in each comparison. Check mapping availability, driver wait
time, CPU store cost and the slowest picture on hardware before
considering enablement.

### How many stores

Counting producer accesses explains why fewer copied bytes need
not give faster writes to a mapping. The new loop emits two
16-byte fields and an 8-byte tail per vertex. The old bulk copy
could span vertex boundaries. The same final vertex stream now
took **23,456 more stores** by QEMU's memory callbacks, even
though the sum of their widths fell by 6,016 bytes. The extra
stores occurred with and without successful mapping.

| Pictures | Stores off → project + mapped | Store bytes off → project + mapped |
|---|---:|---:|
| 1 | 10,716 → 12,207 | 171,456 → 171,120 |
| 2–16 | 158,716 → 180,681 | 2,539,456 → 2,533,776 |

These cover the push buffer only. They exclude writing projected
positions into the old scratch array and reading that array back
for the copy. The [entire thread](#cost-on-the-geometry-load)
executed fewer memory instructions. Neither count gives the
number of transactions on the memory bus.

## Coverage of the single switch

With `--project` alone, the [coverage check](README.md#recheck-the-coverage-totals)
verified **35,712,828,416 bytes on 512 pictures** from 16 ELFs
on both renderers (`--expect 16 32`). They included 267,386,880
picture bytes and 3,134,464 sound bytes. The checks caught 640
external and 20 in-process faults. With and without `--mapped`
the projection builds passed all 12 native tests and matched 13
screenshots including alpha. Both reproduced the control's full
comparison output, including 14 failures out of 74 upstream tests
and three failures out of eight branch tests.

### An unrelated difference in generated code

The [call trace](BLOCKS.md#when-a-different-link-changes-translated-calls)
showed that the `--project` capture executable placed `MIPSInterpretTrampoline`
on a 4 KiB boundary. The control and the executables without
probes did not. The ARM64 emitter could omit an address addition
at every far call to this entry. This happened on both renderers,
including the software renderer where the GLES patch was inactive.

| GLES input | Pictures | Whole thread change | Change inside translated blocks | Rest of the thread |
|---|---|---:|---:|---:|
| Vector | 1 | −15,654 | −14,336 | −1,318 |
| Vector | 2–16 | −227,402 | −229,376 | +1,974 |
| SDK skin | 1 | −3,394 | −1,760 | −1,634 |
| SDK skin | 2–16 | −22,678 | −25,440 | +2,762 |
| Geometry | 1 | −2,599 | 0 | −2,599 |
| Geometry | 2–16 | −39,052 | 0 | −39,052 |

Do not credit the vector or skin block differences to projection.
The geometry result has no such difference. All other inputs
also retained their original translated block counts. The fixed
helpers had identical instruction counts throughout.

These tables complete the [geometry results](#cost-on-the-geometry-load).
They retain the raw counts, including placement effects. Arrows
are off → project. CPU is the mean / slowest host sample in ms,
with picture numbers, from the three shared-host timing passes.
Software rendering can move tile work between threads. The GLES
tables exclude the softpipe render thread.

<details>
<summary>GLES, 15 inputs</summary>

| Input | Pictures | Project + flush | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|---:|
| integer | 1 | 127,647 → 127,772 | 3,951,805 → 3,951,939 | 3,951,805 (#1) → 3,951,939 (#1) | 57.37 / 75.97 (#1) | 82.19 / 87.78 (#1) |
| integer | 2–16 | 187,993 → 189,854 | 1,394,848 → 1,394,943 | 2,473,184 (#2) → 2,473,307 (#2) | 5.06 / 22.69 (#12) | 3.39 / 13.74 (#2) |
| vector | 1 | 126,300 → 126,425 | 6,440,730 → 6,425,076 | 6,440,730 (#1) → 6,425,076 (#1) | 123.41 / 182.65 (#1) | 154.24 / 202.89 (#1) |
| vector | 2–16 | 188,521 → 190,288 | 3,560,020 → 3,544,860 | 6,378,881 (#12) → 6,350,503 (#12) | 20.27 / 96.17 (#2) | 16.55 / 112.14 (#12) |
| SDK skin | 1 | 235,161 → 235,166 | 6,466,329 → 6,462,935 | 6,466,329 (#1) → 6,462,935 (#1) | 86.49 / 100.87 (#1) | 119.84 / 153.88 (#1) |
| SDK skin | 2–16 | 1,161,031 → 1,161,652 | 1,667,972 → 1,666,460 | 2,715,961 (#2) → 2,714,263 (#2) | 25.51 / 83.30 (#7) | 26.35 / 89.07 (#12) |
| draws | 1 | 757,437 → 764,610 | 5,680,618 → 5,687,741 | 5,680,618 (#1) → 5,687,741 (#1) | 139.75 / 186.88 (#1) | 120.78 / 167.21 (#1) |
| draws | 2–16 | 9,914,295 → 10,029,164 | 3,403,499 → 3,411,309 | 6,168,529 (#12) → 6,183,138 (#12) | 17.54 / 83.22 (#12) | 15.99 / 39.80 (#16) |
| textures | 1 | 457,232 → 461,597 | 14,227,510 → 14,231,625 | 14,227,510 (#1) → 14,231,625 (#1) | 100.18 / 117.12 (#1) | 118.36 / 130.03 (#1) |
| textures | 2–16 | 5,087,457 → 5,152,942 | 12,552,090 → 12,553,698 | 13,358,286 (#16) → 13,365,253 (#16) | 30.81 / 57.86 (#2) | 45.38 / 118.20 (#11) |
| sas | 1 | 126,527 → 126,652 | 4,613,507 → 4,613,582 | 4,613,507 (#1) → 4,613,582 (#1) | 86.47 / 109.89 (#1) | 80.09 / 91.55 (#1) |
| sas | 2–16 | 189,652 → 191,499 | 2,147,636 → 2,147,753 | 3,252,634 (#2) → 3,252,858 (#2) | 5.60 / 31.96 (#2) | 5.15 / 18.06 (#2) |
| calls | 1 | 126,263 → 126,388 | 14,382,994 → 14,383,165 | 14,382,994 (#1) → 14,383,165 (#1) | 166.07 / 226.83 (#1) | 273.64 / 317.87 (#1) |
| calls | 2–16 | 188,322 → 190,169 | 665,217 → 665,396 | 1,797,225 (#2) → 1,797,369 (#2) | 5.18 / 25.24 (#6) | 6.83 / 19.37 (#2) |
| vag | 1 | 126,828 → 126,953 | 4,878,262 → 4,878,347 | 4,878,262 (#1) → 4,878,347 (#1) | 74.68 / 88.27 (#1) | 84.83 / 88.78 (#1) |
| vag | 2–16 | 189,986 → 191,833 | 2,440,913 → 2,441,114 | 3,527,015 (#2) → 3,527,138 (#2) | 5.83 / 21.55 (#10) | 6.75 / 17.36 (#2) |
| atrac | 1 | 127,946 → 128,071 | 3,451,878 → 3,452,001 | 3,451,878 (#1) → 3,452,001 (#1) | 102.05 / 134.55 (#1) | 105.85 / 136.03 (#1) |
| atrac | 2–16 | 188,653 → 190,500 | 672,106 → 672,271 | 1,782,506 (#2) → 1,782,629 (#2) | 5.69 / 18.25 (#2) | 5.57 / 18.44 (#2) |
| transfer | 1 | 127,711 → 127,836 | 9,719,714 → 9,719,789 | 9,719,714 (#1) → 9,719,789 (#1) | 98.25 / 118.36 (#1) | 122.99 / 158.95 (#1) |
| transfer | 2–16 | 189,517 → 191,358 | 304,699 → 304,877 | 1,601,990 (#2) → 1,602,113 (#2) | 2.66 / 17.28 (#2) | 3.79 / 16.24 (#2) |
| Direct | 1 | 460,783 → 460,750 | 5,445,859 → 5,445,752 | 5,445,859 (#1) → 5,445,752 (#1) | 77.56 / 79.12 (#1) | 162.99 / 187.66 (#1) |
| Direct | 2–16 | 5,474,878 → 5,475,009 | 2,041,539 → 2,041,526 | 3,036,219 (#2) → 3,036,163 (#2) | 50.31 / 145.63 (#12) | 59.90 / 150.40 (#12) |
| Queued | 1 | 473,093 → 473,064 | 5,598,179 → 5,598,203 | 5,598,179 (#1) → 5,598,203 (#1) | 120.78 / 138.49 (#1) | 184.46 / 218.82 (#1) |
| Queued | 2–16 | 5,661,723 → 5,661,088 | 2,035,002 → 2,035,022 | 3,031,137 (#2) → 3,031,101 (#2) | 32.05 / 67.79 (#12) | 53.52 / 112.68 (#12) |
| Packed | 1 | 699,959 → 699,916 | 7,823,126 → 7,823,081 | 7,823,126 (#1) → 7,823,081 (#1) | 206.80 / 208.47 (#1) | 239.67 / 287.16 (#1) |
| Packed | 2–16 | 9,407,502 → 9,406,968 | 3,859,746 → 3,859,797 | 5,738,489 (#12) → 5,738,154 (#12) | 95.23 / 152.74 (#2) | 101.10 / 175.25 (#12) |
| sprites | 1 | 1,348,733 → 1,348,882 | 5,758,135 → 5,758,330 | 5,758,135 (#1) → 5,758,330 (#1) | 118.52 / 129.80 (#1) | 105.05 / 112.35 (#1) |
| sprites | 2–16 | 20,075,715 → 20,077,967 | 3,244,165 → 3,244,400 | 5,862,189 (#12) → 5,862,820 (#12) | 17.05 / 60.81 (#12) | 14.99 / 59.16 (#8) |
| limits | 1 | 135,798 → 135,879 | 3,226,990 → 3,227,064 | 3,226,990 (#1) → 3,227,064 (#1) | 123.51 / 128.72 (#1) | 69.29 / 79.98 (#1) |
| limits | 2–16 | 9,944,786 → 9,946,230 | 1,538,969 → 1,539,009 | 5,208,195 (#4) → 5,208,216 (#4) | 14.87 / 90.89 (#4) | 11.70 / 64.70 (#4) |

</details>

<details>
<summary>Software renderer, 16 inputs</summary>

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,115,950 → 2,922,982 | 3,115,950 (#1) → 2,922,982 (#1) | 44.20 / 71.27 (#1) | 41.79 / 43.98 (#1) |
| integer | 2–16 | 1,884,558 → 2,282,753 | 2,878,153 (#12) → 2,956,842 (#12) | 1.94 / 7.14 (#2) | 2.84 / 5.84 (#2) |
| vector | 1 | 5,260,157 → 5,399,541 | 5,260,157 (#1) → 5,399,541 (#1) | 49.29 / 65.82 (#1) | 60.08 / 64.14 (#1) |
| vector | 2–16 | 4,079,960 → 4,223,574 | 7,143,157 (#12) → 6,984,086 (#12) | 7.84 / 15.50 (#12) | 10.58 / 19.80 (#12) |
| SDK skin | 1 | 39,159,724 → 42,244,709 | 39,159,724 (#1) → 42,244,709 (#1) | 250.97 / 388.64 (#1) | 261.30 / 266.71 (#1) |
| SDK skin | 2–16 | 36,075,344 → 41,641,085 | 36,956,956 (#16) → 46,279,845 (#15) | 137.32 / 203.12 (#2) | 190.12 / 285.74 (#15) |
| draws | 1 | 5,331,108 → 3,975,028 | 5,331,108 (#1) → 3,975,028 (#1) | 44.99 / 56.60 (#1) | 46.22 / 54.81 (#1) |
| draws | 2–16 | 3,464,687 → 3,241,457 | 6,127,640 (#12) → 6,041,818 (#2) | 8.98 / 19.20 (#12) | 11.36 / 24.60 (#14) |
| textures | 1 | 18,027,956 → 10,368,612 | 18,027,956 (#1) → 10,368,612 (#1) | 77.05 / 89.08 (#1) | 83.95 / 105.04 (#1) |
| textures | 2–16 | 8,945,196 → 9,185,419 | 15,343,434 (#2) → 16,554,756 (#11) | 29.15 / 51.36 (#2) | 39.25 / 129.58 (#3) |
| sas | 1 | 3,425,962 → 3,445,380 | 3,425,962 (#1) → 3,445,380 (#1) | 48.15 / 52.95 (#1) | 46.44 / 54.71 (#1) |
| sas | 2–16 | 2,566,763 → 2,228,233 | 3,341,886 (#8) → 3,326,434 (#3) | 4.38 / 10.33 (#2) | 4.30 / 13.00 (#5) |
| calls | 1 | 13,195,080 → 14,219,528 | 13,195,080 (#1) → 14,219,528 (#1) | 189.08 / 197.17 (#1) | 180.39 / 202.25 (#1) |
| calls | 2–16 | 1,132,067 → 958,837 | 1,304,051 (#2) → 1,814,592 (#10) | 4.27 / 12.08 (#13) | 3.79 / 9.81 (#2) |
| geometry | 1 | 10,475,959 → 10,400,752 | 10,475,959 (#1) → 10,400,752 (#1) | 67.52 / 88.52 (#1) | 124.31 / 148.65 (#1) |
| geometry | 2–16 | 7,789,052 → 12,715,710 | 7,949,281 (#7) → 15,515,376 (#5) | 19.51 / 31.37 (#7) | 41.59 / 63.38 (#5) |
| vag | 1 | 3,510,336 → 3,690,943 | 3,510,336 (#1) → 3,690,943 (#1) | 45.13 / 58.06 (#1) | 58.77 / 76.86 (#1) |
| vag | 2–16 | 2,486,773 → 2,438,154 | 3,619,420 (#5) → 3,658,718 (#2) | 4.22 / 11.81 (#4) | 4.62 / 11.58 (#2) |
| atrac | 1 | 2,508,450 → 2,845,526 | 2,508,450 (#1) → 2,845,526 (#1) | 45.38 / 48.38 (#1) | 40.95 / 43.55 (#1) |
| atrac | 2–16 | 1,240,939 → 1,256,955 | 2,130,754 (#2) → 2,072,444 (#14) | 4.59 / 11.79 (#2) | 4.15 / 12.19 (#2) |
| transfer | 1 | 9,525,894 → 9,058,263 | 9,525,894 (#1) → 9,058,263 (#1) | 44.45 / 60.12 (#1) | 56.87 / 60.37 (#1) |
| transfer | 2–16 | 1,260,272 → 518,385 | 1,508,102 (#2) → 1,638,105 (#3) | 2.07 / 8.00 (#2) | 2.32 / 13.28 (#2) |
| Direct | 1 | 109,436,849 → 124,212,898 | 109,436,849 (#1) → 124,212,898 (#1) | 970.82 / 1139.05 (#1) | 721.00 / 775.23 (#1) |
| Direct | 2–16 | 110,822,642 → 115,801,215 | 170,788,394 (#12) → 171,393,284 (#12) | 697.35 / 1652.33 (#12) | 617.21 / 946.79 (#12) |
| Queued | 1 | 109,490,564 → 110,066,982 | 109,490,564 (#1) → 110,066,982 (#1) | 499.36 / 527.82 (#1) | 706.04 / 883.19 (#1) |
| Queued | 2–16 | 110,156,862 → 126,212,127 | 170,800,347 (#12) → 199,896,486 (#12) | 466.01 / 867.86 (#12) | 607.60 / 1040.12 (#16) |
| Packed | 1 | 149,157,097 → 147,081,071 | 149,157,097 (#1) → 147,081,071 (#1) | 701.21 / 853.39 (#1) | 925.17 / 1044.61 (#1) |
| Packed | 2–16 | 184,630,736 → 151,225,251 | 252,356,136 (#12) → 220,906,866 (#12) | 700.60 / 1064.81 (#12) | 827.43 / 1416.16 (#12) |
| sprites | 1 | 14,421,800 → 25,193,086 | 14,421,800 (#1) → 25,193,086 (#1) | 133.14 / 178.02 (#1) | 131.79 / 191.32 (#1) |
| sprites | 2–16 | 26,653,674 → 19,120,750 | 57,153,207 (#12) → 36,419,805 (#14) | 113.84 / 222.45 (#5) | 90.61 / 208.00 (#7) |
| limits | 1 | 2,041,644 → 2,138,521 | 2,041,644 (#1) → 2,138,521 (#1) | 61.99 / 72.75 (#1) | 51.21 / 55.73 (#1) |
| limits | 2–16 | 4,550,073 → 4,120,591 | 15,689,906 (#11) → 13,044,408 (#4) | 17.54 / 94.29 (#4) | 13.69 / 53.82 (#4) |

</details>
