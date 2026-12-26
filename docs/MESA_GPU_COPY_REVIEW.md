# Panfrost GPU texture copy (verified host dispatch; proposed review)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Exact Mesa 24.0.9 and Buildroot 2025.02.20 archives are verified by
the existing index-check hashes. Ten Buildroot and both birdOS patches
have no overlapping target files. The changes are a separate review
from mapped BOs and the index diagnostic.

[Upstream 1a9bd6af](https://gitlab.freedesktop.org/mesa/mesa/-/commit/1a9bd6af99157c55354c32236c7c71ce2f9abe5b)
by Loïc Molinari, MIT licensed, upstream patch SHA-256
688597890e2e99e8c57146e54886ad93eeafae401f8bd381269fd2b2a7ca5482.
Old `pan_resource_context_init` assigns `util_resource_copy_region`,
the CPU map/memcpy implementation. This earlier pin does not have the
newer pan_blitter.c resource-copy function or has_blit_loop field.
Use existing pan_blit.c and resource header/callback instead.
No compute buffer-copy backport, no changes to any core or selected
recipe.

## First bounded route

Only distinct private same-format R8G8B8A8_UNORM and B8G8R8A8_UNORM
2D resources, single sample, positive single-layer box, supported by
the existing blitter. All three upstream exclusions are explicit:
R32G32B32A32_FLOAT, R8G8B8A8_SNORM, R8G8_SNORM. Mixed formats remain
on the CPU: upstream format compatibility is directional and old
CPU copies preserve raw block bytes, including mixed compressed formats.
Do not assume a shader conversion preserves their exact bits. All
other formats (including sRGB and compressed), buffers, multisample,
arrays/layers, same resources, same underlying BO, shared/display
binds, imported/exported BOs and fixed modifiers stay on old path.
This is deliberately narrower than current upstream because the older
driver lacks its loop handling and broad format evidence.

The proposed path applies existing source/destination AFBC legalization
before saving blitter state (conversion can itself issue a blit).
Use old PAN_RENDER_BLIT to save texture/framebuffer/fragment/render
condition state; util_blitter_copy_texture uses nearest and disables
render condition then restores state. Existing fallback remains exact,
all levels, positions and box forwarded. No new synchronization policy.

## Host evidence

`python3 tools/cloud/check-mesa-gpu-copy.py MESA_ARCHIVE BUILDROOT_ARCHIVE`
checks exact hashes/patch non-overlap, applies the separate patch zero
fuzz, verifies callback and declaration, extracts actual adapted dispatch
and runs authored resource descriptors and mock blitter calls under C11.
30 cases, 2 GPU routes (RGBA8/BGRA8) with capability, destination/source
legalization, save, copy in order; 28 old CPU routes. Covers unsupported
capability, aliases, shared/fixed layouts, buffers, arrays, multisample,
zero or negative box dimensions, mixed/unsupported formats and every upstream
exclusion in same and mixed source/destination directions. All argument
positions/levels/box intact. Two passes. No actual GPU execution.

**Needs owner review:** no saved-state schema change, but wrong GPU copy
can corrupt pixels or state-dependent rendering after resume. Canonical
builds, actual A/B pixel equality for all selected formats/mipmap levels/
offsets, AFBC transitions, context loss, repeated copy and render-state
preservation, same/aliased fallback, import/export, old/new save-state
resume, and real matched performance counters remain mandatory.
No production selection or device timing claim.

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
