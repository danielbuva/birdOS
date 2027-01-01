# birdOS roadmap

[One source implementation](DEV_PLAN.md#the-vision) produces a separate
build for each handheld. Optimize latency first, then memory, battery and
storage. Keep controls, accuracy, saves, verification and recovery dependable.
An engineering build, a release available for download and a card already
in use have independent identities.

## Current implementation

- [RG34XX-SP and RG35XX SP](devices/README.md) share Linux and the
  application sources. Compile the panel, controls and display geometry
  into the programs that use them. Only the second RG35XX SP panel has
  the development configuration described here. The RG35XX H, CubeXX
  and RG28XX remain incomplete ports.
- [Boot](ACTIVE_PATH.md) starts the menu before all of Linux has arrived.
  A split kernel has a whole fallback in the same build.
  [Update recovery](docs/ONE_BUILD_UPDATE.md) can also return to the
  previous build. Those are separate ways back.
- [Menus](docs/FRONTENDS.md) share the catalogue, settings, game list
  and launch contract. [Apps](docs/APPS.md), [language packs](docs/LANGUAGES.md)
  and [configurator choices](docs/CHOICES.md) let owners select substantial
  capabilities while keeping accessories, offline use and accessibility viable.
- [Game startup](docs/GAME_LAUNCH.md) can reuse the active display.
  [Frame pacing](docs/FRAME_LATENCY.md) keeps fixed queues per core.
  Save formats and the [return to the menu](docs/RETURN_PATH.md) are
  part of the same lifecycle. Check [play, sound and input](docs/GAMING_STACK.md)
  together.

## Active engineering objectives

1. **Native startup and whole-system scheduling.** The native early entry
   runs today. The shell continuation is interim. The
   [native continuation](docs/NATIVE_EARLY_INIT.md) removed substantial
   userspace work in emulation and then met kernel code still in transit.
   Revisit kernel block order, storage, core utilization, driver deadlines,
   file preparation, launcher ownership and PID 1 together. Measure the
   first useful action as well as the readiness file. Preserve the script
   recovery path, protected initialization windows and every refusal test.
2. **Application and emulator lifecycle.** Trace the first playable
   picture, sound, input, restore and return. Evaluate setup by its first
   consumer. Keep [timing trials](tools/a53/press/README.md) isolated.
   A synthetic win alone cannot justify changing a game's queue.
3. **Memory, power and storage.** Compare physical and reclaimable memory
   on both targets. Check [idle activity](docs/IDLE_POWER.md) after each
   consumer exits. Account for installed packs, writable data, save reserve
   and update headroom before removing a dependency.
4. **Regression coverage.** Keep the [optimizer](tools/a53/README.md),
   [state models](tools/model-marks.py), guest fault injection and matched
   ARM64 budgets aligned with the binaries. Repeat a device measurement
   when link layout, card, panel or settings change.

## Before wider availability

Qualify every target separately. Verify cold power-on, warm restart,
controller and display behavior, network and accessories, clean power-off,
saves, interrupted updates and rollback on the actual hardware.
Check device identity and key compatibility before offering any update.
Keep [release requirements](docs/ALPHA.md), source availability and
[licensing](LICENSING.md) current. A port or an accepted source change
alone does not authorize publishing firmware.
