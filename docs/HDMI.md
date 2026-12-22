# HDMI out

State: **integrated development build, host-tested only.** No unit has shown
a picture or played sound on a TV with this. HDMI stays `untested` in the
[configurator](../configurator/README.md) until the [device checks](#device-checks) pass.

HDMI is a display tree choice. The panel tree switches the HDMI encoder,
PHY, TV TCON, connector and HDMI sound card off
([make-hdmi-off-dtb.py](../kernel/rocknix/trim/make-hdmi-off-dtb.py)), so a
panel card never probes HDMI, never registers its sound card and never runs
the code below. The HDMI tree is the `hdmi` option, pack `dtb-hdmi-on`.
Everything else is the same SYSTEM and the same selector for both trees.

## TV mode: one 720x480 page on both outputs

The selector passes `video=HDMI-A-1:720x480@60`. The panel tree has no
`HDMI-A-1` connector, so the argument has no consumer there.

Why: sun4i-drm has two CRTCs (LCD TCON for the panel, TV TCON for HDMI).
Linux 7.0's fbdev client clones only with one CRTC
(`drm_client_target_cloned`), so each output gets its own mode, and
`__drm_fb_helper_find_sizes` sizes the page to the largest one. A 1080p TV at
boot would make the fbdev page 1920x1080 (8.3 MB instead of 1.4 MB, before
`DRM_FBDEV_OVERALLOC`). The launcher's geometry check
(`configure_framebuffer_path`) then fails and it draws on its diagnostic path, and
the TV shows the 720x480 menu in one corner. A TV attached later would get a
mode larger than the page.

With the mode named, both CRTCs scan the same 720x480 XRGB8888 page at the
2,880-byte pitch the launcher expects. The menu fills the TV at the panel's
own resolution, which the TV scales. Against the four priorities: the launcher
keeps its fast path (latency), the page stays 1.4 MB (memory), the HDMI pixel
clock is 27 MHz instead of 148.5 MHz (battery), and nothing is stored.
720x480p60 (CEA VIC 2 and 3) is a standard mode for 60 Hz TVs. If a display
lacks it, Linux makes the mode from the command line and that display may
refuse it.

## Sound: the audio session

The [audio session](AUDIO_SESSION.md) inside PipeWire routes HDMI sound
itself (dani, 2026-12-22). [bird-audio.c](../tools/system/bird-audio.c),
rules in [bird-audio.h](../tools/system/bird-audio.h):

- An output whose node or ALSA card name contains `hdmi` ranks
  `BIRD_HDMI_PRIORITY` (1005): above the codec's single node (1000, which
  carries both the speaker and the headphone route), below a USB headset's
  analog output (1009) and a Bluetooth headset (1010). Headphones still move
  the codec between its routes, and a headset still takes sound from the TV.
- The H616 HDMI codec reports no jack, so the session takes availability
  from the connector, `/sys/class/drm/card1-HDMI-A-1/status`. An HDMI output
  counts only while that reads `connected`. The default is the best available
  output, so a TV takes sound when attached and the codec gets it back when
  it is unplugged. Streams move with the default, as for any other output.
  An output the user chose stays chosen while it is available.
- The session reads the connector when the first HDMI output appears and
  again on each kernel `drm` uevent (a netlink socket that only wakes the
  daemon for kernel device events). The panel tree has no HDMI sound card,
  so there it opens no socket and reads nothing.
- A TV that arrives first takes the current volume on all its routes, in the
  same pass that moves streams to it, so it never plays at another level.
  A TV attached at boot gets the saved volume like every card.

This replaced bird-hdmi (57c468e), which ran once from `bird-volume.sh` and
could not follow a plug. `bird-volume.sh` has no HDMI line, so SYSTEM and the
volume script are the same for both trees and for every set of packs
([CHOICES](CHOICES.md)). Without a TV, the cost on the HDMI tree is one file
read when the HDMI sound card appears.

[audio_guest.py](../tools/cloud/audio_guest.py) checks it with a second
snd-dummy card named like the HDMI card, a status file in place of the
connector and a stand-in uevent ([check-uevent.c](../tools/system/check-uevent.c)):
no TV at start, plug in with a stream playing, headphones while on the TV, a
chosen output, unplug, an unrelated device event, then start-up with and
without a TV. Without the uevent, plugging in fails.

## Not done yet

- **Games and apps on the TV.** RetroArch's KMS driver and the kiosk take
  DRM master and drive the panel CRTC. The TV CRTC keeps the last menu page
  until the launcher returns. Mirroring there needs each owner to flip both
  CRTCs, or a choice of TV-only output at launch.
- **Volume set while on the TV.** A level set on the TV's output is not
  carried back to the codec on unplug: the codec keeps its own last level.
- **Switching an installed card** between trees (rewriting the selector's
  FDT line after startup) is still the configurator's open item
  ([OPTIONAL_HARDWARE](OPTIONAL_HARDWARE.md)).
- The release build's second tree is board task 45; the boot-test fixture
  already pairs the original board tree with this SYSTEM.

## Device checks

With the HDMI tree on one unit, a 1080p TV and the mini-HDMI cable:

1. Boot with the TV attached. The menu fills the TV and the panel at once,
   navigation is as fast as on the panel tree, and `bird-bench.py boot` is
   unchanged against a boot without the TV.
2. `cat /sys/class/graphics/fb0/virtual_size` reads `720,480`, and the
   launcher's profile line shows the RG34XX path, not the diagnostic one.
3. The panel still refreshes at 60 Hz with the TV attached. The TV TCON can
   share the video PLL with the panel
   ([refresh notes](DISPLAY_REFRESH_PROPOSAL.md)). On nuubOS a start with the TV
   attached left the panel black until the next start: the TV's mode retuned that
   PLL before the panel was switched on. Our `sun4i_tcon.c` has the same order. If
   the panel is black or off 60 Hz, take their
   [patch 0027](https://github.com/baf93/nuubOS/blob/7be237d/patches/linux/h700/0027-drm-sun4i-tcon-lock-dclk-rate-at-mode-set.patch),
   which locks the panel's clock from the mode set on. Also start with the TV in
   standby: it may not answer until it wakes, and nothing asks again.
4. Sound comes from the TV after boot, `pactl get-default-sink` names a sink
   with `hdmi` in it, and the volume keys change the TV's level. If the name
   has no `hdmi`, the rule doesn't see this card: note `pactl list cards`.
5. Boot again without the TV. Sound comes from the speaker.
6. Attach the TV at the menu with music playing: the picture appears and the
   sound moves to the TV at the same level. Unplug it: the sound returns to
   the speaker.
7. Start and leave a game with the TV attached. Note what the TV shows, and
   that the panel and input behave as without a TV.
8. The TV shows the picture at 4:3 or 16:9. Note which.
