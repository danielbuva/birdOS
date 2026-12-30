# M1 — Sideways panel, no new render pass

**Proposed / analysis, 2026-12-30.** This is a source review, not a
handheld result. Reviewed the port owner's tree
`201363135f5c3b61d99ad53264c19f029687a786`, not a new merged port.
No rotation code, kernel, device tree, panel, loader or build setting
is changed. M2/M3 need coordination with the port owner.

## Verified hardware facts from public sources

- Anbernic's [RG28XX specification](https://win.anbernic.com/product/395.html)
  gives the player's 640×480 IPS display. The upstream [Linux ST7701
  panel driver at a pinned revision](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/%2B/8a0224da5f808694b1fd0d00e26f0c8dcad179b5/drivers/gpu/drm/panel/panel-sitronix-st7701.c)
  defines the RG28XX panel mode as 480 active horizontal pixels by 640
  active vertical pixels. The [2024 upstream panel submission](https://lkml.iu.edu/2408.0/03092.html)
  identifies it as the same handheld's portrait panel. These agree on
  the pixel count, not the logical orientation.
- The other system's own [platform notes](https://github.com/nuubos/nuubOS/blob/main/docs/dev/platform.md)
  describe consuming a connector orientation for its H700 compositor
  and splash. This is useful comparative evidence, not confirmation
  of our device tree, physical mounting direction or scanout support.
- K prerequisite: Anbernic's [RG CubeXX specification](https://win.anbernic.com/product/486.html)
  gives a 720×720 IPS display and joystick lighting. The
  [manufacturer manual (retailer-hosted copy)](https://media.s-bol.com/Nz7JJq5Ev03p/original.pdf#page=1)
  diagrams two analog joysticks, D-pad and ABXY. Do not infer actual
  kernel input bits, stick-click availability or build-time profile
  values from a product photograph/manual alone.

The [DRM KMS rotation property](https://www.kernel.org/doc/html/latest/gpu/drm-kms.html)
can expose supported transformations per plane; generic API
availability does not establish that an H700 plane can rotate 90
degrees. Connector orientation is a separate fact. Require the port
owner's verified panel direction and plane property evidence before
selecting either transform; no runtime model detection is proposed.

## Pixel traffic accounting (not latency measurements)

Both RG28XX orientations are 307,200 pixels. At XRGB8888, one full
surface is 1,228,800 bytes (1.172 MiB). A separate full-frame transpose
would read and write 2,457,600 additional bytes each update, or
147.456 MB/s at 60 updates/s; 294.912 MB/s at 120 updates/s if that
rate were supported. These are arithmetic examples, not panel refresh
claims. Scanout alone reads one surface each refresh, independent of
the logical quarter-turn. A single RGB565 source read/write at
640×480 is 1,228,800 bytes; actual core dimensions vary. At 720×720,
a 32-bit surface is 2,073,600 bytes, 50% larger than 720×480;
a second full transfer adds 4,147,200 bytes. Dirty rectangles can
reduce this; cache-line fills, writes, stride, tiling and format
conversion can increase physical traffic. No timings inferred.

## Owners and alternatives

| Existing route (port source) | Earliest useful place for the transform | Incremental logical traffic and decision |
|---|---|---|
| Plain menu, `launcher/bird-launcher.c` (store_pixel, rectangle, cached/composed regions) | Parameterized logical rectangles/glyph spans written directly into physical orientation, specialized row/column order for portrait output; no new stage in an upright build. | One destination store per pixel as before, no new full-size buffer. Row-contiguous upright fast paths must stay untouched. Tiled/column stores may cost more cache work; measure before adopting. |
| Native kit apps, `apps/kit/bird-kit.c:kit_show` | Transform the already-required dirty-span publish from logical canvas to physical framebuffer; direct-drawing specialization only if matched test shows benefit. | Fused copy reads/writes the same logical dirty pixels, no extra complete copy. A full extra transpose would cost 2.458 MB/update. Keep the public logical kit dimensions and damage semantics. |
| Wayland clients via `kernel/rocknix/stock-root/bird-kiosk.c` (wlroots scene-output commit) | Output transform in an existing renderer pass if it already composites; prefer a verified plane transform when direct scanout is available. | No additional complete surface pass if fused. If it forces composition where direct scanout previously worked, account for source reads and destination writes (+2.458 MB for a matched 32-bit full surface minimum logical model), GPU use and fence/deadline changes. |
| RetroArch direct KMS, `tools/system/bird-run.h` route and optional `bird-plane.h` / `bird-frame.h` | For GL rendering, fuse in the existing final draw. For direct plane rendering, require confirmed rotation of the game and overlay planes, not only connector orientation. | Fused draw does not add another full output read/write. For a plane fallback losing direct scanout, extra full draw/transfer, memory and frame delay must be counted; do not silently trade the existing route away. |
| Native small player, `apps/player/play-screen.h` | Fold rotation into the existing CPU scale/compose destination stores. | Same destination pixel count, no added full-size intermediate. Need matched frame output, vsync ordering and CPU cost including bezel/overlay. |
| PSP, DS (DraStic/DSperate), ports, `bird-run.h` and `bird-dsperate.h` | Verify each real native, SDL/KMS or kiosk route; prefer its existing final draw or compositor transform. | No extra pass is an objective, not guaranteed. DS dual screens, overlays and standalone return path need separate checks. No core orientation/default change for other devices. |
| MPV/video / PiP / media overlays | Transform using the existing composition or verified per-plane transform; preserve video aspect and logical positioning. | Decoded surface may be YUV (640×480 4:2:0 is 460,800 ideal bytes). Extra conversion/composite costs depend on format and pitch; cannot assume one XRGB transfer only. Avoid extra CPU frame copy; assess subtitles and overlay composition. |

The relevant route evidence is in the reviewed port source, also
[PLANE_DISPLAY](PLANE_DISPLAY.md) for the direct-plane accounting.
The existing kit already copies dirty spans; the native small player
already allocates 32-bit scanout buffers. Do not change either route
merely because the panel reports a portrait timing.

## Recommendation and gates

One compile-time logical-to-physical geometry contract, consumed by
the display owners; no general runtime rotation layer. Prioritize
the plain menu's direct drawing (M3 separately), dirty publish for
kit, and an already-existing final draw for rendered applications.
Only use a plane transform if the driver and all visible planes support
it and the matching unit confirms it. A universal post-process
transpose is not the default. If any proposed path adds a render
pass, frame delay, or measurable latency, retain the prior path until
a better solution exists.

M2: with original generated asymmetric picture, verify orthogonal
corner/edge colors, every pixel after inverse transform, clipping at
four boundaries, partial updates, and correct logical directions for
D-pad (do **not** rotate the physical controls a second time). Check
both quarter-turn conventions in a disposable host canvas; exact
device direction remains an owner fact. Check unchanged upright
render/hash and store counts. M3: count actual plain-menu writes and
instructions for the same picture under upright and direct transformed
drawing, including dirty updates; compare a separate-copy control.
No hardware claim from host instruction counts. Do not enable any
rotation in a build from these tests.

**Needs owner review:** the port branch merge/audit interface, exact
panel orientation, DRM plane properties, output format and stride,
device/controller facts, native route and input-to-photon latency,
full menu/apps/game/overlay/HDMI/standby-return correctness. K square
layout also needs the port's agreed geometry contract. Until then
this is a non-overlapping analysis, independent of the unresolved
port merge.

### M2 host coordinate oracle

`python3 -B kernel/rocknix/tests/test-rotated-canvas.py` verifies both
quarter turns on a 7×5 and 640×480 original asymmetric canvas. An
independently enumerated destination and inverse readback match every
pixel. Four corner identities, four logical movement directions,
four edge-intersecting updates and two ordinary interior/corner updates
match. The reference direct-write model uses 307,200 stores for a full
640×480 image, and 21 for the six dirty regions, in each direction.
It does not exercise the launcher's renderer, actual controls or a
driver; use it as an oracle when evaluating M3 or a future implementation.

### M3 host plain-menu content replay

**Experimental host trace**, before the port merge. Run
`python3 -B kernel/rocknix/tests/test-rotated-menu-prototype.py`.
The test copies the actual launcher to a private temporary folder and
adds one trace hook at `rg34xx_rectangle`. It draws the real plain
menu content rows over a full opaque background for four ordinary
pages at 640×480. It then replays the clipped rectangles (including
actual glyph runs) into upright and turned memory, using the existing
`rg34xx_fill_span` unchanged. Upright replay equals the actual source
canvas byte-for-byte; both turned canvases equal it under independent
inverse readback. Original generated settings are unchanged.

| Page | Rectangles | Pixel stores, each direction | Written bytes, each direction | Upright spans | Turned spans |
|---|---:|---:|---:|---:|---:|
| Settings | 801 | 329408 | 1317632 | 2882 | 4604 |
| Games | 1148 | 332112 | 1328448 | 3687 | 5758 |
| Battery | 1153 | 332984 | 1331936 | 3783 | 5954 |
| Screen & sound | 1110 | 331956 | 1327824 | 3676 | 5578 |

Overdraw is included in these stores. Turning rectangle extents
before filling preserves logical destination bytes but increases
the count of physical row spans, about 1.52–1.60× for this trace.
A separate turn-after-draw would add a complete read and write,
2,457,600 bytes, instead. These are logical bytes, not bus reads/writes.

Two host runs, each 15 alternating samples of 20 replays, median
process CPU microseconds per replay (upright / clockwise / counterclockwise):

| Page | First run | Second run |
|---|---|---|
| Settings | 41.085 / 50.320 / 45.495 | 44.275 / 40.918 / 42.107 |
| Games | 48.338 / 45.380 / 47.568 | 45.485 / 50.351 / 57.294 |
| Battery | 43.882 / 45.046 / 43.660 | 53.499 / 45.951 / 52.910 |
| Screen & sound | 43.434 / 45.341 / 46.163 | 46.387 / 49.512 / 50.342 |

The direction of the CPU-time difference is not consistent, and
the increased span count may be expensive on the A53. **Do not
enable this.** An own-process retired-instruction counter probe
returned ENOENT; perf, Valgrind and a suitable QEMU instruction
counter are not present in this VM. Executed instruction counts
are unmeasured; spans are not instructions. No claim of unchanged
latency follows from the host numbers.

The tested branch and reviewed port head have identical
`rg34xx_fill_span`, `rg34xx_rectangle` and `draw_content_rows`
implementations, but not identical glyph drawing sources. These
results therefore describe the actual pre-merge review-branch
content, not a complete run on the newer port. It does not replay
the full header/footer, cached background, direct pixel/strip
writes, transitions or renderer integration. Match those plus
actual instruction counts and device timing after the owner
resolves the canonical port interface. No production build was
modified.
