# birdOS

birdOS is a Linux system for the Anbernic RG34XX-SP. It combines a custom
launcher and device integration with a ROCKNIX compatibility base. We are
progressively taking ownership of the system build and application paths.

Start with the [active roadmap](ROADMAP.md). Its eight stages apply across
boot, navigation, games, music, video, reading, suspend and updates. Optimize
latency everywhere first, then memory, battery consumption and storage.
Keep important user choices available through the [configurator](configurator/README.md).

See [accepted hardware evidence](ACTIVE_PATH.md), the [development workflow](DEV_WORKFLOW.md)
and the [engineering history](docs/history/README.md). Historical results
and lab candidates do not establish the current device configuration.

## Start here

[`ACTIVE_PATH.md`](ACTIVE_PATH.md) is the authority for the current build,
deployment transaction, boot sequence, readiness contracts, runtime ownership
and failure semantics. In particular, `deploy-manifest.tsv` is the single
source for both versioned staging and installed-tree verification; the launcher
B button does not select a boot target. On the main page it
refreshes birdOS in-process; it does not retire the early launcher or open the
stock ROCKNIX frontend.

The active launcher uses a Mister Menu ES-DE-inspired 720x480 presentation with
a `HOME` rail, battery-only home top bar, nested breadcrumbs and a fixed opaque
content panel. Its original pinned PNG is converted deterministically at build
time into BMP and native XRGB assets; the launcher performs no runtime image
decode or alpha blend and does not expose selectable rows before input opens.
Final-root recovery always retains the exact 1,382,400-byte XRGB page. Until
U-Boot frame reuse has an exact hardware-verified contract, the early overlay
carries the same native fallback under a 786,432-byte compressed budget; the
verified reuse mode omits that early duplicate and retains the 262,144-byte
budget. The full contract is documented in
[`launcher/README.md`](launcher/README.md).

Tools includes a direct Input Tester for all 17 gamepad buttons, both sticks,
L3/R3, volume, power and rumble without an idle render loop. Menu triggers a
short rumble test; hold B to return to Bird. It drains but does not count the
first 400 ms of input so the A used to open it is not pre-tested; hold L1+R1
for one second to clear the test and start the same guard again. Its 29/29
RG34XX-SP input and rumble gate passed.

Use [`ROADMAP.md`](ROADMAP.md) for planned work and
[`ROCKNIX_AUDIT.md`](ROCKNIX_AUDIT.md) for the retained-userspace audit.
Historical measurements and the complete version-by-version narrative live in
[`docs/history/PROJECT_CHRONOLOGY.md`](docs/history/PROJECT_CHRONOLOGY.md).

## Publication model

Git holds the source history. Prototype deployments verify retired releases
locally and remove them without creating binary backups. For an explicit
milestone, `--archive-releases` also uploads the releases being retired to
the private `danielbuva/birdOS-release-archive` repository and verifies the
downloads before removal. The option covers only old releases being retired.

## Development loop

For supported birdOS-owned launcher, early-initramfs, helper and runtime-file
changes, use the mutable development release instead of rebuilding the whole
product on every iteration:

```sh
./dev-build-and-deploy.sh --changed
```

Use `./dev-build-and-deploy.sh --all-local` for the complete local rebuild and
host-test gate at the end of a development cycle. See
[`DEV_WORKFLOW.md`](DEV_WORKFLOW.md) for supported groups, recovery and the
full-release-only boundary.

`dev-current` is never an accepted release, production rollback, previous
selector or archive candidate. The 128 MiB `BIRD` partition has one canonical
base and a development slot. Device-written updates also keep the running
release through card handoff. Before starting a canonical production build, remove
the mutable slot and its metadata.

```sh
./dev-build-and-deploy.sh --clean
./build-and-deploy.sh --release
```

The production path fails closed while `dev-current` or its metadata exists.
If damaged development metadata prevents ordinary rollback while
`dev-current` is selected, `./dev-build-and-deploy.sh --recover-production`
verifies and restores the separately saved production selector without
altering the damaged evidence. After retaining any evidence you need, run
`./dev-build-and-deploy.sh --clean-recovered` to remove only the reserved
development state without trusting the damaged metadata. Production also
refuses stale `.dev-current.new.*` copies left by a hard interruption. Cleanup
is restartable through the durable top-level `bird-dev-cleanup.tsv` authority;
while that record or its `.bird-dev-cleanup.tsv.dev-new.*` publication
temporary exists, recover production and finish with `--clean-recovered`.

