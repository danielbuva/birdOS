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

## Sound: bird-hdmi

On the HDMI tree, `card.py` puts `/usr/bin/bird-hdmi || exit 1` on the
`BIRD_HDMI_ROUTE` line of `bird-volume.sh`, so it runs once at boot, after
Pulse answers and before the saved volume is applied.
[bird-hdmi.c](../tools/system/bird-hdmi.c) reads
`/sys/class/drm/card1-HDMI-A-1/status`, opens one Pulse connection and sets
the default sink at most once ([rule](../tools/system/bird-hdmi.h)):

| Connector | Default now | Result |
| --- | --- | --- |
| connected | not HDMI | first sink whose name contains `hdmi` |
| connected | HDMI | unchanged |
| connected, no HDMI sink yet | anything | unchanged, logged, no wait on the boot path |
| disconnected | HDMI (remembered from a TV boot) | first other real sink |
| disconnected | not HDMI or none | unchanged |
| unknown or unreadable | anything | unchanged, no Pulse connection |

It replaces ROCKNIX's `hdmi_sense`, which started bash, sourced
`/etc/profile` a second time and ran up to five `pactl` processes on the
application-readiness path. Dropped on purpose: `/run/hdmi-status.last` (read
only by a systemd path unit; bird-init has none), pointing the default source
at a speaker monitor (nothing records), and the card profile switch (the
codec has one fixed profile, [audio.sh](../tools/system/audio.sh)).
SYSTEM carries the binary for both trees, because SYSTEM is identical for
every choice.

## Not done yet

- **Plugging a TV in after boot.** The picture follows (the fbdev client
  handles hotplug, at the named mode) but sound stays where boot put it.
  The [audio module](AUDIO_SESSION.md) already sees HDMI cards and picks the
  highest-priority output; the hotplug rule belongs there as "an available
  HDMI port outranks the built-in codec", so no extra process waits for
  events. That module belongs to the sound path work.
- **Games and apps on the TV.** RetroArch's KMS driver and the kiosk take
  DRM master and drive the panel CRTC. The TV CRTC keeps the last menu page
  until the launcher returns. Mirroring there needs each owner to flip both
  CRTCs, or a choice of TV-only output at launch.
- **The sound route on a card made from packs.** In the one-build model
  ([CHOICES](CHOICES.md)) the HDMI tree is the `dtb-hdmi-on` pack and
  SYSTEM, the selector and `bird-volume.sh` are the same signed files for
  every card. The selector's mode already works that way. The sound route
  does not yet: only `card.py` composition fills `BIRD_HDMI_ROUTE`. The
  cheapest base-only trigger is one shell test for the connector at that
  line (`[ -e /sys/class/drm/card1-HDMI-A-1 ]`, no fork, no probe, false on
  the panel tree), but the audio policy test forbids any HDMI path in the
  panel script, so that needs dani's decision.
- **Switching an installed card** between trees (rewriting the selector's
  FDT line after startup) is still the configurator's open item.
- The release build's second tree is board task 45; the boot-test fixture
  already pairs the original board tree with this route.

## Device checks

With the HDMI tree on one unit, a 1080p TV and the mini-HDMI cable:

1. Boot with the TV attached. The menu fills the TV and the panel at once,
   navigation is as fast as on the panel tree, and `bird-bench.py boot` is
   unchanged against a boot without the TV.
2. `cat /sys/class/graphics/fb0/virtual_size` reads `720,480`, and the
   launcher's profile line shows the RG34XX path, not the diagnostic one.
3. The panel still refreshes at 60 Hz with the TV attached. The TV TCON can
   share the video PLL with the panel
   ([refresh notes](DISPLAY_REFRESH_PROPOSAL.md)).
4. Sound comes from the TV after boot, the boot log has
   `bird-hdmi: default sink ...`, and the volume keys change the TV's level.
5. Boot again without the TV. Sound comes from the speaker.
6. Attach the TV at the menu: the picture appears. Note what sound does.
7. Start and leave a game with the TV attached. Note what the TV shows, and
   that the panel and input behave as without a TV.
8. The TV shows the picture at 4:3 or 16:9. Note which.
