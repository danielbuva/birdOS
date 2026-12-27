# Games on the display engine's own plane

A software core's picture goes from its pixels to the panel without the GPU:
the H700's display engine scales it while it scans out. A kernel patch and a
RetroArch video driver do this. Both are an **experiment, not in the build**.
Started 2026-12-22. Labels: **source** was read, **host** ran on a PC,
**elsewhere** was seen by others on another H700 console, **unknown** needs B.

| File | What it is |
| --- | --- |
| [h700-plane.patch](../tools/system/h700-plane.patch) | Kernel: scaling on one plane, with filters for pixel art |
| [bird-plane.h](../tools/system/bird-plane.h) | The planes, images and flips. Knows libdrm, not RetroArch |
| [bird-plane.patch](../tools/system/bird-plane.patch) | RetroArch: the `bird_plane` video driver and its fallback |
| [check-plane.c](../tools/system/check-plane.c), [test-bird-plane.py](../kernel/rocknix/tests/test-bird-plane.py) | A pretend display and the host tests |

## What it saves

For each picture, from source. "Today" is `glcore` on direct KMS.

| | Today, two images | Today, threaded, three images | Plane driver |
| --- | --- | --- | --- |
| Copies by the CPU | 1, into a texture | 2, the first to the video thread | 1, or 0 when the core draws in place |
| GPU draws | 1, the whole 720x480 screen | 1 | 0 |
| Waits | the GPU's fence, then the flip | the same, on the video thread | the flip |
| Display updates | 1 | 1 | 1 |

Bytes over memory for each picture, by arithmetic. Today's column counts the
copy's read and write, the GPU's read of the texture, its 1,382,400 bytes out
and the same bytes read by scanout. The driver may add its own conversion,
and the threaded path adds one more copy.

| Picture, RGB565 | Copied by the CPU | Moved today | Moved by the plane driver |
| --- | ---: | ---: | ---: |
| Game Boy 160x144 | 46,080 | 2,903,040 | 138,240 |
| GBA 240x160 | 76,800 | 2,995,200 | 230,400 |
| SNES 256x224 | 114,688 | 3,108,864 | 344,064 |
| NES 256x240 | 122,880 | 3,133,440 | 368,640 |
| Mega Drive 320x224 | 143,360 | 3,194,880 | 430,080 |

The host test counts one update a picture and exactly the copied bytes above
for Game Boy, GBA and SNES, and zero when the core draws in place.

