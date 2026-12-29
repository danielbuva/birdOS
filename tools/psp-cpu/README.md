# PPSSPP CPU experiments

Offline only. Nothing here runs in the provider recipe. The control starts from
the SHA-256 in [providers.sources](../system/providers.sources) and applies the
four patches and copied headers in [provider order](../system/providers.sh).
Use the release archive of 2.0.2, which includes pspautotests and the
submodules. The [original A53 review](https://github.com/danielbuva/birdOS/blob/510c327e234c813034cad600ded38c7af32bc674/docs/PPSSPP_2_0_2_A53_REVIEW.md)
is archived in Git history.
These loads test correctness and work counts. Their frequencies are
artificial, so they cannot determine priorities for the handheld.

## Current results

The [merged provider check](CURRENT.md) uses clean control and
27-switch ARM64 builds. Both passed the 12 native checks and
matched 13 RGBA screenshots. The same 14 upstream comparisons
and three additional branch comparisons failed on both builds.
All performance changes remain off.

The [merged builds](CURRENT.md#full-byte-comparison) matched
**40,176,933,376 bytes on 576 pictures** across 20 homebrew ELFs.
All 20 in-process and 720 external faults were detected. See
[work by thread](THREADS.md) for translated code, the compiler,
vertex work, draw setup and sound. Picture 1 is separate.
These are computer measurements under QEMU.

In [paired runs without the source probes](PAIRED.md#all-27-switches)
mean and peak instruction counts fell on all 16 GLES inputs
after picture 1. Mean host CPU time fell on eight. The worst
sample fell on eight. On Direct, mean instructions fell 14.4%
but the peak CPU time rose from 65.94 to 102.79 ms. On Packed,
the [slowest later picture](PAIRED.md#slowest-host-cpu-samples)
rose from 149.35 to 381.27 ms on picture 12. Even the
[same-executable controls](PAIRED.md#repeating-the-control)
showed large timing variation. There is no measured A53 speedup.

The [merged copy trace](CURRENT.md#what-disappeared-from-flush)
shows why the two upload switches are separate. Mapping alone
left all 396 large copies in place on Direct. Direct decoding
removed all 396, totaling 25,520,508 bytes.

On four weighted inputs [direct decoding and mapping](CURRENT.md#writing-vertices-into-gl-memory)
wrote 71,339,112 vertex bytes straight into GL memory. Producer
accesses fell 58.9%, but the sum of store widths into the mapping
rose by 15,824,152 bytes compared with mapping alone. A failed
map can fall back locally. If GL reports lost contents at unmap,
that submission cannot be recovered. Keep both switches off
pending driver measurements.

## Which build was measured

The measurements through `3df4cc33a` used the PPSSPP 2.0.2 tree
prepared before the merge. The four provider patches matched. One
of the nine copied headers, `bird-save.h`, still had its contents
from before `e09b44cd6`. Three objects include that header. Even
when a load makes no saves, the executable layout can affect
[generated code](BLOCKS.md#when-a-different-link-changes-translated-calls).
Keep the earlier pairs together as historical results.

Run [check-build.py](check-build.py) after configuration and before
building. It checks all nine headers in the source tree named by
CMake. A fresh extraction is needed after a provider update.
The host test flips one bit in each copy and removes one header.
The check rejected all ten faults and the actual older tree.

## Earlier results

These are the original single-switch and combined measurements.
The [earlier full comparison](INTEGRATION.md#with-projection-after-clipping)
also matched 40,176,933,376 bytes. Use the [current measurements](#current-results)
for the merged tree.

* On the [large skinned strips](STREAMS.md#both-switches-together),
  `--decode` removed 396 large emulation-thread copies totaling
  25,520,508 bytes. With `--mapped` as well, GL accepted 23,543,676
  vertex bytes through mappings. These are two stages of the same
  stream. Index uploads stayed local. [Tracing producer accesses](STREAMS.md#count-producer-reads-and-writes)
  showed 82,253,748 → 31,192,756 bytes across the temporary and
  vertex buffers. Mapping alone left this count unchanged. On the
  [four weighted inputs](STREAMS.md#stores-to-driver-memory), direct
  decoding increased stores to mapped memory by 15,824,152 bytes.
  In the [isolated runs](PAIRED.md#weighted-vertex-uploads)
  the later mean and worst host CPU samples increased in all
  eight comparisons with direct decoding. Check the cost of
  overlapping stores on hardware before considering enablement.
* [`--vertexstep`](STRIDES.md#measured-on-gles) folds two pointer
  additions into the generated ARM64 vertex loop. On the large
  direct strips, vertex instructions fell from 20,674,242 to
  19,341,846 on pictures 2–16. The SDK sample kept the original
  loop. Some singleton counts and host time peaks increased.
* [`--rects`](RECTANGLES.md#cost-of-the-single-switch) writes
  screen-space rectangles into the final GLES vertex buffer. On
  `--sprites` it removed 136 copies totaling 22,282,240 bytes.
  With `--mapped` as well, 20,316,160 of those bytes went straight
  into mappings. The later mean instruction count fell 13.7% with
  `--rects` alone. The worst host CPU sample increased.
* [`--project`](PROJECTION.md) reserves the final range for
  triangles after clipping. It removed 336 copies totaling
  1,906,560 bytes on `geometry`. The later emulation-thread
  instruction count fell only 0.2%. It also used 23,456 more
  stores to the final vertex buffer. An [unrelated link
  effect](BLOCKS.md#when-a-different-link-changes-translated-calls)
  explained the apparent block savings on vector and SDK skin.
* [Straight GE copies](COPIES.md#straight-ge-transfers) still moved
  every byte. Their inclusive emulation-thread count on pictures
  2–16 went from 1,254,029 to 986,429 instructions. Check the
  first-picture regression on the software renderer separately.
* [Generated ARM64 code](BLOCKS.md) covers linked entries, indirect
  exits, syscall register transfers and the cost of recompilation.
  On 1,024 call targets `--entry` alone reduced taken downcount
  branches from 136,105 to 62,053 on pictures 2–16.
  The [23rd experiment](BLOCKS.md#indirect-exits-with-time-left),
  `--timeout` alone, reduced the same count to 74,056. It changed
  branch direction without saving instructions, and added work
  during translation. The two results have the same baseline.
  The [24th experiment](BLOCKS.md#fall-through-after-a-system-call),
  `--dispatch`, removed 31,361 unconditional branches and the same
  number of fixed instructions in that interval on its own. The
  [24 switches together](INTEGRATION.md#with-the-dispatcher-change)
  saved 316,304 block and fixed instructions on the same input.

## How the work was chosen

The [handheld profile](PROFILE.md) guides the choice of experiments.
In scene 2 with all pictures drawn, software transform, bounding boxes
and the command loop accounted for 13.0%, 7.2% and 7.0% of the emulation
thread. Generated code was spread over thousands of sampled regions.
This points to repeated work across draws and common block operations.
The first profile had a single sample run per condition, an overlay
that inflated drawing costs and no trustworthy timing of short audio
threads.

In scene 1 the [caller recording](COPIES.md#scene-1-on-the-handheld)
attributes 7.35% of emulation samples to straight block transfers and
1.85% to four returns in `DrawEngineGLES::Flush`. On the separate
drawing thread, 19.88% returned into the driver. Its API and buffer
type remain unconfirmed. The profile has no libc build ID.

[Opt-in patches and paired measurements](EXPERIMENTS.md) show the work
saved and the regressions. Each switch is independent and defaults off.
The [first twelve changes across all ten inputs](RESULTS.md) include
both renderers. Read the software totals alongside the [tile work
by thread](COUNTS.md#why-the-software-renderer-varies-between-runs).
The [function counts](REPEATED.md) trace repeated work in the linked
executable, including shader keys and the GLES palette hash.

## GLES control

This first table uses the original ten inputs (`loads/build.sh loads --pcm`).
The [mixed SAS control](COUNTS.md#mixed-sas-voices) uses the current
default, with 16 compressed and 16 PCM voices in `sas`. All nine other
ELFs, including the 32-voice compressed test, reproduce byte for byte.

**No handheld speedup has been measured.** These are executed AArch64
instructions in PPSSPP under QEMU and host CPU milliseconds on the
emulation thread. Instruction counts have no fixed conversion to A53
cycles. The softpipe render thread is excluded from every total.

The control used GCC 14.2.0, QEMU 10.0.2, Mesa 25.0.7 softpipe and
`SkipGPUReadbackMode=1`. Each timing cell gives **mean / slowest** across
three runs without the plugin. For pictures 2–16 that is 45 observations.
The number in parentheses identifies the picture. The instruction peak
and the slowest picture can differ. The largest measured emulation-thread
sample was 539.94 ms on picture 1 of calls. Among pictures 2–16 it was
112.98 ms on picture 15 of skin.

| Load | Compile calls on 1 | Instructions on 1 | Mean on 2–16 | Most on 2–16 | Host CPU ms on 1 | Host CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|---:|
| integer | 47 | 3,952,534 | 1,395,294 | 2,478,325 (#2) | 192.86 / 224.73 | 6.63 / 45.55 (#12) |
| vector | 51 | 6,441,675 | 3,559,934 | 6,378,938 (#12) | 139.69 / 187.20 | 15.45 / 35.36 (#12) |
| skin | 127 | 6,466,272 | 1,667,998 | 2,715,914 (#2) | 162.39 / 178.77 | 40.43 / 112.98 (#15) |
| draws | 40 | 5,674,290 | 3,396,961 | 6,156,972 (#12) | 108.09 / 119.65 | 18.40 / 47.84 (#2) |
| textures | 53 | 14,226,590 | 12,549,111 | 13,353,096 (#16) | 217.22 / 266.15 | 42.63 / 83.41 (#2) |
| sas (PCM only) | 48 | 4,349,898 | 1,848,725 | 2,970,360 (#2) | 114.49 / 142.06 | 6.07 / 27.06 (#2) |
| calls | 562 | 14,384,027 | 665,166 | 1,797,175 (#2) | 457.87 / 539.94 | 10.95 / 41.97 (#2) |
| geometry | 76 | 4,937,267 | 1,230,542 | 2,300,472 (#2) | 162.01 / 251.67 | 18.98 / 54.08 (#2) |
| vag | 48 | 4,878,778 | 2,440,800 | 3,526,875 (#2) | 153.20 / 222.21 | 8.83 / 33.50 (#3) |
| atrac | 50 | 3,451,506 | 672,178 | 1,782,522 (#2) | 182.74 / 216.28 | 8.65 / 32.62 (#2) |

All ten loads made three additional compiler calls on picture 2 and
none on 3–16. These counts begin at display enable. The calls load
reached 2,078 HLE dispatches per picture, including 2,048 explicit
thread queries. SAS ran one mix with 32 voices. Textures made 256
texture applications and 257 palette calls. See the [work by area,
memory counts, wall times and repeated profiles](COUNTS.md).
The [audio call measurements](COUNTS.md#isolating-audio-calls)
separate the ATRAC3 decoder from its surrounding HLE call.
An independent [copy trace](COPIES.md) breaks down calls into libc.
The [code coverage check](BLOCKS.md) counts visited 64-byte regions
and branch instructions in translated blocks.

### Exactness

Two independent control runs matched on all 160 pictures per renderer.
That is 3,200 comparisons across ten captured buffers, ten loads,
16 swaps and two renderers. Each had 16 different pictures and 16
different audio buffers. All 20 one-bit injections (ten per renderer) were
detected only on picture 3 and only in the intended buffer. Omitting
the readback setting also stopped the capture as expected.

Compare each build against the control on the **same renderer**. Across
GLES and software, RAM, scratchpad, sound and CPU state agreed, while
pixels and VRAM differed.

Run `python3 -B "$lab/report.py" control candidate --digest` for one
SHA-256 after the complete comparison. It covers the ten ELF hashes,
renderer, INI hash, sizes, sample hashes and format and activity checks
at all 16 swaps. Timings, build identities and directory names can
change independently. Compare runs within one renderer and input set.
Replacing the ELF or changing toolchains can change the result even
with the same emulator.

| Renderer | SAS input | Digest of the ten checked runs |
|---|---|---|
| GLES | Default mixed | `695bbf84d7ab0faa31ae46ed5761716d873dcb0301b806c6f423a954df32b5a4` |
| Software | Default mixed | `f8259b052d85b2d796d26175d5c3ca01766f406c9d19377df51bf852f346cc68` |
| GLES | `--pcm` | `c59f9a66fbefbd9b8ac95a4530c24d16a274aaac1acf0218ff38a987ad54723c` |
| Software | `--pcm` | `b75c45a14b849a82280e3935afcf783009e662b9bd42b6152576ee75fa0f9b91` |

For a second check that reads every sample byte, enable `--probe --bytes`
on two builds and use [compare.py](compare.py). It first checks both
builds against the existing control. It then compares the full buffers
in 1 MiB chunks, including RAM, VRAM, scratchpad, the complete stereo mix
and all register groups. A missing header, wrong size or trailing byte
fails. `--faults` requires the injected bit at its exact offset and
rejects any other difference. The two raw captures are temporary and
removed after each load. Allow about 2.1 GiB of scratch space. Use this
only on the generated test ELFs, with disposable memory sticks.

```sh
python3 -B "$lab/compare.py" --loads loads --faults --control control --out bytes-gl \
    --binaries off-build/PPSSPPHeadless on-build/PPSSPPHeadless
python3 -B "$lab/compare.py" --loads loads --faults --graphics software --control software \
    --out bytes-sw --binaries off-build/PPSSPPHeadless on-build/PPSSPPHeadless
```

For the builds **without** source probes, [an independent QEMU
reader](WINDOWS.md#checking-the-timing-builds) checks the same ten
buffers. It uses the headless screenshot command on GLES. Include
`--audits` in the paired run to tie the checks to the exact timing
executables. The headless audio backend is off. Tests cover the stereo
mix up to that point. Playback, resampling and deadlines still require
the device.

The uninstrumented build with the [first twelve changes](RESULTS.md)
matched both `--pcm` control digests. This was 160 pictures per
renderer, with all 3,200
buffer lengths and hashes equal. The external reader detected 100
one-bit changes per renderer, one per buffer in every load. On the
integer load, even the changed hashes matched those from the original
source injections. The same executable also matched all 13 reference
GLES screenshots, including alpha.

### Recheck the coverage totals

Use [proof.py](proof.py) after `compare.py` and both `audit.py`
runs. Give it one group per load directory and renderer, with
the control, comparison and both audit directories in that order.
The two example groups cover the same ten default ELFs twice.
Use `--faults` for each comparison including `integer`.

```sh
python3 -B "$lab/proof.py" --plugin state.so --expect 10 20 \
    --captures off-build/PPSSPPHeadless on-build/PPSSPPHeadless \
    --plain raw-off-build/PPSSPPHeadless raw-on-build/PPSSPPHeadless \
    --group loads control bytes-gl raw-off-audit raw-on-audit \
    --group loads software bytes-sw raw-off-audit-sw raw-on-audit-sw
```

The checker reads the saved manifests and logs, verifies the
executables, plugin, ELF and config hashes and reconciles each
picture's lengths and field digests with the two external audits.
It checks that both methods detected the same changed bit on the
integer input. It also rejects counting a single ELF twice on the
same renderer. The raw byte comparisons took place during capture.
Rerun `compare.py` to repeat them.

Rechecking the first 24 and first 25 switches separately with
`--expect 18 32` reproduced 35,712,834,560 bytes and 640 external
faults in each case. For `--vertexstep` alone, `--expect 14 28`
reproduced 31,248,729,600 bytes and 560 external faults. Each
comparison also detected 20 in-process faults.

### Each switch by itself

The independent reader also checked **24 individual builds** with
the default input set. Each had just one performance switch, plus
`--egl --layout --vertices` for testing. Compare to the same build
without the performance switch. For the first 19 experiments I reused
the nine identical ELFs from the earlier runs after checking the input
and configuration digests, then checked mixed `sas` with the same
executable. All 24 retained the two default control digests. The
reader matched **76,800** lengths and hashes (24 × 2 renderers × 10
loads × 16 pictures × 10 fields). It detected all 4,800 isolated bit
changes and reproduced the control's faulty hashes. The control and
combined builds are outside those counts.

### All 22 together

The interaction test uses the **default mixed SAS** inputs. Compare
each candidate with its own renderer's control. Keep the switches
separate for performance decisions. [Combined counts and slowest
pictures](INTEGRATION.md) show the work by area and the movement of
tile work between threads on the software renderer.

| Area | Switches used together |
|---|---|
| [Transform, bounds and command processing](EXPERIMENTS.md) | `--normals --positions --colors --bounds --flush` |
| [Texture ranges](RANGES.md) and [state hashing](REPEATED.md) | `--batch --extent --clut --neonhash --shaderkeys` |
| [Translated code](BLOCKS.md) | `--link --indirect --context --sysregs --entry --miss` |
| [Vector and vertex code](EXPERIMENTS.md#vector-dot-product) and [depth work](DEPTH.md) | `--dot --bones --depth` |
| [Vertex writes](STREAMS.md) and [block transfers](COPIES.md) | `--mapped --decode --transfer` |

For the full byte check, use `--egl --layout --vertices --probe
--work --bytes` on both builds. Enable the 22 options only on the
second one. Run the two `compare.py` commands above. Across 160
pictures per renderer the following bytes matched. They include the
entire captured stereo mix, even where the submitted and mixed
sample counts differ.

| Compared field | Bytes across both renderers |
|---|---:|
| RGBA including alpha | 167,116,800 |
| Stereo mix | 1,964,032 |
| Main RAM | 21,474,836,480 |
| VRAM | 671,088,640 |
| Scratchpad | 5,242,880 |
| GPR, FPR, VFPU, prefixes and control | 273,920 |
| Total | **22,320,522,752** |

The twenty independent bit injections on `integer` each failed on
exactly the expected byte on picture 3. In a second pair of builds
with only `--egl --layout --vertices` as test options, the external
reader reproduced both default digests. It caught all 100 injected
faults per renderer per build. The faulty hashes for `integer` also
matched those from the internal test. The [extra copy loads](STREAMS.md)
and [GE input](COPIES.md#a-separate-block-transfer-input) passed the
full byte comparison and external checks on both renderers too.

For the [23-switch test](INTEGRATION.md#with-the-indirect-timeout-change)
add `--timeout` to the candidate. For the
[24-switch test](INTEGRATION.md#default-inputs-with-24-switches)
also add `--dispatch`. Both reproduced the full byte totals, digests
and fault checks on the ten default inputs.

The 25th opt-in switch is [`--vertexstep`](STRIDES.md). Its
[single-switch comparison](STRIDES.md#coverage-of-the-single-switch)
matched 448 pictures. It can also run with the 24 above.
The 26th and 27th are [`--rects`](RECTANGLES.md) and
[`--project`](PROJECTION.md). Select either, both, or neither.
For either switch, add `--mapped` to test writes to GL memory.
Without it the final GLES buffer is local to PPSSPP.
Each alone matched 512 pictures on 16 inputs across both
renderers. The [combined check](INTEGRATION.md#with-projection-after-clipping)
also includes the four larger call layouts on software rendering.

## Reference results

The provider-patched control and the detailed `--probe --egl --work`
control passed **all 12 native tests**. The original `--probe --egl`
control passed the first six. VertexJit covered 240,300 formats, including
48,017 JIT formats, with no mismatching kinds. Strict CPUEquivalence
reported zero differences in 2,000 cases each for IR and JIT. The ARM64
dot test included the two-, three- and four-term helpers.
BoundingBoxFast
checked 30,000 randomized draws, of which 5,990 were culled and 24,010
passed. DepthRaster checked 53,921,713 covered pixels. A [separate
depth test](DEPTH.md) checks every output byte including gradients
and pixels outside the triangle.

An optional native [transform test](profile/vertices.h) exercises 6,144
draws. It varies normal and color formats, UV presence, UV generation
and projection, normal reversal, lighting, secondary color and depth
clipping. It also checks that normalizing and packing every byte value
in each channel preserves the original color. On the control there were
216,154 transformed vertices and 6,701 clipped triangles. Each comparison
checks 9,060,538 bytes of positions including W, UVs, fog, both colors,
draw counts, clipping statistics and indices. This includes vertices
that never contribute a pixel. A private copy with one flipped UV bit
must fail.

All three builds passed **60/74 pspautotests** using the software renderer.
Their verbose output matched byte for byte, including the failures
(normalized SHA-256 `ac19592efd970ee928f54c9cc126fa2224eddb5c1a53cccf52e2137699bc949c`).
The following 14 reference mismatches remain failures in each run.

| Group | Cases |
|---|---|
| CPU FPU | denormal, fcr |
| CPU VFPU | fcr31, nan_gen, overlap_vcrsp, prefix_consume, prefix_sat, prefix_unpack, prefixes, specials, vector |
| GPU | displaylist/state, textures/mipunset |
| Audio | sascore/setadsr |

Matching the control establishes equivalence for the checked outputs.
The reference failures prevent a claim of full PSP conformance.

### Extra branch checks

The separate `--branches-only` pass for changes to generated ARM64 code
adds eight PRXs. The control passed five, covering return addresses,
delay slots, unaligned jumps, instruction cache invalidation and a floating
point branch. Both branch-hazard tests (FP and vector) and `lsu/cacheop`
failed on the provider build. The detailed control reproduced the entire
transcript (normalized SHA-256
`e96fec33fc70b29b690e55372233877ea673b6173bb19c4b79a87e9b8ee0ffe9`).
These cases are additional to the 74 above.

### GLES screenshots

The EGL and detailed controls produced the same 13 distinct 512×272
RGBA8 screenshots from the release PRXs. Five test texture matrices,
including normals as a coordinate source. The rest exercise vertex
formats, commands and primitive types. The extra width includes padding
beyond the visible 480 pixels. This comparison uses the entire PNG,
including alpha, with the same encoder. It compares builds against one
another and makes no claim that the control agrees with a PSP.

## What did not help

* Changing the destination only at the final GLES flush removed
  **zero** large copies. The decoder had already written scratch.
  Deferring work across a bone change would skin earlier vertices
  with the wrong matrix. [The queued test](STREAMS.md#test-a-bone-change-within-a-batch)
  exercises this boundary.
* The first normal shortcut helped the unlit geometry load but cost
  1,026,048 extra instructions with lighting on in the [direct
  test](EXPERIMENTS.md#interaction-between-transform-changes).
  Skipping color conversion for byte colors also increased total work.
  Both implementations were replaced.
* On the [1,024-target call test](BLOCKS.md#more-call-targets), nearby
  links saved a branch on common exits but cost more to compile on
  picture 1. They touched more code regions. Both exit changes had a
  worse slowest host sample after invalidation.
* Batching texture insertions shifted far fewer bytes during uploads.
  The later [sparse queries](RANGES.md) cost 9.8% more instructions
  with batching alone and 1.9% more with both index changes. The
  [caller recording](COPIES.md) puts block transfers ahead of index
  work for scene 1.
* Skipping empty depth groups helped long diagonal strips but added
  9.6% to the instruction count on small or degenerate triangles.
  The [depth worker](DEPTH.md) runs independently. Saving work there
  may affect power without improving the rate of emulation.
* Combining picture 1 with later pictures obscured the time spent
  translating. The calls load alone executed 12,397,640 instructions
  inside the compiler on picture 1 and 76,412 across all 15 later pictures.
* Counting softpipe included billions of instructions for a host GL
  implementation. Its entire thread is excluded. Even without a plugin,
  wall time still includes waiting for it.
* The ELF loader enables Media Engine emulation for homebrew. In 2.0.2
  this lets code anywhere access kernel addresses, and the IR frontend
  sends quad vector memory operations through the interpreter. A diagnostic
  run of the seven software-rendered loads with the existing
  `--me-core=false` flag changed the RAM digest on **112/112** pictures.
  The boot paths differ even before drawing, including allocation of a
  kernel event handler by `MeCore::KernelInit`. The other nine buffers
  matched. This fails the memory check. The flag is **not** used by the
  runner and no bytes are masked out.

## What the handheld still needs to measure

Repeat the anonymized profile with the overlay removed. Keep the
first picture separate. Distinguish generated blocks, dispatch and helpers,
interpreter calls, translation, vertex decoding, draw setup, textures,
driver work, audio mixing and waits. The homebrew boot path, deliberately
chosen operation frequencies and software GL driver limit extrapolation.
The generated ATRAC3 stream exercises stereo noise only. It cannot
represent every bit rate, joint stereo, streaming or ATRAC3plus.

For each candidate, compare matched runs with instrumentation off and
one switch changed. Hold clocks, display mode, inputs, sound settings and
starting thermal state fixed. Count unique pictures and emulation speed.
Measure thread CPU per unique picture, cycles, retired instructions,
branch and cache misses, GPU waits, worst picture and its index, and
the distribution across repeated runs. Check input-to-display latency,
audio underruns and throttling. A change that saves instructions can
still cost cycles or delay a picture on an in-order A53.

Use the normal birdOS SDL build and its own link order. For a test
build only, apply one file in [patches](patches) after the provider
patches and before compiling. Leave the [measurement patches](profile)
out of the timed build. Alternate the order of control and candidate
runs and take an unchanged pair to estimate run-to-run variation.
Keep the actual GL queue, driver and depth thread separate in device
measurements. Record the maximum and its picture number even when
reporting percentiles.

| Handheld question | Evidence needed |
|---|---|
| What required software transformation? | Reason per draw, vertex count, normal and lighting use, cycles per transformed vertex and per bounds scan. Check the compiler still emits lane operations. |
| How much work can the two threads avoid? | Count transfers by size, alignment, memory region and stride. Identify the driver API and buffer type at the sampled return. Measure upload bytes, map and unmap time, GPU stalls and any driver-side copies. |
| How often do the ARM64 changes apply? | Count exits by distance, timeouts, shadow hits, recompilations, helper calls, emitted bytes, branch misses and instruction-cache misses. Count five- to eight-weight vertices separately. |
| What affects other threads? | Thread CPU across the run, depth coverage and energy, plus audio buffer deadlines. Short wakeups can be missed by sampling. |

## Build the control

For a quick check without either toolchain, run
`./run-host-tests.sh psp-cpu` at the repository root. It tests the
readers, failure detection and reporting rules on small fixtures.

From the repository root, with CMake 3.31, Ninja and a Linux AArch64 toolchain
with GLES, EGL, zlib and libpng, run

```sh
lab=$PWD/tools/psp-cpu
mkdir -p kernel/work/psp-cpu
cd kernel/work/psp-cpu
curl -fLO "$(awk '$2=="ppsspp-2.0.2.tar.xz"{print $3}' "$lab/../system/providers.sources")"
"$lab/prepare.sh" ppsspp-2.0.2.tar.xz base
"$lab/configure.sh" base build -DCMAKE_TOOLCHAIN_FILE="$lab/cross.cmake"
python3 -B "$lab/check-build.py" build
ninja -C build PPSSPPHeadless PPSSPPUnitTest
```

The example toolchain assumes Debian multiarch. For a private sysroot,
set its paths and keep both compilers at `-mcpu=cortex-a53`. This uses the release core at the provider's default
`-O2` with the headless and test frontends, bundled FFmpeg and no Wayland.
The SDL window, board sysroot, provider link order and physical GPU are
outside this test.

For an additional comparison with the provider's link order, see
[whole pictures without source probes](WINDOWS.md). That mode also
checks that a change in code around an instrumentation marker has
not accounted for the apparent savings.

## Inputs

Build with [PSPDEV for Debian](https://github.com/pspdev/pspdev/releases/tag/v20261203)
(`pspdev-debian-latest.tar.gz`, SHA-256
`63ace3d6269e5ab213dcb787237f4904ffc01a91c5dbedbc83cf616cf4ec892b`).
Export `PSPDEV` pointing to its extracted directory and put `$PSPDEV/bin`
on PATH. Run `"$lab/loads/build.sh" loads`. By default the runner uses
the ten resulting ELF files. Give each optional input its own
directory and control. [Large block transfers](COPIES.md#a-separate-block-transfer-input)
use `--only transfer`. The [direct and queued strips](STREAMS.md) and
the [packed strips](STREAMS.md#packed-vertices-with-one-to-eight-weights)
use `--only upload` with different ELFs. The [large textured rectangle
batches](RECTANGLES.md) use `--only sprites`. No downloaded art,
music, user input or card data is needed.

* **integer** mixes shifts, bit fields and data-dependent loads/stores in 16 KiB.
* **vector** uses aligned quad loads, products, sums, differences and dot
  products. The full outputs go to RAM.
* **skin** builds the SDK's BSD-licensed GU skinning example by Jesper
  Svennevid and Renaldas Zioma locally, with a fixed stop and stereo probe.
  Four indexed cylinders use eight weights per vertex and moving bones.
* **draws** changes scissor, pixel mask and shading around 512 small sprites.
* **textures** draws a grid of 256 sprites per picture from 128 distinct
  indexed 64×64 images. Each sprite reloads a 256-color palette from 64
  banks. The image and palette pairs change between pictures.
* **sas** alternates 16 looping mono PCM sources and 16 looping VAG
  sources with independent pitches and channel volumes. It checks that
  all voices are still playing and queues the actual stereo mix. Use
  `"$lab/loads/build.sh" pcm-loads --pcm` to reproduce the previous
  32-PCM input. Use a separate control directory for each input set.
* **calls** makes 2,048 indirect calls per picture across 256 short functions
  in changing order. Every target queries the kernel for thread ID or
  priority. Its result contributes to RAM, pixels and samples.
  Two [optional variants](BLOCKS.md#more-call-targets) use 1,024 targets.
  One also invalidates code on picture 9. A [third](BLOCKS.md#longer-branch-distances)
  visits 8,192 targets over four pictures.
* **geometry** submits 48 moving 3D meshes. It alternates flat and varied
  depth, indexed and non-indexed positions, triangles crossing the near
  plane and objects outside the frustum. Every other group of four uses
  explicit conditional rendering. One format has vertex normals and
  color with lighting disabled.
* **vag** exercises 32 looping compressed SAS voices. It generates raw
  ADPCM blocks from deterministic non-musical test data, cycling through
  all five predictors, and passes the mixed stereo samples to the PSP
  audio queue. No media files are used.
* **atrac** builds a RIFF stream in RAM with independent, deterministic
  noise in all four synthesis bands, at 384 bytes per stereo block.
  It consumes the initial 955 sample pairs before measurement. Every
  measured decode must return 1,024 pairs, with both channels active
  and different. All pairs enter a checksum that determines pixel colors.
  The first 704 go to the audio queue. The full decoded block remains in
  the captured RAM. The HLE dispatch count includes decoding. The mixer
  remains separate.

Two extra loads use the same hooks as `textures`. Build each in its
own directory and use the indicated `--only` with the normal checks.

* `"$lab/loads/build.sh" sprites --sprites` and `--only sprites` test
  [many consecutive rectangle batches](RECTANGLES.md) and a rollover
  inside picture 12.
* `"$lab/loads/build.sh" limits --limits` and `--only limits` test
  [single large draws](loads/limits.h). Pictures 4 and 8 supply
  32,768 and 32,769 indexed corners respectively. Both fill the
  65,536-vertex output after ignoring any unmatched corner. Pictures
  11 and 12 supply 32,770 corners sequentially and by index. PPSSPP
  must split each into two draws. Every picture also has a clear,
  two small screen-space batches before the varying draw, projected
  rectangles with one rejected pair, and a final screen-space pair.
  For a staged versus direct upload comparison use `streams.py`
  with `--expanded --routes --access access.so`. The reader checks
  vertex and index lengths and expansion scratch by picture across
  buffer changes. The projected pairs must still use scratch.

All run for 16 buffer swaps. Picture 12 doubles the loop count in integer,
vector and draws. Each load queues 704 stereo sample pairs
per picture. The build checks the sample source before editing a private
copy. Neither its source nor any SDK/test binaries are redistributed here.

## Measurement

Use a disposable Linux working directory as above. First run the reference
tests on the build without probes, then on the measurement build. Both
commands preserve reference failures in their exit status. The measurement and
offscreen GLES patches are separate, opt-in changes. The latter reuses
PPSSPP's EGL pbuffer support in its Linux headless frontend. Enable both
on the freshly prepared tree and rebuild. No board binary loads these probes.

```sh
export QEMU_LD_PREFIX=/usr/aarch64-linux-gnu  # or your AArch64 sysroot
python3 -B "$lab/upstream.py" base build unmodified
python3 -B "$lab/upstream.py" base build branch-control --branches-only
"$lab/enable.sh" base --probe --egl
ninja -C build PPSSPPHeadless PPSSPPUnitTest
python3 -B "$lab/test.py"
python3 -B "$lab/upstream.py" base build instrumented --control unmodified
python3 -B "$lab/upstream.py" base build branch-check --branches-only --control branch-control
python3 -B "$lab/screens.py" base build screens-control
```

Use QEMU 10 Linux user mode with plugin support, AArch64 binutils, the matching
`include/qemu/qemu-plugin.h`, host C compiler, glib development headers
and pkg-config. Check that `qemu-aarch64 -help` lists `-plugin`.
Set `QEMU_LD_PREFIX` to the AArch64 sysroot. Put that QEMU on PATH.
For GLES, install the target Mesa EGL and software rasterizer in that
sysroot. Set the vendor and driver paths to those of the target if necessary.
The smoke test compiles with `aarch64-linux-gnu-g++` (or `CXX`) and must
count four outer and three inner instructions. It also checks two JIT
address ranges with four instructions and two loads per category across
both ranges. Its copy test checks 32 varying sizes over 16 pictures
and excludes calls between them. No hardware performance counters are needed.

```sh
"$lab/profile/build.sh" /path/to/qemu/include/qemu
export EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=softpipe
run_psp_loads() {
    python3 -B "$lab/run.py" --binary build/PPSSPPHeadless --plugin count.so --loads loads "$@"
}
run_psp_loads --out control --faults
run_psp_loads --out software --graphics software --faults
run_psp_loads --out repeat --control control --check-only
run_psp_loads --out repeat-sw --graphics software --control software --check-only
python3 -B "$lab/report.py" control
python3 -B "$lab/report.py" control --summary
python3 -B "$lab/copy_report.py" --binary build/PPSSPPHeadless --plugin copies.so \
    --loads loads --control control --out copies
```

Both runners append [bird.ini](bird.ini) after the headless defaults.
The capture and measurement paths reject any effective
`SkipGPUReadbackMode` other than 1. Explicit test readbacks run only in
the separate correctness pass. Each invocation gets a new empty memory stick. Use a fresh output directory
for each build. [upstream.py](upstream.py) selects 74 shipped PRXs and requires
their reference files and successful comparisons, plus Arm64Emitter, VertexJit,
IRPassSimplify, strict CPUEquivalence, CPURoundingMode, VFPUDotJit,
BoundingBoxFast, DepthRaster, QuickTexHash, GEMath, VFPUDot and ColorConv.
It checks the full verbose transcript against `--control`, including the
actual text of failed comparisons. It normalizes the source root in that
transcript and ignores test duration in the status table. Exit 1 reports
reference failures even if unchanged. Exit 2 reports a unit failure,
unexpected emulator status or a difference from the control.
This runs the release archive's own tests locally. Their placeholder license
does not establish redistribution permission.

Use `--control control --out candidate` on a candidate build. For software
rendering use `--graphics software --control software` and another fresh
output directory. For the extra GLES cases, run
`python3 -B "$lab/screens.py" base build screens-candidate --control screens-control`.
Missing, repeated or corrupt screenshots fail the check. For each matched
screenshot the reader flips the top bit of the last pixel's alpha in a
private copy. The original and changed rows are compressed the same way,
and both must parse as valid PNGs. The comparison must flag that image.
Compare only within one renderer. Run
`python3 -B "$lab/report.py" control candidate --threads` for every thread
of both builds. The report checks the ELF, settings, capture logs and
timing records before comparing. It rejects a directory that mixes
different binaries, configurations, renderers or repetition counts.
Each thread has a total and one row per active area. The CPU columns
show the sum, mean per picture in the interval, and maximum with its
picture number in the **instrumented** run. The instruction peak can
occur on a different picture. Use the separate runs without counters
for whole-picture timing. No softpipe thread enters either CPU total.
For a compact comparison of several candidates, run
`python3 -B "$lab/report.py" reference-gl first-gl second-gl --changes`.
It gives the reference instruction counts and signed differences for
picture 1 and the sum for pictures 2–16. Use `--summary` for means,
peaks and timings on the same runs.

To identify work that translated blocks call into, use a separate tree
prepared with `"$lab/enable.sh" source --probe --egl --callouts` before
building. [callouts.patch](profile/callouts.patch) adds five nested scopes.
The direct MIPS fallback is `interpret`, its inner vector memory helper
is `quad`, and fallback to the IR interpreter is `ir`. The fixed code's
kernel memory helpers are `kernel_load` and `kernel_store`. The marker
instructions are excluded, but surrounding code and register allocation
can change. Measure this switch independently, using the same ELF and
`--control`. The regular control keeps this switch off.

For matched optimization comparisons add `--work` to `--probe --egl` on
both builds. [work.patch](profile/work.patch) splits out bounding-box
checks, primitive submission, nonempty GLES flushes, software transform,
projection, clipping, texture hashing, depth rasterization and VAG
sample decoding. In the [detailed control](COUNTS.md#detailed-control-by-area-and-thread),
the textures load recorded 257 `LoadClut` calls and 256 `ComputeTextureHash`
calls per picture. These took 51,914 and 667,904 instructions on picture 1
and 778,710 and 10,018,560 in total on pictures 2–16, respectively.
The `cluthash` probe is in `TextureCacheCommon::UpdateCurrentClut`.
GLES overrides that method. An empty `cluthash` row cannot tell us how
much work GLES did hashing palettes.

Events have zero instructions. `empty` counts
empty flushes. The first sufficient reason for each software transform
is recorded as `through`, `simple` (rectangles, lines, points), `flat`
(constant depth), `clipped` or `fallback`. In the geometry control,
every picture recorded 71 bounding-box checks and 44 submissions.
Of 22 software transforms, 21 were flat and one was through-mode.
No clip or depth decision is changed by these counters.

To compare the ARM64 bounding-box calculations before reduction, run
`"$lab/profile/compare-bounds.sh" control-build candidate-build` from the
directory containing `scan.so`. This needs unstripped test executables.
For this release, `BoundingBoxFast` calls the vectorized scan 50,007 times.
The plugin takes the accumulator address from X0 and reads ten vectors
at each return, before the cull test can hide a difference. The script
compares all 8,001,120 bytes. It also counts instructions in the scan
function itself. This test assumes the pinned AArch64 calling convention,
layout and non-inlined functions. Missing scans or incomplete output fail it.
The comparator also flipped the first accumulator's low bit in a private
copy and detected the change at byte one.

For the direct transform and vertex decoder tests add `--vertices` to
both `enable.sh` invocations. This adds four `PPSSPPUnitTest` commands.
Build that target and run the following beside `count.so`.

```sh
"$lab/profile/compare-vertices.sh" control-build candidate-build
"$lab/profile/compare-rectangles.sh" control-build candidate-build
"$lab/profile/compare-decode.sh" control-build candidate-build
python3 -B "$lab/strides.py" --plugin "$PWD/count.so" --out guarded \
    --binaries control-build/PPSSPPUnitTest candidate-build/PPSSPPUnitTest
```

To count only the transform calls, build both with `--vertices` and
without `--probe` or `--work`. Run
`"$lab/profile/compare-vertices.sh" --count control-build candidate-build`.
The 12 rows per build give group number, instructions and memory
instructions. Rows 1–3 have no normals and no lighting, with material,
packed and float color respectively. Rows 4–6 repeat with lighting.
Rows 7–12 follow the same order with all three normal formats. There
are 256 draws per row without normals and 768 with normals. Counts
include the calls and boundary overhead but exclude generating inputs
and comparing results.

The [rectangle comparison](RECTANGLES.md#check-the-expanded-corners)
checks ordered indices and all four corners after rotation, including
half-pixel adjustments and the palette byte selection.

The two identical outputs on the pinned setup had SHA-256
`266c914f402ca3eca1f17f7530b5a50846eeff1b59a74bd8c564ff9bf7c44263`
for the transform. The [decoder test](profile/decode.h) calls 72 generated
functions directly. It refuses a missing JIT. It crosses one to eight
weights, three weight formats and three position/normal formats. Each
decoder gets a singleton and a batch of 257 vertices with different bone
matrices. The comparison includes the alpha flag, complete destination
and extra space allowed for wide stores. A one-bit change immediately
after the first header must be detected. The first eight counter rows
give totals for nine singletons each at weights 1–8. Rows 9–16 repeat
that order for the batches. The 707,904-byte result had SHA-256
`bd3864ae360cde332306be986eea2754f545ab98ee3e891f9cefc6887f678967`.

The [guarded decoder test](STRIDES.md) repeats 11,520 formats at
both ends of a page. Narrowing the vector stores matched all bytes
but raised both instruction and memory operation counts.

### What is counted

1. The initial display enable starts the interval. The next 16 completed
   list submissions each end at a buffer swap. This is a boundary for these
   loads only. The first picture includes cold translation after display
   enable. Startup and shutdown outside the interval are excluded.
2. A correctness run checks the synchronized 480×272 render target including
   alpha, all signed 32-bit stereo mixer samples before the output gain and
   resampler, full mapped main RAM, VRAM, scratchpad, integer, FP and vector
   registers, VFPU controls and PC/HI/LO/FCR31/condition/address. Compare
   byte lengths and XXH3-128 for each part on each picture. The runner also
   checks format, activity and 16 distinct picture and audio digests.
   With `--faults`, ten extra
   integer runs each flip one bit of a private copy of a different captured
   buffer before hashing. Each must fail only the expected part on picture 3.
   The 704 sample pairs describe the submitted buffers. At a swap the mixer
   can have processed a different count in whole hardware blocks. Lengths
   and every sample in those blocks enter the check.
3. A separate plugin run counts executed AArch64 instructions, memory
   instructions (including pairs and prefetch) and thread CPU ns by picture
   and Linux user-mode vCPU. The thread that swaps is marked `emu`. Fixed
   code, dot helpers and translated blocks are identified by their actual
   allocated code ranges. Scoped regions include callees, except work charged
   to an inner scope. `draw` includes GE command handling and submission,
   `state` covers GLES state application, `vertex` includes the generated
   decoder, `skin` and `transform` separate software work, and `render`
   includes the GL queue or software tiles. The `texture` and `palette`
   scopes cover texture application and CLUT loads. `sas` and `voice`
   separate the SAS mix from its per-voice work, and `syscall` counts the
   two HLE dispatch wrappers. `other` retains the remainder.
   A counter at the start of each straight-line segment assumes completion
   without a mid-block fault. A worker can be processing an earlier submission
   when the emulation thread swaps. Its row counts work during the interval.
4. Three further runs without the plugin or readbacks give wall time and emulation
   thread CPU time. The same measurement build retains no-op
   markers and timer calls. The tables separate picture 1 from pictures
   2–16. Timing cells give the mean and **largest individual sample** with
   its picture number. Totals count only the emulation thread. The GLES
   report excludes the entire softpipe render thread, including its
   unscoped work. Wall time can still include waiting for it. The local CSV
   retains thread detail. Plugin CPU time includes QEMU compilation and instrumentation.
   None of these times measure A53 cycles or physical presentation latency.
