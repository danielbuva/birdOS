# Films on the video decoder

The H700 has a video decoder that birdOS doesn't use: MPV decodes films on
the CPU and the GPU draws them. These patches let the decoder write each picture
into memory once and let the display engine scan that same memory out. An
**experiment, not in the build**. Started 2026-12-22. Labels: **source** was read,
**host** ran on a PC, **guest** ran in a virtual machine with a stand-in
decoder, **elsewhere** was measured by others on another H700 console, **unknown** needs B.

| File | What it is | License |
| --- | --- | --- |
| [h700-video.patch](../tools/system/h700-video.patch) | Kernel: H616 and H700 support in the `cedrus` driver | GPL-2.0 |
| [h700-video-plane.patch](../tools/system/h700-video-plane.patch) | Kernel: film formats on the display plane, on top of [h700-plane.patch](PLANE_DISPLAY.md) | GPL-2.0 |
| [h700-video.dtso](../tools/system/h700-video.dtso) | Device tree: the decoder, its SRAM and its memory | GPL-2.0 |
| [ffmpeg-v4l2-request.patch](../tools/system/ffmpeg-v4l2-request.patch) | FFmpeg 6.1: the way from a film to that driver | LGPL-2.1 or later |
| [mpv-plane-color.patch](../tools/system/mpv-plane-color.patch) | MPV 0.38.0: tells the display engine which YCbCr a film uses | LGPL-2.1 or later |

**Firmware: none.** The kernel programs the decoder's registers for each picture, so
nothing has to be shipped, loaded or licensed.

## What it can decode (source)

| Film | Decoder | Notes |
| --- | --- | --- |
| H.264 | yes | 8 bit, interlaced too |
| HEVC (H.265) | yes | 8 and 10 bit |
| VP9 | yes | 8 and 10 bit |
| VP8, MPEG-2 | yes | |
| AV1 | no hardware | CPU, as today |
| MPEG-4 (DivX, Xvid), VC-1, 4:2:2 and 4:4:4 | no driver path here | CPU, as today. LibreELEC has VC-1 in the kernel, FFmpeg lacks it |

The driver takes pictures from 16x16 up to 4096x2304. The memory set aside here covers
1080p. MPV asks the decoder first and goes back to the CPU by itself when the
format, the size or the memory doesn't fit, so every film that plays today still plays.

## The path of a picture

1. **FFmpeg** reads the film and puts the compressed picture into the decoder's
   input buffer, with its headers as V4L2 controls, in one media request.
2. **cedrus** decodes into a contiguous NV12 buffer. The decoder keeps using that
   buffer as a reference for later pictures.
3. FFmpeg hands MPV the buffer's dma-buf. Nothing is copied.
4. **MPV** (`drmprime-overlay`, code it already has) makes it a framebuffer and puts it
   on plane 0, the bottom one, with the size and place on the panel.
5. **The display engine** reads it during scanout, scales it and turns it into RGB.
   Subtitles and MPV's own messages are a transparent picture on the plane above.

The GPU draws only when a subtitle or a message changes. A 1080p film at 24 fps
costs 3.1 MB of decoder output per picture and nothing after it but scanout.

**Guest result.** MPV 0.38 with these patches, a virtual display with an overlay plane and
the kernel's stand-in decoder (`visl`): MPV reports
`Using hardware decoding (drm)` and `Using HW-overlay mode`. The kernel shows
the overlay plane holding a 640x360 NV12 framebuffer of the decoder, at 0,60 on a
640x480 screen, under MPV's transparent layer, and it changes from picture to picture. The same
for H.264, HEVC, VP9, VP8 and MPEG-2. FFmpeg alone decodes all 96 pictures of each clip through
the decoder too, none of them equal to the software decoder's.
With no decoder, or when the decoder's memory ran out at the sixth picture, MPV said
"Using software decoding" and played the film.
The stand-in paints a test picture, so this proves the path and not one decoded pixel.

