# RG34XX-SP refresh paths (task 31)

**Verified source / proposed device trial.** Read-only analysis of the
Linux 7.0.11, ROCKNIX and RetroArch source archives locked by
[boot.sources](../tools/system/boot.sources) and [sources](../tools/system/sources).
All three archive hashes passed. No kernel, panel firmware or default
was changed. The 120 Hz mode is advertised on B according to
[GAMING_STACK](GAMING_STACK.md#hardware-facts-that-shape-policy), not demonstrated
on-screen. A or C cannot be classified from B's mode list.

## Which mode is actually advertised?

The pinned [original DTS][v1] selects `anbernic,rg34xx-sp-panel`;
the [v2 DTS][v2] selects `anbernic,rg34xx-sp-v2-panel`. Both use
`panel-mipi-dpi-spi`. The [generic panel patch][panel-driver] uses the
first compatible string to load `panels/<compatible>.panel` and marks
the firmware's preferred index. Decode the records as big-endian
per that driver (16-byte header, 48-byte configuration including
preferred index and timing count at the end, 32-byte timing records).
The [integrated recipe][build] embeds both blobs but emits the base
(non-v2) DTB, with its listed overlays. An embedded blob alone doesn't
select a panel or identify what's running on another unit.

| Driver data | Preferred index | Clock(s), kHz | Exact nominal refresh with those clocks |
| --- | ---: | --- | --- |
| [rg34xx-sp-panel.panel][fw1] | 0 | 26,000; 52,000 | 60.0006; 120.0012 Hz |
| [rg34xx-sp-v2-panel.panel][fw2] | 0 | 26,000 only | 60.0006 Hz |

All records have H active/front/sync/back **720/47/4/42** and V
**480/33/4/16**: **813 × 533** total, flags 0x0a. These numbers are
clock divided by total pixels, not observed scanout. The internal path is
RGB/DPI scanout from the LCD TCON with SPI panel commands in the
[H700 display patch][h700-display]; the [connector rename][connector]
makes it appear as DSI-1 to clients. A DSI connector label is not
evidence that there is a MIPI DSI pixel-link or a DSI lane-rate limit.

## Clock feasibility, not a modeset pass

The [H700 display graph][h700-display] routes a mixer through TCON TOP
to LCD TCON0; the [CRTC modeset][crtc] programs the TCON and display
engine for the requested mode. [RGB mode validation][rgb] checks sync
and dimensions; it deliberately skips clock-tolerance checks for a
direct panel. These dimensions are in range for the RGB path. The
[RGB programmer][rgb-set] sets the clock and writes totals/sync; the
[dot-clock code][dclk] walks integer dividers, prefers an exact
rounded parent and otherwise chooses the nearest returned divider
result. The H700 R40 LCD fallback quirk gives minimum 1; the RGB
mode set caps at 127. The [H616 CCU][ccu] mux can request rates from
the video PLLs and their fixed-factor outputs. The direct paths have
24 MHz reference, integer N and M, and fixed post-divide by four.
[The NM rate code][nm] and [common comparator][ccmp] bound and round
parent requests. Current birdOS's [PLL patch][bp] only reorders
CPU/GPU notifier registration, not this video divisor calculation.

With totals unchanged, the following **attainable examples** use
a direct video PLL parent with legal divisors. They don't predict
the runtime CCF parent, arbitration with HDMI, the exact rounding
for any requested modeline, PLL lock, or the physical refresh.

| Target | Ideal pixel clock | Example with N / M / LCD divider (PLL post-divide 4) | Result with 813 × 533 |
| --- | ---: | --- | ---: |
| Advertised 60 Hz | 26.000 MHz requested | 13 / 1 / 3, 78 MHz parent | 60.0006 Hz |
| Advertised 120 Hz | 52.000 MHz requested | 26 / 1 / 3, 156 MHz parent | 120.0012 Hz |
| 59.73 Hz | 25.882741 MHz | 69 / 1 / 16, 414 MHz parent → 25.875 MHz | 59.7121 Hz |
| 50 Hz | 21.666450 MHz | 65 / 1 / 18, 390 MHz parent → 21.666667 MHz | 50.0005 Hz |

The examples use `24 MHz * N / M / 4 / divider` with video VCO
within 288–2,400 MHz and do not depend on 4x-clock naming. The first
two can be synthesized exactly as clock requests; the latter two
are only examples close to target, not modes shipped by either
firmware. A 59.73 Hz request represented in integer kHz is itself
rounded before hardware clock rounding. An exact content match
might require different blanking totals or another rate, which needs
panel timing limits and a physical cadence check. Do not infer more
modes from the fact that the DRM mode list accepted the two currently
described modelines.

## Console refresh records

**State: watched on A, off by default.** `panel_rates=0` in
[kernel.sh](../tools/system/kernel.sh) keeps both panel descriptions as pinned.
`panel_rates=1` appends the 60 and 50 Hz records below to the original panel's
description and checks its hash; the revised panel's file stays as pinned,
since nobody has watched one. `panel_rates=2` also appends the
[doubled ones](#twice-the-rate-120-hz-panel-only) and h700-reclock.patch, a
trial ([check B5c](HANDHELD_CHECKS.md)).
[bird-refresh.patch](../tools/system/bird-refresh.patch) (RetroArch) and
[h700-retime.patch](../tools/system/h700-retime.patch) (kernel) are in the
build either way and do nothing without a record. Every record keeps a clock
the panel already lists and moves only the front porches, so the switch is a
retime with the panel on, not the full modeset (panel off and on, about 0.25 s
each way by dani's estimate) the first records needed. The panel took all six
on A with no missed refresh and no difference dani could see
([check B5](HANDHELD_CHECKS.md), 2026-12-24). No record becomes a default until
launch and return are measured in games ([check B5d](HANDHELD_CHECKS.md);
dani, 2026-12-22).

### What the cores report

RetroArch can only match the rate a core reports, so the records follow the
pinned cores, not the consoles' published rates.

| System, core | Reports | Source |
| --- | ---: | --- |
| GB, GBC (Gambatte) | 59.727501 | `libretro.cpp:103`, 4,194,304 / 70,224 |
| GBA (mGBA) | 59.727501 | `libretro.c:1367`, 16,777,216 / 280,896 |
| SNES (snes9x) | 60.098812, PAL 50.006979 | `libretro.cpp:883` |
| Mega Drive, Sega CD (Genesis Plus GX) | 59.922743, PAL 49.701459 | `libretro.c:3167`, `system.h:62–66` |
| PC Engine (Beetle PCE Fast) | 59.82 | `libretro.cpp:43` |
| NES (Nestopia) | 60.0, PAL 50.0 | `libretro.cpp:429` |
| PlayStation (PCSX ReARMed) | 60.0, PAL 50.0; 59.817 / 49.751 with its fractional framerate option | `psxcounters.c:80–106` |
| DS (DraStic, standalone under bird-kiosk) | not reported; the DS runs 33,513,982 / 560,190 = 59.826, DraStic runs it at 60.00 | [emulated](DSPERATE.md#the-screens-rate) |

So NES and PlayStation already match mode 0 (60.0006 Hz, 10 ppm), and a
60.0988 Hz NES record would never be used: Nestopia runs the NES at 60.0.

### The records

`panel-timing.py pick` keeps the panel's 26 MHz clock, sync widths and back
porches, moves only the front porches (shrinking by at most 8, growing as far
as needed), and among records within 50 ppm takes the smallest change.
Original consoles' crystals drift more than 50 ppm, so the last few ppm buy
nothing. RetroArch accepts a record within 500 ppm of the core, so one record
serves several cores.

| Target | Front porches H, V (totals) | Refresh | Off by | Serves |
| --- | --- | ---: | ---: | --- |
| today, mode 0 | 47, 33 (813 × 533) | 60.000600 | | menu, kiosk, everything else |
| 59.727501 | 60, 27 (826 × 527) | 59.728648 | 19 ppm | GB, GBC, GBA |
| 60.098812 | 58, 25 (824 × 525) | 60.101711 | 48 ppm | SNES |
| 59.922743 | 45, 35 (811 × 535) | 59.923713 | 16 ppm | Mega Drive, Sega CD |
| 59.826 | 54, 30 (820 × 530) | 59.825127 | 16 ppm | DS; PC Engine (86 ppm); PCSX fractional (130 ppm) |
| 50.0 | 62, 128 (828 × 628) | 50.001539 | 31 ppm | Nestopia, PCSX, snes9x PAL (109 ppm) |
| 49.701459 | 63, 131 (829 × 631) | 49.703785 | 47 ppm | PAL Mega Drive |

The PLL stays at one rate for all of them. The rates near 60 Hz
shorten one porch by up to 8 (SNES's vertical front porch goes from 33 to
25 lines); the 50 Hz records add about 100 blank lines. A panel that minds
either shows it on those rows first. `solve` still lists records at other
clocks (the first GBA record, 26.2 MHz at a 1,572 MHz PLL, 0.2 ppm), which
would need the full modeset.

### Twice the rate, 120 Hz panel only

The original panel lists 52 MHz too, so `panel_rates=2` gives it every record a
second time at that clock, with the same totals: 119.457 Hz for GB and GBA,
120.203 SNES, 119.847 Mega Drive, 119.650 DS and PC Engine, 100.003 and 99.408
PAL. The revised panel lists 60 Hz only and gets none.

[h700-reclock.patch](../tools/system/h700-reclock.patch) (applied only with
`panel_rates=2`) lets 26 and 52 MHz share a 156 MHz parent, divided by 6 or 3.
Then changing between them moves one divider in vertical blank and never touches
the PLL, so it can be a retime with the panel on like the others.
[test-h700-reclock.py](../kernel/rocknix/tests/test-h700-reclock.py) checks the
divider, the parent and which changes qualify. Both patches compile without
warnings in the full 7.0.11 tree. Whether the panel takes the change without a
flash only a unit can show.

RetroArch takes a doubled record only with `video_swap_interval = "0"`, which no
default sets. The record must be 1.6 to 2.02 times mode 0, within 1% of twice
the game's rate, and leave the game no further from its own speed than the
record it would take otherwise. So with today's two modes a GBA game goes to
120.0012 Hz, 0.46% fast as now. With the 59.73 Hz record it stays there until
119.457 Hz is listed too. The
[KMS context holds each picture](FRAME_LATENCY.md#twice-the-rate-each-picture-shown-for-two-refreshes)
for two refreshes.

**How a game takes one.** With birdOS's automatic size, RetroArch's KMS
context used to take mode 0. (Until 2026-12-22 the choice below never ran: the
GL drivers fill in the lit size before they ask for a mode, so 0 x 0 never
arrives. A guest run showed it, and the patch now goes by the settings.) The patch takes a copy of mode 0 (same size and
flags, refresh from 80% of mode 0 up to 1% above, so never the 120 Hz record)
when it is within 500 ppm of the core and nearer than mode 0, and sets
`video_refresh_rate` to it quietly so sound sync follows. Black frame
insertion, an explicit size, custom timings and a second connector that isn't
reported disconnected (HDMI with a TV) keep mode 0. RetroArch already syncs mismatched games by running them at 60.0006
and stretching sound (`audio_max_timing_skew` 0.05), so today GBA runs 0.46%
fast rather than dropping frames; a record makes speed and pitch true. On exit
RetroArch restores the CRTC it found; if it dies, the fbdev client restores
mode 0 when the last DRM master closes.
[test-bird-refresh.py](../kernel/rocknix/tests/test-bird-refresh.py) builds the
patched function and checks every row above.

**DS: not for DraStic.** The idea was a `BIRD_KIOSK_REFRESH=33513982/560190`
line from `kiosk_start` in [bird-run.h](../tools/system/bird-run.h). DraStic holds
60.00 frames a second by its own clock and doesn't wait for the screen, so a
59.83 Hz panel would drop a picture about every 5.7 s
([measured in emulation](DSPERATE.md#the-screens-rate)). DSperate, its proposed
replacement, drives the panel itself and would pick a mode without the kiosk.
The DS record stays for that and for PC Engine.

### Switching with the panel on (h700-retime.patch)

Built, host-tested only. In the CRTC's atomic check, when the new mode has
the running mode's clock, size, flags, sync widths and back porches and
only the front porches differ, on TCON0's RGB output with the same
connectors (h700-reclock.patch also allows 26 to 52 MHz and back), the patch clears `mode_changed` (as i915 does for its fastset).
DRM then skips the CRTC disable, mode set and enable, so the panel driver's
unprepare and prepare (its setup waits) never run and the PLL is never
touched. `atomic_flush` leaves the new totals for the TCON's interrupt
handler, which writes TCON0's horizontal and vertical totals (`BASIC1`,
`BASIC2`; their "back porch" fields hold sync plus back porch, which stay)
and the clock delay at the next vertical blank, before it reports the flip.
So the switch waits no longer than a mode set to the same mode (one blank),
and no task can run between the start of the blank and the write. A 26 to 52
MHz change (h700-reclock.patch) also needs the clock framework, which sleeps,
so it still waits for the blank in the task, and takes the next one if it woke
late. Everything else, HDMI and the 120 Hz record included, keeps the full
modeset. Returning to mode 0 is the same retime, from RetroArch's CRTC
restore or the fbdev client's.
[test-h700-retime.py](../kernel/rocknix/tests/test-h700-retime.py) builds the
check from the patch: every record above qualifies both ways, and a clock,
sync, back porch, size, flag or output change does not. Both patches compile
without warnings (`W=1`, clang, arm64) against the patched 7.0.11 tree.

Builds 17 and 18 carry the first version of the patch, which waited for the
blank in the task and then wrote: the same write at the same point of the
frame, one refresh later. So their kernels can show how the panel takes new
totals ([check B5](HANDHELD_CHECKS.md)).

What only a unit can show: whether H700's TCON0 takes new totals at the next
frame without a torn or rolled frame (mainline never writes them while
running, and I could not check whether these registers are double-buffered),
and how long the retime takes against `panel_rates=0`.

**Exact pacing, later.** One mode could serve every rate: keep the totals
and alternate the vertical total between two neighbouring values each frame
from a phase counter in the vblank interrupt (GBA averages 535.44 lines,
50 Hz 639.61), with a CRTC property for the target rate that the driver
resets when the DRM master drops. It needs the same register writes, so it
waits for the retime result.

**Checked in the source, 2026-12-24** (not on a unit):

- *Sound.* RetroArch sets the audio input rate after the video driver has set
  its mode (`drivers_init`), so it follows the record. A core that changes its
  rate reinitialises the drivers and goes the same way.
- *Sleep and dimming.* Standby and dimming turn the backlight off or down and
  never change the mode. A system suspend restores the mode with a full mode
  set. The pixel clock is the same at every record, so power should be too.
- *Back to the menu.* RetroArch restores the CRTC it found, also on the quick
  way out (bird-leave.patch). If it dies, the kernel restores mode 0 when the
  last user of the display closes.
- *Start and launch.* Nothing runs at start but a longer panel file. A matched
  game asks for the connector list once more.

**Against other systems.** [BaseOS](https://github.com/pvaibhav/BaseOS/blob/main/docs/14-panel-refresh-rate.md)
loads a module that writes the H700's registers from outside the display
driver: more vertical lines plus the video PLL's fraction, horizontal totals
untouched, synced to the scan line with interrupts off, inside 48 to 60.5 Hz.
[Its NextUI](https://github.com/pvaibhav/NextUI) sets each core's rate, puts
60 Hz back at exit and after a crash, and sets it again after sleep. Their
live writes working on this chip are good evidence for ours; unlike them we
also change the horizontal total, which only a look can clear. Taken from
them: the write can't be delayed by another task. Already covered: restore on
exit and crash, HDMI, sleep, sound. Not taken: registers written behind the
display driver, and the PLL fraction, since porches already land within 50 ppm.

**What a person must check, with `panel_rates=1`, per panel version:**
the mode list shows the extra 720 × 480 modes; launch and return time against
`panel_rates=0` (`bird-bench.py`), which decides whether any record ships
(steps in [checks B5 and B5d](HANDHELD_CHECKS.md));
`drm.debug=0x02` shows "Retiming to" and no CRTC disable when a matched game starts
and ends; the panel never goes dark; the pixel clock, worked out
from the measured refresh and the totals, stays 26 MHz (52 for a doubled record) (our kernel has no debugfs
for `clk_summary`); no torn or rolled frame at the switch, and no tearing,
rolling, colour shift or edge artefacts after it; vblank intervals steady over
ten minutes; the 50 Hz records light at all; the menu back at 60 Hz every
time, also after the exit chord, a killed RetroArch and standby; sound with no
crackle; battery draw against today.

## Who requests the switch?

- **RetroArch KMS/GBM.** The [pinned context][ra-select] falls back to
  connector mode 0 if both dimensions reaching it are zero or the
  session isn't fullscreen. In the explicit/fullscreen mode branch it
  matches dimensions then minimizes distance to `video_refresh_rate`,
  with a multiplier for black-frame insertion. This is not automatic
  content-matching from the panel list. The [native launch validation][ra-config]
  expects automatic dimensions in the normal config. Record the dimensions
  actually passed to the context and the selected connector clock; don't
  assume the config always reaches one branch. [Vendor 0004][ra-vendor]
  can also issue an early legacy modeset from an existing
  `/var/run/drmMode` index, but it doesn't remove the context's later
  selection and CRTC programming. [apps.sh][ra-patches] applies it,
  adjusting the context's logging anchor to the pinned tree.
- **bird-kiosk.** [On output creation][kiosk] the compositor admits its
  named internal output and commits its preferred mode through wlroots.
  The output-state request callback commits a supplied output state;
  the normal [frame callback][k-frame] commits scene buffers, not a
  content refresh policy. Adding a second advertised mode therefore
  doesn't select 120 Hz. A future shared policy would need explicit
  output selection and safe restore, not a per-port SDL hint.
- **Full modeset, not a page flip.** The [DRM atomic helper][atomic]
  marks an unequal mode as changed; [mode comparison][mode] includes
  the clock and timings even if the active size is unchanged.
  The [sun4i CRTC hooks][crtc] disable/enable the output and program
  the engine/TCON; the [RGB encoder hooks][rgb-enable] can
  disable/unprepare and prepare/enable the panel. RetroArch's
  [switch branch][ra-flip] uses `drmModeSetCrtc` before its ordinary
  `drmModePageFlip`. A transition can visibly blank or retrain the
  panel; there is no seamless refresh switch guarantee here.

## Needs Mac: physical screen gate

On a recoverable, owner-approved trial, log the live DT compatible,
advertised and active mode, actual PLL/TCON rate and vblank intervals.
Start and end at verified 26 MHz/60 Hz. Test the already described
52 MHz mode only on the matching panel first, not as an index or
global default. Capture repeated 60→120→60, warm and cold launch,
menu/RetroArch/kiosk handoff, failed commit and recovery, lid suspend
and wake. A separate observer should check blank duration, flicker,
line artifacts, colors, orientation, dropped or repeated frames and
input responsiveness. Use a moving numbered pattern and an optical
capture to distinguish 120 distinct scans from duplicated 60 Hz
content; measure p95/p99 response and frame cadence under matched
clocks/audio load. Reject added stalls, A/V drift, HDMI interference,
unstable resume or failure to restore 60 Hz. Only then consider new
59.73/50 Hz timing records. No timing change is proposed for v2 first.

[v1]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/devices/H700/linux/dts/allwinner/sun50i-h700-anbernic-rg34xx-sp.dts#L7-L17
[v2]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/devices/H700/linux/dts/allwinner/sun50i-h700-anbernic-rg34xx-sp-v2-panel.dts#L7-L17
[panel-driver]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/devices/H700/patches/linux/0110-v2_20250226_kikuchan98_drm_panel_add_generic_mipi_panel_driver.patch
[build]: ../tools/system/kernel.sh#L125-L158
[fw1]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/linux-firmware/kernel-firmware/extra-firmware/panels/anbernic,rg34xx-sp-panel.panel
[fw2]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/linux-firmware/kernel-firmware/extra-firmware/panels/anbernic,rg34xx-sp-v2-panel.panel
[h700-display]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/devices/H700/patches/linux/0002-rg35xx-enable-HDMI-LCD.patch
[connector]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/devices/H700/patches/linux/0155-sun4i-set-rgb-connector-as-DSI.patch
[crtc]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/gpu/drm/sun4i/sun4i_crtc.c?h=v7.0.11#n108
[rgb]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/gpu/drm/sun4i/sun4i_rgb.c?h=v7.0.11#n62
[rgb-set]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/gpu/drm/sun4i/sun4i_tcon.c?h=v7.0.11#n505
[rgb-enable]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/gpu/drm/sun4i/sun4i_rgb.c?h=v7.0.11#n159
[dclk]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/gpu/drm/sun4i/sun4i_tcon_dclk.c?h=v7.0.11#n70
[ccu]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/clk/sunxi-ng/ccu-sun50i-h616.c?h=v7.0.11#n135
[nm]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/clk/sunxi-ng/ccu_nm.c?h=v7.0.11#n119
[ccmp]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/clk/sunxi-ng/ccu_common.c?h=v7.0.11#n42
[bp]: ../tools/system/h700-pll.patch
[ra-select]: https://github.com/libretro/RetroArch/blob/bdba046fa6766380bc2457532f38e589df769aaf/gfx/drivers_context/drm_ctx.c#L840-L955
[ra-flip]: https://github.com/libretro/RetroArch/blob/bdba046fa6766380bc2457532f38e589df769aaf/gfx/drivers_context/drm_ctx.c#L565-L583
[ra-config]: ../tools/system/bird-run.h#L405-L426
[ra-patches]: ../tools/system/apps.sh#L93-L105
[ra-vendor]: https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/emulators/libretro/retroarch/patches/0004-drm-resolution.patch#L9-L23
[kiosk]: ../kernel/rocknix/stock-root/bird-kiosk.c#L192-L241
[k-frame]: ../kernel/rocknix/stock-root/bird-kiosk.c#L179-L189
[atomic]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/gpu/drm/drm_atomic_helper.c?h=v7.0.11#n663
[mode]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/gpu/drm/drm_modes.c?h=v7.0.11
