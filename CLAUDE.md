# birdOS agent guide

birdOS is a latency-first OS for exactly one device, the Anbernic RG34XX-SP.
The accepted release uses ROCKNIX. B and C have private independent
installations. See the source handoff for the exact build. `AGENTS.md` is a symlink to this file.

Start with `git pull`, [DEV_PLAN.md](DEV_PLAN.md) and `git log -30`. Then read
only what the task needs:

| Need | Read |
| --- | --- |
| Accepted release, boot sequence, readiness contracts | [ACTIVE_PATH.md](ACTIVE_PATH.md) |
| Build, deploy, USB, measuring, charging | [DEV_WORKFLOW.md](DEV_WORKFLOW.md) |
| Independent system state and recipes | [source handoff](docs/SOURCE_SYSTEM_HANDOFF.md), [tools/system](tools/system/README.md) |
| Loader, memory map, handoff to Linux | [boot contract](docs/BOOT_CONTRACT.md), [uboot-fast](kernel/uboot-fast/README.md) |
| Saves, packs, updates and recovery | [DATA_V1](docs/DATA_V1.md), [COMPONENTS](docs/COMPONENTS.md), [OFFLINE_UPDATE](docs/OFFLINE_UPDATE.md) |
| Runtime measurements on C | [runtime evidence](docs/BOOT_TO_GAME_HANDOFF.md) |
| Hardware tuning | [tools/a53](tools/a53/README.md) |
| Behavior that must not regress | [DEVICE_PROFILE.md](DEVICE_PROFILE.md), [REGRESSION_BASELINES.md](REGRESSION_BASELINES.md) |

Keep three states apart in code, notes and reports: the **installed**
reference, the **integrated development build**, and **experiments or
proposals**. A passing build or guest test does not change what is installed.

## Working together

- Multiple sessions share `main`. Pull before editing and again before
  pushing. Never force-push or overwrite someone else's changes. Check
  others' edits before changing shared files.
- The dev plan names current work, not permanent owners. Before using a
  handheld, check which session has it. Select the unit explicitly and
  never mix A, B and C cards, prefixes or backups.
- Use the main checkout for serial work. For parallel edits on the Mac use
  `~/.codex/worktrees/<name>/birdOS`. Remove idle, clean checkouts with
  `git worktree remove`. Preserve uncommitted work, stashes, active build
  inputs and device recovery files.
- Keep temporary output in ignored `kernel/work/` or a temporary directory.
  No sibling project folders, per-run journals or committed build outputs.
- Keep the host storage footprint as small as possible and always clean
  up after yourself, after each experiment and before handing off. Remove
  your obsolete builds, extracted trees, test images, logs, Docker images,
  containers, volumes and build cache, and worktrees. Tag the Docker images
  you build so you can remove exactly those. Leave no archives. Use Git for source history.
  Keep one current build when it also serves for recovery. During a change
  retain the last known-good build until recovery is verified.
- Share verified immutable source caches, SDKs and toolchains read-only
  across workers. Isolate writable outputs. Before removing shared resources,
  check active sessions, mounts, unique work and reproduction inputs.
  Use targeted cleanup, never a global prune.
- Keep only backups with a current recovery purpose. Rarely used copies
  may live on `/Volumes/blue`. Verify the volume and copied bytes before
  removing local copies. Keep required on-hand recovery files available
  during device work. Retire superseded copies once replacement is verified.

## How to approach a change

