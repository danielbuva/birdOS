# Repeated work on the emulation thread

The [handheld profile](PROFILE.md) puts bounds, transform and the command
loop ahead of isolated instruction patterns. Earlier tests cover
[the scan](EXPERIMENTS.md#bounding-boxes), [transform and why it
runs](EXPERIMENTS.md#software-transform), [empty flushes in the command
loop](EXPERIMENTS.md#draw-setup) and [copy callers](COPIES.md). This
pass follows the linked functions themselves. It also distinguishes
the three kinds of data going through XXH3 in these GLES loads.

## Control without source probes

Counts below are **inclusive** on the thread doing the swaps. For
example, `xxh3/palette` is inside `palette`. Never add parent and child.
Each pair of counts is picture 1 / **sum** over pictures 2–16. Memory
counts are executed load/store instructions, including pairs and
vectors as single instructions. CPU milliseconds come from this
shared host running QEMU with callbacks active. They include the cost
of observation. Only a device can give A53 timing.

| Load | Function / nearest observed caller | Calls | Instructions | Memory | CPU ms on 1 | CPU ms on 2–16, mean / slowest |
|---|---|---:|---:|---:|---:|---:|
| geometry | scan | 46 / 690 | 140,555 / 2,111,145 | 25,575 / 384,929 | 30.148 | 7.819 / 13.171 (#13) |
| geometry | transform | 22 / 330 | 568,724 / 8,432,460 | 206,582 / 3,062,226 | 55.345 | 23.995 / 47.887 (#7) |
| draws | run | 2,053 / 32,843 | 2,222,668 / 17,224,451 | 674,743 / 6,463,964 | 213.701 | 32.348 / 52.195 (#12) |
| draws | state | 513 / 8,207 | 226,893 / 3,882,386 | 85,806 / 1,507,672 | 36.753 | 10.374 / 28.287 (#12) |
| draws | xxh3/vs | 137 / 2,069 | 4,110 / 62,070 | 274 / 4,138 | 0.125 | 0.080 / 0.127 (#12) |
| draws | xxh3/fs | 264 / 4,115 | 7,920 / 123,450 | 528 / 8,230 | 0.161 | 0.584 / 4.151 (#2) |
| textures | load/run | 256 / 3,840 | 52,480 / 787,200 | 22,016 / 330,240 | 9.169 | 4.145 / 21.221 (#5) |
| textures | load/other | 1 / 15 | 205 / 3,075 | 86 / 1,290 | 0.007 | 0.167 / 2.242 (#11) |
| textures | palette | 256 / 3,840 | 184,320 / 2,764,800 | 40,960 / 614,400 | 2.786 | 4.316 / 23.739 (#3) |
| textures | xxh3/palette | 256 / 3,840 | 173,568 / 2,603,520 | 35,840 / 537,600 | 2.351 | 2.787 / 22.015 (#3) |
| textures | texture | 256 / 3,840 | 671,232 / 10,068,480 | 138,752 / 2,081,280 | 27.112 | 11.087 / 31.199 (#10) |
| textures | xxh3/texture | 256 / 3,840 | 653,568 / 9,803,520 | 133,888 / 2,008,320 | 14.057 | 8.289 / 25.486 (#10) |

* `scan` counts calls to the out-of-line `ScanBoundingBox` specializations.
  A check can finish without calling one. The broader [work
  counters](COUNTS.md#detailed-control-by-area-and-thread) saw 71 bounds
  checks per geometry picture. `transform` is `RunSoftwareTransform`.
* `run` is `GPUCommonHW::FastRunLoop`. `state` is `ApplyDrawState`.
  `vs` and `fs` are `ApplyVertexShader` and `ApplyFragmentShader`.
  Both shader cache keys were eight bytes. On draws, picture 12 alone
  made 257 vertex and 513 fragment key hash calls.
* `load` is `LoadClut`. The texture load made 256 calls under `run`
  and one outside it per picture. `palette` is the **GLES override**
  of `UpdateCurrentClut`. The `--work` probe in the common version
  misses that override. `texture` is `ComputeTextureHash`.
  Each picture hashed 262,144 bytes of palettes and 1,048,576 bytes
  of texture data. No inference about the handheld's input sizes
  follows from these totals.
* `xxh3` measures calls to the linked `XXH3_64bits` symbol. The plugin
  reads X1 for the length, including on calls outside these scopes.
  An inlined hash stays in its caller. Compare the caller's count
  when inlining changes. `other` means no tracked enclosing call.

## Reproduce

Use the builds and external state checks from
[the whole-picture test](WINDOWS.md#reproduction). Keep the same INI,
ELFs, release flags, linker order and `--egl` on both sides. `--audit`
checks the actual executable and all captured buffers against the
source-probe reference before starting. Use a fresh output directory.

```sh
python3 -B "$lab/scopes.py" measure --binary raw-off-build/PPSSPPHeadless \
    --plugin scopes.so --control reference-gl --loads loads --audit raw-off-audit \
    --only draws textures geometry --out control-scopes
python3 -B "$lab/scopes.py" report control-scopes
```

[scopes.so](profile/scopes.c) locates functions in the unstripped
executable, follows the AArch64 return address in X30 and ends all
scopes sharing that return address on a tail call. It rejects an
unclosed scope at a measured swap. The build smoke test uses 16
swaps with alternating lengths 256 and 384. The nested function
takes two instructions including one load, the outer one six including
three memory operations. All 32 observations matched. The reader also
rejects a wrong key width, missing draws and duplicate records.

## Palette copies

`--clut` changes the AArch64 complete-block path of `LoadClut`. Each
block holds 32 bytes. Handle an odd first block, then move pairs with
four 128-bit vectors. Keep the existing address, partial copy,
framebuffer, padding, cache and readback decisions. This never reads a
following block to finish a short transfer.

| GLES textures, both callers | Picture 1 off → on | Pictures 2–16 off → on |
|---|---:|---:|
| Calls | 257 → 257 | 3,855 → 3,855 |
| Instructions | 52,685 → 37,265 | 790,275 → 558,975 |
| Memory instructions | 22,102 → 13,878 | 331,530 → 208,170 |

These linked-function counts give 205 → 145 instructions per call.
The earlier four-way compiler unroll gave 209. Combining transfers
reduces the number of instructions, with the same bytes moved.
A device still needs to time the multi-register operations.
The external GLES check passed all 160 texture samples and detected
the ten injected faults.

From the directory with `count.so`, run `"$lab/profile/check-clut.sh"
SOURCE NEW_OUTPUT_DIR` for each tree. It extracts that build's loop
and checks every length from 0 through 2,048 by 32, at 16 source
offsets, including transfers ending exactly at a protected page.
Both builds matched 1,040 cases, detected the injected bit in the
1,024-byte case and used 145,434 → 83,994 instructions for 1,024
such copies. The 64-byte case showed no reduction.

## Long hashes

`--neonhash` selects all eight NEON lanes and unrolls the two long-input
loops in the standalone AArch64 GCC xxHash object. The stock object
mixes six vector and two scalar lanes. The arithmetic, input lengths
and keys stay the same. There is no change to shader lookup policy.

| Input per hash | AArch64 instructions for 512 hashes, off → on |
|---|---:|
| 1,024 bytes (palette) | 350,746 → 297,498 |
| 4,096 bytes (texture) | 1,310,746 → 1,068,570 |

These are direct counts with GCC 14.2. Selecting eight lanes alone
regressed to 1,714,714 at 4,096 bytes. The two- and four-lane trials
also cost more. Count the linked caller separately, and check on a
device before assuming this instruction mix saves time.

From the plugin build directory run
`"$lab/profile/check-lanes.sh" SOURCE OFF_BUILD ON_BUILD NEW_OUTPUT_DIR`.
It links the two actual objects, checks 65,824 cases at 16 alignments
with lengths up to 1 MiB and compares the 64- and 128-bit outputs,
including seeds and streaming checks. The output matched byte for
byte. A one-bit fault was detected at byte 49,153.

## Shader IDs

`--shaderkeys` lets the compiler see the fixed eight-byte length in
the two GLES lookups. Supply the low 32 bits of the same XXH3 result
to the existing probe sequence. Insert, deletion, equality, bucket
order and the shader IDs themselves are unchanged. Include the inline
implementation after the shared definitions so they see the original
declarations in every translation unit.

| Direct test on 65,536 keys | Instructions off → on |
|---|---:|
| Hash only | 2,424,863 → 1,048,615 |
| Full lookup including the hash | 4,219,564 → 2,843,316 |

Run `"$lab/profile/check-keys.sh" PATCHED_SOURCE BUILD NEW_OUTPUT_DIR`
beside `count.so`. Half the IDs were inserted and half of those
removed before querying every ID. The 32-bit hashes, full 64-bit hashes
and observed lookups matched across 1,048,576 bytes. A flipped high
bit was caught at byte 262,230. In the executable, a hash that gets
inlined disappears from the XXH3 symbol count. Compare the enclosing
shader functions to include its cost.
