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
