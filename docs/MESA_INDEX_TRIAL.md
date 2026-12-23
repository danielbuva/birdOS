# Mesa indexed-draw investigation (task 4)

**Analysis / host only.** No device, physical timing, Mesa binary, or
performance fix claimed. This diagnostic is deliberately not selected by
the normal composition recipe. No change to the core patches, loader or
GPU synchronization contract. Keep the Flycast and PPSSPP range experiments
as references and possible fallbacks.

## Verified source and decision

The independent system imports Mesa 24.0.9 through Buildroot 2025.02.20
([package hash](https://github.com/buildroot/buildroot/blob/2025.02.20/package/mesa3d/mesa3d.hash)).
The official Mesa and Buildroot archive hashes are pinned by the checker
below. The ten Buildroot Mesa patches and the two birdOS Mesa patches
have no overlapping target files.

* [Panfrost bounds selection](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/drivers/panfrost/pan_helpers.c#L121-L155)
  uses explicit caller bounds, the existing cache, or a fallback scan.
  [The ordinary fallback](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/auxiliary/util/u_vbuf.c#L1297-L1404)
  maps/reads/unmaps, handling index widths and primitive restart. The
  indirect path also scans directly, so the wrapper is not a census of
  all index reads.
* [Gallium transfer](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/auxiliary/util/u_transfer.c#L7-L38)
  uploads with map/copy/unmap. [Panfrost resource](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/drivers/panfrost/pan_resource.c)
  owns its transfer and BO lifecycle; GL's initial index bind does not
  prove that later uses of the same buffer are CPU-only.
* **Rival A, needs-owner-review: write-back BOs.** Linux 7.0.11 Panfrost
  has the 1.6 WB mapping/sync ABI
  ([UAPI](https://github.com/gregkh/linux/blob/v7.0.11/include/uapi/drm/panfrost_drm.h)).
  [Mesa 26.3.3 kmod](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-26.3.3/src/panfrost/lib/kmod/panfrost_kmod.c)
  is useful reference for capability gating and sync operations. A create
  flag alone is not a valid backport. Preserve all existing ordering and
  fences, cache maintenance in both directions, CPU/GPU and imported/exported
  ownership, map/flush/orphan/copy and BO reuse. Hold until these lifetimes
  can be demonstrated on the selected driver and kernel.
* **Rival B, needs-owner-review: bounded CPU-upload shadow.** Only consider
  the latest successfully uploaded byte interval, with width/restart and
  exact interval accounted for at each scan; reuse the existing scanner
  rather than inventing another. Leave GPU BO and synchronization unchanged.
  Reject uncertain or GPU-writeable lifetimes, invalidate on writes, maps,
  copy, orphan and export, exclude shared/imported/persistent buffers, and
  cap memory. Allocation or admission failure must fall back. Do not extend
  the existing cache without proving its identity/invalidation semantics.
  Hold until complete write/lifecycle coverage and observed upload-path
  frequency are established. No performance patch selected.

## Experimental diagnostic

Host verification, with already obtained official archives (no network):
```sh
python3 tools/cloud/check-mesa-index-diag.py mesa-24.0.9.tar.xz buildroot-2025.02.20.tar.xz
python3 tools/cloud/check-mesa-index-diag.py --host-only
```
SHA256 checks, target overlap checks, exact zero-fuzz apply, and C11
arithmetic test passed in cloud. Twelve buckets, 128 sampled events of
8192, four report epochs. The original GLES fixture passed strict host
syntax checking against EGL/GLES3/GBM headers. Neither constitutes a linked
Mesa build or GPU test.

**Owner-only proposed trial.** From a disposable review checkout, append
`tools/cloud/mesa-index-diag.patch` to the scratch copy of
`tools/system/mesa-readpixels.patch` (already fingerprinted by compose).
Use a fresh named Buildroot source volume, normal private
[source build stages](../tools/system/README.md), no release/signing or
installed-state changes. Enable `BIRD_INDEX_DIAG=1` in the tested
application environment; if the native owner does not pass that environment,
make the diagnostic option default true in the scratch patch before
appending. Record the scratch patch, exact selected cores, Mesa/kernel
identities and profile, and never ship that modified recipe. Run regular
guest gates first. A GPU-less guest/stub does not establish pixel parity.

Log prefix `bird-index-diag-v1`. Each lane/group has cumulative bucket
records at the first, 64th, and each 4096th event; use the difference of
complete epochs from the same process/lane, not the sum of snapshots.

* `scan`: buckets 0..5 mapped, 6..11 user indices; within each six,
  pairs widths 8/16/32, even restart off and odd restart on. Counts and
  requested index bytes are exact for reported epochs; map/scan/unmap
  wall nanoseconds are sampled (first event and about 1/64 thereafter).
* `bounds`: buckets 0 explicit, 1 existing-cache hit, 2 mapped fallback,
  3 user fallback. This is the Panfrost bounds path, not all draws.
* `upload`: buckets 0 successful full, 1 successful partial, 2 failed
  ordinary subdata on index-bound buffers. Not direct maps, copies,
  uploader or GPU writes in general. Bytes on failed upload are requested,
  not committed. No full semantic coverage is implied.

Time includes scheduling and diagnostic overhead; sample count matters.
There is no destructor flush; end-of-run unreported tails can be up to
4095 events per lane. Compare counter intervals and record missing epochs
rather than inventing zeros. No application data or addresses emitted.
Instrumentation is not a timing candidate.

## Proposed A-device replay (owner)

1. Compile `tools/cloud/frame-path/mesa-index-pixels.c` with matching
   target SDK using `cc -O2 -std=c11 mesa-index-pixels.c -lEGL -lGLESv2 -lgbm -o mesa-index-pixels`
   (target compiler and matching headers/libraries, not host binary).
   Run outside gameplay in the permitted isolated test profile using the
   real render node. Require actual Panfrost renderer. The original fixture
   compares framebuffer bytes with equivalent non-indexed geometry, rejects
   clear-only results for visible triangles, tests ordinary 8/16/32-bit
   indices including nonzero byte offsets and different widths, fixed
   restart including restart-only, positive/negative base vertex where
   supported, same-buffer CPU rewrites, queued draws, orphan/refill, explicit
   flush and copy. An unsupported base-vertex extension is an explicit
   skip, not coverage. Baseline must pass before comparing any driver.
2. Capture cumulative epochs with the above prefix only from the actual
   content-process log, e.g. the stock-root-content-latest.log owned by
   the native launcher. Keep logs and original saves in the owner's
   isolated profile. Run matched, steady 30-second title windows using
   the existing [play-trace](../tools/a53/README.md#play-trace-isolated-lab-only)
   and its host comparison. Record exact renderer, scene, core hashes,
   settings, clocks/temperature and diagnostic intervals. Compare Flycast
   Soulcalibur without core range/wait patches first, then the unchanged
   core reference separately; PPSSPP with existing settings and known
   source patch comparison (do not alter frame skip for this trial);
   one N64 title and one native 3D port. A negligible read/scan share
   outside the original title is a reason to stop, not force a redesign.
3. Any later *noninstrumented* candidate needs identical ordinary fixture
   pixels, same visual captures/frame pacing, sound and control timing,
   settings and progress, matched repeated ABBA runs against stock driver.
   Record full distributions and slow tails with [frame-rate controls](PSP_FRAME_RATE.md).
   No improvement in pictures/s can repair broken audio, inaccurate
   pictures, or a regression in other workloads. An absent counter,
   unsupported feature or guest-only pass is not hardware evidence.
