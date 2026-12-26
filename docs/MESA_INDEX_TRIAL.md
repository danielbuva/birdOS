# Mesa indexed-draw investigation (task 4)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Analysis / host build only.** No device, physical timing, canonical
Mesa binary or performance fix claimed. This diagnostic is deliberately not selected by
the normal composition recipe. No change to the core patches, loader or
GPU synchronization contract. Keep the Flycast and PPSSPP range experiments
as references and possible fallbacks.

**2026-12-26:** the look through the indices got wider loads and the driver's memory of ranges a repair, in
[MESA_COUNTED](MESA_COUNTED.md#what-the-switch-does) (off). It needs no record of uploads, so the experiment at the end stays unused.
The pixel fixture below now also draws one place again after its indices were replaced, names each wrong picture and goes on.
Today's driver is expected to fail some of them. On a handheld it has not run yet.

## Verified source and decision

The independent system imports Mesa 24.0.9 through Buildroot 2025.02.21
([package hash](https://github.com/buildroot/buildroot/blob/2025.02.21/package/mesa3d/mesa3d.hash)).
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
python3 tools/cloud/check-mesa-index-diag.py mesa-24.0.9.tar.xz buildroot-2025.02.21.tar.xz
python3 tools/cloud/check-mesa-index-diag.py --host-only
```
SHA256 checks, target overlap checks, exact zero-fuzz apply, and C11
arithmetic test passed in cloud. Twelve buckets, 128 sampled events of
8192, four report epochs. The original GLES fixture passed strict host
syntax checking against EGL/GLES3/GBM headers. Neither constitutes a linked
Mesa build or GPU test.

### Linked cloud build (host evidence, no GPU execution)

Both official archives verified, all ten Buildroot patches, both Bird
patches and the diagnostic applied in recipe order without fuzz. The
complete Panfrost-only EGL/GBM/GLES Mesa build linked on the cloud twice:
native x86-64 GCC 14.2 and cross AArch64 GCC 14.2 with
`-mcpu=cortex-a53`, signature/hash-verified Debian trixie tool/sysroot
packages, Meson 1.7.0, Ninja 1.12.1. This is not the pinned full Buildroot
SDK or its exact binaries. Both builds compile actual u_vbuf.c,
u_transfer.c and pan_helpers.c and contain the diagnostic option and
format string. The original pixel fixture linked against each newly
built EGL/GLESv2/GBM library. No GPU execution, pixel result or game timing.

| Artifact (unstripped diagnostic build) | SHA-256 |
| --- | --- |
| x86-64 libgallium_dri.so | `2e0a2679958f7a28035ab39076cf899501c3057c48cddd3300470d74680693d8` |
| AArch64 libgallium_dri.so | `c0302341fd1e981275d9ac1375121fe72babbbb47f798f5efa2886ecc1fa6405` |
| AArch64 pixel fixture | `29541ebcf3ecff9ddafac495a305107c9a6245b638b22c0141ac50b91739702c` |

Configure a disposable prepared Mesa tree, with appropriate signed
compiler/dependency paths and AArch64 Meson cross file for the target
case (C/C++ Cortex-A53, target pkg-config sysroot, no executable wrapper):

```sh
meson setup BUILD --buildtype=release -Dplatforms= -Dgallium-drivers=panfrost \
  -Dvulkan-drivers= -Dglx=disabled -Dllvm=disabled -Degl=enabled -Dgbm=enabled \
  -Dgles1=disabled -Dgles2=enabled -Dopengl=true -Dshared-glapi=enabled \
  -Dgallium-va=disabled -Dgallium-vdpau=disabled -Dgallium-xa=disabled \
  -Dglvnd=false -Dvalgrind=disabled -Dlibunwind=disabled -Dbuild-tests=false -Dtools=
ninja -C BUILD -j5
```

For the cross case add `--cross-file` specifying the target compiler,
sysroot and target pkg-config dependencies. Initial native attempt
needed the extracted Bison data path; set BISON_PKGDATADIR and M4 to that
root's supplied tools. No binary artifacts are delivered or selected.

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
   Record full distributions and slow tails with [the race of the PSP runs](EMULATORS.md#wipeout-on-psp).
   No improvement in pictures/s can repair broken audio, inaccurate
   pictures, or a regression in other workloads. An absent counter,
   unsupported feature or guest-only pass is not hardware evidence.

## Experimental: exact CPU-upload interval, inactive

`tools/cloud/mesa-index-range.patch` adds a bounded 72-byte record to
the existing Panfrost cache type. No recipe selects it, and no upload or
draw call site invokes the new API. It uses only the still-available CPU
bytes, not an uncached GPU read. All three possible aligned widths are
recorded because a later draw supplies the index type. Two distinct
extrema on each side suffice to exclude any single primitive-restart
value, including a custom token; all-restart results match Mesa's
width-specific empty sentinel. Lookup accepts only the exact uploaded
byte interval, width, and count; no whole-buffer estimate is substituted
for a subdraw. The record is discarded on any observed write transfer,
and a new confirmed partial upload replaces the entire record. No new
allocation, runtime search, or raw data shadow is needed.

**Verified host / ARM64 guest, not a GPU result.** With the pinned
Mesa archive:

```sh
python3 tools/cloud/check-mesa-index-range.py mesa-24.0.9.tar.xz
```

The checker applies the patch without fuzz and calls the actual
`u_vbuf_get_minmax_index_mapped` source as the oracle. Native GCC and
AArch64 Cortex-A53 cross-build/QEMU both checked 14,440 exact recorded
ranges and 9,145 fallback comparisons: 8/16/32-bit widths, fixed/custom
restart, repeated/empty/restart-only lists, subranges, nonzero offsets,
reinterpretation and changed uploads. The existing cache wrapper's
read-transfer retention, write-transfer invalidation and explicit
forget paths are also exercised using a small transfer stub. The complete ARM64 Mesa build also linked with all ten pinned
Buildroot patches, the two existing Bird patches, the counting patch and
this dormant API (GCC 14.2, Meson 1.7.0, Cortex-A53; libgallium_dri.so
SHA-256 4ccca311457e0c5f31185a5007d97b603fb6a37cd1cc7158c08ab1d5cf16b766).
This is not GL draw-path coverage: caller-supplied bounds, indirect draws,
multi-draw intervals, user indices and any unproved resource ownership
must retain their current scan paths until integration is proven.

**Needs-owner-review:** `pan_resource.c` owns successful uploads,
resource creation, maps and BO lifecycle. Only its owner can connect
the record after confirmed private CPU ownership and successful
transfer, and clear it before map/write/copy/orphan/discard/GPU writes
or imported/exported/shared/persistent ownership. No new lookup should
be used before that audit; a missed update can yield wrong geometry.
A successful allocation or API submission alone is not proof the
bytes reached the resource. The ordinary GL threaded draw path packs
start/count into min/max fields, so do not change that path or bypass
already-provided bounds. Preserve all current synchronization and
unknown-path fallbacks. Compute cost (up to three linear passes across
the upload bytes), extra record memory, and actual hit rate must be
weighed against avoided uncached scans with real workloads before
selection. Do not infer a physical latency gain from the host tests.
