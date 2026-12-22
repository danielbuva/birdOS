# Inherited patch decisions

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
