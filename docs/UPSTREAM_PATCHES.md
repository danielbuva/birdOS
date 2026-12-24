# Inherited patch decisions

Newer fixes elsewhere that birdOS lacks: [UPSTREAM_FIXES](UPSTREAM_FIXES.md).

**Analysis**, exact source `13c42c0`, pinned ROCKNIX distribution
`3e4ee5852e6ca5ea73a38369d2639fad2262648b`. The existing local
archive matched its locked SHA-256. This first slice is not an
exhaustive applied-patch inventory or a resolved target build.
No patch removed; preserve accessibility, accessory, alternative
menu and fallback functionality unless target evidence supports a
change. See also [the native RetroArch review](../tools/retroarch/README.md).

| Applied vendor patch (RetroArch) | Actual purpose | Current decision |
| --- | --- | --- |
| 0001 menu scaling | GLUI/Ozone sizing, Ozone widget scaling | Retain pending accessible alternative-menu checks; managed RGUI is not proof those paths are unreachable. |
| 0003 OGA mode fallback | Fallback when display mode lacks preference | Needs resolved flags for both routes; candidate leave only if OGA is absent. |
| 0004 DRM mode selection (recipe context adjustment) | Optional direct mode selection | Keep pending external/display-mode owner decision. |
| 0006 Lakka brightness handling | Prevent reset/hook in that frontend | Candidate leave if Lakka is proven absent; birdOS owns brightness. |
| 0009 Vulkan background | Solid checkerboard change | Candidate leave if both resolved routes disable Vulkan; current configure does. |

The source recipe applies the archived numbered series in order
([apps.sh](../tools/system/apps.sh)); this table is a read-only slice,
not proof of compile reachability or measured runtime/size cost.

**Local SDK changes, not inherited ROCKNIX patches:** compose applies
the Mesa lazy GLSL builtin change and SDL2 mapping index/Wayland
recreation guard to both ABIs; optional SDL gamepad FD wait is arm64
only. Buildroot changes move wlroots 0.18.2 to 0.19.3 and protocols
1.39 to 1.41, select SDL Pulse/Wayland/HIDAPI/virtual-joystick and
libusb/xkbcommon. Keep the actual kiosk Wayland/Xwayland and direct
DRM routes. Old Mesa and SDL timing results are in MESA and
BOOT_TO_GAME_HANDOFF; current canonical size/relocation and cold vs
cache-hit results remain unmeasured. Preserve SDL GUID ordering,
fallback, controller hotplug, sensors and timed effects. Only a
matched feature/latency/compatibility check can justify a removal.
Kiosk scanout is an opt-in trial, not a default inherited patch.

## Audio and media slice

