# Is a newer Mesa worth it on the Mali-G31?

**Stay on 24.0.9** (task 57, 2026-12-22). Mesa 26.3.3, the newest stable
release, does not fix either cost we know of, and the newer package I could run
used more CPU for everything but compiling shaders. Nothing was changed in the
build. The security question is separate and still open in
[UPSTREAM_SECURITY_REVIEW](UPSTREAM_SECURITY_REVIEW.md).

Labels: **source** was read at 26.3.3 (fdf425f), **guest** was counted on an
emulated Cortex-A53, **unknown** needs a build or a unit.

## Counted in a guest

Instructions a program spends in Mesa and the kernel, in millions, third of
three runs. Ubuntu's arm64 packages: 24.0.9 and 26.0.3. They are built with
other options than ours, without our start-up patch and with LLVM, so compare
the columns, not the numbers with a unit.
[How](../tools/cloud/README.md#frame-path-guest).

| Step | 24.0.9 | 26.0.3 | |
| --- | ---: | ---: | --- |
| Open EGL | 4.4 | 6.1 | +41% |
| Create a context | 4.7 | 8.9 | +90% |
| First shader (creates GLSL's built-in functions) | 20.8 | 15.1 | -27% |
| Second shader | 0.8 | 0.7 | -19% |
| Link both | 2.4 | 3.3 | +37% |
| 10,000 small draws | 39.6 | 44.0 | +11% |
| 3 million fresh indices, sent and drawn | 43.0 | 43.9 | +2% |
| 100 read-backs of 320x240 | 36.4 | 41.5 | +14% |

Our [start-up patch](../tools/system/mesa-builtins.patch) already skips the
built-in functions when the shaders are cached. What is left to pay is then
larger in the newer one, not smaller: about 12 million against 19.

## The two known costs (source)

- **Unpacking a picture after a read-back (F-Zero X).** Same in 26.3.3:
  `panfrost_ptr_map` waits for the GPU, then unpacks tiles on the CPU from
  uncached memory (`pan_resource.c:1548`, ours `:1094`). The new kernel
  interface for cached buffers exists in our kernel and in Mesa's library, but
  only the Vulkan driver uses it. The OpenGL ES driver never asks for it
  (`pan_bo.c:39`).
- **Rescanning vertex indices (Soulcalibur).** Same in 26.3.3
  (`pan_helpers.c:110`, ours `:121`). About 13 instructions an index in both.
  The small cache of earlier ranges now also knows the index size, which is a
  correctness fix.

So neither game is a reason to upgrade. [Our fixes](GAMING_STACK.md#why-soulcalibur-and-f-zero-x-show-few-pictures)
are being checked on B.

## What else reaches a Mali-G31

| Since | Change | For us |
| --- | --- | --- |
| 24.2.8 | Compressed pictures start on 128 bytes, not 64 (`pan_afbc.h:397`, ours `pan_layout.c:202`) | Correctness. Small enough to take alone |
| 25.0, 25.1 | Tile lists sized to the GPU's budget | Maybe less memory, unknown |
| 25.1 | 16-bit varyings and vertex data | Maybe less bandwidth in heavy games, unknown |
| 25.0 | AFBC in 32x8 blocks | Nothing: the panel can't show it either |
| 25.0 | A GPU hang while reloading a color buffer | Nothing: the fix is for newer Mali chips |
| 24.1 to 26.3 | Newer Mali chips, OpenCL, Vulkan | Nothing |

If B ever shows corrupt blocks in a picture, try the first one on 24.0.9 before a
new version. The "maybe" rows come from the release notes, not from a test.

## If it is tried later

- [mesa-builtins.patch](../tools/system/mesa-builtins.patch) no longer applies.
  [A version for 26.3.3](../tools/cloud/frame-path/mesa-builtins-26.3.3.patch)
  does. It was not compiled.
- Building Panfrost now needs LLVM, libclc and SPIR-V tools on the build
  machine. They stay off the card.
- The [kiosk change](FRAME_PATH.md#the-kiosk-change) needs
  `-Dlegacy-wayland=bind-wayland-display`. Without it every kiosk program fell
  back to drawing on the CPU in the guest.

**Not done:** library sizes for both ABIs and start-up with our own options.
Building Mesa from source was not allowed in the cloud session. Ubuntu's
packages hold every driver, so their sizes say nothing about ours.

**What would settle it (B16):** one trial image with 26.3.3, the port of the
patch and the option above, nothing else changed. Upgrade only if both libraries
grow by less than 1 MB together, launch time is equal or better, and a GPU-bound
game (Soulcalibur, F-Zero X or a PSP game) draws at least 5% more pictures with
no new fault. Otherwise stay.
