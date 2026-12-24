# Panfrost cached CPU mapping (verified host lifecycle; in the recipe for build 19)

Measured on A and taken on 2026-12-24: [result](UPSTREAM_FIXES.md#measure-before-deciding). The review below is
from before that.

Current Mesa 24.0.9, official archive SHA-256
51aa686ca4060e38711a9e8f60c8f1efaa516baf411946ed7f2c265cd582ca4c;
Buildroot 2025.02.20 archive
fa79fa606387b3d485a6cfd30eb2302b2cc30775ffb668f2a1269ff4c9674b6b.
Ten Buildroot Mesa patches and both birdOS patches applied with zero fuzz.

nuubOS at 7be237d327576ab97c873c89740e2e602ea515cb,
[0004](https://github.com/baf93/nuubOS/blob/7be237d/patches/packages/mesa3d/25.0.6/0004-panfrost-keep-cached-BOs-mapped.patch),
patch SHA-256 74ea946112e5afaf624403893f134dfec2900b651eb093c74fa272538a421952.
Their source is newer (25.0.6); our file is `src/panfrost/lib/pan_bo.c`.
MIT source copyright and author attribution retained. Adapt only the
three mapping-lifetime changes.

Ordinary release previously unmapped before putting a BO in the cache.
Move unmap to the common final free, before zeroing the object, unbinding
GPU VA and releasing kmod BO. Exact flag/size match, wait for outstanding
access, make-unevictable success requirement, evictable transition,
same locks, stale cleanup and explicit cache flush are unchanged.
Shared/imported/exported and no-cache BOs still free immediately;
invisible and never-mapped delayed BOs stay unmapped. No new CPU/GPU
access or synchronization authority, no cached pointer use on a
kernel-declared purge. Cache cleanup is on later insertion or flush,
not a hard timer; a mapping can therefore survive several idle seconds.

## Actual host code, mocked kmod (not a real Mali)

`python3 tools/cloud/check-mesa-mapped-bo.py MESA_ARCHIVE BUILDROOT_ARCHIVE`
verifies both hashes, applies the actual dependency patch order,
compiles the actual pinned BO mapping, refcount, cache, wait, eviction/
final-free functions and actual Mesa list implementation. Uses real
anonymous CPU mmap/munmap, authored kmod wait/madvise/purge responses and
a controlled clock. Passed control and candidate twice: wrong size/flags,
live reference, busy refusal, normal reuse, kernel-declared purge,
shared/no-cache immediate free, delayed/invisible no-map cleanup,
stale and full eviction. Exactly seven frees/binds, two waits,
six make-evictable and two reclaim calls in each; control 6 map/unmap
pairs, candidate 5. Separate 100 successive single-entry recycles with
full CPU writes and final flush: **100 pairs vs 1 pair**, no surviving
mapping at completion. This is an operation count, not timing.

Potential costs: extra mapped address space, page tables and retained
resident pages while cached; especially measure ARM32 VA pressure and
low-memory recovery. The cache already owns bytes; keeping mappings
does not establish whether the kernel can reclaim those bytes under
real GEM madvise, or whether CPU/GPU cache visibility agrees. Wrong
lifetime can expose stale pixels or faults. No saved-state format
changes; real frame correctness, save/resume both ways, context loss,
import/export, delayed maps, real pressure/purge/eviction, and
canonical ARM32/ARM64 linking on target are separate gates.
Do not select or benchmark as production until those are checked.

## On a handheld (owed on C before build 19 is signed)

Real memory pressure without filling memory: writing 2 to `/proc/sys/vm/drop_caches` calls every
shrinker, and Panfrost's takes back just the buffers that wait. `dmesg` must say "Purging N bytes"
in each run, or the run proves nothing. Time nothing beside it, and restart before the next timing.

1. [mesa-mapped-bo-unit.c](../tools/cloud/mesa-mapped-bo-unit.c), `120 purge`, built for 64 and for 32 bits, with the old
   and the new driver. It compares every pixel it draws. Its own check, `5 wrong`, must fail.
2. Soulcalibur and Super Mario 64, five minutes each, with a purge every 0.5 s. No wrong picture, no crash.
3. A 32-bit port under the kiosk, when a free one is at hand.
4. A position saved with one driver opens with the other, both ways.

If one fails, the patch leaves `compose.sh`.

## Native source link (verified host, no GPU)

Actual Mesa24.0.9 Panfrost-only EGL/GBM/GLES build linked using
GCC/G++14.2, Meson1.7.0, Ninja1.12.1 and verified Debian trixie
rootless dependencies. Full build selected only the copy review;
then exact three source files restored to baseline and linked again;
then mapped review alone applied and linked, verifying copy files
equal baseline. Same build configuration throughout: glx disabled,
LLVM disabled, no Vulkan, no X11/Wayland platforms, EGL/GBM/GLES2 and
OpenGL enabled, release optimization. Corrected two rootless Bison
data/m4 path setup failures; complete build and both independent
incremental relinks exited zero. These are x86-64 host binaries, not
production ARM32/64 or canonical Buildroot artifacts.

| Panfrost DRI shared object | linked bytes | stripped bytes |
| --- | ---: | ---: |
| control | 18329688 | 17154336 |
| GPU-copy only | 18338088 | 17162528 |
| mapped BO only | 18329728 | 17154336 |

The actual Panfrost copy and resource callback sources recompiled;
the unstripped copy link has local panfrost_resource_copy_region
symbol absent from control. The actual BO library source recompiled
and linked for the mapping trial separately. No real Panfrost GPU
jobs, frame equivalence, device memory usage or runtime gains
inferred from these sizes and host object linkage.