**Analysis** at `171d94f8`. Pinned ROCKNIX archive verified; exact
Buildroot 2025.02.20 upstream tree commit
[2f9129e](https://github.com/buildroot/buildroot/tree/2f9129e7909bff6d78ae8cfda3d0e73503dfcac6)
and relevant patch text verified, not the complete Buildroot archive
in this run. Inherited Buildroot package patches are distinct from
the local birdOS changes.

| Inherited package patches | Source function | Decision |
| --- | --- | --- |
| FFmpeg 6.1.5 0001/0003/0005 | x86 swscale guard, auxv/MIPS configure, Raspberry Pi MMAL build | Architecture-specific or compile-only on H700; keep upstream patch series for easy rebases, no ARM runtime benefit proven. |
| FFmpeg 0002/0007 | VAAPI H.264 robustness, DRM interop buffer type | Check resolved VAAPI configuration before leave; not inferred from defconfig. |
| FFmpeg 0006 | Endian-specific PCM DVD/Blu-ray pointer correction | Keep source compatibility; no measured H700 cost. |
| PulseAudio 17.0 0001 | C11 static assert for uClibc | Both current ABIs glibc; compile compatibility, not runtime work. |
| ALSA-lib 1.2.13 0001/0002; ALSA-utils 1.2.13 0001 | noMMU guard, sequencer rawmidi dependency, conditional info helpers | Keep MIDI/peripheral and optional ALSA feature correctness; no measured gain from removing patch text. |

No inherited patch files in the exact PipeWire/WirePlumber/libass
package directories. The local buildroot change chooses OpenSSL
over GnuTLS if both are selected and disables XML2 for FFmpeg;
preserve network/media coverage before further specialization.
The local MPV patch preserves playback positions; Lua 5.1/5.4
headers remain separate. The frontend's lazy media-library load
and PipeWire connection/buffer work are local, not inherited.
Inactive V4L2 and plane-color patches remain experiments.

Inherited configs are not source patches: MPV input bindings and
legacy PipeWire Pulse unit/config files still have fallback or
user paths to consider. Current one-process audio owner and
selected WirePlumber fragments deliberately preserve Bluetooth
routing and headset volume, while excluding unrelated portal,
camera and reserve services. Candidate retirement only after
owner tests show no fallback or accessibility/peripheral consumer.
No patch or config removal, resolved-target size or runtime result.

## Standalone provider slice (task 73)

**Analysis** at `083523d`: three exact pinned ROCKNIX patch blobs at
`3e4ee5852e6ca5ea73a38369d2639fad2262648b`, reviewed against the current
[provider recipe](../tools/system/providers.sh) and
[installation recipe](../tools/system/install-providers.sh).
This is a partial provider inventory, not a new compiled target result.

| Patch | Purpose and selected consumer | Decision |
| --- | --- | --- |
| `oga_controls/patches/000-fix-libevdev.patch` (`d719f6ac`) | Header include spelling compatible with pkg-config libevdev; OGA controls is an installed optional-port controller helper. | Retain compile compatibility; include spelling is not a measured runtime cost. |
| `openbor/patches/openbor-02-addplatform.patch` (`50473bdf`) | GNU/Linux make targets, including the actual AArch64 build branch and SDL, graphics, threads, audio/video libraries. The recipe selects `BUILD_LINUX_aarch64=1`. | Retain the necessary target build contract and gameplay/media functionality; the x86-64 make branch is not selected, so dropping it has no demonstrated ARM runtime gain. |
| `ppsspp-sa/patches/001-do-not-mute.patch` (`6ec129a0`) | `Core/Config.cpp` removes the post-load assignment that mutes secondary PPSSPP instances. The managed native route directly launches PPSSPPSDL. | Retain volume and routing semantics pending ordinary relaunch and non-primary-instance checks if supported. No measured frame/start latency or memory gain. |
| `ppsspp-sa/patches/002-fullscreen-drm.patch` (`d194f6bc`) | SDL fullscreen selection and low-resolution/FBDEV behavior, with a frontend fullscreen-control change; the selected recipe enables FBDEV, GLES2 and Wayland WSI. | Keep until native and compatibility display ownership, external-display behavior, first picture and restore are matched. Kiosk geometry may supersede some behavior, but that has not been proved. |
| `ppsspp-sa/patches/003-disable-mouse.patch` (`688772ef`) | `SDL/SDLMain.cpp` event processing and startup force the SDL cursor hidden; mouse events are not disabled. The selected PPSSPPSDL path uses SDL/GLES/Wayland. | Keep pending owner review of USB/Bluetooth pointers, accessible navigation, HDMI, and focus/fullscreen. Cursor visibility is UI policy, not a demonstrated latency gain. |
| `ppsspp-sa/patches/004-set-paths.patch` (`57a7b816`) | `Core/Config.cpp`, `Core/Util/PathUtil.cpp`, SDL joystick and UI startup, and `SaveState.cpp` set persistent config, save/state and screenshot paths, assets and controller mapping. `install-providers.sh` seeds those paths and the local `ppsspp.patch` adds the path-keyed `bird/` slot namespace under the state root. | Retain data ownership and controller mapping; no path retirement without migration, custom settings and exact save/slot preservation. The local patch depends on this context. |
| `ppsspp-sa/patches/005-hide-unsupported-ui-items.patch` (`3eda2c87`) | PPSSPP main and credits screens omit web/Gold and some game/homebrew help links while retaining main browser tabs, settings and About. The managed content route passes `--pause-menu-exit`, but the provider's UI remains. | Retain pending owner review of accessible help, links and author credits. Only those menu widgets are candidates for a UI-specific reduction; no normal-game cost measured. |

**Additional analysis at `53ef8d3`**: the additional four PPSSPP rows above were read from the
same locked vendor archive (`2f91938c…`), all selected by the top-level
wildcard in `providers.sh:77–83`; the SM8250 subdirectory is not selected.
No removed patch, default changes, cost measurement or new hardware
result. The five selected top-level PPSSPP patches now have decisions;
other provider patch owners still need review.

### Selected core build patches (task 73, analysis)

Same verified vendor archive; the generic and AArch64 patch globs in
`tools/system/cores.sh:39–50` select these two additional patches.

| Patch | Purpose and selected consumer | Decision |
| --- | --- | --- |
| `flycast2021-lr/patches/01-fix-gcc14.patch` (`c8a480c2`) | Unconditional `unistd.h` includes in bundled `core/deps/libzip/{mkstemp.c,zip_close.c}` provide Linux POSIX file-operation declarations. Selected Flycast 2021 `603814c9`. | Retain compile compatibility and archive support. Includes alone do not demonstrate runtime cost. |
| `handy-lr/patches/aarch64/handy-01-add-emuelec.patch` (`da4d9e8a`) | Makefile's EmuELEC platform selects AArch64 rather than ARM32 hard-float flags and retains NEON. The selected Handy `fca23920` build uses AArch64 and `platform=emuelec`, serving optional Lynx. | Retain the selected build contract. Any tuning requires resolved flags and ordinary authored gameplay, sound, saves and controller parity. No measured cost. |
| `mupen64plus-nx-lr/patches/000-platform.patch` (`3f63effe`) | Adds the selected H700 platform by substituting `@DEVICE@` in the Makefile, with AArch64 dynarec and ELF64 assembly. `cores.sh` selects `platform=H700`, GLES3 and libGLESv2 for pinned Mupen64Plus-Next `7c7f1106`. | Retain the active N64 ARM64/GLES contract; a different compiler or renderer path needs matched picture, sound, state and input checks. No measured cost. |
| `pcsx_rearmed-lr/patches/aarch64/pcsx_rearmed-add_platform.patch` (`2ba07c5e`) | Adds H700 AArch64 ari64, NEON GPU, PIC shared core and vectorization for selected pin `228c14e1`. ARM32 same-name patch is outside the selected wildcard. | Retain chosen PlayStation ABI/GPU/dynarec and peripheral/save behavior; no size or runtime gain shown. |
| `yabasanshiro-lr/patches/aarch64/01-optimization.patch` (`e79140fa`) | Makefile rockpro64 branch uses AARCH64 and ARM64 DRC, retaining GLES and omitting hardcoded legacy ARM32/other-SoC flags. Pinned `39535a6a`; the selected A53 recipe invokes `platform=rockpro64 FORCE_GLES=1 HAVE_NEON=0`. | Retain active Saturn build compatibility and renderer/sound/state semantics; inspect resolved flags before tuning and require an ordinary matched replay. No measured gain. |

No build or default changes in this slice.

## ROCKNIX incremental review (task 74)

**Analysis**, birdOS `8dc13a7`, latest observed upstream endpoint
[751cd67e](https://github.com/ROCKNIX/distribution/commit/751cd67e2cdee0979e3e1153ab513c8cd6115990),
2026-12-22 12:12 UTC. The
[delta from prior reviewed b6415cc4](https://github.com/ROCKNIX/distribution/compare/b6415cc4e154c04edb6b72f16dafe8576adc4730...751cd67e2cdee0979e3e1153ab513c8cd6115990)
reports nine commits ahead and 136 changed paths. No H700 kernel,
display, power, USB or firmware paths changed in this delta. Azahar
(131 paths), EmulationStation config and an RK3566 RG DS sensor
mapping are not our selected device/routes.

The shared optional compatibility overlap is Box64/Box86/Wine:
upstream Box64 e9f186d7, Box86 bb716a2a and Wine 12.0-rc2,
with added Box64 tuning for other SoCs. Our independent pinned
Box64 7eeb5016 and Box86 0579f8b9 use explicit Cortex-A53 flags;
Wine is not selected. **Retain** until matched optional port
correctness, startup, size, source and license review identifies a
benefit. Do not transfer non-H700 hardware tuning. This is the
bounded new delta only, not exhaustive review of the thousands of
commits since the pinned ancestor or proof of current branch HEAD.
No source downloads, builds or defaults changed.

## H700 kernel vendor slice, from actual default build inputs

**Analysis** at `20448d3`, default rootless kernel build
`e10b1b5`. Relevant vendor archive member hashes match the build's
23 ordered vendor patch records; resolved kernel config and both
built SP DTBs were inspected. No individual patch cost or
indispensability follows from enabled capability alone.

| Vendor patch subjects | Actual selected route | Decision |
| --- | --- | --- |
| 0002 HDMI/LCD, 0003 TCON, 0155 RGB connector label | H616 DE33 display, HDMI/TCON and userspace connector ABI | Retain display and external HDMI compatibility. |
| 0008 PWM controller, 0009 H616 node, 0010 PWM-backlight | PWM controller and backlight built in, both DTBs enabled | Retain brightness, low-light and PWM capabilities. |
| 0110 generic MIPI panel, 0111 family DTS transition | Generic MIPI driver and distinct panel compatibles in both SP variants | Keep both panel variants and sequencing. |
| 0007 GPU OPP, 0200 CPU OPP | GPU OPP selected and PM/DEVFREQ enabled | Retain until owner checks actual board bin/thermal, matched latency and battery; no voltage/range change. |
| 0140 joypad, 0150 force feedback | Both DTBs select H700 Gamepad and PWM rumble | Retain controller/accessibility/feedback capability. |
| 0152 OTG wiring, 0040 MUSB compatibility | Both DTBs OTG with dual-role/gadget support | Keep host, accessory, offline and recovery routes; MUSB compatibility needs matched owner hardware review. |
| 0153 alias/pins/labels, 0901 LED metadata | UART5 currently disabled, GPIO status LED present/red | First is a review candidate only after exact recipe-without-patch DTB diff and overlay/consumer checks; keep accurate status feedback. |

Family DTS patches can be superseded by later copied DTS or overlays;
actual selected capability is not proof every original patch is
indispensable. No removal, cost measurement or handheld result.

## Remaining default kernel vendor subjects

**Analysis** at `47e6b45`: the seven remaining records in the same
`e10b1b5` default build's 23-entry applied patch list matched the
pinned archive byte-for-byte. Read those vendor changes and the existing
resolved config/DTBs; no new build or measured cost. Individual patch
necessity remains unproved even where the resulting capability is used.

| Vendor patch | Actual source and consumer | Decision |
| --- | --- | --- |
| Mainline 0005 RTL8733BU | Adds a Realtek USB Bluetooth controller record and firmware metadata in shared btrtl/btusb sources. Resolved `BT_HCIBTUSB=n`, `BT_RTL=m`, UART RTL support selected. | Keep shared UART Bluetooth, controller/accessibility and future accessory policy. Review USB-only portions against all supported configurations before considering retirement; no claim of UART cost or missing current hardware. |
| H700 0124 battery name | Renames two AXP battery supply descriptors to `battery`. `BATTERY_AXP20X=y`; launcher and slot launcher explicitly read `/sys/class/power_supply/battery`, as does the trial reader. | Retain the userspace name contract and all battery/charge detection and recovery behavior. |
| H700 0126 additional hardware | Family DTS storage aliases, supplies, card-detect and H-board USB supplies. Both SP DTBs retain alias order TF1 / secondary card / SDIO and all three MMC controllers enabled. The boot wait, device contract, card mode and rescue refer to `mmcblk0`. | Retain storage identity, live detect and regulator wiring; H-only USB parts require exact include/overlay coverage before leave. Don't equate controller number to Linux device number or alter power configuration. |
| H700 0127 MMC1 | Moves the non-removable SDIO supply/bus definition into the family base and retains power in suspend. The SP DTBs contain enabled non-removable MMC at 4021000 with `keep-power-in-suspend`. | Retain Wi-Fi/SDIO and suspend/resume functionality; distinguish non-removable radio from both card slots. |
| H700 0144 H-board joypad | Adds `amux-count=4` only in the RG35XX-H DTS. The copied RG34XX-SP v1/v2 DTSs independently declare four channels and inherit RG35XX-SP → Plus → 2024, not RG35XX-H. | Candidate leave for this exact SP-only target after single-patch-exclusion DTB/config checks; retain native pad, ADC and accessibility paths, not a reason to change control routing. |
| H700 0154 DT identity | Adds family `rocknix-dt-id` strings. The copied SP v1/v2 DTSs set their own distinct IDs; both final DTBs preserve them. No direct tracked userspace reference outside source-review records was found. | Preserve the identification ABI and external/PortMaster compatibility until owner checks consumers; the original family edit may be redundant after DTS copy, not established by source alone. |
| H700 0204 HDMI sound | Adds legacy H616 audio-hub and HDMI machine DTS nodes, some enabled in both SP trees. Exact base Linux sound source has no matching legacy `sunxi-snd-plat-ahub` / `sunxi-snd-mach` driver found; resolved `SND_SUN4I_I2S` and `SND_SOC_HDMI_CODEC` are built in. `bird-audio.c` explicitly follows HDMI connection/output selection. | Owner review legacy node binding separately from actual HDMI/codec/I2S support. Retain speaker/headphone, HDMI hotplug/audio, USB and accessibility audio; require device and route evidence before any legacy-node retirement. |

The two copied SP DTSs set their own model-specific properties; they
also inherit upstream family fields. No selected patch was removed.
