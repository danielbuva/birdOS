# Vulkan

An optional [app](../../docs/APPS.md) that lets ports use Vulkan, for example Nintendo 64 recomps
that draw with RT64. An experiment: some programs won't start or will draw wrong pictures. birdOS
itself stays without Vulkan, and a card without this app pays nothing but one short read when a
port opens.

**State.** The driver passed all five checks of [check.c](check.c) on a handheld (build 20, kernel
7.0.11). The page, the window library and the hook for ports have run on a computer only, and RT64
has only had its shaders compiled there. In no build and not in the store's list.

## What is in it

| File | What |
| --- | --- |
| `lib/libvulkan_panfrost.so` | PanVK of Mesa 26.3.3, for the Mali-G31 (Bifrost v7) alone, with [25 patches](upstream.tsv) |
| `lib/libvulkan.so.1` | Khronos' loader. It looks nowhere but where `VK_DRIVER_FILES` points |
| `lib/libSDL2-2.0.so.0` | birdOS's SDL, same version and patches, with Vulkan switched on |
| `bin/vulkan` | The row's page: a cube drawn with Vulkan in a window. A runs `bin/check` |

birdOS's OpenGL ES driver is another Mesa (24.0.9) and stays as it is. The hook that gives `lib/`
to ports is `use vulkan` in [APPS](../../docs/APPS.md#hooks). When birdOS changes its SDL, change
the pin here with it.

## What we changed in the driver

- **Lists of textures (patches 18 to 20).** RT64 wants two lists of 8,192 textures that it fills
  after binding them. Upstream offers no such lists on v7, because there every draw has a table of
  its own. Ours keeps all descriptors in one 2 MB heap that shaders index. A program that doesn't
  ask for such lists gets no heap. The limits: 65,534 descriptors in all, and none in push
  descriptor sets.
- **Tables filled by the processor (21).** Upstream runs a job on the graphics chip before each
  draw that uses textures or uniform buffers. On the handheld, 4,000 draws with texture lists went
  from 23 to 30 ms to 13 to 18 ms, and plain ones from 100.6 to 92.7 ms (three runs each).
  `PANVK_DEBUG=copy_desc_jobs` brings the jobs back for comparison.
- **Compiling big shaders (22 to 24).** RT64's general shader has 16,000 values and needed over
  three minutes on a computer, because each value that found no register started the work again.
  Now about four seconds, with 532 values put aside as before. Shaders that never ran out of
  registers come out the same: 114,500 lines compared.
- **Groups of four (14 and 17).** The G31 runs four threads together, not the eight that Mesa
  assumed for v7. Group operations stopped the chip.

Patches 1 to 15 are other people's work, taken with their names from
[bmdhacks/armsx2-turnip](https://github.com/bmdhacks/armsx2-turnip) and MIT like Mesa. Nothing of ours is sent to
Mesa or RT64, whose rules on AI-made changes don't allow it.

## Build and try

`tools/apps/release.sh KEY OUT vulkan`. It installs LLVM in the build container, because Mesa
compiles some shaders of its own.

`bin/check` needs no window. Its argument is the last check to run, 1 to 6, so a new driver can be
tried one step at a time. 6 also times 4,000 draws.

## Owed on a handheld

1. The page: does the cube turn at 60 pictures a second, and does B leave it?
2. How long RT64's shaders take, first and second time.
3. A port that uses Vulkan through SDL, and one from PortMaster.
4. Ordinary ports with the app installed: they get its SDL too.
