# Fixed RG34XX-SP experience

Development units A, B and C all report 2048 MiB. USB slots are 1 for A,
2 for B and 0 for C. B and C use layout A with DATA on p2. Shipping units
with less, and different, RAM [exist](docs/BOOT_CONTRACT.md#ram-types-in-shipping-units-public-sources). Do not infer RAM geometry from
that sample. Detect it on every start.

This document records the RG34XX-SP hardware and behavior contract.
See `bird-device-contract.tsv` for machine-readable facts, [ACTIVE_PATH.md](ACTIVE_PATH.md)
for the accepted binding and [the dev plan](DEV_PLAN.md#feature-policy) for
the distinction between fixed requirements and optional user choices.

## Fixed hardware

- Device: Anbernic RG34XX-SP only (`rg34xx-sp`).
- SoC: Allwinner H700, AArch64 Cortex-A53.
- Internal display: 720x480, landscape, 3:2.
- Input: built-in left and right analog sticks, D-pad, A/B/X/Y, shoulders,
  triggers, Start/Select/Menu, L3/R3 and lid switch. Both sticks and all four axes
  (`ABS_X`, `ABS_Y`, `ABS_RX`, `ABS_RY`) are required hardware; their ADC
  sampling must not be removed as presumed-unused polling.
  The primary launcher device is the exact `H700 Gamepad` identity
  `0019:484b:14df:0100` with its complete generated event, key, absolute-axis
  and force-feedback closure. Retained hardware captures establish the full
  force-feedback bitmap as `107030000 0`.
- Primary storage: the OS card's content partition, retained by the early
  launcher at `/storage/bird-data`. The active catalog and providers use
  `/storage/roms` and `/storage/media` directly; mutable Bird state lives under
  `/storage/bird-data/Bird`. No active launcher-time path translation remains.
- Keep the existing partition layout and recovery paths. Use the
  [deployment workflow](DEV_WORKFLOW.md) for release retention.
- Offline boot uses the panel and built-in controls. Check optional
  accessory paths separately before removing dependencies.
- Preserve HDMI and Bluetooth use cases. HDMI is a configurator choice
  with validation pending. An offline boot alone cannot establish disuse.
- CPU core count and governor, GPU governor and bounded H700 overclock, and CPU
  turbo are retained adjustable RG34XX-SP capabilities. Their implementation
  may use fixed board paths and verified limits, but later optimization must
  not collapse them into one immutable performance mode.
- The built-in PWM vibrator is retained hardware. Rumble may be enabled or
  disabled by policy and remains available to compatible content; removing
  generic device discovery is not permission to remove force feedback.

## Fixed behavior

Protect responsiveness through the entire transition, including regaining
input on return. Defer unrelated cleanup. Measure the launch benefit,
memory and idle energy of warm services before changing their lifetime.

- Launcher language: English is built in. Any other language is one optional
  file on the card ([LANGUAGES](docs/LANGUAGES.md)).
- Startup destination: the custom launcher's main menu.
- Network: completely off at boot; loaded only for the explicit PortMaster
  network task.
- Game discovery: a generated cache, never a boot-time directory scan.
- Storage readiness: the cached collection remains browsable while storage is
  made ready asynchronously; launching is gated on the selected ROM path.
- Diagnostics: no probe gates the first usable frame. Ordinary boots retain
  exact readiness, supervisor, content, emergency and shutdown records but do
  not run the broad post-autostart probe set. A full snapshot is explicitly
  armed by persistent marker
  `/storage/bird-data/Bird/boot-diagnostics.request`,
  publishes under its own boot ID and refreshes
  `stock-root-boot-state-latest.log`; remove the marker to disarm subsequent
  captures.
- Upstream source: board patches, profiles and compatibility scripts come from
  the pinned ROCKNIX 20260701 source. See [ROCKNIX_AUDIT](ROCKNIX_AUDIT.md).
- Boot failure policy: retain no alternate kernel, selector, UI, retry counter,
  or automatic supervisor restart. Verification failures persist a reason and
  stop with the selected release unchanged. Return the card to the host, then
  repair or redeploy from verified canonical bytes. B on the main menu refreshes
  birdOS in-process and never chooses or modifies a boot selector.

## Launcher menu

The permanent fixed shell starts with nine roots, in this order: Play, Listen,
Read, Watch, Create, Tools, Recent, Settings, Quit. [MENU](docs/MENU.md) owns
the whole tree, its settings and the home tiles a person can change.

It embeds only its English bitmap glyphs, draws directly to the Linux
framebuffer, reads evdev directly, and remains the permanent shell. B from Home
returns to the first row and is not a UI route into the boot fallback.

Play contains Systems, Ports and Favorites. Systems opens the
embedded game catalog. It is browsable before ROM
storage mounts; storage readiness and individual ROM availability remain
separate.

**Input Tester** is under Settings > Hardware. It is a direct,
event-driven visual check of all 17 gamepad controls, both analog sticks,
L3/R3, volume, power and vibration. It remains idle without a frame loop; Menu
gives a short rumble test and holding B exits. The first 400 ms are drained but
not counted, and holding L1+R1 for one second clears the session and repeats
that guard. Its 29/29 RG34XX-SP gate passed.
Quit contains Sleep, Restart and
Shutdown. These remain explicit launcher handoffs rather than direct power or
process-management syscalls from the UI.

Favorites is an exact-path cache, not a scan. Y adds or removes the selected
title, album, system, app or page, an atomic text file persists the selection across boots and catalog
reordering, and the cache is loaded only after ROM storage becomes ready.

Menu opens the [quick panel](docs/MENU.md#the-quick-panel) from any page (build 21 and later; in build 20 it
opens [Recent](docs/RECENT_GAMES.md)). Menu with a volume key stays the brightness chord.

Ready titles use their compiled launch mappings, including RetroArch cores,
standalone PPSSPP, DraStic, OpenBOR and Port scripts. The custom launcher
releases display and input ownership while content runs, then returns to the
exact previous view and row. No automatic core discovery is part of this
device.

Listen, Read and Watch open their own compiled category/file catalogs.
Listen and Watch use the firmware-native MPV bridge; Read opens the exact
selected book or comic (EPUB, PDF, FB2, MOBI, CBZ, CBR, CBT) through the installed KOReader PortMaster application.
None of these views scans storage at boot.

The fixed MPV control contract follows the documented regular and one-handed
RG34XX-SP layout without SDL aliases:

| Control | Regular action | While L1 or R1 is held |
| --- | --- | --- |
| A | Pause/play | Seek forward 5 seconds |
| B | Advance one frame and remain paused | Seek backward 60 seconds |
| X | Cycle audio language/off | Seek forward 60 seconds |
| Y | Playback time/details | Seek backward 5 seconds |
| D-pad left/right | Seek backward/forward 5 seconds | Pause/playback details |
| D-pad down/up | Seek backward/forward 60 seconds | Frame step/cycle audio |
| L1/R1 | Tap for player volume -/+2; hold for one-handed mode | Modifier |
| L2/R2 | Previous/next chapter | Previous/next playlist item |
| Select | Cycle subtitles | Cycle audio track |
| Start | Toggle subtitles | Toggle subtitles |
| Select+Start | Exit through Bird's global content contract | Same |

Dedicated volume keys change system volume, and Menu+volume changes display
brightness. Bird adds two non-overlapping picture-control chords: Menu+D-pad
left/right changes contrast by -/+1, and Menu+D-pad down/up changes saturation
by -/+1. Menu+L1/R1 changes MPV's player-local video brightness by -/+1
without changing display backlight or system volume. These extensions are not
represented as historical muOS controls.

PortMaster is an explicit network boundary: its selected session may acquire
Wi-Fi, resolver and time services, then release them before returning. Saved
network configuration is used only by that direct scoped session; network setup
never enters offline boot. The currently accepted provider is the official
`2026.07.28-1212` managed inventory. Python caches found on the games partition
are never trusted as provider code: every Port and KOReader execution uses a
fresh tmpfs `PYTHONPYCACHEPREFIX` and disables bytecode writes. PortMaster
itself keeps its compiled files in `/storage/.cache/portmaster-pycache`, on the
system's own partition, and starts them afresh after a power cut. A card with none
takes the ones the system carries, where they match its source
(`tools/system/portmaster-usercustomize.py`). PortMaster's splash is left out: it
made PortMaster wait until it had gone. Shutdown
from the birdOS menu follows the normal [shutdown path](ACTIVE_PATH.md#boot-and-runtime-sequence).

PortMaster draws without waiting for Wi-Fi. When the card has its port lists, an
opening without Wi-Fi's answer shows them as they are and puts off PortMaster's
own hourly refresh and update question; Options > Update Ports and Update
PortMaster ask when the player wants. A download waits for Wi-Fi, and Select +
Start ends that wait. Leaving while Wi-Fi connects ends the whole attempt, so the
menu never waits for it
([the hook](tools/system/portmaster-sitecustomize.py)).
The port pictures (100 MB on a card's first opening online, then the parts that
changed) download behind PortMaster's screen and not before it. A port shows its
picture once it has arrived, an install holds the download back, and what has
arrived is kept when PortMaster is closed
([the hook](tools/system/portmaster-usercustomize.py)).

A port gets a mouse from gptokeyb or a plugged-in one (bird-kiosk, from build 28).
Nothing for it exists until such a device does. No cursor of our own is drawn:
only the game's picture, while the mouse moves, gone after 3 s of rest and with
the game. Known gap: a game that locks the mouse before the device has been
found, in about its first second, doesn't get the lock.

The active boot path has no animation or startup sound while earliest
interaction is being optimized. The fixed controls worker owns manual
brightness. Its stable low-end ticks are 5, 3 and 1 percent. The accepted
canonical release stores the rounded 10-percent cold-start level before
unblanking, with no timed strike or restore; RG34XX-SP testing showed the Bird
menu without a black interval or flash and was descriptively about 50--55 ms
earlier than the preceding cold-strike boots. Release
`v6.23-20260814-201218` passed the separate immutable physical gate. Lid/power
wake still briefly starts the panel at the measured
10-percent threshold, then restores the exact saved dim level. Suspend is the
retained H700 fake-suspend policy:
CPU0 remains online, CPU1--CPU3 park, real suspend is disabled and
only the controls worker owns the power key and lid switch. Missing application defaults are
recovered individually so they cannot reset this policy. A fixed post-recovery
verifier may reassert `off` and `AllowSuspend=no`; on an accepted ordinary boot
it performs read-only checks. A late generic brightness or suspend-policy reset
is not part of the contract. Final effects will be designed only after the
fixed init/kernel path is complete.

See the earlier device profile (`git show b9ba081:docs/history/DEVICE_PROFILE.md`) for
firmware trials and [current loader guidance](kernel/uboot-fast/README.md)
for measured hardware limits.

## Efficiency contract

Follow the [active priorities](DEV_PLAN.md#performance-priorities) across
all interactions. Evaluate latency, memory use, battery consumption and
storage use in that order. Preserve supported optional configurations.

## Further visual decisions

- Replacement artwork for the currently pinned static wallpaper.
- Whether any animation can justify a fixed framebuffer-write and battery
  budget without adding an ordinary idle wakeup.
- Animation motion and duration.
- Boot sound.
- Exact game-system grouping and emulator mappings after the real library is
  added.