After committed production-builder or updater changes, an older production
base intentionally cannot initialize `dev-current`. Build and physically
accept a clean canonical release from the current commit or a descendant first;
then use that release as the development base. See the one-time transition in
[`DEV_WORKFLOW.md`](DEV_WORKFLOW.md).

## Build and deploy from macOS

Insert the RG34XX-SP card and wait for exactly one `BIRD` and one `BIRD-DATA`
volume to mount. From the repository root, use one command:

```sh
./build-and-deploy.sh --release
```

For a launcher profiling build:

```sh
./build-and-deploy.sh --profile
```

To name the preferred immutable release explicitly, or to perform a read-only
preflight without deleting, building, or deploying anything:

```sh
./build-and-deploy.sh --release --release-id v6.24
./build-and-deploy.sh --profile --dry-run
```

Device deployments use timestamped IDs by default. An occupied ID receives
a timestamp suffix. The check covers the card and, only with
`--archive-releases`, the private repository.
The command verifies the fixed removable-card identity, pinned inputs, toolchain,
free space and generated canonical manifest before invoking the existing
transactional updater.

The same preflight accepts the installed PortMaster provider only when its
managed files match the repository-pinned official `2026.07.28-1212` release.
The upstream nested `pylibs.zip` may be absent after first use or present with
its one exact recorded digest; an arbitrary replacement is rejected. Generated
Python caches remain card data but are made inert by redirecting every
PortMaster execution to a fresh `/run/bird` cache prefix with bytecode writes
disabled. A legitimate later network update must be imported into a new exact
manifest before the next birdOS deployment.

The selected release stays intact through activation. When staging space
is tight the installer can first reclaim verified inactive releases. It checks
the manifest, installed files and corresponding SYSTEM, then moves the previous
selector off the retired directory before removing it. With `--device`, the
running release writes the update itself and stays until a later deployment.
The process leaves ROMs, BIOS, media and saves alone.

birdOS retains no fallback kernel, fallback selector or alternate UI. Release
verification failures write `bird-loader-failure.txt` and stop without changing
the selector or rebooting. If a candidate does not boot, return the card to the
Mac and repair or redeploy it from the verified canonical base.

Run `./build-and-deploy.sh --help` for the complete contract and, after a
profiling boot, collect
`BIRD-DATA/MUOS/Bird/log/early-initramfs-latest.log`.

## Repository map

- [`ACTIVE_PATH.md`](ACTIVE_PATH.md): authoritative active build, deployment,
  boot and runtime graph.
- [`kernel/rocknix/build-stock-root-compat.sh`](kernel/rocknix/build-stock-root-compat.sh):
  complete accepted-baseline build.
- [`kernel/rocknix/stock-root/`](kernel/rocknix/stock-root/): active final-root
  integration sources.
- [`firmware/mac-update-rocknix-stock-root-v6.sh`](firmware/mac-update-rocknix-stock-root-v6.sh):
  guarded transactional card deployment.
- [`build-and-deploy.sh`](build-and-deploy.sh): guarded one-command macOS build,
  manifest validation and deployment entry point.
- [`dev-build-and-deploy.sh`](dev-build-and-deploy.sh): transactional mutable
  `dev-current` build and deployment entry point for supported local changes.
- [`DEV_WORKFLOW.md`](DEV_WORKFLOW.md): development commands, supported
  component map, recovery and production handoff contract.
- [`KERNEL_DELTA.md`](KERNEL_DELTA.md): exact accepted and candidate kernel
  differences from stock ROCKNIX.
- [`launcher/bird-launcher.c`](launcher/bird-launcher.c): active freestanding
  launcher source.
- [`DEVICE_PROFILE.md`](DEVICE_PROFILE.md): fixed hardware and experience
  contract.
- [`docs/history/README.md`](docs/history/README.md): index of superseded paths
  and retained engineering evidence.

An untouched image or spare card can remain external insurance. The card itself
has no fallback kernel, alternate selector, or old UI. A failed boot persists a
diagnostic and returns the card to the host for verified repair or redeployment.

## License

birdOS's own code is released under the [MIT License](LICENSE). Upstream
components it builds on, including the Linux kernel, ROCKNIX and PortMaster,
keep their own licenses.
