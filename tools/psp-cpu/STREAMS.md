# Checking the GLES vertex stream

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
bone halfway through so the first 512 vertices can already be skinned
at the final flush. The runner checks that the decoder actually ran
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
python3 -B "$lab/streams.py" --loads uploaddemo --only upload \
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
