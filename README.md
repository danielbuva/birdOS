# birdOS

![birdOS: an orange quail beside the name](brand/svg/banner.svg)

birdOS is a handheld operating system. The RG34XX-SP and RG35XX SP
[development builds](devices/README.md) share source. Each is built for
its own screen, controls and memory. birdOS
treats firmware, Linux, the menu, games, music, video and reading as one
product and optimizes latency first, then memory, battery and storage.

birdOS is not a general-purpose system. It is built for one chip, the H700,
and it controls the whole stack, so any inherited part can be redesigned
when that makes the handheld better. [The vision](DEV_PLAN.md#the-vision)
says how.

## Install

Public source and an installable release have separate readiness checks.
Use an image intended for the exact model and panel. The RG34XX-SP
[install guide](docs/INSTALL.md) covers preparing a card and adding games.
An RG34XX-SP update cannot be used to convert a card for an RG35XX SP.

## How it works

The loader trains RAM and starts Linux. A small launcher in the early
initramfs draws the menu directly and reads the buttons directly, so it is
usable before storage, audio or services are ready. Choosing something hands
the display and input to RetroArch, or to mpv, KOReader and ports under the
bird-kiosk compositor. Leaving returns to the same row. Saves, settings and
media live outside the system image.

The [ownership map](ROCKNIX_AUDIT.md#stage-1-ownership-map) shows the whole system.

## What exists today

There is one build: birdOS's own Linux, launcher, services and apps, built
from pinned source with Buildroot. A small birdOS program,
[bird-init](docs/SUPERVISOR.md), starts and stops everything after the menu
in place of systemd. Our RG34XX-SP development handhelds start with a loader of
our own that is still experimental. There is no public image yet. The [roadmap](ROADMAP.md) says which
features have run on a handheld, which are built but untried, and which are
still coming. The
[dev plan](DEV_PLAN.md) has the vision and the engineering rules.

Where a page names handhelds A, B and C, they are our three test units.

## Build and test

```sh
./run-host-tests.sh              # host tests
tools/system/build.sh check      # check an already populated source cache
```

For a fresh checkout, read [source composition](tools/system/README.md) and
[cloud build prerequisites](tools/cloud/README.md) first. The source check
does not fetch inputs or build SYSTEM.

Read the
[development workflow](DEV_WORKFLOW.md) before touching a device. A failed
release verification stops and the card goes back to the host for repair.
A split kernel has a whole fallback in the same build, and an update that is
not yet accepted can return to the previous one
([failure and rollback](docs/ONE_BUILD_UPDATE.md)).

## Documentation

| Topic | Page |
| --- | --- |
| Rules for agents and contributors | [CLAUDE.md](CLAUDE.md) |
| Installing birdOS | [INSTALL](docs/INSTALL.md) |
| Public roadmap | [ROADMAP.md](ROADMAP.md) |
| Development plan for agents | [DEV_PLAN.md](DEV_PLAN.md) |
| Device contract and behavior to protect | [DEVICE_PROFILE.md](DEVICE_PROFILE.md) · [REGRESSION_BASELINES.md](REGRESSION_BASELINES.md) |
| Launcher, kernel, loader, firmware tools | [launcher](launcher/README.md) · [kernel](kernel/README.md) · [loader](kernel/uboot-fast/README.md) · [firmware](firmware/README.md) |
| Startup, services and device events | [SUPERVISOR](docs/SUPERVISOR.md) · [CRASH_LOG](docs/CRASH_LOG.md) |
| Games, sound and memory | [GAMING_STACK](docs/GAMING_STACK.md) · [EMULATORS](docs/EMULATORS.md) · [AUDIO_SESSION](docs/AUDIO_SESSION.md) · [IDLE_MEMORY](docs/IDLE_MEMORY.md) |
| What still comes from ROCKNIX | [ROCKNIX_AUDIT.md](ROCKNIX_AUDIT.md) |
| Saves and user data | [DATA_V1](docs/DATA_V1.md) · [STORAGE](docs/STORAGE.md) · [LIBRARY_INDEX](docs/LIBRARY_INDEX.md) |
| Packs and choices | [COMPONENTS](docs/COMPONENTS.md) · [configurator](configurator/README.md) · [themes](themes/README.md) |
| Updates, cards and recovery | [ONE_BUILD_UPDATE](docs/ONE_BUILD_UPDATE.md) · [OFFLINE_UPDATE](docs/OFFLINE_UPDATE.md) · [PROVISIONING](docs/PROVISIONING.md) |
| RetroArch and Cortex-A53 tuning | [tools/retroarch](tools/retroarch/README.md) · [tools/a53](tools/a53/README.md) |
| Lessons from retired stages | [REGRESSION_BASELINES.md](REGRESSION_BASELINES.md#lessons-from-retired-stages) |
| Engineering research and validation | [RESEARCH_INDEX](docs/RESEARCH_INDEX.md) |

## License

birdOS's own code is free software under the
[GNU General Public License, version 2](LICENSE) or (at your option) any later
version. Patches and upstream components, including Linux, U-Boot, ROCKNIX,
RetroArch, the emulator cores and PortMaster, keep their own licenses.
Versions published before this change stay available under the MIT License.
[LICENSING.md](LICENSING.md) says what the GPL covers.
