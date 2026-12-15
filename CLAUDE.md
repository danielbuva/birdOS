# birdOS agent guide

birdOS is a latency-first OS for exactly one device, the Anbernic RG34XX-SP,
built on ROCKNIX. `AGENTS.md` is a symlink to this file.

Start with `git pull`, the active `ROADMAP.md`, relevant `DEV_WORKFLOW.md`
sections and `git log -30`. Pull before pushing. Multiple sessions share main.
Use historical records only for the evidence needed by the current task.
For local notes start with `~/Documents/dani's obsidian/birdOS/birdOS roadmap.md`.

During parallel development reserve Device B/Card B and pre-Linux work
for Claude. The runtime session uses C/C for Linux, the independent
system, apps and power. Select the assigned unit explicitly. Dot owns
installation, update, distribution and configurator work in the cloud.
Keep source capability contracts in [the system guide](tools/system/README.md)
and [component documentation](docs/COMPONENTS.md). Check others' edits
before changing shared optimizer files, notes or the roadmap.

## Planning work

Use the eight stages in [the roadmap](ROADMAP.md#engineering-stages) for
every workstream. Start with system cohesion and ownership, then descend
as far as the evidence warrants. Revisit earlier assumptions when useful.
Boot remains active alongside gameplay, media, reading, power and updates.
Follow the same order across boot and apps. Start with (1) system cohesion
and integration, then (2) minimal composition, (3) execution and lifecycle,
(4) hardware utilization, (5) algorithms and data structures, (6) memory
and data movement, (7) compilation and binary layout, (8) microarchitecture.
Stages describe the depth of a change. Performance priorities rank outcomes.

**Reuse the implementation. Reconsider the architecture.** Treat both
sides of an interface as changeable. Eliminate redundant work, simplify
the exchange, integrate shared code, relocate ownership or retain the
boundary for a demonstrated benefit. Shared source can compile into
separate consumers. Avoid moving setup, IPC or polling onto the boot or
menu path. Preserve useful isolation, synchronization and user control.

**Preserve the outcome. Reconsider where the work belongs.** For every
capability you keep on the path under review, independently justify its
owner, form, timing and connections. Even a useful interface can stay
while work moves across it. Ask where each fact first becomes known and
where it must still be current. Consider splitting the work across phases
or folding it into an existing operation. See [placement examples](ROADMAP.md#value-and-placement-examples).

Before accepting “required”, trace both sides of the boundary. Name the
user outcome, first consumer, earliest safe start and latest safe finish.
Identify what would break if the step disappeared. For a costly dependency,
compare at least one design outside the current function, process or boot
phase. Consider changing the producer and consumer together, preparing work
earlier, overlapping it, deferring it or eliminating it. Test the whole
interaction, including cancellation, failure and the cost to other users.
See [worked examples](ROADMAP.md#challenge-the-current-design).

Before removing anything, identify affected RG34XX-SP users, including
accessory, accessibility, offline and recovery use. Personal preference
and absence in a trace are insufficient evidence. Keep uncertain cases.
For substantial optional capabilities such as HDMI or core profiles, use
the GitHub Pages configurator with presets and reversible choices. Group
related settings, retain everyday controls on device and keep implementation
details out of the picker. Preserve existing selections, saves and settings.
See [feature policy](ROADMAP.md#feature-policy) before changing defaults.

Keep one visible checkout. Use the existing main checkout for serial work.
For parallel edits on this Mac use `~/.codex/worktrees/<name>/birdOS`.
Remove idle, clean checkouts with `git worktree remove` when finished.
Preserve uncommitted work, active build inputs and device recovery files.
Keep temporary output in ignored `kernel/work/` or a temporary directory.
Use Git for history and keep the latest measured result and next gate in
the roadmap. Avoid sibling project folders and per-run journals.

For boot optimization, if available, open the local Obsidian index at
`~/Documents/dani's obsidian/birdOS/Boot/Boot index.md` and read only the
relevant phase and dependencies. After a measured decision, update that
note in place with conditions, delta, disposition, evidence commit and
when to revisit. Include useful regressions. Keep raw runs out of the vault.
Use the roadmap evidence links and `kernel/uboot-fast/boot-baseline.json`
for matched comparisons. Timing flags prompt investigation. Never accept
or reject a change solely on a flag or its absence.

For H700 work read `tools/a53/README.md` and, when available,
`~/Documents/dani's obsidian/birdOS/Hardware Optimization/Hardware optimization index.md`.
Follow the relevant mechanism and Boot links. Inspect the linked binary
before blaming the source. Rank matched clocked samples with
`python3 -B tools/a53/tune.py profile --boots FILE`. Review the local
device-lab handoff and coordinate hardware use before separate tuning.
Keep automatic analysis offline and advisory. Never install during search.
After a meaningful comparison, update the mechanism note in place with
the prediction, controls, median and range, n, counterexamples, confidence,
invalidators, next test and evidence commit. Cross-link the affected phase.
Keep raw trials private in ignored work space. Record reviewed choices in
`tools/a53/profiles.json` with the actual recipe and scope. Preserve working
defaults without the analyzer. Keep isolated wins separate from device
workload, whole-boot and physical acceptance.

Develop the optimizer alongside birdOS performance work. Read the relevant
item in `Hardware Optimization/Optimizer roadmap.md` beside the local index
when available. Use the existing tools first. When a workload exposes a
repeatable gap in measurement, search or reuse, extend `tools/a53` with a
focused test and a correctness check. Validate the extension on that workload,
document its limits in `tools/a53/README.md` and update the roadmap in place
with evidence and the next question. Skip unrelated tooling changes. Keep
the vault optional and private. Builds and tests must work without it.

## Minimal by default

Apply this to every layer of birdOS, including our own code and tools.
Start from what the RG34XX-SP and its users need. For the path you touch,
identify what each dependency, abstraction, process and startup step does.
Remove unused features, redundant work and generic paths for unsupported
hardware. Prefer build-time choices for fixed facts. Preserve real unit
variation, optional supported workflows and failure paths.

Track upstream provenance, licenses and security fixes. For the full-stack
goal, cover all supported components, including every emulator core. A
single working provider or source build is an intermediate milestone.
Verify clean composition without hidden ROCKNIX inputs and document any
unavoidable binary exceptions. Retain accuracy and save compatibility.

Check what ships and what executes. Prove removals safe with focused tests,
including recovery and updates where affected. Measure the result against
the existing priorities. Smaller binaries alone do not establish faster
execution. See the project-wide policy in `ROADMAP.md`.

## House rules

- Optimize in strict order. First reduce latency everywhere, then memory
  usage, then battery consumption, then storage usage. Never pay a
  higher-priority cost for a lower-priority gain. Preserve behavior and
  recovery throughout.
- Solo prototype: commit and push straight to `main` in small commits. No PRs.
- Work autonomously and batch anything that needs dani to the end. For sudo
  on the Mac, open Terminal with the command already running (osascript) so
  dani only types the password; don't hand over commands to paste.
- Native ports: never do per-port work. Ports run under the bird-kiosk
  compositor. Only first-class apps like RetroArch get the direct
  no-compositor path.
- Hardware that varies between units (like RAM) is probed once and cached,
  never hardcoded to one unit. Fixed RG34XX-SP facts (display, input names,
  paths) stay fixed.
- Verify every change on the device with before and after timings
  (`bird-bench.py`). Don't trust or claim untested results.
- For supervised SSH work and ordinary interactive trials on stable
  external power use a 20% minimum. Check live voltage, health, heat,
  the 70% development cap and the battery trend. Stop on lost margin.
  Keep operation-specific safety margins for writes and recovery.
  See [screen-off charging](DEV_WORKFLOW.md#screen-off-charging).
- Keep C's CPU mask fixed after the [unexplained restart](docs/SOURCE_SYSTEM_HANDOFF.md#reset-evidence).
  Avoid wake scripts that cycle CPUs, real hotplug and system sleep on C.
  Use disposable workloads at the existing mask and simulate transitions.

## Commands

Host tests (macOS or Linux, about a minute; this is what CI runs):

```sh
./run-host-tests.sh              # everything
./run-host-tests.sh kiosk xor    # only tests whose name contains a word
```

A test exits 77 with `SKIP: reason` when the host lacks something real
(Docker, or the Mac-only `kernel/work` ROCKNIX trees); sections that can't
run print `skip - reason`. Linux needs `clang`, `lld` and `libclang-rt-dev`.

Device (RG34XX-SP plugged into the Mac over USB):

```sh
./bird-usb.sh ssh [cmd]          # shell or one command on the device
./bird-usb.sh try FILE...        # bind changed stock-root files until reboot
./bird-usb.sh card               # reboot into card mode (BIRD/BIRD-DATA on Mac)
./bird-usb.sh snapshot | logs    # readiness and diagnostics
python3 bird-bench.py boot|mem|report   # boot and memory measurements
```

Deploy:

```sh
./dev-build-and-deploy.sh --changed --device --reboot   # dev deploy, no sudo or card mode
./dev-build-and-deploy.sh --all-local                   # full local rebuild + host-test gate
./build-and-deploy.sh --release --device                # canonical release
```

`--device` means the device's own kernel writes BIRD, never macOS (macOS's
FAT driver corrupts 8.3 short names). If macOS ever does write BIRD, card mode
runs `bird-fat-check` for duplicate short names; check its result. Fast
U-Boot work: `kernel/uboot-fast/README.md` (back up first, follow its recovery
steps). The release page and configurator live in `site/` and `configurator/`.

## CI

`.github/workflows/host-tests.yml` runs `./run-host-tests.sh` hourly, only
when `main` has a commit it hasn't tested yet, and on manual dispatch. It
doesn't run on every push on purpose.

## Launcher and release reference

birdOS is a purpose-built operating system for exactly one device: the Anbernic RG34XX-SP. It is not intended to be portable or a general Linux distribution.

Active launcher path:
- launcher/bird-launcher.c
- launcher/catalog.generated.h, generated by generate-launcher-catalog.py
- firmware/generate-launcher-bootlogo.py
- kernel/rocknix/build-stock-root-compat.sh
- kernel/rocknix/build-stock-root-early-initramfs.sh
- kernel/rocknix/tests/launcher-runtime-host.c
- related active stock-root tests

Active development workflow:
- Use `./dev-build-and-deploy.sh --changed` for supported birdOS-owned local
  implementation changes.
- Use `./dev-build-and-deploy.sh --all-local` as the complete local rebuild and
  host-test gate at the end of a development cycle.
- Read `DEV_WORKFLOW.md` before changing the workflow or crossing a
  full-release-only boundary.
- `dev-current` is mutable test state. It is never an accepted production
  release, previous production selector, rollback release or archive target.
- Prototype deployments verify and retire old releases locally. Keep Git as
  history. Do not create workspace archives. Use `--archive-releases` only
  on explicit request. Keep the active release and its SYSTEM intact through
  device handoff. A later canonical deploy reclaims the inactive pair after
  verifying it and moving any previous selector off it. The mutable slot
  belongs to `dev-current`.
- No alternate boot release, fallback kernel, fallback selector or boot-attempt
  retry journal is retained. Manifest and release verification remain mandatory;
  failure persists a diagnostic and stops. Return the card to the host and repair
  or redeploy through the verified workflow.
- Never run the canonical production deployment while `dev-current` or
  `/flash/bird-dev` exists. Run `./dev-build-and-deploy.sh --clean` first. A
  pending `/flash/bird-dev-cleanup.tsv` or
  `/flash/.bird-dev-cleanup.tsv.dev-new.*` also blocks production.
- If malformed development metadata blocks rollback while `dev-current` is
  selected, use `./dev-build-and-deploy.sh --recover-production`; do not
  reconstruct or guess a production selector. After retaining needed evidence,
  use `./dev-build-and-deploy.sh --clean-recovered` to cross the verified
  production boundary without parsing the damaged state. The top-level cleanup
  authority is the restart record after deletion begins; never remove or
  reconstruct it manually.
- A successful `dev-current` test is not production acceptance. Promotion still
  requires the canonical immutable build and its separate physical gate.
- If committed full-release-only tooling changes are newer than the selected
  production base, the first development build must stop. Build and physically
  accept a clean canonical release from the current commit (or a descendant)
  before deriving `dev-current`; never bypass that provenance boundary.
- The fast workflow is in stabilization. Prefer real `--changed`/`--all-local`
  evidence over speculative recovery states. Add hardening only for an observed
  recurring failure, an ordinary false rebuild or misleading result, or a
  direct production/data-loss risk.

Historical muOS launchers, S03birdlauncher, old clean-root experiments, the committed launcher object, optional emulator/core binaries and old card installers were removed from the tree on 2026-12-11 (last present at commit 977a864; see docs/history/README.md). Do not restore them unless an active build script needs them. Never commit build outputs (`*.o`, `*.so`, release images).

Within latency, boot means boot into a genuinely usable menu: do not visibly
present interactive menu controls until launcher input is working.
Button-to-photon interaction speed counts as latency too.

Fixed RG34XX-SP paths, display geometry, input names, dimensions, framebuffer behavior, policies, and device assumptions are intentional. Do not report them as portability problems or replace them with generic hardware discovery without a measured reason.

Launcher architectural constraints:
- Keep the launcher freestanding AArch64 Linux.
- No libc dependency.
- No dynamic loader.
- No SDL.
- No DRM compositor dependency.
- No font library.
- No runtime image decoder.
- No runtime configuration parser.
- No dynamic allocation unless explicitly justified and approved.
- No rendering thread.
- No fixed-rate frame loop.
- No general widget framework.
- No runtime plugin system.
- Keep direct framebuffer and direct evdev ownership.
- Keep ordinary idle blocking in ppoll with no periodic frame wakeup.
- Keep storage, application setup, audio, networking, controls, and optional services outside the launcher.
- Keep the embedded catalog; never add a boot-time ROM scan. The card's own
  catalogue (`Bird/state/library.catalog`, docs/LIBRARY_INDEX.md) is built in
  the background by bird-library-index.py and only replaces the embedded
  tables when its identity differs.

Readiness contracts:
- First-frame ready means the visible menu is interactive and input works.
- First-frame ready must not wait for ROM storage or the complete application runtime.
- Storage remains asynchronous.
- A selection made before storage readiness may be represented by exactly one cancellable pending intent.
- Application readiness is a separate later contract.
- Do not conflate visible frame, usable frame, storage readiness, and application readiness.

Accepted behavior that must remain:
- Main menu sections Play, Listen, Read, and Watch.
- D-pad navigation and wrapping.
- Paging.
- A selection.
- B navigation and main-page reload.
- Favorites persistence.
- Cached catalog browsing before storage is ready.
- Pending launch behavior before storage readiness.
- Exact previous-page and previous-selection return after content.
- Game and media request handoff.
- Charging and battery percentage display.
- Input reconnect recovery.
- No ordinary full-screen redraw caused merely by storage becoming ready.
- No duplicate content launches.
- No launcher/input ownership loss during later initialization.

Performance rules:
- Optimize measured memory traffic and syscall count before microscopic arithmetic or branch tricks.
- A normal selection movement should not redraw the entire framebuffer.
- A battery update should not redraw the entire framebuffer.
- Input processing should take priority over background storage and power events.
- Do not place filesystem persistence or verbose logging before the visible response to navigation.
- Do not claim a hardware timing improvement without hardware measurements.
- Host-side metrics may be described as instruction, syscall, byte-write, or synthetic-render improvements, not as measured device latency.

Implementation rules:
- Preserve a full-render fallback for initial render, view changes, recovery, and uncertain framebuffer state.
- Generate data at build time where practical instead of computing or parsing it at runtime.
- Generated catalog files must be changed through their generator, not hand-edited.
- Prefer explicit fixed structs and enums over abstractions.
- Keep hot rendering functions static and visible to the optimizer in the same translation unit or through included static-inline/generated headers.
- Do not add product features while doing performance work.
- Do not change the visual design unless the task explicitly asks for visual changes.

For every implementation task:
1. Inspect the active call path before editing.
2. State the concrete hot path being changed.
3. Preserve accepted behavior.
4. Add or update focused tests.
5. Run relevant launcher and catalog tests.
6. Compile both the final-root and early-initramfs launcher variants where the environment permits.
7. Report changed files, tests run, measured host-side differences, and anything requiring RG34XX-SP verification.
8. Be honest when hardware behavior cannot be proven in the current environment.

Implementation summaries must put a short explanation of why the previous
implementation existed before describing what changed. Independently testable
changes may be batched into one hardware cycle when each active path, assertion,
host test, measured delta, and rollback boundary remains explicit.
