# Flycast depth-only comparison (verified host; hold proposed change)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

The locked Flycast2021 source is metallic77/flycast
603814c9f73b773c455d9a497f389d2f93a257fd, archive SHA-256
8aa94bdd669bab05a10ff03c8a977eccd41a30063271da3f81a7a50b1a72f4ca.
Compared to nuubOS 7be237d327576ab97c873c89740e2e602ea515cb,
`0002-GLES-renderer-cheaper-on-Mali-with-Panfrost.patch`,
blob 3c04636e3249245558c547a659653915b2f8ab34, patch SHA-256
91f63e863d4940e116ad5ef533241c0360833b7571ad19399249e17e6c5828dc.
The newer upstream work also changes ranges and mapped-buffer handling;
those are not part of this trial.

The old GLES3 vertex shader uses vpos.z=vpos.w, and pixel and
modifier fragment shaders write log2(1+gl_FragCoord.w*100000)/34.
The proposed linear depth is 2*z/max over the screen after perspective
division, potentially permitting earlier depth rejection. It changes
precision and clip-space acceptance, not just execution placement.
Old RenderFrame sets min=0 and sanitizes negative/nonfinite/above 2^20
max to 10240 before adding 0.1% margin. A vertex beyond that fallback
may now clip; previously positive reciprocal-W produces a log depth
without this vertex clipping. The new upstream GLES2 fog expression is
also different from our pin; do not fold that into this comparison.

`tools/cloud/check-flycast-depth.py ARCHIVE` extracts actual pinned
vertex and modifier fragment shaders (GLES3, Gouraud enabled) and
constructs an isolated depth-only alternative, preserving old GLES2 fog.
It compiles on real software OpenGL ES, draws overlapping triangles
with the actual depth coefficient rule, and observes winner alpha via
readback. This fixture excludes textures, full polygon/stencil behavior
and game data. Verified llvmpipe LLVM19.1.7: **7 of 28** comparisons
differ, including **3 of 14** on packed D24S8 (the pinned FBO format).
Both GREATER and GEQUAL normal/equal/valid-boundary cases match.
On packed D24S8 GREATER, tight gap z=1/1.0001 with max=1e6:
old later draw alpha191, linear earlier alpha64. On fallback max
2e6 and depth pair 1/20000, both GREATER/GEQUAL choose later alpha191
on the old path but earlier alpha64 on the candidate. D16 additionally
loses low-depth pixels against cleared depth in GREATER. Same host
results on D24 depth-only and packed stencil attachment.

**Disposition:** no patch selected or shipped; do not suggest current
source equivalence. This is a concrete precision/clipping counterexample
to mechanically applying the depth portion, not proof of occurrence in
a specific title. Actual Panfrost performance, visual differences,
depth/stencil/alpha/shadows, fog and frame pacing require matched
real content and rendered captures. Fix or explicitly justify range and
quantization behavior before considering adoption. No buffer, disc or
range changes, no production patch, and no hardware latency claim.
