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

## 59.7275 Hz for GB, GBC and GBA (integrated development build, host only)

**Integrated development build since 2026-12-22, host-tested only; no unit has
shown it.** The record below is in both built panel descriptions and RetroArch
takes it for games that run at 59.7275 Hz (see *How birdOS switches*).
dani, 2026-12-22:
the panel is a nominal 60 Hz panel; the question is whether it can run at
the GBA's 59.7275 Hz (16,777,216 / 280,896) for even frame pacing.
[panel-timing.py](../tools/system/panel-timing.py) decodes the panel records,
models the 7.0.11 dot-clock walk above (first exact divider, else the nearest
rate below, which is what the kernel picks for the 59.73 and 50 Hz examples:
25.882352 and 21.662337 MHz, not the table's), and searches records that
only lengthen the front porches. [test-panel-timing.py](../kernel/rocknix/tests/test-panel-timing.py)
pins the result and reproduces both advertised modes (78 MHz / 3, 156 MHz / 3).

| Record | Clock | Totals | Refresh | Off by | Clock source |
| --- | ---: | --- | ---: | ---: | --- |
| Today, preferred | 26,000 kHz | 813 × 533 | 60.000600 Hz | +4,572 ppm | pll-video0 78 MHz / 3 |
| **Proposed** | **26,200 kHz** | **823 × 533** | **59.727488 Hz** | **−0.2 ppm** | pll-video0 393 MHz / 15 (24 MHz × 131 / 2 = 1,572 MHz) |
| Fallback | 26,400 kHz | 814 × 543 | 59.728237 Hz | +12 ppm | pll-video0 132 MHz / 5 (528 MHz) |

The proposed record is H **720/57/4/42**, V **480/33/4/16**, flags 0x0a: ten
more clocks of horizontal front porch, same syncs and back porches, so the
picture keeps its place. At −0.2 ppm the panel drifts one frame against the
GBA every 21 hours; today's 60 Hz mode drifts one every 3.7 s. The clock is
0.8% above today's and inside what other systems already drive on this
panel: the stock timing BaseOS models is 820 × 536 at 26.18 MHz
(59.569 Hz), and BaseOS's own 59.7275 Hz setting runs 26.25 MHz using the
PLL's fractional mode. Mainline doesn't model that mode for the video PLLs
(`pll_video0_clk` has no SDM), so here only integer N, M and dividers exist,
and the line length is the free variable instead of the PLL fraction. The
PLL runs much higher than for 60 Hz (1,572 vs 312 MHz, both inside the
288–2,400 MHz the clock driver allows), so every switch relocks it. The
fallback keeps it at 528 MHz if that misbehaves, or if G5 shows the faster
PLL costs battery (unmeasured). HDMI shares pll-video0, so
the TV tree (board task 45) must not use this mode while HDMI is on.

**How birdOS switches.** [kernel.sh](../tools/system/kernel.sh) runs
`panel-timing.py trial` on both pinned panel descriptions and pins the result:
the 26.2 MHz record goes after the others, never preferred, so mode 0 stays
60.0006 Hz for the launcher (fbdev), bird-kiosk and every other game.
[bird-refresh.patch](../tools/system/bird-refresh.patch) changes one branch of
RetroArch's KMS context: with birdOS's automatic size (`video_fullscreen_x/y = 0`,
which [bird-run.h][ra-config] requires) it used to take mode 0. Now it takes a
copy of mode 0 (same size and flags, refresh within 1%) when that copy is within
500 ppm of the core's own frame rate and nearer than mode 0. No launch file,
route, setting or per-core file changes, and nothing runs for other games
beyond a loop over two or three modes.

- **Which games:** mGBA (GBA, 16,777,216 / 280,896) and Gambatte (GB and GBC,
  4,194,304 / 70,224) both report exactly 59.7275 Hz, so all three systems
  get it. NES, Mega Drive, PC Engine (1,647 ppm away), 50 Hz and anything
  at 120 Hz keep mode 0. [test-bird-refresh.py](../kernel/rocknix/tests/test-bird-refresh.py)
  builds the patched function and checks these cases.
- **What it changes:** RetroArch already syncs these games to the panel by
  speeding them up to 60.0006 Hz and stretching sound to match
  (`audio_max_timing_skew` 0.05 in the seed, `retroarch.c:1365–1395`), so today
  they run and sound 0.46% fast rather than dropping frames. At 59.727488 Hz they run at their
  own speed and pitch, with 0.2 ppm left for sound rate control. The patch sets
  `video_refresh_rate` to the lit mode so sound sync follows it, quietly (no
  on-screen notice; `config_save_on_exit` stays off).
- **Back to 60 Hz:** on exit RetroArch puts back the CRTC it found
  (`drm_restore_crtc`, the launcher's page at mode 0). If RetroArch dies without
  that, the kernel's fbdev client restores its own mode when the last DRM master
  closes. Both switches are full modesets (relock, panel off and on).
- **Guards:** black frame insertion, an explicit size or custom timing, a panel
  without the record and a second connector that isn't reported disconnected
  (the HDMI tree with a TV, which can share pll-video0) all keep mode 0.
- **Undo:** remove the loop and hash check from kernel.sh. The patch alone is
  inert without the record.

**What a person must check, per panel version** (both descriptions carry the
same 26 MHz record; v2 is a different controller and must be tried on its
own): the mode list shows the third mode; a GBA launch reports 59.7275 Hz and
the clock reads 26.2 MHz with pll-video0 at 393 MHz (debugfs
`clk/clk_summary`, where mounted); no tearing, rolling, colour shift or
artefacts along the right edge; vblank intervals of 16.743 ms with no repeats over ten minutes of a
moving test pattern; the blank on entry and exit, and that the menu returns at
60 Hz every time, including after suspend and a failed commit. If the panel
rejects the longer line, try the fallback record.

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
