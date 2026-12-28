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
