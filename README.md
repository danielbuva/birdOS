# birdOS

birdOS is an operating system for one handheld, the Anbernic RG34XX-SP. It
treats firmware, Linux, the menu, games, music, video and reading as one
product and optimizes latency first, then memory, battery and storage.

## How it works

The loader trains RAM and starts Linux. A small launcher in the early
initramfs draws the menu directly and reads the buttons directly, so it is
usable before storage, audio or services are ready. Choosing something hands
the display and input to RetroArch, or to mpv, KOReader and ports under the
bird-kiosk compositor. Leaving returns to the same row. Saves, settings and
media live outside the system image.

The [ownership map](ROCKNIX_AUDIT.md#stage-1-ownership-map) shows the whole system.

## What exists today

| State | Status |
| --- | --- |
| Installed system | birdOS kernel, launcher, scripts and packs on a pinned, pruned ROCKNIX 20260701 base. [Accepted release and evidence](ACTIVE_PATH.md) |
| Independent system | Built from pinned source with Buildroot. Boots and updates in virtual machines, and parts run in isolation on a handheld. Not installed. [State and recipes](docs/SOURCE_SYSTEM_HANDOFF.md) |
| Experiments | Faster loader and single-component trials. [Boot contract](docs/BOOT_CONTRACT.md) · [runtime evidence](docs/BOOT_TO_GAME_HANDOFF.md) |

There is no supported public image. The [roadmap](ROADMAP.md) lists features. The [dev plan](DEV_PLAN.md) has the ranked
work, open decisions and checks that need a person.

## Build and test

```sh
./run-host-tests.sh                                     # host tests
./dev-build-and-deploy.sh --changed --device --reboot   # development deploy over USB
./build-and-deploy.sh --release --device                # canonical release
tools/system/build.sh check                             # independent system, see its README
```

Read the [development workflow](DEV_WORKFLOW.md) before deploying. It covers
setup, the canonical and development releases, recovery, charging and
measurements. A failed release verification stops and the card goes back to
the host for repair. There is no fallback kernel or interface on the card.

## Documentation

| Topic | Page |
| --- | --- |
| Rules for agents and contributors | [CLAUDE.md](CLAUDE.md) |
| Public roadmap | [ROADMAP.md](ROADMAP.md) |
| Development plan for agents | [DEV_PLAN.md](DEV_PLAN.md) |
| Device contract and behavior to protect | [DEVICE_PROFILE.md](DEVICE_PROFILE.md) · [REGRESSION_BASELINES.md](REGRESSION_BASELINES.md) |
| Launcher, kernel, loader, firmware tools | [launcher](launcher/README.md) · [kernel](kernel/README.md) · [loader](kernel/uboot-fast/README.md) · [firmware](firmware/README.md) |
| What still comes from ROCKNIX | [ROCKNIX_AUDIT.md](ROCKNIX_AUDIT.md) |
| Saves and user data | [DATA_V1](docs/DATA_V1.md) · [STORAGE](docs/STORAGE.md) · [LIBRARY_INDEX](docs/LIBRARY_INDEX.md) |
| Packs and choices | [COMPONENTS](docs/COMPONENTS.md) · [configurator](configurator/README.md) · [themes](themes/README.md) |
| Updates, cards and recovery | [OFFLINE_UPDATE](docs/OFFLINE_UPDATE.md) · [PROVISIONING](docs/PROVISIONING.md) · [CARD_LAB](docs/CARD_LAB.md) |
| RetroArch and Cortex-A53 tuning | [tools/retroarch](tools/retroarch/README.md) · [tools/a53](tools/a53/README.md) |
| Lessons from retired stages | [REGRESSION_BASELINES.md](REGRESSION_BASELINES.md#lessons-from-retired-stages) |

## License

birdOS's own code is released under the [MIT License](LICENSE). Upstream
components, including Linux, ROCKNIX, RetroArch, the emulator cores and
PortMaster, keep their own licenses.