**Why MPV leaves the kiosk for this.** The kiosk (wlroots 0.19) can scan out a
client's buffer only on the primary plane, and that plane has no YCbCr formats on
this chip. A film under the kiosk is always drawn by the GPU. That is
one more copy per picture and keeps the GPU awake.

## Kernel

Upstream added the H616 to `cedrus` for Linux 7.4 (Chen-Yu Tsai): same registers as the
H6. The patch brings that to 7.0.11 with the fixes the H616 needs:

- From [LibreELEC](https://github.com/LibreELEC/LibreELEC.tv) (Jernej Skrabec): VP9, 10 bit,
  long-term references, interlaced MPEG-2, freeing motion buffers, a reset when the format
  changes, and the 256-bit memory mode. Without that mode the H616 reads wrong chroma in references.
- Also from LibreELEC: a film whose headers claim more than its buffers is refused.
  Such a file would hang the decoder until a restart.
- From [Handtop](https://github.com/Handtop/handtop), which runs this on an RG35XX H: 64-byte
  rows, so that the GPU can take the same picture for a TV, and cleared padding rows.

[nuubOS](https://github.com/baf93/nuubOS) found on its own H700 consoles that the decoder reads H.264
references with rows rounded up to 32 bytes. Upstream's 16 turned every
predicted picture of a 720-wide film into streaks, without an error. Our 64 covers that,
in the buffer and in the decoder's registers. No nuubOS code is used here.

**Modules, loaded only for a film.** `MEDIA_SUPPORT` goes from built in to a module,
so the boot image doesn't grow. A film loads nine modules (host, arm64 build): 782 KB on the card before
compression, 376 KB of memory while loaded. `v4l2-dv-timings` is built too and never needed.
`mc` (79 KB of it) must stay outside the optional part: with the media controller on, USB sound
needs it. The device appears at boot, so `sunxi-cedrus` gets a `blacklist` line as
`hci_uart` has, and the player loads it by name.

**The display.** Our driver offers plane 0 no film format, for two reasons: it
wouldn't scale, which h700-plane.patch fixes, and it couldn't turn YCbCr into RGB on this
generation. The second patch adds LibreELEC's conversion for it and opens the
formats on the one channel that scales. It also corrects the vertical filter, which
picked its table from the horizontal scale. That matters when a film is shrunk
unevenly.

**Checked on a host:** both kernel patches and every module compile for arm64, the
device tree overlay applies to both pinned RG34XX SP trees, and nothing else in them changes.

## Memory

The decoder and the display both need contiguous memory. Two ways exist:

| | Dedicated reusable pool | IOMMU |
| --- | --- | --- |
| Contiguous | by reservation, lent to programs until a film starts | by address translation |
| Display | untouched | must go through the same IOMMU, or it faults and the screen stays black (elsewhere: Handtop, nuubOS). nuubOS connects it and runs that way |
| Cost when idle | the pool can hold only movable pages | none |

With the IOMMU every scanout read of the panel would go through address translation, in games
too, for the sake of films. So the memory stays contiguous, and nuubOS's way is the
fallback. `h700-video.dtso` reserves nothing of its own: the decoder shares the default 32 MB
pool with the display until a trial shows that films need more. What a film takes, by
arithmetic from the driver's sizes and the picture counts seen in the guest:

| Film | Pictures | 720p | 1080p | 4K |
| --- | ---: | ---: | ---: | ---: |
| H.264, 4 references | 11 | 21 MB | 42 MB | 153 MB |
| H.264, 16 references (rare) | 23 | 39 MB | 82 MB | 314 MB |
| HEVC, 8 bit | 12 | 22 MB | 44 MB | 158 MB |
| HEVC, 10 bit | 12 | 26 MB | 53 MB | 196 MB |
| VP9, 8 bit | 15 | 27 MB | 54 MB | 195 MB |
| VP9, 10 bit | 15 | 32 MB | 66 MB | 242 MB |

Software decoding holds its own pictures in ordinary memory today, so the difference is
smaller than this. B measures it.

Three choices keep it small:

- **10-bit films are shown as 8 bit.** The decoder makes an 8-bit picture anyway and keeps the
  other two bits beside it for references. Asking for 10-bit output writes a
  second picture: 10.2 MB each at 1080p instead of 3.9 MB, and more memory traffic. The panel takes 8 bits.
- **One input buffer.** The FFmpeg branch gave every picture its own 4 MB input buffer
  and request. The decoder works on one picture at a time and FFmpeg waits for it, so
  one of each serves the whole film. That saves 4 MB for each picture.
- **All pictures are taken at the start.** If the memory isn't there, MPV falls back to the CPU
  before the first picture (guest) and not in the middle of the film.

A 4K film needs more than any pool here and falls back to the CPU, which can't play it in time.
Playing most 4K files would take a 200 MB pool.

## FFmpeg and MPV

The FFmpeg patch is Jonas Karlman, Boris Brezillon and Jernej Skrabec's `v4l2-request` branch
([Kwiboo/FFmpeg](https://github.com/Kwiboo/FFmpeg), `v4l2-request-n6.1.1`), whose newer version nuubOS
uses too, moved to our 6.1 (written against 6.1.5, applies to 6.1.7) with these changes: the memory choices above, a full input buffer
is an error and not a cut picture, and no search for devices. Every RG34XX SP
has one decoder, so it opens `/dev/media0` and `/dev/video0`, and libudev is gone. It
adds 36 KB to libavcodec (host, arm64 build).

MPV needs one addition. It never told the plane whether a film uses
the SD or HD color matrix, so SD and HD films could not both look right.
Everything else is a matter of options:

```
--vo=gpu --gpu-context=drm --drm-device=/dev/dri/card1
--hwdec=drm --hwdec-codecs=h264,hevc,mpeg2video,vp8,vp9
--gpu-hwdec-interop=drmprime-overlay
```

**On a TV** the film can't use this plane: the HDMI mixer's planes don't scale YCbCr
in this patch. With a TV connected the film stays under the kiosk with
`--hwdec=drm`, and the GPU draws the decoder's buffer without a copy by the CPU.

## What others measured on an H700 (elsewhere)

Handtop on an RG35XX H with Linux 7.2, against software decoding:

| Film | CPU decoding | Decoder, GPU draws | Decoder, on a plane |
| --- | ---: | ---: | ---: |
| 1080p24 VP9, share of one core | 107 % | 21 % | 11 % |
| 1080p H.264 in MPV | 152 % | 18 % | not given |

nuubOS on an RG40XX-V, 900 frames with the decoder at the same 600 MHz: H.264 5.9 ms and
HEVC 4.7 ms per 1080p picture, 1.6 and 1.1 ms at 640x480. A 24 fps film leaves 41.7 ms.

Handtop found H.264, HEVC, MPEG-2, VP8 and VP9 output identical to software, 8 and 10 bit. These are
other boards and kernels, and say nothing about the RG34XX SP's battery.

## What has to change to use it

Not done here, because the launch path belongs to the birdOS project:

1. **bird-run.h**: a title under `WATCH/` starts without the kiosk when no TV is connected,
   as RetroArch does, and the player gets `film` instead of `kiosk` as its second
   argument. `LISTEN/` stays as it is.
2. **bird-mpv-player.sh**: with `film`, `modprobe sunxi-cedrus` and the options above in
   place of `--hwdec=auto-safe`. If the module isn't there, MPV finds no decoder and uses the CPU.
   With `kiosk`, `--hwdec=drm` when a TV is connected.
3. **Volume and brightness messages**: the kiosk draws them today. Without it, the
   global volume worker's message has to go to MPV's socket as `show-text`.
4. **Configurator**, once B passes: a part `film-decoder`, "Play films on the video chip",
   which needs `movies`. Its pack is `kernel/drivers/media` without `mc` and
   `kernel/drivers/staging/media`. The FFmpeg and MPV changes stay in the base,
   because they do nothing without the modules. The tree node stays in both display trees, so no
   new tree is needed. If a pool of its own is added and turns out to cost memory at rest,
   the pool moves into the part.

## Trial on B

A disposable build next to the baseline, never the default. The checks are B17 in
HANDHELD_CHECKS.

Set `video_decoder=1` in `tools/system/kernel.sh`, `compose.sh`, `apps.sh` and `console.sh`
(`test-video-decoder.py` holds the four to one value, so change its expected value too).

| Recipe | What the switch adds | Cost of building it |
| --- | --- | --- |
| `kernel.sh` | the three kernel patches, `sunxi-cedrus` as a module, the decoder's overlay | the boot step |
| `compose.sh` | ffmpeg-v4l2-request.patch in Buildroot's FFmpeg, `--enable-v4l2-request` | a fresh base volume |
| `apps.sh` | mpv-plane-color.patch | the apps step |
| `console.sh` | `blacklist sunxi-cedrus`, so no start loads the driver | the system step |

No launch change is needed for the trial. Stop the menu as for the other direct display
trials, `modprobe sunxi-cedrus` and start MPV over SSH with the options above.

Checked on a computer on 2026-12-25, against that day's recipe: the three kernel patches apply
with no fuzz, the changed driver folders compile for arm64 with warnings as errors, both device
trees take the overlay, FFmpeg 6.1.7 with the patch builds all five decoders (on x86), and the
mpv patch applies. Not done: a whole kernel or card image, and anything on a handheld.

What the reservation may cost, from reading the kernel and not measured. A trial times each, and
a pool of its own can only stay on for everybody if the first two come out at nothing:

1. **Start.** Reserved memory is prepared early, on one core. Time the overlay alone against the
   same build without it.
2. **Games.** Only memory that can be moved is lent, so graphics memory can't use the pool. Run the
   largest games with memory tight.
3. **The first film.** Lent pages are moved out before it starts. Time it right after a big game.

The recipe's trial starts with no pool of its own: the decoder works in the 32 MB default pool
beside the display (720p with 4 references takes 21 MB by the table; whether it fits is to be
seen). Go up only if films need it. For 64 or 96 MB add this to h700-video.dtso, with
`memory-region = <&video_pool>;` in the `video-codec@1c0e000` node, and give kernel.sh the
matching tree hashes:

```
&{/reserved-memory} {
	video_pool: video-pool {
		compatible = "shared-dma-pool";
		reusable;
		size = <0x0 0x04000000>;    /* 96 MB: 0x06000000 */
		alignment = <0x0 0x00400000>;
	};
};
```

| Pool | RG34XX-SP tree | Revised panel tree |
| --- | --- | --- |
| none | in kernel.sh | in kernel.sh |
| 64 MB | `5b84e4a9553f56a19f068d13d303b1a4d5f5f54008a31256fbb7230779fef2b9` | `49b8561c041ac0f86df25a9a849d2ae686174ac899a921f579a49e6b257f309b` |
| 96 MB | `b26925c0f629537928dc241c4e214ae2bcff5557bd346f3cd4ff444dd9d2279e` | `7b2fbb99d46ee99667fa6e7dbcc5721db576b9449094fa3efadadaac6e9e9947` |

**Keep it** if the pictures equal software decoding, no film drops more pictures
than today, and battery or heat improve. **Drop it** if the decoder can hang the unit or the display
flashes and neither can be fixed.

## Limits and open questions

- **HDR films look flat.** The display engine converts BT.2020 but has no tone mapping.
  MPV on the GPU has. Decide on B whether HDR films go back to the GPU path.
- **Deep sleep.** The decoder's SRAM switch is set once when the module loads. If deep
  sleep clears it, a film paused by closing the lid comes back broken. Unloading the
  module on close is the fix.
- **Picture edges.** The plane uses the display engine's Lanczos filter, MPV today bilinear on the GPU.
- **Bigger pictures in the middle of a film** (some streams) take new buffers. The first
  picture of the new size comes one refresh late.
- The converter's registers are written on every flip with the same values. h700-plane.patch
  skips that for the scaler because it tore elsewhere. If films tear, do the same here.
