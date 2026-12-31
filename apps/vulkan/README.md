# Vulkan

An optional [app](../../docs/APPS.md) that lets ports use Vulkan, for example Nintendo 64 recomps
that draw with RT64. An experiment: some programs won't start or will draw wrong pictures. birdOS
itself stays without Vulkan, and a card without this app pays nothing but one short read when a
port opens.

**State.** On a handheld (build 20, kernel 7.0.11) the driver passed all five checks of
[check.c](check.c), the page ran in a window at 60 pictures a second, and RT64's shaders compiled:
the first time 5.3 s for the general one and 0.5 s for the common ones, afterward 15 and 7 ms,
because they are kept. The start screen of Zelda 64: Recompiled 1.2.2 stood there for two minutes
(215 MB while its shaders were compiled, 53 MB with kept ones). With build 23 ports find the
app too, see [below](#shown-on-a-handheld). In no build; the
[store build list](../../tools/apps/list.tsv) holds Vulkan pending the two
handheld checks below.

## What is in it

| File | What |
| --- | --- |
| `lib/libvulkan_panfrost.so` | PanVK of Mesa 26.3.3, for the Mali-G31 (Bifrost v7) alone, with [50 patches](upstream.tsv) |
| `lib/libvulkan.so.1` | Khronos' loader. It looks nowhere but where `VK_DRIVER_FILES` points |
| `lib/libSDL2-2.0.so.0` | birdOS's SDL, same version and patches, with Vulkan switched on |
| `recomp/` | Empty stand-ins for GTK, see [recomps](#recomps) |
| `bin/vulkan` | The row's page: a cube drawn with Vulkan in a window. A runs `bin/check` |

birdOS's OpenGL ES driver is another Mesa (24.0.9) and stays as it is. The hook that gives `lib/`
to ports is `use vulkan` in [APPS](../../docs/APPS.md#hooks). When birdOS changes its SDL, change
the pin here with it.

## What we changed in the driver

- **Lists of textures (patches 18 to 20).** RT64 wants two lists of 8,192 textures that it fills
  after binding them. Upstream offers no such lists on v7, because there every draw has a table of
  its own. Ours keeps all descriptors in one 2 MB heap that shaders index. A program that doesn't
  ask for such lists gets no heap. The limits: 65,534 descriptors in all, none in push
  descriptor sets, and 256 writable images and short lists of texel buffers together in one shader (30). Lists of
  more than 64 read-only texel buffers don't count, because shaders read those from the program's own list (52).
- **Tables filled by the processor (21).** Upstream runs a job on the graphics chip before each
  draw that uses textures or uniform buffers. On the handheld, 4,000 draws with texture lists went
  from 23 to 30 ms to 13 to 18 ms, and plain ones from 100.6 to 92.7 ms (three runs each).
  `PANVK_DEBUG=copy_desc_jobs` brings the jobs back for comparison.
- **Compiling big shaders (22 to 24, 26 to 29, 31 to 33).** RT64's general shader has 16,000 values and needed over
  three minutes on a computer, because each value that found no register started the work again.
  With 22 to 24 it took 13.9 s on a handheld at 1416 MHz, with 26 to 29 it takes 5.3 s, and the
  common shaders 484 ms instead of 644 (four rounds each, driver tried by itself). Compiling
  needs 100 MB at most, not 176. Only a shader that runs out of registers comes out differently,
  because values that are equally far from their next use are now taken in a fixed order: the
  general one has 42 more reads from memory among 4,743, and as many writes. All of RT64's other
  shaders are the same text. 31 brought 5.28 s down to 4.86 and the memory to 77 MB, an early form of
  32 to 4.49 s. 33 has only been counted, 4% fewer instructions. None of the three changes a shader.
- **Recording a draw (34, 36 to 38, and the build from counts).** Counted in emulation, a draw like PPSSPP's takes
  3,686 instructions instead of 6,100, one like a port's 3,253 instead of 5,233. An earlier set without 37 and 38
  brought a picture of 800 draws from 5.47 to 4.47 ms of the processor on a handheld. `driver-counts.tar.xz` tells
  GCC which paths run often. It fits GCC 14 and these sources. A function changed later is built without it, and `build.sh`
  says how many there are. The build folder has to lie inside of Mesa's sources: with one outside, GCC found no counts for
  4,500 private functions and didn't say so. 49 uploads a stage's constants only when they changed.
- **Index ranges (36 to 38).** An indexed draw needs its lowest and highest index first. Upstream runs three jobs on
  the chip for each draw to find them, which costs the chip 0.12 ms, because each waits for the last one. 38 lets up
  to 64 draws share one job. On a handheld, 800
  draws like PPSSPP's then take the chip 137 ms instead of 204 and the processor 4.40 ms instead of 5.10, and 800 like a
  port's 156 instead of 247, with the same pictures bit for bit. The switch `PANVK_DEBUG=cpu_index` (36), off,
  lets the processor look when the draw is recorded. It gains the chip 5% more and costs the
  processor more. Draws of 1,024 to 65,536 indices share the job too since 50, with a thread for every 1 KB of indices: a
  picture with one draw of 3,000 indices among 14 takes a handheld's chip 6.31 ms instead of 6.72, small draws take as long
  as before, and 21 pictures with indices of every kind are the same. Larger draws run jobs of their own. With the switch, a program that writes its indices after recording gets wrong triangles, which Vulkan
  allows it to do. PPSSPP 2.0.2 writes them before, by its source.
- **Recordings that are sent again (40 to 44).** Upstream put job headers and tiler state back with the processor
  while the last run could still use them. That gives faults, or a wrong picture without a fault. Only a recording
  begun with `SIMULTANEOUS_USE` is hit, and only it waits now, once each time it is sent. A recording with only events
  gets a new job header and doesn't wait. 43 is a fault of its own: an indirect dispatch sent again
  after its size changed between nothing and something became a vertex job. Seen in emulation only.
- **A depth that doesn't change (46).** PPSSPP takes PanVK for Arm's own driver and works around a fault of that one:
  many draws that touch only the stencil write their own depth back from the shader. That moved the tests behind the
  shader, so hidden pixels were shaded. The shader says that the depth doesn't change, so the write is left out now.
  In one scene of one PSP game on a handheld, the fragment work of 50 seconds went from 24.7 to 21.3 s, with the pictures
  drawn alike.
- **No search at all (47).** In one scene of one PSP game on a handheld, looking for each draw's vertex range filled
  the chip's vertex engine for 22.0 s of 50 s. With the processor looking (`cpu_index`) it was 5.1 s, but the processor
  worked more. A program can say how many vertices there are: by binding its vertex buffer with a size
  (`vkCmdBindVertexBuffers2`). Then the range is that size, if the program doesn't ask for robust access and the size is no
  more than the draw can use. On a handheld, with
  PPSSPP changed to say it: 5.5 s, less processor work than with `cpu_index`, and the pictures drawn alike.
- **Not needed: old depth in every tile.** The OpenGL driver loses pieces of a large triangle on the G31 when a pass goes on
  with the depth of an earlier one, unless it loads that depth in every tile. A handheld drew [640 random scenes](../../tools/cloud/frame-path/vulkan-passes-pixels.c)
  with this driver, in several passes and in one, and all were the same bit for bit. Loading every tile would cost about 0.35 ms a pass, so it is left out.
- **Groups of four (14 and 17).** The G31 runs four threads together, not the eight that Mesa
  assumed for v7. Group operations stopped the chip.

Patches 1 to 15 are other people's work, taken with their names from
[bmdhacks/armsx2-turnip](https://github.com/bmdhacks/armsx2-turnip) and MIT like Mesa. Nothing of ours is sent to
Mesa or RT64, whose rules on AI-made changes don't allow it.

## Recomps

The Nintendo 64 recomps link GTK for the window that picks a game file. birdOS has no GTK, so they
wouldn't start. [recomp.c](recomp.c) is a stand-in that says there is no such window. It isn't in
`lib/`, where every port would find it: the script that starts a recomp adds it last.

```sh
export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:${VK_DRIVER_FILES%/lib/*}/recomp
```

Without that window the player's game file has to lie in the recomp's folder already. Zelda 64:
Recompiled 1.2.2 takes `mm.n64.us.1.0.z64` beside the program when there is a `portable.txt` too (read
in its source, not tried). **It deletes a file that isn't exactly that version**, so it must only
ever get a copy.

## Build and try

`tools/apps/release.sh KEY OUT vulkan`. It installs LLVM in the build container, because Mesa
compiles some shaders of its own.

`bin/check` needs no window. Its argument is the last check to run, 1 to 6, so a new driver can be
tried one step at a time. 6 also times 4,000 draws.

## Cloud test scope

The [text page test](../../kernel/rocknix/tests/test-vulkan-page-ordinary.py)
checks the actual text renderer in ten languages without a graphics API.
The [isolated picture budget](../../kernel/rocknix/tests/test-vulkan-text-first-picture-budgets.py)
measures that renderer at three panel sizes, not the cube or driver.
[Page](../../kernel/rocknix/tests/test-vulkan-page-compilers.py) and
[check](../../kernel/rocknix/tests/test-vulkan-check-compilers.py) compilation tests
use pinned SDL2 2.30.12 and Vulkan-Headers 1.4.372, all ten generated shader
headers and two ARM64 compilers. Compiling these source files is not linking
the application, running CTS or testing the GPU.

## Owed on a handheld

1. A recomp with a game, and the sound of an ordinary port with the app installed.

## Shown on a handheld

- With build 23: the page opened from Tools ran at 60 pictures a second and closed with B. A small OpenGL port got the
  app's driver and SDL both ways a port can start, also after PortMaster's `get_controls`, at 60.1 pictures a second
  with and without the app. A real port showed the same picture and took as much memory. With the app removed, ports
  are as before.
- Recordings that a program sends again while they still run (40 and 41), 20 rounds: right without a fault. In upstream's
  order most runs had faults, and all runs that compute or draw gave a wrong result.
- Pictures written and read at places outside their edge, 216 runs: no fault. One place, x = -2147483648, came back in
  at 0 when the picture had layers or depth. With patch 53 none of 342 runs did that, and 480 Khronos cases with
  layers, cubes and 3D pictures had no failure and no fault.
- The whole app with all 50 patches: the page at 60 pictures a second, and its own checks all passed.
- Khronos' [Vulkan tests](../../tools/cloud/vulkan-cts/README.md): 3,000 cases with patches 1 to 29 gave 1,652 passed,
  1,344 that asked for something the driver doesn't offer, 4 failed and no crash. The four ask for 712 texel buffers in
  one list. The chip's table holds 256, and the chip was restarted each time, with patch 30 too. With patch 52 they pass
  without a fault, and so do the other 114 cases about such lists. A test build that reads every texel buffer that
  way failed none of 575 cases, with every format and with reads outside a buffer; about 220 of them ask for formats
  the driver doesn't offer. One more case, `synchronization2.basic.event.none_set_reset`, passes but leaves a fault
  line of the chip in the kernel log, with an unpatched Mesa 26.3.3 as well.
