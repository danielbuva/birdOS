# From a program to the panel

What happens to one game picture and one film picture under
[bird-kiosk](../kernel/rocknix/stock-root/bird-kiosk.c), step by step, and which
steps birdOS can drop (task 56, 2026-12-22). When each step happens is in
[FRAME_LATENCY](FRAME_LATENCY.md).

**Result:** the kiosk draws every picture again with the GPU, although it is
already a full-screen picture. A kiosk change of about 80 lines puts the
program's own buffer on the panel instead. It works in a guest and waits for B.
It is **not in the build**.

Labels: **source** was read, **guest** ran in
[an emulated machine](../tools/cloud/README.md#frame-path-guest), **model** is
arithmetic, **unknown** needs a unit. Source lines are of the pinned Linux
7.0.11 (read at v7.0), Mesa 24.0.9, wlroots 0.19.3, SDL 2.30.12 and MPV 02254b9.

## One game picture (SDL2, GLES)

| Step | Where (source) | Copy, change or wait |
| --- | --- | --- |
| The kiosk tells programs which buffers it takes: whatever its own GL can read | bird-kiosk.c:830, wlroots `wlr_linux_dmabuf_v1.c:887` | No word about the panel |
| Mesa picks a format and layout from that list | Mesa `platform_wayland.c:949` | XR24, AFBC 16x16 (`0x800000000000351`), compressed and scattered in memory. Up to four buffers (`egl_dri2.h:383`) |
| SDL waits for the kiosk's frame callback, then swaps | `SDL_waylandopengles.c:144`, `:181` | One wait, by design: it paces the game |
| Mesa submits the GPU work and hands the buffer over | `platform_wayland.c:1537` | No copy. The buffer belongs to the kiosk until it is released |
| The kiosk waits until 3 ms before the next refresh | bird-kiosk.c:202 | A wait, by design |
| wlroots tries the buffer on the panel: one picture on screen, right size, no bar over it | `wlr_scene.c:2165`, `:1889` | **Refused:** `fb.c:173`, "cannot be scanned out". The planes take linear only (`sun8i_ui_layer.c:255`, `sun8i_vi_layer.c:406`) |
| wlroots draws the picture into its own buffer | `wlr_scene.c:2231`, `gles2/pass.c:60` | **One GPU job for vertices and one for pixels, each picture.** AFBC to linear |
| The kernel waits for the GPU, then flips at the refresh | `drm_gem_atomic_helper.c:171`, `drm_atomic_helper.c:1834` | A wait for the picture and for the redraw |

RetroArch does not take this path: it asks the display device for its buffers
and has no redraw.

## One film picture (MPV, `--vo=gpu`)

The same path from the swap on, with three differences.

| Step | Where (source) | What it costs |
| --- | --- | --- |
| MPV takes the first EGL config, the one with the most color bits | `egl_helpers.c:141` to `165` | A 10-bit buffer (XR30, AFBC). No plane takes XR30, and the board wires 8 bits a color at most |
| Decode on the CPU, upload, then scale with filters | `video.c:306`: lanczos up, hermite down | About five GPU passes a picture before the last one |
| Swap, then wait for the frame callback | `context_wayland.c:70`, `:73` | One wait |

The hardware decoder and its buffers are another task.

## What the guest showed

Mesa 24.0.9 (Ubuntu's arm64 build) and the real kiosk, with a pretend GPU driver
that says it is a Mali-G31 and a display driver with our planes' rules. It
proves which path a picture takes. **Its times mean nothing.**

| 60 pictures | Kiosk of today: kiosk GPU jobs | With the change |
| --- | ---: | ---: |
| Game, Wayland | 62 | 3, all at the start and end |
| Game, X11 through Xwayland (gone from build 24) | 60 | 3 |
| Film, 1280x720 | 59 | 3 |
| Game, 200 pictures with the volume bar raised once | not run | 39, only while the bar shows |

MPV's own passes that never reach the screen, 60 film pictures: 307 to 317 as
shipped, 21 with `--profile=fast`, all at the start.

## Steps to drop, in order

| | Step | Saves each picture (model) | How | State |
| --- | --- | --- | --- | --- |
| 1 | The kiosk's redraw | 2.76 MB over memory (1,382,400 bytes read, the same written; 166 MB/s at 60 Hz), 0.3 to 0.6 ms of GPU at 600 MHz, and a wait on that job | `offer_scanout()` in [bird-kiosk.c](../kernel/rocknix/stock-root/bird-kiosk.c) | Written. Guest in December, no handheld yet. Check B14 |
| 2 | MPV's filters | About five GPU passes over a film picture. Time unknown | `profile=fast` in birdOS's MPV defaults. It changes how a scaled film looks, so it needs eyes | Guest count. Check B15 |
| 3 | MPV's 10-bit picture | Nothing alone, but it blocks 1 for films | In the same kiosk patch | Guest |
| 4 | Part of the kiosk's 3 ms wait | Up to about 1 ms for a game that finishes late | Without a redraw the wait only covers the wakeup and the commit. Measure again after 1 | Unknown |

Step 1 does **not** save a whole refresh. A picture handed over in time already
reaches the next one. It gives the GPU back to games that need all of it (each
one on this path pays the redraw), lets a picture that is ready late still make
its refresh, and saves power. A game's own drawing goes to linear memory
instead of AFBC, as in RetroArch today. Whether that costs a heavy game more
than the redraw did is what B has to say.

**Keep:** the frame callback, the kernel's wait for the GPU and the flip. They
keep pictures whole and paced.

## The kiosk change

Two things have to be right from the first buffer.

- **Layout.** The kiosk lists what the panel's plane takes first, and leaves out
  deep color formats.
- **Memory.** The display engine has no address translation in our device tree,
  so a buffer must lie in one piece (`drm_gem_dma_helper.c:450`). Only the
  display device hands that out. The kiosk names `/dev/dri/card1` as the device
  to use, and Mesa then allocates there and lets the GPU draw into it
  (`pan_resource.c:679`), as it does for RetroArch. With the layout alone the
  first buffer was refused in the guest, others passed by luck.

The names are fixed in the source: every RG34XX-SP has the same planes and the
same card1. No check runs at start. wlroots still tests each buffer and redraws
when a bar or a second window is up, so a wrong guess costs a redraw, never a
picture. `BIRD_KIOSK_TEST_SCANOUT=0` brings the old behavior back for a
comparison and goes away before a release.

**Costs.** Game buffers move to the 32 MiB of contiguous memory: 1.4 MB each, up
to four, beside the kiosk's own two or three. Programs must be able to open
`card1`, which they can as root. It uses two wlroots fields marked private, so a
wlroots update has to be read against it. With a Mesa newer than ours it needs
[one build option](MESA.md#if-it-is-tried-later).

**Not chosen:** wlroots' own per-window feedback (asks every program to
reallocate 30 pictures in, and again after each bar), a Mesa patch that makes
Panfrost allocate contiguous memory (same result, larger patch), and the H616's
IOMMU for the display (a device tree change that touches the boot picture).

**Checks.** [check-kiosk-scanout.c](../kernel/rocknix/tests/check-kiosk-scanout.c) runs with the kiosk's
host test: what programs are offered, in which order and from which device. Whether the panel then shows
their picture takes the guest above or a handheld:
[scanout.py](../tools/a53/gaming-trial/scanout.py) plays each game both ways and says what fails. The steps
for a handheld are in HANDHELD_CHECKS B14, for films B15.
