# Panfrost cached CPU mapping (verified host lifecycle; proposed patch)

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
three mapping-lifetime changes. No build selects this patch.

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