**Latency.** The plane does not save a refresh by itself: both paths flip at the
next one. It takes the GPU's draw out of the time between reading the pad and
that refresh, so the [frame delay](FRAME_LATENCY.md#late-reading)
can be longer by that much. How much is unknown. A start also skips opening
EGL, starting Mesa's driver and compiling shaders, unknown too.

**Memory.** Two Game Boy images take about 100 KB instead of 2.8 MB, and what
Mesa allocates to run is never allocated. The menu's two pages (1.4 MB) exist only while it is
open and the message strip (about 70 KB) only after the first message.

**Battery.** The GPU has nothing to do and may stay off. Unknown until measured.

## What the planes allow (source)

The panel's mixer has three channels, bottom to top:

| Channel | Kernel plane | Scaler | Used for |
| --- | --- | --- | --- |
| 0, video | overlay, zpos 0 | 8 taps across, 4 down | the game |
| 6, UI | primary, zpos 1 | 4 across, 2 down | the menu, the launcher's page |
| 7, UI | overlay, zpos 2 | 4 across, 2 down | messages |

- **Our kernel refuses to scale on every plane today**: ROCKNIX's
  `sun50i_planes.c` sets `scaler_mask = 0` with a TODO. The scaler code is there
  but nothing can reach it. The patch opens channel 0 only.
- **Why only channel 0.** The maker's own H616 driver treats the two scalers
  differently. `sun8i_vi_scaler.c` writes the layout of channel 0's. The small
  one takes another coefficient table, so the UI planes would show garbage.
- **Formats.** Channel 0 takes RGB565 and XRGB8888, linear, straight from a
  core. The UI planes also blend RGBA4444, the format RGUI draws, so the menu
  needs no conversion.
- **Limits.** At least 8x8 pixels in, any enlargement up to the screen, down to a
  sixteenth when shrinking. Lines up to 4096 pixels on channel 0.
- **Filters.** 32 positions between two source pixels, weights in 64ths. The
  kernel's own Lanczos tables ring at the edges of pixel art. The patch writes
  its own, chosen by the plane's `SCALING_FILTER`:
  - *Nearest Neighbor* shows the source pixel under each screen pixel's center,
    as `GL_NEAREST` does. This is today's look (`video_smooth = "false"`).
  - *Default* averages only where two source pixels meet, so all columns look equally wide
    at uneven scales such as Game Boy's 3.33. `video_smooth = "true"` picks it.
    It is sharper than the GPU's bilinear.
- **What waits for the next refresh.** Only the picture's address (elsewhere:
  [nuubOS](https://github.com/baf93/nuubOS) and
  [MicroDeck](https://github.com/xXJSONDeruloXx/MicroDeck)). Sizes, position, the scaler and
  its weights act at once, mid-picture. So the patch leaves the scaler alone
  while nothing changed, and when a plane appears or changes shape it sends the
  address first and the rest one refresh later. That costs one refresh at the first
  picture and at a change of size, never in play. The planes above the game have the same in a
  patch of their own, [h700-plane-address.patch](../tools/system/h700-plane-address.patch), which every build applies.
- **X bytes.** Most cores leave the unused byte of XRGB8888 at 0, and the kernel
  took it for transparency. The patch fixes that on both kinds of plane, after
  LibreELEC's fix by Jernej Skrabec.

nuubOS came to the same order on a unit (elsewhere, its patches 0032, 0034 and
0035): address first on every change of size, line length or format, also when
the picture shrinks, and the scaler left alone while nothing changed. Both were
visible faults before. Its 0033 gives the small scaler the right 4 by 2 tap
table, so the menu's plane could scale too if birdOS ever wants that.

LibreELEC also has a longer series that queues all registers until the refresh.
It is the next step if B shows a flash when the shape changes.

## The driver

- **Core to panel.** A core that asks for `GET_CURRENT_SOFTWARE_FRAMEBUFFER` draws
  into the next image. Of our pinned cores only PCSX-ReARMed does. The rest
  are copied once, row by row. The images are slow to read, so a core that wants to
  read its picture back is refused and copied.
- **Flips.** One atomic update per picture. Two or three images, by the same
  `video_max_swapchain_images` the [queue decision](GAMING_STACK.md#retroarch-frame-queue-on-b)
  sets. It never runs on RetroArch's video thread, because nothing in it
  waits except for the flip.
- **Menu.** RGUI's own pixels, made larger by a whole number, on the primary
  plane. Off in play.
- **Messages.** A strip at the bottom, on from the first message and see-through
  between messages. A new message is only a write to memory.
- **Start and end.** The launcher's page stays up until the first picture, and is
  back on the panel before the game's plane goes off. The
  [refresh for each console](DISPLAY_REFRESH_PROPOSAL.md) is chosen by the same
  function as today.

**It hands over to `glcore`** at the start of a game for: a core that draws with
the GPU, a shader, an overlay or bezel, a rotated picture, black frame
insertion, a connected TV, and a kernel without the patch. Nothing on the
screen has changed by then. The log says why.

## What is lost

- Shaders, overlays, bezels and rotation switched on *during* a game do nothing until
  the next start, which then uses the GPU.
- RetroArch's animated message boxes. Messages are plain text with a shadow.
- Bilinear smoothing. The blended filter replaces it.
- With overscale and whole-number scaling, the cut edge moves by whole source pixels.

CPU video filters, screenshots, fast forward and rewind keep their paths.

## What ran on a host

- The kernel patch applies without fuzz and its directory compiles for arm64 with
  warnings as errors.
- Its filter code against a model of the scaler, all sizes from 8 to 720 pixels: nearest matches
  the GPU's choice except where a center is on an edge, whole-number scales
  are exact, and the blend is within a tenth of a screen pixel.
- The driver on a pretend display, every pixel of the panel at 1x, 2x, 3x and 4x
  and at Game Boy, GBA, SNES and NES sizes, RGB565 and XRGB8888, copied and in
  place. Also: growing pictures, skipped frames, fast forward, the menu half
  transparent over a game, messages, a dark panel, and refusal by today's kernel.
- The pinned RetroArch with every birdOS patch builds with the driver on x86 and
  its changed files compile for the H700. The whole program ran on the pretend display
  with a test core: same checks, plus RGUI and a message.

The model's rules come from the maker's driver and other consoles' reports. A
host can't show the real scaler, the real refresh or any time or power.

To repeat the last one, build check-plane.c with `-DCHECK_PRELOAD -shared -fPIC -ldl`
and start RetroArch with it in `LD_PRELOAD`. `BIRD_FAKE_SAVE=file.ppm` saves the
panel at the 90th refresh, and `BIRD_FAKE=noscaler` or `tv` shows the fallback.

## Trial on B

A disposable build next to the baseline, never the default.

1. `tools/system/kernel.sh`: after the h700-panel-id.patch line add
   `patch -p1 --fuzz=0 </recipe/h700-plane.patch`.
   `tools/system/apps.sh`: after bird-pipewire.patch add
   `git apply /recipe/bird-plane.patch`, and add `/recipe/bird-plane.h` to the
   line that copies the headers. armhf.sh the same for the 32-bit frontend.
2. **Kernel alone first**, everything else as before: the menu, a kiosk game, an N64
   game and an SNES game look the same.
3. Set `video_driver = "bird_plane"` for the trial. The log's `[Plane]` lines
   say the size, the filter and, at the end, flips, late flips and copied bytes.
4. **Look.** Game Boy, GBA, SNES, NES and Mega Drive next to the old build: white is
   white, no column missing, no line at an edge, colors equal. Then the same with
   smoothing on. The owner picks nearest or blended for uneven scales.
5. **Flashes.** Film 20 starts, 20 returns to the menu, opening and closing the RetroArch
   menu, a message, and an SNES game that changes width. Any flash of an old
   picture means the queued-register series is needed first.
6. **Fallback.** A shader, a bezel, a rotated arcade game, an N64 game and a
   connected TV each start on the GPU and log why. Close the lid and open it
   in a game: the picture returns at the right size.
7. **Numbers**, old and new alternating, two launches each at the same clock:
   40 injected presses to the flip, late flips in ten minutes, frame time
   p50 and p99, launch and return times, RetroArch's own memory.
   Then the frame delay raised until a flip is late, on both.
   [play-trace](../tools/a53/README.md#play-trace-isolated-lab-only) with
   `--arm plane` for the new one gives late pictures, GPU awake time and wakeups in
   one `compare`. The pacing probe sees the plane driver's commits too.
8. **GPU asleep.** `/sys/class/devfreq/*gpu*` and the GPU's `runtime_status`
   stay idle and `suspended` in play.
9. **Battery.** Voltage and current over ten minutes, unplugged, ABBA.

**Keep it** if the picture matches, nothing flashes, no more flips are late and
presses or power improve. It then becomes the way software cores draw, with no
switch. **Drop it** if a flash or a wrong picture can't be fixed.

## Open

- Does a plane that is off still take its address at the next refresh? If not,
  one refresh of an old picture shows at the start. Step 5.
- Does the scaler round its position as the maker's driver suggests? If not, a
  column is off by one screen pixel. Step 4.
- The driver asks the kernel for plane and property numbers at every start. They
  are the same on every unit with one kernel, so they can become constants
  of the build once this is kept.
- `bird_content_mode()` loses its `static` in RetroArch's drm_ctx.c. A change to
  bird-refresh.patch must keep that name.
