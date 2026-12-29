# Checking the GLES vertex stream

See the [merged provider measurements](CURRENT.md#writing-vertices-into-gl-memory)
for repeated access traces, failed mappings and per-picture groups
of [copy calls](CURRENT.md#what-disappeared-from-flush).

## Where GLES stages vertices

The source links below refer to the pinned 2.0.2 release. The
[provider patches](prepare.sh) still apply in the measurements.

1. [DrawEngineGLES](https://github.com/hrydgard/ppsspp/blob/v2.0.2/GPU/GLES/DrawEngineGLES.cpp#L82-L85)
   starts with a 2 MiB vertex push buffer and a separate 256 KiB index
   buffer for each in-flight slot. Non-clipped, unweighted hardware
   draws already decode into a push-buffer allocation. [Weighted and
   clipped draws](https://github.com/hrydgard/ppsspp/blob/v2.0.2/GPU/GLES/DrawEngineGLES.cpp#L301-L334)
   copy from decoder scratch. Software transform pushes its own output.
2. [The normal strategy](https://github.com/hrydgard/ppsspp/blob/v2.0.2/Common/GPU/OpenGL/GLRenderManager.cpp#L61-L92)
   for the target uses local memory. Closing the buffer queues
   [a pointer, offset and length](https://github.com/hrydgard/ppsspp/blob/v2.0.2/Common/GPU/OpenGL/GLRenderManager.h#L443-L455).
   [The init step](https://github.com/hrydgard/ppsspp/blob/v2.0.2/Common/GPU/OpenGL/GLQueueRunner.cpp#L189-L206)
   passes that range to `glBufferSubData`. A [flush of a still-open
   buffer](https://github.com/hrydgard/ppsspp/blob/v2.0.2/Common/GPU/OpenGL/GLMemory.cpp#L83-L129)
   can call the same API directly.
3. [The render thread](https://github.com/hrydgard/ppsspp/blob/v2.0.2/Common/GPU/OpenGL/GLRenderManager.cpp#L503-L544)
   handles initialization, flushes and unmaps the streams, runs
   draws, then prepares storage for the next use. This is the point
   at which PPSSPP can ask GL for a writable range. It still owns
   the same slot until the existing handoff to the producer.

Skipping the scratch copy affects the emulation thread. Writing to a
driver mapping can avoid the subsequent subdata upload. Neither change
identifies the anonymous driver return site. A GL implementation can
stage a mapping internally or wait for GPU work at map time.

## Input with large vertex buffers

Run `"$lab/loads/build.sh" strips --upload`. Use `--loads strips
--only upload` with the ordinary GLES runners. The ten main ELFs
remain unchanged. [The source](loads/upload.h) generates two-weight
triangle strips, with and without index arrays. Four groups change a
bone after the first 512 vertices. The direct list stalls between the
two parts. See the queued case below for a partial decode within one
batch. The runner checks that the decoder actually ran
at least 24 times and at least 36 times on picture 12.

A skinned UV pair, color, normal and position take 36 decoded bytes.
The four strip lengths of 2,281, 2,594, 2,358 and 1,308 vertices thus
give 82,116, 93,384, 84,888 and 47,088 bytes. They exercise the lengths
seen at a [sampled return](COPIES.md#scene-1-on-the-handheld). These
choices of stride, weights, indices and repetition are synthetic.
Picture 12 intentionally exceeds the initial vertex capacity. The
original strip allocation pattern resumes on picture 13.

### Measured control

The [libc entry trace](COPIES.md#counting-calls-at-the-loaded-libc-entry)
counts calls returning to `DrawEngineGLES::Flush` on the emulation thread.
The two right columns show the subset at least 16 KiB each.

| Pictures | memcpy calls | Bytes | Instructions inside memcpy | Large calls | Large bytes |
|---|---:|---:|---:|---:|---:|
| 1 | 29 | 1,594,210 | 199,486 | 24 | 1,537,380 |
| 2–16 | 447 | 24,796,154 | 3,102,754 | 372 | 23,983,128 |
| 12 alone | 41 | 2,513,822 | 314,526 | 36 | 2,459,808 |

The large calls total 25,520,508 bytes. They include the split
batches. All pictures produced the same ten captured fields in the
instrumented and externally observed controls. The latter caught ten
independent bit faults. The GLES `report.py --only upload --digest`
result was `fc9b678d95e167382a3b779cbf9cc67ad97475a2f95b79c20f5e181d1c86a7fc`.

The detailed counting build (`--egl --vertices --layout --probe
--work --bytes`) ran 5,445,859 emulation instructions on picture 1
and averaged 2,041,539 on 2–16, peaking at 3,036,219 on picture 2.
Three host runs without the counting plugin gave emulation CPU
mean / slowest of 77.56 / 79.12 ms on picture 1 and 50.31 / 145.63 ms
on 2–16 (#12). These times include QEMU overhead. All emulation
totals exclude the softpipe thread.

## Check the GL contents before drawing

Add `--probe --streams` to both GLES builds, keeping `--egl
--vertices --layout` identical. Use a separate run for counts and
timings. Reading the buffers back can stall the renderer. Here
`upref-gl` is a checked control from `run.py` using the same ELF
and configuration as above.

```sh
python3 -B "$lab/streams.py" --loads strips --only upload \
  --control upref-gl --out stream-check \
  --binaries stream-off/PPSSPPHeadless stream-on/PPSSPPHeadless
```

The probe saves lengths at flush, then reads the GL buffers after
upload and unmap, before the corresponding draws. It restores the
previous binding. Vertex and index buffers are independent. The check
compares the order, in-flight slot, sync boundary and every used byte
within each stream. Unused capacity is excluded. The control and
repeat each produced 17 vertex buffers (25,520,508 bytes) and 16
index buffers (819,168 bytes). Coverage went from no buffer readback
to all 26,339,676 bytes per run. A one-bit change in each stream
separately failed at the affected buffer. The script also repeats
the normal ten-field check without the extra GL reads. It writes the
sizes, hashes and binary identities to `stream-check/streams.json`.

Use these checks only with a GLES 3 context. They are separate from
the birdOS build and from its `SkipGPUReadbackMode=1` setting.

## Write to a mapped vertex buffer

[`--mapped`](patches/mapped.patch) is off by default. Only the GLES
draw engine opts its vertex stream in. On Linux GLES 3 or newer,
when PPSSPP would otherwise use subdata, the GL thread asks for a
write-only mapping of the single mutable buffer in the slot. It
invalidates the old store, explicitly flushes the used range and
unmaps before drawing. This keeps the existing synchronization and
gives GL the option to wait or replace storage. There is no
unsynchronized access or new fence. The emulation thread writes
through the existing allocation interface. Index uploads stay local.

Keep aligned local memory for new, growing or replaced buffers and
for null or misaligned mappings. A mid-picture sync also drops the
old pointer and resets the offset before trying again. There is a
limit to recovery. If GL reports lost contents on unmap (`GL_FALSE`)
the bytes for that submission are already lost. Log the error and
stop mapping that stream. A failed map before any writes still has
an exact fallback.

Add `--mapped` to the second build and to the `streams.py` command.
The latter requires actual mapped writes and repeats the checks
with failed maps. All four runs matched the ten fields and all
26,339,676 GL bytes. Each caught both stream faults.

| Run on `upload` | Vertex chunks mapped / total | Mapped bytes | Vertex subdata bytes |
|---|---:|---:|---:|
| Off | 0 / 17 | 0 | 25,520,508 |
| On | 15 / 17 | 23,543,676 | 1,976,832 |
| Every map fails | 0 / 17 | 0 | 25,520,508 |
| Every second map fails | 8 / 17 | 12,299,040 | 13,221,468 |

Picture 1 used 1,537,380 mapped bytes. On 2–16, 22,006,296 bytes
were mapped. The second buffer on #12 (439,452 bytes) and the
larger replacement on #14 (1,537,380 used bytes) needed subdata.
This avoided 92.3% of explicit vertex upload bytes across the run.
The 819,168 index bytes still went through subdata.

The detailed build counted 5,445,859 → 5,445,697 emulation
instructions on #1 and 2,041,539 → 2,041,509 per picture on 2–16
(peak 3,036,219 → 3,036,081 on #2). Without internal probes, the
inclusive `Flush` count from `scopes.py` was 464,838 either way
on #1 and 5,531,430 → 5,531,244 total on 2–16. The emulation
thread still copies from scratch. Its host CPU mean / slowest on
the instrumented build went to 104.76 / 134.34 ms for picture 1
and 60.23 / 136.28 ms (#13) for 2–16. Host jobs ran concurrently.
The external state audit matched the control and caught all ten
faults. Driver time and map stalls need a board measurement.

For deterministic failure cases run `"$lab/profile/check-mapped.sh"
fresh map-test` on the host. It compiles PPSSPP's actual push-buffer
code with a fake GL backend. This includes mid-picture sync, poisoned
storage, bad alignment, growth, lost contents, and contexts that
must stay local. Local / mapped bytes went from 904 / 0 to 440 / 464.
The harness caught the planted corruption in each build.

### Independent render-thread check

The ordinary `skin` sample also passed all four `streams.py` trials.
Off / on / all failures / alternating failures wrote 0 / 5,308,416 /
0 / 2,654,208 bytes through mappings. In each run the same 5,308,416
vertex bytes and 1,732,608 index bytes arrived in GL. All ten fields
matched and the two buffer faults were caught.

A separate [`traffic.py` pass](COPIES.md#counting-calls-at-the-loaded-libc-entry)
on `upload` counted libc `memcpy` calls from outside the executable
on the softpipe render thread. On picture 1 neither trace captured
a call at least 16 KiB long. During pictures 2–16, 28 such calls
(22,723,068 bytes) fell to 17 (3,215,844 bytes). The largest fell
from 2,020,356 to 1,537,380 bytes. The windows follow the emulation
thread, so queued work can land outside them. Use the GL readback
above for complete volume. This secondary check neither identifies
every caller in the driver nor measures the handheld. No render
thread figures are included in emulation totals.

## Test a bone change within a batch

The SDK's `GU_DIRECT` code updates the stall address at each draw.
GLES finishes deferred work there. In a second test the program
records the strips with `GU_CALL` and invokes that list from a short
direct list. This leaves the same four bone changes between strips
but lets them share a batch. Only the strips go into the sublist.
The render target and clear remain in the direct list. A trial using
`GU_SEND` failed capture on picture 2. Putting the clear in the
sublist also failed the software control's framebuffer check on #1.
With the clear back in the direct list, all 16 pictures and stereo
mixes matched the original strips on **both** renderers. The two
ELFs still need separate memory and register references.

```sh
"$lab/loads/build.sh" queued --queued
python3 -B "$lab/run.py" --binary off-build/PPSSPPHeadless --plugin count.so \
    --loads queued --only upload --out qref-gl
```

Use a fresh control and `--loads queued --only upload` for all the
paired checks. The pre-existing ten default ELFs and both optional
copy inputs were byte-identical after adding this alternative.
Run the same command with `--graphics software --out qref-sw` in
place of `--out qref-gl` for a second control.

| Renderer | Queued digest |
|---|---|
| GLES | `6c54bee2e5be5e99bf8b1aaf7c74749f416a312901356e9d83e0213e7cb4e7d0` |
| Software | `19747fde9927734178297317d9b1f60a3f4933c5594ec306686f307ed2286816` |

| Control on emulation thread | Pictures | Large copies from `Flush` | Large bytes | Instruction mean | Peak | CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|
| Direct | 1 | 24 | 1,537,380 | 5,445,859 | 5,445,859 | 77.56 / 79.12 |
| Queued | 1 | 20 | 1,537,380 | 5,598,179 | 5,598,179 | 120.78 / 138.49 |
| Direct | 2–16 | 372 | 23,983,128 | 2,041,539 | 3,036,219 (#2) | 50.31 / 145.63 (#12) |
| Queued | 2–16 | 312 | 23,983,128 | 2,035,002 | 3,031,137 (#2) | 32.05 / 67.79 (#12) |

The 64 fewer large calls correspond to four joins per picture.
The same number of vertex bytes reached `memcpy`. Counts are from
separate `--traffic` and detailed passes. Timing uses three host runs
of the detailed builds with the counting plugin off.

## Decode skinned vertices into the push buffer

[`--decode`](patches/decode.patch) is a second independent switch,
also off. It targets the emulation thread. With `--mapped` enabled
as well, the decoder can write directly into the driver's mapping.

A first attempt changed only `DrawEngineGLES::Flush`. It removed
**zero** of the 396 large copies on the direct input. Detailed
emulation counts grew from 5,445,859 to 5,445,946 on #1 and
2,041,539 to 2,041,686 per picture on 2–16. The [end of
`Execute_Prim`](https://github.com/hrydgard/ppsspp/blob/v2.0.2/GPU/GPUCommonHW.cpp#L1314-L1328)
had already called `FlushSkin` and decoded into scratch. The
[skin check](https://github.com/hrydgard/ppsspp/blob/v2.0.2/GPU/Common/DrawEngineCommon.h#L120-L128)
must run before a change to the bones.

The revised patch defers that partial decode only for weighted
draws on the GLES fast path when a full flush is imminent.

* At the list's stall address, GLES goes through `FinishDeferred`.
* A changed command marked `FLAG_FLUSHBEFOREONCHANGE` flushes first.
* A world matrix load flushes before writing a changed component.
  Check only a complete, valid range before the stall. Stop on the
  first other command. An unchanged matrix does not qualify.

There is no new draw or change to list position, guest cycle
accounting or stall handling. Leave partial decoding in place
before bone updates. At the existing flush, after the shader choice,
reserve space for the exact bounds of the pending vertices. Retain
any already skinned prefix byte for byte, then continue the original
decoder with the current bones. A final vector store for XYZ can
write a fourth lane. Reserve 16 extra bytes even at rollover, then
rewind the unused space. Do not read the output mapping. CPU
clipping, software transform, completed decodes, predecoded tails
and out-of-range counts keep the old path.

Run `"$lab/profile/check-decode.sh" fresh guard-test` to compare
the decision with the original world matrix handler. Of 2,928
cases, 0 → 736 deferred. The harness checks changed and unchanged
words, short lists, invalid ranges, other commands, other backends
and the slow interpreter. It rejected an unsafe forced deferral in
both builds. The patched harness also passed ASan and UBSan.

### Copies returning to Flush

The following `traffic.py` runs compare `--decode` alone with off.
“Sample” is the SDK `skin` load. Bytes include all `memcpy` calls
from `DrawEngineGLES::Flush`, including index copies. Large means at
least 16 KiB. The last column is the highest byte total on a single
picture in that interval. The instructions are just those inside libc.
Each candidate matched the ten-field GLES control for its input.

| Input and switch | Pictures | Calls | Bytes | Large calls | Large bytes | Instructions in memcpy | Peak bytes |
|---|---|---:|---:|---:|---:|---:|---:|
| Direct Off | 1 | 29 | 1,594,210 | 24 | 1,537,380 | 199,486 | 1,594,210 |
| Direct Off | 2–16 | 447 | 24,796,154 | 372 | 23,983,128 | 3,102,754 | 2,513,822 (#12) |
| Direct Decode | 1 | 5 | 56,830 | 0 | 0 | 7,142 | 56,830 |
| Direct Decode | 2–16 | 75 | 813,026 | 0 | 0 | 102,202 | 56,830 (#2) |
| Queued Off | 1 | 29 | 1,645,360 | 20 | 1,537,380 | 205,886 | 1,645,360 |
| Queued Off | 2–16 | 447 | 25,563,404 | 312 | 23,983,128 | 3,198,754 | 2,564,972 (#12) |
| Queued Decode | 1 | 13 | 210,364 | 4 | 102,384 | 26,390 | 210,364 |
| Queued Decode | 2–16 | 196 | 3,134,468 | 61 | 1,554,192 | 393,232 | 225,980 (#12) |
| Sample Off | 1 | 8 | 440,064 | 8 | 440,064 | 55,056 | 440,064 |
| Sample Off | 2–16 | 120 | 6,600,960 | 120 | 6,600,960 | 825,840 | 440,064 (#2) |
| Sample Decode | 1 | 4 | 108,288 | 4 | 108,288 | 13,560 | 108,288 |
| Sample Decode | 2–16 | 60 | 1,624,320 | 60 | 1,624,320 | 203,400 | 108,288 (#2) |

On the direct input, 25,520,508 bytes disappeared from these calls.
All 17 vertex buffers and 16 index buffers read back identically,
and both fault checks fired. On the queued input, 23,863,932 bytes
disappeared. Some copies must remain, including prefixes decoded
under earlier bones. The SDK sample saved 5,308,416 bytes, exactly
its vertex volume. Its 1,732,608 index bytes remained. These
figures concern the copy into the push buffer. The mapping trial
measures a different copy on the way from there to GL.

## Both switches together

Enable `--mapped --decode` on a new candidate, keeping both out of
the control. There are two separate questions. Where does the decoder
write on the emulation thread? Which GL buffers use mapped storage on
the drawing thread? A prefix can be copied from scratch into a mapping,
and a decoder can write straight into a local buffer when a map fails.
Do not add the two byte savings and call that the vertex volume.

The [entry trace](traffic.py) for both switches reproduced every
`Decode` row in the preceding table, including the per-picture
peak bytes. The independent [driver check](streams.py) gave the
following totals for 16 pictures. Every index used the original
upload path. All four trials for each input matched the GL bytes,
slot and submission order, detected the two separate bit changes and
passed the ordinary ten-field check.

| Input | Vertex / index buffers | Vertex bytes | Index bytes | Mapped vertex bytes | Mapped with alternate failures | Mapped with all failures |
|---|---:|---:|---:|---:|---:|---:|
| Direct | 17 / 16 | 25,520,508 | 819,168 | 23,543,676 | 12,299,040 | 0 |
| Queued | 17 / 16 | 25,520,508 | 1,637,568 | 23,543,676 | 12,299,040 | 0 |
| SDK skin | 16 / 16 | 5,308,416 | 1,732,608 | 5,308,416 | 2,654,208 | 0 |

Separately, [compare.py](compare.py) compared **3,348,077,696
bytes** of synchronized pixels, pre-output stereo mix, memory
and CPU state against GLES controls. This covers 1,116,025,728
bytes for each strip input and 1,116,026,240 for the SDK load.
The builds without internal probes also matched all 480 captured
buffers in the [external audit](WINDOWS.md#checking-the-timing-builds)
and rejected all 30 planted faults.

A trap when reading the scope profile is that decoding now happens
inside `Flush`. On the direct input, the `flush / other` rows in
`scopes.py` went from 464,838 to 1,599,925 instructions on #1 and 5,531,430
to 23,238,241 on #2–16. The number of those calls stayed at 28 and
432 respectively. Include the command loop and the rest of the
picture before judging the change.

## Measure writes from the decoder to GL

To check the actual destination, add [`--routes`](profile/routes.patch)
to both `--streams` builds and the reader. This is a correctness
probe. It is off by default and excluded from timing. The following
pair exercises both performance changes.

```sh
"$lab/enable.sh" off --egl --layout --vertices --probe --work --bytes --streams --routes
"$lab/enable.sh" on  --egl --layout --vertices --probe --work --bytes --streams --routes --mapped --decode
# Configure and build one at a time as for the control.
python3 -B "$lab/streams.py" --loads strips --only upload \
    --control upref-gl --out routed --binaries off-build/PPSSPPHeadless \
    on-build/PPSSPPHeadless --mapped --routes --decode
```

The producer records the destination interval of each decoder call
that skipped scratch. The GL thread matches disjoint intervals against
the actual used address range of each vertex buffer **before unmap**.
It rejects overlap or a range extending across a buffer boundary.
The new trace records lengths and flags without addresses. The reader reconciles
direct bytes against producer totals and checks the corresponding
chunk sizes and mapping flags against the GL readback. A one-bit
change to the first direct count stays in range and must fail this
reconciliation, independently of the two payload faults. The reader's
`--decode` also requires real push-buffer writes and checks that
map failures preserve the decoder's per-buffer counts. Omit that
reader flag when testing mapping alone.

The first check on the unmodified control failed by 512 bytes. A
second counter at the actual `SW_CLEAR` action found 16 × 32
decoded bytes. Those draws became GL clears, so they produced no
vertex upload. The strip check requires that total decoder bytes
equal GL vertex bytes **plus the measured clears**. There is no
fixed allowance. The payload comparison remains byte for byte.

Every row covers 16 pictures. Direct and queued use the two strip
ELFs. In this test each picture delivered one nonempty GL vertex
buffer except for two on #12, in the same slot. The last three
columns only count bytes written by the decoder into live mappings.
“Failed” and “alternating” refer to the map requests.

| Input and switches | Scratch calls | Scratch bytes | Push calls | Push bytes | Into mappings | Into mappings on 1 | Into mappings on 2–16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Direct off | 412 | 25,521,020 | 0 | 0 | 0 | 0 | 0 |
| Direct both | 16 | 512 | 396 | 25,520,508 | 23,543,676 | 1,537,380 | 22,006,296 |
| Direct both failed | 16 | 512 | 396 | 25,520,508 | 0 | 0 | 0 |
| Direct both alternating | 16 | 512 | 396 | 25,520,508 | 12,299,040 | 1,537,380 | 10,761,660 |
| Queued off | 412 | 25,521,020 | 0 | 0 | 0 | 0 | 0 |
| Queued both | 96 | 1,657,088 | 316 | 23,863,932 | 22,036,572 | 1,434,996 | 20,601,576 |
| Queued both failed | 96 | 1,657,088 | 316 | 23,863,932 | 0 | 0 | 0 |
| Queued both alternating | 96 | 1,657,088 | 316 | 23,863,932 | 11,479,968 | 1,434,996 | 10,044,972 |
| SDK skin off | 80 | 5,308,928 | 0 | 0 | 0 | 0 | 0 |
| SDK skin both | 16 | 512 | 64 | 5,308,416 | 5,308,416 | 331,776 | 4,976,640 |
| SDK skin both failed | 16 | 512 | 64 | 5,308,416 | 0 | 0 | 0 |
| SDK skin both alternating | 16 | 512 | 64 | 5,308,416 | 2,654,208 | 331,776 | 2,322,432 |
| Direct map | 412 | 25,521,020 | 0 | 0 | 0 | 0 | 0 |
| Direct map failed | 412 | 25,521,020 | 0 | 0 | 0 | 0 | 0 |
| Direct map alternating | 412 | 25,521,020 | 0 | 0 | 0 | 0 | 0 |
| Direct decode | 16 | 512 | 396 | 25,520,508 | 0 | 0 | 0 |

The two separate switches explain the result. Mapping alone still
decodes to scratch. Decoding alone skips scratch, but the GL thread
still uploads every byte. With both, **23,543,676 direct** and
**22,036,572 queued** bytes went from the decoder straight into
GL mappings. The difference of 1,507,104 bytes is data copied into
mappings from prefixes skinned with the earlier bones. The other
149,472 prefix bytes landed in local storage. Those two amounts
sum to the 1,656,576 vertex bytes still copied on the queued input.

All 18 trials, including repeated controls, passed the ten-field
check, GL readback and the planted decoder count, index and vertex
faults. This proves the write destinations under softpipe. Only
the driver can decide what to do with a mapping internally.

## What the Panfrost source does

There is a concrete path from the GL call to a copy. The path can
be checked on a computer **without identifying the sampled driver
return**. The target recipe uses Mesa 24.0.9. The GL runs above used
softpipe 25.0.7. Keep those results separate.

* [Mesa buffer objects](https://gitlab.freedesktop.org/mesa/mesa/-/blob/839270df1c5a428b05f768dfcec211fa6ac2b9eb/src/mesa/main/bufferobj.c#L78)
  pass an ordinary subdata write to `pipe->buffer_subdata`. For a
  Panfrost context that is [`u_default_buffer_subdata`](https://gitlab.freedesktop.org/mesa/mesa/-/blob/839270df1c5a428b05f768dfcec211fa6ac2b9eb/src/gallium/auxiliary/util/u_transfer.c#L7).
  It maps a range, calls `memcpy(map, data, size)` and unmaps.
  The birdOS accelerated texture upload has separate dispatch.
* The candidate maps the full mutable buffer with write, invalidate
  buffer and explicit flush. Mesa converts those flags to
  `WRITE | DISCARD_WHOLE_RESOURCE | FLUSH_EXPLICIT`. For an ordinary
  [linear buffer](https://gitlab.freedesktop.org/mesa/mesa/-/blob/839270df1c5a428b05f768dfcec211fa6ac2b9eb/src/gallium/drivers/panfrost/pan_resource.c#L1166),
  `panfrost_ptr_map` gives back the buffer object's CPU pointer plus
  the offset. Flushing a used prefix records a valid range. No vertex
  data is copied on that path. For a valid mapping the Mesa unmap
  helper clears the pointer and returns `GL_TRUE`.
* If an unsubmitted batch reads the buffer, a **partial** write to
  previously used storage can make the driver preserve the entire old
  allocation in a replacement. A full invalidation skips that copy.
  A busy submitted buffer can also require replacement. When no
  replacement is available the driver can flush and wait. A direct
  pointer by itself says nothing about write bandwidth or time spent
  waiting.

### Reproduce the driver check

Use [check-pan.py](profile/check-pan.py) with the release archive or
an extracted `mesa-24.0.9` tree. It verifies the six relevant files
by SHA-256. Here the files came from the release tag at
`839270df1c5a428b05f768dfcec211fa6ac2b9eb`. None of the ten Mesa
package patches in Buildroot 2025.02.21 touches those files. The
test applies the birdOS upload and repair hunks to `pan_resource.c`
in a private temporary directory.

```sh
python3 -B "$lab/profile/check-pan.py" mesa-24.0.9.tar.xz routed/streams.json
```

For each GL run above with `--mapped`, replay the vertex lengths and
map decisions from `streams.json`. The [host harness](profile/pan.c)
uses synthetic bytes in separate stores for each range. It
compiles the actual GL buffer operations, Gallium copy helper,
Panfrost map, flush and linear unmap path. It verifies the dispatch
and calls the transfer callbacks directly. Texture staging is excluded
and asserted absent. Storage, kernel waits and GPU activity are
simulated. The test covers unused and idle ranges, a pending reader,
and a submitted busy buffer with and without a replacement.

This first replay used a fixed 2 MiB allocation for each range.
The table counts the explicit upload copy. Each strip row applies
independently to the direct and queued inputs. The last column is
the extra copy **only in the artificial case where every range has
a pending reader**, an existing valid range and a spare 2 MiB store.
Do not add it to any measured driver totals.

| Input and maps | Ranges | Subdata bytes | Bytes through maps | Extra bytes with pending reader |
|---|---:|---:|---:|---:|
| Strips off or failed | 17 | 25,520,508 | 0 | 35,651,584 |
| Strips on | 17 | 1,976,832 | 23,543,676 | 4,194,304 |
| Strips alternating | 17 | 13,221,468 | 12,299,040 | 18,874,368 |
| SDK off or failed | 16 | 5,308,416 | 0 | 33,554,432 |
| SDK on | 16 | 0 | 5,308,416 | 0 |
| SDK alternating | 16 | 2,654,208 | 2,654,208 | 16,777,216 |

On the strips, explicit copies were 1,537,380 → 0 bytes on picture 1
and 23,983,128 → 1,976,832 on 2–16. The largest later picture went
from 2,459,808 bytes on #12 to 1,537,380 on #14. In 12 trials, all
1,000 range and state combinations matched. Corrupting one bit in
a copied byte, a mapped byte or the preserved tail failed all three
checks for each input. ASan, UBSan and LeakSanitizer passed. The
sampled API, device buffer sizes, GPU dependencies, frequency of
replacement and costs on the board remain open.

### Replay growth of the vertex buffer

Run the same command with [producer access traces](#count-producer-reads-and-writes).
`GLPushBuffer::TryAddBuffer` uses the same capacity for the local
allocation and `CreateBuffer`. The checker uses that capacity for
both stores and verifies that packet order, used length and map
decision agree with the upload trace. It requires the same sequence
of capacities across all four trials. Older traces without `--access`
still use the fixed 2 MiB model above.

Growth leaves the explicit copy and mapped bytes unchanged. It
matters when the driver has to preserve contents outside an update.
The last two columns assume a pending reader and available spare
storage on **every** range, as above. These are simulated bytes,
not an estimate of the number of copies on the handheld.

| Input | Ranges at 2 / 4 / 6 MiB | Subdata off → mapped | Extra off or failed → mapped | Extra alternating |
|---|---:|---:|---:|---:|
| Direct or queued strips | 15 / 2 / 0 | 25,520,508 → 1,976,832 | 39,845,888 → 6,291,456 | 20,971,520 |
| Packed strips | 15 / 2 / 0 | 24,323,904 → 1,647,576 | 39,845,888 → 6,291,456 | 20,971,520 |
| SDK skin | 16 / 0 / 0 | 5,308,416 → 0 | 33,554,432 → 0 | 16,777,216 |
| Small draws | 16 / 0 / 0 | 1,392,640 → 0 | 33,554,432 → 0 | 16,777,216 |
| Textures | 16 / 0 / 0 | 655,360 → 0 | 33,554,432 → 0 | 16,777,216 |
| `--sprites` | 15 / 2 / 0 | 22,282,240 → 1,966,080 | 39,845,888 → 6,291,456 | 20,971,520 |
| `--limits` | 8 / 2 / 8 | 10,521,920 → 5,248,480 | 75,497,472 → 20,971,520 | 44,040,192 |

The four weighted inputs each had four traces (mapping alone,
with direct decode, and with the first 24 or 25 switches). Four
[rectangle inputs](RECTANGLES.md) added one trace each. The 20
traces gave 1,340 upload ranges across 80 trials. All 6,700
combinations with buffer states passed and all 60 one-bit faults
were detected. ASan, UBSan and LeakSanitizer produced the same
results. The driver model cannot determine whether the sampled
driver instruction actually ran during a vertex upload.

## Emulation work for each vertex switch

See the [paired upload measurements](PAIRED.md#weighted-vertex-uploads)
for runs without probes and the [four individual
rounds](PAIRED.md#check-the-order-of-the-four-rounds) for the
effect of test order.

Use four GLES builds of the same source with `--egl --layout
--vertices --probe --work --bytes` and each combination of
`--mapped` and `--decode`. Use `run.py` and `report.py --summary`,
with no stream readbacks or copy tracing. Direct and queued use
the two separate `upload` controls. Sample is the SDK `skin` input.
The softpipe thread is excluded. CPU times are mean / slowest in
milliseconds with the picture number, from three separate timing
runs per build with other jobs active.

| Input and switches | Pictures | Mean instructions | Peak instructions | Mean memory instructions | Host CPU ms |
|---|---|---:|---:|---:|---:|
| Direct Off | 1 | 5,445,859 | 5,445,859 (#1) | 1,602,544 | 77.56 / 79.12 (#1) |
| Direct Off | 2–16 | 2,041,539 | 3,036,219 (#2) | 636,768 | 50.31 / 145.63 (#12) |
| Direct Map | 1 | 5,445,697 | 5,445,697 (#1) | 1,602,492 | 104.76 / 134.34 (#1) |
| Direct Map | 2–16 | 2,041,509 | 3,036,081 (#2) | 636,750 | 60.23 / 136.28 (#13) |
| Direct Decode | 1 | 5,253,877 | 5,253,877 (#1) | 1,506,195 | 81.80 / 83.79 (#1) |
| Direct Decode | 2–16 | 1,841,991 | 2,844,226 (#2) | 536,603 | 33.69 / 73.18 (#12) |
| Direct Both | 1 | 5,253,785 | 5,253,785 (#1) | 1,506,170 | 139.70 / 165.88 (#1) |
| Direct Both | 2–16 | 1,841,821 | 2,844,165 (#2) | 536,546 | 43.19 / 101.08 (#13) |
| Queued Off | 1 | 5,598,179 | 5,598,179 (#1) | 1,647,756 | 120.78 / 138.49 (#1) |
| Queued Off | 2–16 | 2,035,002 | 3,031,137 (#2) | 633,397 | 32.05 / 67.79 (#12) |
| Queued Map | 1 | 5,598,048 | 5,598,048 (#1) | 1,647,719 | 93.72 / 125.94 (#1) |
| Queued Map | 2–16 | 2,035,031 | 3,030,973 (#2) | 633,402 | 32.97 / 64.65 (#12) |
| Queued Decode | 1 | 5,422,327 | 5,422,327 (#1) | 1,558,398 | 99.66 / 144.99 (#1) |
| Queued Decode | 2–16 | 1,851,861 | 2,855,281 (#2) | 540,308 | 33.56 / 67.21 (#12) |
| Queued Both | 1 | 5,422,191 | 5,422,191 (#1) | 1,558,350 | 102.42 / 131.51 (#1) |
| Queued Both | 2–16 | 1,851,620 | 2,855,145 (#2) | 540,234 | 41.83 / 69.48 (#12) |
| Sample Off | 1 | 6,466,329 | 6,466,329 (#1) | 1,747,260 | 86.49 / 100.87 (#1) |
| Sample Off | 2–16 | 1,667,972 | 2,715,961 (#2) | 361,965 | 25.51 / 83.30 (#7) |
| Sample Map | 1 | 6,466,110 | 6,466,110 (#1) | 1,747,216 | 137.45 / 159.67 (#1) |
| Sample Map | 2–16 | 1,668,015 | 2,715,818 (#2) | 361,941 | 29.17 / 91.83 (#13) |
| Sample Decode | 1 | 6,424,754 | 6,424,754 (#1) | 1,726,459 | 106.43 / 118.26 (#1) |
| Sample Decode | 2–16 | 1,626,426 | 2,674,531 (#2) | 341,153 | 17.40 / 35.41 (#2) |
| Sample Both | 1 | 6,424,618 | 6,424,618 (#1) | 1,726,411 | 84.64 / 86.53 (#1) |
| Sample Both | 2–16 | 1,626,470 | 2,674,439 (#2) | 341,132 | 21.05 / 32.69 (#2) |

On pictures 2–16 the two switches together saved about 199,718
emulation instructions per direct picture, 183,382 per queued
picture and 41,502 per SDK picture. Almost all of that change
comes from the earlier decode destination. Mapping alone changed
the emulation mean by −30, +29 and +43 instructions respectively.
Measure drawing-thread CPU, stalls and buffer replacement to
judge that switch.

The slowest later sample with both switches fell from 145.63 to
101.08 ms on direct, rose from 67.79 to 69.48 ms on queued and
fell from 83.30 to 32.69 ms on the SDK input. The first direct
picture regressed in these runs. Host times also moved considerably
with mapping alone, despite little change in the emulation counts.

The [22-switch build](README.md#all-22-together) separately passed
all 12 GL stream comparisons on these inputs, including alternating
and forced failures. The number of mapped buffers, vertex and index
bytes reproduced the two-switch table in
[both switches together](#both-switches-together).

## Packed vertices with one to eight weights

Build `"$lab/loads/build.sh" packed --packed`, then run each renderer
with `--loads packed --only upload` in a fresh control directory.
[This input](loads/packed.h) uses a called list with byte weights,
16-bit texture coordinates, 565 color, byte normals and signed short
positions. It changes the stride every second draw format. The first
two groups use 219 byte indices starting at 5 and 2,431 short indices
starting at 13. Neither range includes either end of the strip. In the
last group each of eight unindexed strips changes its last bone after
258 of 2,463 vertices. Picture 12 repeats the two indexed groups.

The GLES control made 33 vertex and 33 submit calls per picture,
including the clear, rising to 49 of each on picture 12. Each renderer
produced 16 distinct pictures. The table counts the emulation thread.
Host CPU times are the mean and maximum of three untraced runs on a
shared computer. Tile scheduling affects the software renderer.

| Control | Pictures | Instructions/picture | Peak | CPU ms mean / max |
|---|---|---:|---:|---:|
| GLES | 1 | 7,823,126 | 7,823,126 (#1) | 206.80 / 208.47 (#1) |
| GLES | 2–16 | 3,859,746 | 5,738,489 (#12) | 95.23 / 152.74 (#2) |
| Software | 1 | 149,157,097 | 149,157,097 (#1) | 701.21 / 853.39 (#1) |
| Software | 2–16 | 184,630,736 | 252,356,136 (#12) | 700.60 / 1,064.81 (#12) |

The `--routes` check matched 17 vertex buffers (24,323,904 bytes)
and 17 index buffers (4,047,648 bytes) in order on **each** row.
Both streams detected their planted faults. All indices used subdata.

| Switches and map result | Decoder calls to push | Bytes to push | Vertex bytes in mappings | Decoder bytes written directly into mappings |
|---|---:|---:|---:|---:|
| Off | 0 | 0 | 0 | 0 |
| Both, normal | 384 | 21,856,824 | 22,676,328 | 20,450,448 |
| Both, all failed | 384 | 21,856,824 | 0 | 0 |
| Both, alternating | 384 | 21,856,824 | 11,780,352 | 10,550,880 |

Of the 20,450,448 direct bytes, 1,318,860 were on picture 1 and
19,131,588 on pictures 2–16. The 2,467,080 uploaded bytes left in
scratch equal the 128 pre-update prefixes of 9,288 bytes plus the last
draw in each called list (15 × 79,380 and 1 × 87,516). A return from
a list gives no guarantee of an immediate flush. The 16 clears add
another 512 decoded bytes that never reach the vertex stream.
The two-switch GLES run also matched all 1,116,025,728 captured
bytes and the independent reader matched 160 fields and caught
all ten faults on the build without probes.

SHA-256 for the ELF and the two independent control capture sets
(`report.py`, one load per renderer) follows.

```
2681fab8d43fa04c2254c7eccd181be251b21bc1f9de7a7e48d8122c91ca3649  upload.elf
53eebae95572f9a75d15c4966128717a7094c238c43979625e8103a73d84c4de  GLES
90a0d48a693abfa45d1546c5d3c80b5f59bfd25a615eee3ca04bfeac6933af2a  software
```

### Cost of packed vertices

Use the same [four builds](#emulation-work-for-each-vertex-switch)
and the packed ELF above. These are GLES emulation-thread counts.
Times are mean / maximum whole-picture CPU ms across three runs
per build, with other host jobs running.

| Input and switches | Pictures | Mean instructions | Peak instructions | Mean memory instructions | Host CPU ms |
|---|---|---:|---:|---:|---:|
| Packed Off | 1 | 7,823,126 | 7,823,126 (#1) | 1,895,551 | 206.80 / 208.47 (#1) |
| Packed Off | 2–16 | 3,859,746 | 5,738,489 (#12) | 803,110 | 95.23 / 152.74 (#2) |
| Packed Map | 1 | 7,822,885 | 7,822,885 (#1) | 1,895,460 | 186.42 / 241.10 (#1) |
| Packed Map | 2–16 | 3,859,746 | 5,738,100 (#12) | 803,097 | 81.37 / 162.74 (#5) |
| Packed Decode | 1 | 7,662,698 | 7,662,698 (#1) | 1,813,557 | 135.48 / 166.89 (#1) |
| Packed Decode | 2–16 | 3,693,337 | 5,487,143 (#12) | 717,961 | 55.26 / 144.90 (#12) |
| Packed Both | 1 | 7,662,380 | 7,662,380 (#1) | 1,813,458 | 202.33 / 285.88 (#1) |
| Packed Both | 2–16 | 3,693,087 | 5,485,993 (#12) | 717,902 | 86.76 / 202.33 (#2) |

Mapping alone saved **three** emulation instructions over the
whole later interval. The two means round to the same number.
With both switches on, the mean dropped by 166,659 instructions
per later picture. The decoder executed exactly 2,712,350
instructions on picture 1 and 42,090,950 on 2–16 in each of the
four builds. The separate flush count fell from 699,959 to 537,158
on picture 1 and from 9,407,502 to 6,872,581 on the rest. The
slowest host CPU samples regressed with both switches on.

As a check on interactions, the [first 22 switches](README.md#all-22-together)
together gave 7,585,344 instructions on picture 1, then a mean of
3,665,981 and a peak of 5,453,081 on picture 12. CPU ms were
225.73 / 241.42 on picture 1 and 74.46 / 135.57 on 2–16 (#2).

The software renderer reached neither changed GLES path. Its
vertex totals were identical with the two switches off and on.
The mean whole-thread instruction count on 2–16 moved from
184,630,736 to 160,467,564. Its slowest picture rose from 1,064.81
to 1,071.88 CPU ms (both #12), and its first-picture CPU mean /
maximum rose from 701.21 / 853.39 to 929.03 / 1,078.49 ms. See
[software tile scheduling](COUNTS.md#why-the-software-renderer-varies-between-runs).

All four GLES candidates and the two combined builds on the
software renderer each matched 1,116,025,728 captured bytes.
Across the six candidates and two controls, the independent
reader checked 1,280 fields and detected all 80 one-bit changes.
With `--timeout` added to the 22 switches, all four GLES
mapping trials reproduced the packed stream lengths, used bytes
and direct decoder counts above.

### Cross-check with 23 switches

Add `--timeout` to the [22-switch combination](README.md#all-22-together)
and repeat the [decoder check](#measure-writes-from-the-decoder-to-gl).
The direct, queued, packed and SDK inputs each ran with the control,
normal maps, forced failures and alternating failures. Every field
of the `streams.json` load records matched the corresponding
`--decode --mapped` pair, including slots, sync flags, lengths,
digests and decoder bytes per buffer. The 16 trials covered
322,693,344 vertex bytes and 32,947,968 index bytes, including
repeated controls. All 48 planted faults were detected.

Counting only the four normal mapping runs, 71,339,112 of
80,673,336 vertex bytes went from the decoder straight to a GL
mapping. This total describes these inputs. Application frequencies
and driver waits still need measurement.

## Count producer reads and writes

The [`--routes` check](#measure-writes-from-the-decoder-to-gl)
establishes where the final vertices landed. A different question
is how much memory work the decoder removed, and whether the
emulation thread ever read back from a write-only mapping. For
this use the separate [`--access` probe](profile/access.patch)
and [QEMU plugin](profile/access.c). Keep both out of timing runs.

Prepare the same clean pair as [above](#check-the-gl-contents-before-drawing).
Build `access.so` with [the other plugins](README.md#measurement).
Run from the directory containing the plugins.

```sh
"$lab/enable.sh" access-off --egl --layout --vertices --probe --work --bytes --streams --routes --access
"$lab/enable.sh" access-on  --egl --layout --vertices --probe --work --bytes --streams --routes --access --mapped --decode
# Build each tree in turn.
python3 -B "$lab/streams.py" --loads strips --only upload \
    --control upref-gl --out writes --binaries access-off-build/PPSSPPHeadless \
    access-on-build/PPSSPPHeadless --mapped --routes --decode --access "$PWD/access.so"
```

For mapping alone, omit `--decode` from the candidate and the reader.
Use the corresponding ELF and control for queued strips, packed
strips and SDK skin. Each pair runs off, on, every map failing, and
alternating failures. Every trial also runs the normal ten-field
comparison without stream reads.

* The plugin counts memory accesses from the thread that swaps,
  while the vertex buffer is open to the producer. The two ranges
  are `DrawEngineCommon::decoded_` and the current vertex push
  buffer. The latter can be local or mapped. The plugin records
  lengths and counts. It never samples the data or logs pointers.
* It marks each written byte, checks the submitted prefix for holes
  and reports the farthest write beyond that prefix. A vector store
  can touch the next vertex and be overwritten. Total store bytes
  include these writes. A hole, a read from a write-only mapping or
  a write more than 16 bytes past the used end fails the check.
  An access straddling an allocation boundary aborts the run. Memory
  accesses wholly outside the tracked ranges are out of scope.
  The probe requires aligned buffers and excludes mid-picture GL sync.
* [The reader](streams.py) checks sizes and map flags against the GL
  thread. On the weighted inputs it groups consecutive chunks with
  the same slot and verifies the bytes against decoder calls and
  measured clears between swaps. This keeps both chunks of the
  rollover on picture 12 together. Scratch reads must cover the
  copied prefix and stores must cover all scratch output.
* The plugin smoke test writes overlapping vectors into ordinary
  test memory. It exercises a hole, a read and a five-byte overhang.
  On each real trace the reader plants a hole and, if a mapping was
  used, a read. The negative tests also shift one byte across swaps
  while preserving the global totals.

These are **access sizes reported by QEMU**. The sum covers the
producer's push stores and scratch loads and stores. It excludes
source vertices, indices, GL consumption and other threads. A write
to cached memory may cost very differently from one to a driver
mapping. Only hardware measurements can establish cache behavior,
DRAM traffic or time.

### Access sizes on the weighted inputs

Mapping alone left producer access sizes unchanged on every chunk.
Arrows go from off to `--mapped --decode`. Both versions made zero
reads from the push buffer.

| Input | Pictures | Used vertex bytes | Push stores | Scratch stores | Scratch reads | Total bytes accessed |
|---|---|---:|---:|---:|---:|---:|
| Direct | 1 | 1,537,380 | 1,537,984 → 1,879,020 | 1,879,052 → 32 | 1,538,016 → 32 | 4,955,052 → 1,879,084 |
| Direct | 2–16 | 23,983,128 | 23,992,512 → 29,312,712 | 29,313,192 → 480 | 23,992,992 → 480 | 77,298,696 → 29,313,672 |
| Queued | 1 | 1,537,380 | 1,537,920 → 1,856,348 | 1,879,052 → 125,168 | 1,537,952 → 102,496 | 4,954,924 → 2,084,012 |
| Queued | 2–16 | 23,983,128 | 23,991,552 → 28,968,552 | 29,313,192 → 1,900,048 | 23,992,032 → 1,555,888 | 77,296,776 → 32,424,488 |
| Packed | 1 | 1,472,544 | 1,473,408 → 1,765,732 | 1,799,808 → 187,868 | 1,473,440 → 153,824 | 4,746,656 → 2,107,424 |
| Packed | 2–16 | 22,851,360 | 22,864,768 → 27,416,980 | 27,929,920 → 2,827,964 | 22,865,248 → 2,315,504 | 73,659,936 → 32,560,448 |
| SDK | 1 | 331,776 | 331,840 → 405,504 | 405,536 → 32 | 331,872 → 32 | 1,069,248 → 405,568 |
| SDK | 2–16 | 4,976,640 | 4,977,600 → 6,082,560 | 6,083,040 → 480 | 4,978,080 → 480 | 16,038,720 → 6,083,520 |

On the direct strips, decoding into the push buffer removed 51,060,992
bytes of accesses across 16 pictures. This is twice the 25,530,496
bytes stored by the original copy, including its overlapping stores.
The 396 large copies carried
25,520,508 useful bytes. The replacement wrote **31,191,732** bytes
to the push buffer, of which 28,775,604 went to mappings. The
difference between stores and useful bytes is why counting only
`memcpy` lengths can give an incomplete picture.

All 32 trials across the two pairs and four loads matched their GL
bytes. Every used byte in 536 chunks was written. The largest write
past the end of the submitted range was four bytes within the reserved
padding. The checks detected 64 payload faults, 32 decoder length
faults, 32 holes and 16 unexpected reads in the trace.

### Stores to driver memory

Both normal mapping runs used the same 75,072,096 mapped bytes
across the four loads. The decoder wrote directly to 71,339,112
of them with both switches. The remaining 3,732,984 bytes went
through scratch, including prefixes skinned before a bone change.
Those bytes still need copying even if the push buffer is mapped.

| Input | Used mapped bytes | Store bytes with mapping alone | Store bytes with mapping and direct decoding |
|---|---:|---:|---:|
| Direct | 23,543,676 | 23,552,864 | 28,775,604 |
| Queued | 23,543,676 | 23,551,904 | 28,441,876 |
| Packed | 22,676,328 | 22,689,632 | 27,222,448 |
| SDK | 5,308,416 | 5,309,440 | 6,488,064 |
| Total | 75,072,096 | 75,103,840 | 90,927,992 |

Adding direct decoding reduced total accesses to the two producer
buffers from 260,020,008 to 106,858,216 bytes. **Stores to mapped
memory rose by 15,824,152 bytes** as overlapping decoder stores
replaced copy loops. This difference matters if the driver supplies
memory with a different cache policy. Keep mapping alone, direct
decoding alone and the pair separate when measuring hardware.
These are input totals, with no weighting by scene frequency.

### How much reached the mapping across all inputs

With the [24 switches](INTEGRATION.md#with-the-dispatcher-change),
**79,768,768 of 85,370,008 vertex bytes were mapped** in the normal
GLES run. Of those, the decoder wrote **71,937,864** straight into the
mapping. All 8,544,192 bytes of indices used the original upload path.
On geometry only 598,752 of the 2,505,312 mapped bytes came directly
from the decoder. The small draws and texture uploads used mappings
without any direct decoder writes. A mapped byte alone tells us
nothing about how much work was saved producing it.

For this comparison repeat the [access test](#count-producer-reads-and-writes)
with the full candidate. Omit the reader's `--decode` assertion for
inputs other than `upload` and `skin`. Use the [default ten](README.md#inputs),
direct, queued and packed strips, and the [transfer input](COPIES.md).
Each uses its own control ELF. Group consecutive vertex chunks by
frame slot, then check direct writes against the decoder between swaps.
Even when clipping or expansion changes the final vertex count we can
check the direct part this way. Keep the stricter comparison against
all decoded bytes and clears for the four weighted inputs.

All columns are sums in bytes. **Direct** means decoder output in mapped
memory. **Producer** counts scratch stores, scratch reads and push stores,
with the same probes on both sides. The seven identical rows are shown
once per interval for integer, vector, calls, mixed SAS, VAG, ATRAC and
block transfers. These are the bytes for **each** load.

| Input | Pictures | Vertex bytes | Mapped | Direct | Producer off → on |
|---|---|---:|---:|---:|---:|
| Direct | 1 | 1,537,380 | 1,537,380 | 1,537,380 | 4,955,052 → 1,879,084 |
| Direct | 2–16 | 23,983,128 | 22,006,296 | 22,006,296 | 77,298,696 → 29,313,672 |
| Packed | 1 | 1,472,544 | 1,472,544 | 1,318,860 | 4,746,656 → 2,107,424 |
| Packed | 2–16 | 22,851,360 | 21,203,784 | 19,131,588 | 73,659,936 → 32,560,448 |
| Queued | 1 | 1,537,380 | 1,537,380 | 1,434,996 | 4,954,924 → 2,084,012 |
| Queued | 2–16 | 23,983,128 | 22,006,296 | 20,601,576 | 77,296,776 → 32,424,488 |
| SDK | 1 | 331,776 | 331,776 | 331,776 | 1,069,248 → 405,568 |
| SDK | 2–16 | 4,976,640 | 4,976,640 | 4,976,640 | 16,038,720 → 6,083,520 |
| Geometry | 1 | 158,580 | 158,580 | 37,620 | 306,880 → 287,872 |
| Geometry | 2–16 | 2,346,732 | 2,346,732 | 561,132 | 4,550,656 → 4,265,536 |
| Small draws | 1 | 81,920 | 81,920 | 0 | 139,328 → 139,328 |
| Small draws | 2–16 | 1,310,720 | 1,310,720 | 0 | 2,229,184 → 2,229,184 |
| Textures | 1 | 40,960 | 40,960 | 0 | 73,792 → 73,792 |
| Textures | 2–16 | 614,400 | 614,400 | 0 | 1,106,880 → 1,106,880 |
| Each of seven others | 1 | 1,280 | 1,280 | 0 | 2,240 → 2,240 |
| Each of seven others | 2–16 | 19,200 | 19,200 | 0 | 33,600 → 33,600 |

The 56 trials include off, on, every map failing and alternating
failures on all 14 inputs. All 908 vertex chunks and 900 index chunks
matched in length, order and content. Every used byte was written,
no producer reads touched the push buffers, and the largest extra
write extended four bytes past the used range. All ten picture
checks matched. Repeating without the memory plugin and its probe
gave the same uploads and decoder destinations.

The reader detected 112 payload faults, 56 wrong decoder lengths,
56 holes and 28 reads from write-only mappings. Moving a byte
across a picture boundary with the totals unchanged also failed
the [reader test](test.py). Replaying the 268 weighted ranges
with the original fixed 2 MiB stores
through the [driver check](#reproduce-the-driver-check) agreed with
the runs using only `--mapped --decode`. This exercises the source
with simulated busy buffers. Actual driver calls, memory type and
waits on the A53 still need measurement.