Use the [eight stages](DEV_PLAN.md#engineering-stages) to choose where to
intervene and the [priorities](DEV_PLAN.md#performance-priorities) to judge
the result. Start at system cohesion and go only as deep as the evidence
warrants.

**Reuse the implementation. Reconsider the architecture.** Both sides of an
interface can change. Eliminate, simplify, integrate, relocate or retain
work deliberately. Before accepting "required", name the user outcome, the
first consumer, the earliest safe start and the latest safe finish, and
compare one design outside the current function, process or boot phase. See
[challenging the design](DEV_PLAN.md#challenge-the-current-design). Do not
move setup, IPC or polling onto the boot or menu path.

**Minimal by default.** Ship and run only what the RG34XX-SP and its users
need. Prefer build-time choices for fixed facts. Smaller is not proof of
faster. Before removing anything, check accessory, accessibility, offline
and recovery use. Absence in one trace is not evidence. Offer substantial
optional capabilities in the configurator under the
[feature policy](DEV_PLAN.md#feature-policy). Preserve selections, saves and
settings.

**Correctness before speed.** Never trade saves, recovery, verification or
emulation accuracy for latency. Track upstream provenance, licenses and
security fixes for every component.

## House rules

- Optimize in strict order: latency everywhere, then memory, then battery,
  then storage. Never pay a higher-priority cost for a lower-priority gain.
- Solo prototype: commit and push straight to `main` in small commits. No PRs.
- Work autonomously and batch anything that needs dani to the end. For sudo
  on the Mac, open Terminal with the command already running (osascript) so
  dani only types the password; don't hand over commands to paste.
- Native ports: never do per-port work. Ports run under the bird-kiosk
  compositor. Only first-class apps like RetroArch get the direct
  no-compositor path.
- Hardware that varies between units (like RAM) is probed once and cached,
  never hardcoded to one unit. The loader still detects RAM geometry live on
  every boot. Never cache electrical RAM timing with it. Fixed RG34XX-SP
  facts (display, input names, paths) stay fixed and are not portability
  problems.
- Verify every change on the device with before and after timings
  (`bird-bench.py`). Don't trust or claim untested results. Say whether a
  result is host, guest, isolated on a device or installed.
- For supervised SSH work and ordinary interactive trials on stable
  external power use a 20% minimum. Check live voltage, health, heat,
  the 70% development cap and the battery trend. Stop on lost margin.
  Keep operation-specific safety margins for writes and recovery.
  See [screen-off charging](DEV_WORKFLOW.md#screen-off-charging).
- Keep C's CPU mask fixed after the [unexplained restart](docs/SOURCE_SYSTEM_HANDOFF.md#reset-evidence).
  Avoid wake scripts that cycle CPUs, real hotplug and system sleep on C.
  Use disposable workloads at the existing mask and simulate transitions.
- A new loader, partition layout, boot record, trust model, release or
  production promotion needs dani's decision. The raw loader area is not
  part of ordinary updates.

## Commands

Host tests (macOS or Linux, up to about 17 minutes for everything; this is
what CI runs):

```sh
./run-host-tests.sh              # everything
./run-host-tests.sh kiosk xor    # only tests whose name contains a word
```

A test exits 77 with `SKIP: reason` when the host lacks something real
(Docker, or the Mac-only `kernel/work` ROCKNIX trees); sections that can't
run print `skip - reason`. Linux needs `clang`, `lld` and `libclang-rt-dev`.
CI runs hourly when `main` has an untested commit, and on manual dispatch.

For B and C use the identity-checking wrappers in the private device lab
guide. Keep C open and its CPU mask fixed. Generic USB examples for an
eligible stock-root unit follow.

```sh
./bird-usb.sh ssh [cmd]          # shell or one command on the device
./bird-usb.sh try FILE...        # bind changed stock-root files until reboot
./bird-usb.sh card               # reboot into card mode (BIRD/BIRD-DATA on Mac)
./bird-usb.sh snapshot | logs    # readiness and diagnostics
python3 bird-bench.py boot|mem|report   # boot and memory measurements
```

Deploy only to an eligible stock-root target. Never use these on B or C.

```sh
./dev-build-and-deploy.sh --changed --device --reboot   # dev deploy, no sudo or card mode
./dev-build-and-deploy.sh --all-local                   # full local rebuild + host-test gate
./build-and-deploy.sh --release --device                # canonical release
```

`--device` means the device's own kernel writes BIRD, never macOS (macOS's
FAT driver corrupts 8.3 short names). The independent system has its own
[build stages](tools/system/README.md) and is never deployed with these.
The release page and configurator live in `site/` and `configurator/`.

## Deployment boundaries

[DEV_WORKFLOW.md](DEV_WORKFLOW.md) is the authority. Read it before changing
the workflow or crossing a full-release boundary.

- `dev-current` is mutable test state. It is never an accepted release,
  rollback target or archive. Passing on it is not production acceptance.
- Run `./dev-build-and-deploy.sh --clean` before a canonical build. Pending
  `bird-dev` or `bird-dev-cleanup.tsv` state blocks production.
- If development metadata is damaged, use `--recover-production`, then
  `--clean-recovered`. Never guess or rebuild a selector or cleanup record.
- If committed release tooling is newer than the production base, the first
  development build stops. Accept a new canonical release first.
- No fallback kernel, selector or retry journal exists on the card. A failed
  verification stops for host repair. Keep the active release and its SYSTEM
  intact. Remove obsolete releases through the verified cleanup workflow.
- Add workflow hardening only for an observed failure or a direct risk of
  losing data or production state.

## Launcher

Active path: `launcher/bird-launcher.c`, `launcher/catalog.generated.h`
(from `generate-launcher-catalog.py`), `firmware/generate-launcher-bootlogo.py`,
the two builders in `kernel/rocknix/` and `launcher-runtime-host.c`.

Architecture:
- Freestanding AArch64 Linux. No libc, dynamic loader, SDL, DRM compositor,
  font library, image decoder, runtime configuration parser, widget
  framework or plugin system. No dynamic allocation without approval.
- No rendering thread or fixed-rate frame loop. Idle blocks in ppoll with no
  periodic wakeup.
- Direct framebuffer and evdev ownership. Storage, application setup, audio,
  networking, controls and optional services stay outside the launcher.
- Never add a boot-time ROM scan. The card's catalogue
  ([LIBRARY_INDEX](docs/LIBRARY_INDEX.md)) is built in the background and
  replaces the embedded tables only when its identity differs.

Readiness:
- Boot means a usable menu. Do not show interactive controls before input
  works. First-frame ready never waits for storage or applications.
- A selection made before storage is one cancellable pending intent.
- Visible frame, usable frame, storage readiness and application readiness
  are different contracts. Never infer one from another.

Keep this behavior:
- Play, Listen, Read and Watch. D-pad navigation, wrapping and paging. A
  selects. B goes back and reloads the main page.
- Favorites persistence, cached browsing before storage, pending launch.
- Exact page and selection after content. Game and media request handoff.
- Charging and battery display. Input reconnect recovery.
- No full redraw because storage became ready. No duplicate launches. No
  loss of launcher or input ownership during later initialization.

Performance:
- Button-to-photon speed counts as latency. Input comes before storage and
  power events. No persistence or verbose logging before the visible
  response.
- Reduce memory traffic and syscalls before arithmetic or branch tricks. A
  selection movement or battery update must not redraw the whole screen.
- Keep a full-render fallback for first render, view changes, recovery and
  uncertain framebuffer state.

Implementation:
- Generate data at build time. Change generated files through their
  generator. Prefer fixed structs and enums. Keep hot rendering functions
  static and visible to the optimizer.
- No product features during performance work. No visual changes unless asked.

## Finishing a change

1. Inspect the active call path before editing and name the hot path.
2. Add or update focused tests and run the relevant ones. For launcher work
   compile both the final-root and early-initramfs variants.
3. Explain why the old implementation existed, then what changed. Report
   files, tests, measured differences and what still needs the device. Host
   metrics are instruction, syscall or byte counts, not device latency.
4. Update the affected contract in the same commit, and the dev plan row if
   the result or next step changed. Update
   [ROADMAP.md](ROADMAP.md) only when a user-visible feature changes. Record decisions once. Git is the history.

The private Obsidian vault at `~/Documents/dani's obsidian/birdOS/` holds
detailed evidence and reasoning. Start at `birdOS roadmap.md` when it is
available and update the one note that owns a finding, with conditions,
range, n, counterexamples and commit. Never publish its contents. Builds
and tests must work without it.

For H700 tuning inspect the linked binary before blaming the source, keep
analysis offline and advisory, and extend `tools/a53` only for a repeatable
gap with a test. Record reviewed choices in `tools/a53/profiles.json`. A
timing flag prompts investigation and never decides by itself.
