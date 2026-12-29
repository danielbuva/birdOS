# Generated vertex loops on ARM64

[Measuring writes into the driver mapping](STREAMS.md#stores-to-driver-memory)
found 15,824,152 more store bytes with direct skinning than with mapping
alone across four weighted inputs. A generated decoder writes 16 bytes
for a 12-byte normal or position. The next write can cover the fourth
lane. Removing those overlaps is worth testing separately from removing
a copy.

## Check both ends of the buffer

Build both `PPSSPPUnitTest` executables with `--vertices` using the
[provider preparation and link layout](README.md#build-the-control).
Keep `--probe` and `--work` out of these two builds. Run beside
`count.so`, with a fresh output directory.

```sh
"$lab/profile/compare-decode.sh" control-build candidate-build
python3 -B "$lab/strides.py" --plugin "$PWD/count.so" --out guarded \
    --binaries control-build/PPSSPPUnitTest candidate-build/PPSSPPUnitTest
```

The [first comparison](profile/decode.h) uses finite floats, packed
integers and 257-vertex batches. The [second test](profile/strides.h)
requires 11,520 ARM64 decoders to compile. It crosses the following
choices and calls the generated functions directly.

* One to eight weights with three storage types.
* Texture coordinates absent or in one of three formats, with ordinary
  or environment mapping.
* Four color formats or no color. Three normal formats or no normal.
* Three position formats. Every case uses skinning in the decoder.

Each format gets one vertex and then 33. For both lengths the test
repeats the call at the two ends of a page, using the same input bytes.
Both pages have inaccessible neighbors. The source is read-only while
the generated loop runs. At the high end, the last 16 bytes are still
accessible for vector reads and stores. The test checks the prefix,
the output and the full tail, including the original last fourth lane.
Bytes beyond that lane must keep the canary. It also compares the
full-alpha flag.

The [reader](strides.py) requires the 46,080 calls to produce identical
counts at both page edges. It checks the order of formats, counts, strides,
alpha flags, untouched padding and every output byte against the control.
The result contains one copy per edge pair, 12,566,016 bytes with SHA-256
`77e0180f2d542c6581cd4fb36ab038d4a433754d043384cf5e7f1b82421e2e2f`.
It caught all four bit flips in the alpha flag, the first vertex, the
last fourth lane and the final byte of padding. The smaller comparison
caught its independent change at byte 17.

## Narrow stores cost more instructions

One discarded prototype wrote an eight-byte pair and the third lane
instead of a 16-byte vector. For each active normal and position it
advanced a separate pointer with the lane store. It also wrote the
last position's fourth lane once at the end of each batch. Omitting
that write would have changed memory outside the submitted range.

Both comparisons matched including the extra bytes. The instruction
and memory operation counts below cover the calls into generated code,
including boundary overhead. Each row sums over all listed formats.
For the guarded test only **one** page edge is counted. The input
generator and comparisons are outside the counters.

| Formats | Vertices per call | Instructions off → narrow | Memory operations off → narrow |
|---:|---:|---:|---:|
| 11,520 | 1 | 1,373,571 → 1,438,947 | 309,649 → 341,329 |
| 11,520 | 33 | 20,817,072 → 21,527,568 | 3,727,008 → 4,403,808 |
| 72 | 1 | 8,784 → 9,108 | 2,262 → 2,478 |
| 72 | 257 | 958,032 → 995,220 | 198,870 → 235,950 |

For the 33-vertex calls, avoiding overlap added 710,496 instructions
and 676,800 memory operations. We kept the wide stores. A driver
mapping could still have different write costs from ordinary cached
memory. These host counts cannot settle that question.

## Fold the pointer updates into the vertex loop

[`--vertexstep`](patches/vertexstep.patch) changes the ARM64 code
generated for a sequence common to skinned vertices. It is off.
The decoder has to read weights first, write prescaled texture
coordinates first in the output, and finish with a skinned position.
The two-weight-vector `LDP` used for seven or eight float weights has
a scaled immediate. It keeps the original loop. The checks run
when compiling a decoder.

For each pointer, start one position field short of the first
vertex. A pre-indexed access first adds the distance back to the
vertex base. This is the weight load on input and the UV store on
output. The position access then adds its offset from that base.
The two distances add to exactly one stride. No memory access
uses the temporary address before the buffer. The loop loses both
explicit adds while keeping the original addresses, access sizes,
floating-point operations and final padding store.

Add `--vertexstep` to the candidate's `enable.sh` options. For the
[guarded comparison](#check-both-ends-of-the-buffer) add `--check-step`
to `strides.py`. It checks memory operations on both lengths and
subtracts the singleton result to separate loop cost from prologue
and alignment. Both ends of the pages gave the same counts.

| Formats | Count | One vertex off → on | 33 vertices off → on | Memory operations at 33, either build |
|---|---:|---:|---:|---:|
| No UV | 2,880 | 331,455 → 331,455 | 4,869,792 → 4,869,792 | 788,112 |
| Environment mapping with UV | 4,320 | 513,078 → 513,078 | 7,827,408 → 7,827,408 | 1,467,288 |
| Paired float weight loads | 360 | 58,434 → 58,434 | 833,076 → 833,076 | 146,304 |
| Eligible prescaled UV | 3,960 | 470,604 → 470,028 | 7,286,796 → 7,032,780 | 1,325,304 |

For the eligible group, 254,016 fewer instructions minus 576 saved
on the singletons leaves **253,440**, exactly two per extra vertex.
Loop alignment still matters. In the smaller 72-format comparison,
the nine five-weight singletons rose from 1,158 to 1,176 instructions
and the eight-weight group from 1,542 to 1,554. Over all 72 singletons
the count fell from 8,784 to 8,712. At 257 vertices per call it went
from 958,032 to 924,168. Adding [`--bones`](EXPERIMENTS.md#generated-skinning-decoder)
as well gave 8,676 and 914,916. Memory operations stayed at 2,262
and 198,870 in all three builds.

### Measured on GLES

See the [paired runs without probes](PAIRED.md#generated-vertex-loop)
for the full emulation thread, including the step after mapping
and direct decoding.

The same four [weighted inputs](STREAMS.md#access-sizes-on-the-weighted-inputs)
were run with all performance patches off and then only `--vertexstep`.
Vertex instructions and memory operations are **sums** for the
interval. The mean and peak cover the whole emulation thread. CPU
is mean / slowest ms over three separate host passes including the
picture number. Other jobs were active on this host.

| Input | Pictures | Vertex instructions | Vertex memory ops | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|---:|---:|
| Direct | 1 | 1,325,283 → 1,239,873 | 384,797 | 5,445,859 → 5,361,063 | 5,445,859 (#1) → 5,361,063 (#1) | 77.56 / 79.12 (#1) | 136.44 / 143.72 (#1) |
| Direct | 2–16 | 20,674,242 → 19,341,846 | 6,002,778 | 2,041,539 → 1,952,786 | 3,036,219 (#2) → 2,950,836 (#2) | 50.31 / 145.63 (#12) | 45.86 / 73.65 (#2) |
| Queued | 1 | 1,325,283 → 1,239,873 | 384,797 | 5,598,179 → 5,513,499 | 5,598,179 (#1) → 5,513,499 (#1) | 120.78 / 138.49 (#1) | 147.40 / 155.15 (#1) |
| Queued | 2–16 | 20,674,242 → 19,341,846 | 6,002,778 | 2,035,002 → 1,946,224 | 3,031,137 (#2) → 2,945,770 (#2) | 32.05 / 67.79 (#12) | 58.62 / 226.44 (#4) |
| Packed | 1 | 2,712,350 → 2,630,638 | 440,434 | 7,823,126 → 7,749,951 | 7,823,126 (#1) → 7,749,951 (#1) | 206.80 / 208.47 (#1) | 344.62 / 430.54 (#1) |
| Packed | 2–16 | 42,090,950 → 40,822,918 | 6,834,758 | 3,859,746 → 3,775,331 | 5,738,489 (#12) → 5,614,260 (#12) | 95.23 / 152.74 (#2) | 99.47 / 246.80 (#16) |
| SDK | 1 | 562,684 → 562,684 | 119,944 | 6,466,329 → 6,466,260 | 6,466,329 (#1) → 6,466,260 (#1) | 86.49 / 100.87 (#1) | 182.72 / 200.25 (#1) |
| SDK | 2–16 | 8,440,260 → 8,440,260 | 1,799,160 | 1,667,972 → 1,668,152 | 2,715,961 (#2) → 2,715,964 (#2) | 25.51 / 83.30 (#7) | 49.27 / 184.04 (#12) |

The two large float inputs saved 85,410 vertex instructions each on
picture 1 and 1,332,396 each on the remaining pictures. Packed input
saved 81,712 and 1,268,032. Its whole-thread saving on picture 1
was smaller at 73,175. The SDK sample uses eight float weights, so
its decoder ran exactly the same number of instructions. Small
whole-thread differences on that input do not measure this change.

All **4,464,103,424 bytes** matched. The independent reader checked
the executables used for timing and caught changes to all ten fields on
each input. The single switch and the pair with `--bones` matched
both decoder tests, all 13 RGBA images and the control's 60/74
upstream result. The 12 selected native tests passed on all three
builds. The patch checks passed with all 25 switches individually,
all 300 pairs and the full set in both orders, with and without the
ten measuring switches.

The slowest later picture got worse on queued and packed strips
in these shared runs. The A53 still has to execute the writeback
addressing modes. Measure cycles per vertex, picture tails and
the distribution of eligible batch sizes before considering it.

## With direct decoding and mapping

Leave `--mapped --decode` on in both builds. Add `--vertexstep` to
only the second. Repeat the GLES comparison above and the
[producer access test](STREAMS.md#count-producer-reads-and-writes)
using the original copying build as the reference for each stream.
The column definitions match the preceding table. CPU values are
host milliseconds, mean / slowest (picture).

| Input | Pictures | Vertex instructions | Vertex memory ops | Mean instructions | Peak instructions | CPU before | CPU after |
|---|---|---:|---:|---:|---:|---:|---:|
| Direct | 1 | 1,325,283 → 1,239,873 | 384,797 | 5,253,785 → 5,168,982 | 5,253,785 (#1) → 5,168,982 (#1) | 139.70 / 165.88 (#1) | 349.23 / 726.42 (#1) |
| Direct | 2–16 | 20,674,242 → 19,341,846 | 6,002,778 | 1,841,821 → 1,753,024 | 2,844,165 (#2) → 2,758,760 (#2) | 43.19 / 101.08 (#13) | 69.58 / 248.24 (#15) |
| Queued | 1 | 1,325,283 → 1,239,873 | 384,797 | 5,422,191 → 5,337,432 | 5,422,191 (#1) → 5,337,432 (#1) | 102.42 / 131.51 (#1) | 149.53 / 191.85 (#1) |
| Queued | 2–16 | 20,674,242 → 19,341,846 | 6,002,778 | 1,851,620 → 1,762,834 | 2,855,145 (#2) → 2,769,820 (#2) | 41.83 / 69.48 (#12) | 51.11 / 136.29 (#14) |
| Packed | 1 | 2,712,350 → 2,630,638 | 440,434 | 7,662,380 → 7,589,347 | 7,662,380 (#1) → 7,589,347 (#1) | 202.33 / 285.88 (#1) | 451.43 / 924.96 (#1) |
| Packed | 2–16 | 42,090,950 → 40,822,918 | 6,834,758 | 3,693,087 → 3,608,562 | 5,485,993 (#12) → 5,361,929 (#12) | 86.76 / 202.33 (#2) | 134.86 / 537.17 (#4) |
| SDK | 1 | 562,684 → 562,684 | 119,944 | 6,424,618 → 6,424,835 | 6,424,618 (#1) → 6,424,835 (#1) | 84.64 / 86.53 (#1) | 160.88 / 180.65 (#1) |
| SDK | 2–16 | 8,440,260 → 8,440,260 | 1,799,160 | 1,626,470 → 1,626,517 | 2,674,439 (#2) → 2,674,369 (#2) | 21.05 / 32.69 (#2) | 29.90 / 41.20 (#16) |

The generated loops saved exactly as many instructions as they did
with local decoding. No vertex memory operations were saved. All
4,464,103,424 bytes matched again. The timing builds passed the ten
independent fault checks on every input. The combined build also
passed the 12 native tests, matched all 13 images and reproduced the
control's 60/74 upstream result.

The two stream runs agreed on every chunk, decoder destination
and producer access count. In each run the four inputs under four
conditions (control, normal, failed and alternating maps) gave 268
vertex and 260 index chunks. The reader caught 32 changed payloads,
16 bad decoder lengths, 16 holes and eight reads from write-only
mappings. Real producer reads from the push buffer stayed at zero.

| Pictures, normal maps | Vertex bytes | Mapped | Direct to mapped | Push store bytes | Scratch read bytes | Scratch store bytes |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 4,879,080 | 4,879,080 | 4,623,012 | 5,906,604 | 256,384 | 313,100 |
| 2–16 | 75,794,256 | 70,193,016 | 66,716,100 | 91,780,804 | 3,872,352 | 4,728,972 |

The push store column includes local buffers and overlapping stores.
The [extra writes to driver memory](STREAMS.md#stores-to-driver-memory)
remain. The mixed host timings, including the slowest direct picture
at 101.08 → 248.24 ms, leave the A53 timing question open.

## Coverage of the single switch

The full comparison of `--vertexstep` alone covered the default
ten inputs, the three additional weighted strips and the straight
transfer input on both renderers. All **31,248,729,600 bytes over
448 pictures** matched. These include 233,963,520 RGBA bytes,
2,747,392 mixed stereo bytes and the complete memory and register
captures at each swap. The [external check](WINDOWS.md#checking-the-timing-builds)
caught 560 changes across the two timing executables. The twenty
in-process bit changes on `integer` also failed as expected.

On GLES, only direct, queued and packed had a different vertex
instruction total in either interval. Generated CPU block and
fixed-code totals each stayed the same on all 28 input/renderer
combinations, in both intervals. This separates the vertex JIT
from the CPU JIT.

Here are the corresponding **software renderer** emulation-thread
counts and host CPU times for the weighted inputs. CPU columns
show mean / worst milliseconds (picture). Raster work can move
between this thread and workers, even on identical builds.
For example, the second packed interval had fewer instructions on
the emulation thread and a worse slowest host picture. Use these
runs to check correctness.

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|
| SDK | 1 | 39,159,724 → 41,544,749 | 39,159,724 (#1) → 41,544,749 (#1) | 250.97 / 388.64 (#1) | 276.61 / 291.08 (#1) |
| SDK | 2–16 | 36,075,344 → 40,102,606 | 36,956,956 (#16) → 46,093,070 (#5) | 137.32 / 203.12 (#2) | 185.35 / 231.88 (#16) |
| Direct | 1 | 109,436,849 → 112,547,621 | 109,436,849 (#1) → 112,547,621 (#1) | 970.82 / 1139.05 (#1) | 639.69 / 702.57 (#1) |
| Direct | 2–16 | 110,822,642 → 111,972,456 | 170,788,394 (#12) → 170,480,420 (#12) | 697.35 / 1652.33 (#12) | 571.06 / 893.17 (#12) |
| Queued | 1 | 109,490,564 → 117,290,113 | 109,490,564 (#1) → 117,290,113 (#1) | 499.36 / 527.82 (#1) | 645.24 / 668.80 (#1) |
| Queued | 2–16 | 110,156,862 → 114,271,606 | 170,800,347 (#12) → 171,258,879 (#12) | 466.01 / 867.86 (#12) | 588.65 / 901.41 (#12) |
| Packed | 1 | 149,157,097 → 147,161,097 | 149,157,097 (#1) → 147,161,097 (#1) | 701.21 / 853.39 (#1) | 862.05 / 919.14 (#1) |
| Packed | 2–16 | 184,630,736 → 151,121,434 | 252,356,136 (#12) → 218,635,612 (#12) | 700.60 / 1064.81 (#12) | 860.38 / 1454.00 (#12) |
