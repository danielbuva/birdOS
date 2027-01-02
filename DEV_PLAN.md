# birdOS development plan

Agents work from this plan. The public summary is [ROADMAP.md](ROADMAP.md).
Build one coherent console experience for each supported handheld. Start with the
whole interaction, from the user's action to the result they can see,
hear or control. Use the stages to decide where to intervene and the
performance priorities to judge the outcome.

## The vision

One shared source implementation, specialized at build time for each
device, with no unnecessary cross-device runtime cost. The RG34XX-SP and
RG35XX SP should each feel like the only target. Share source and evidence.
Resolve fixed hardware facts before linking, package only the selected
assets and dependencies, and measure the existing build when another device
changes. Keep the checks that protect real panel revisions, RAM detection
and safe recovery.

> Our goal is a deeply integrated operating system built specifically for
> each handheld. We reuse valuable upstream code while
> ruthlessly questioning every inherited assumption, including the architecture,
> organization, dependencies, interfaces, algorithms, hardware utilization, scheduling,
> ownership, when work happens, where it happens, whether it can happen concurrently,
> and whether it needs to happen at all. Because we control the entire stack, we can
> reorganize functionality across conventional boundaries, eliminate unnecessary
> abstraction layers, resolve fixed decisions at build time, and integrate software
> directly with the hardware wherever beneficial. We preserve functionality that
> genuinely serves users, make substantial optional capabilities configurable, and
> eliminate everything unnecessary. Every decision is evaluated against our four
> priorities in strict order: reducing latency everywhere, optimizing memory usage,
> minimizing battery consumption, and reducing storage usage, while preserving
> correctness, reliability and user data. The ultimate goal is for every part of
> birdOS to work together as one deliberately engineered system.

The player illustrates what this means for the rest of the system.

> we aren't just building a player we are building birdOS itself. so the player can be
> completely reimagined to fit our goals and priorities because we control the whole stack.

So before improving a component, write down what a person needs from it, then ask what
it would be if birdOS were designed today with the kernel, drivers, sound, display and menu
all open to change. "It came that way" is no reason to keep a design. A better one still
has to prove itself against the current one, and saves come first.

### What this asks of the work

Added by the owner, January 2027.

- **birdOS is not general purpose, and that is its advantage.** The chip is known at build time,
  one game runs at a time, and we know what it is. Code written to serve any computer or any
  program is a thing to question.
- **Years of work on a part are no reason to keep it.** Everything birdOS came from had years
  of work behind it. Keep an inherited part for a concrete reason that can be named: behavior
  that games or programs need, security fixes that must stay easy to take in, the safety of saves,
  or a measurement in which it beats the alternative. "It is proven" alone is not one.
- **Full speed is not the finish.** The aim is the most the hardware can give, by wasting less
  and not by drawing more power. A system that already runs at full speed can still answer a
  button sooner, use less memory and last longer on the battery.
- **The parts are connected, so design them together.** The kernel, the graphics driver, the
  compiler, sound, display and the emulators work on the same frame. A fix inside one of them may
  belong in another, or in the way they hand work to each other.
- **Experiment.** Build a prototype and measure it. A study that only plans is not finished.
  Experiments leave the installed build and saves alone, and what has not run on a handheld is
  written as unproven.

## Reuse the implementation. Reconsider the architecture.

Treat firmware, Linux, services, applications and cores as parts of one
console. Trace a user action across them. Where do we discover the same
fact twice, translate a value back and forth, copy data or wait for a new
owner? Change both sides together when that solves the real problem.

**Keeping a capability leaves its placement open.** For every valuable
part of the path, ask who should own it, what form it should take, when
it should run and how its consumers should get the result. Where is the
answer first known? What can invalidate it? Who must react when it changes?
Revisit those questions even when keeping the same code or interface.
See [value and placement examples](#value-and-placement-examples).

| Decision | Example |
| --- | --- |
| Eliminate | Remove a profile lookup when a verified built-in mapping supplies the same answer. |
| Simplify | Pass a validated selection once instead of reconstructing it in several scripts. |
| Integrate | Compile the same device definitions into independent consumers without a resident broker. |
| Relocate | Put fixed defaults in the build and leave the final user override with the consumer. |
| Retain | Keep process isolation for crash recovery or an efficient callback for synchronization. |

Combine these choices as needed. Preserve useful upstream implementations.
Neither a rewrite nor a smaller interface count demonstrates progress on its
own. Compare complete interactions, including users who never open the app.

## Full-stack objective

Build the complete supported system and selectable components from declared,
pinned inputs without a preassembled ROCKNIX image or extracted SYSTEM.
Own assembly, configuration, maintenance, updates and recovery. Pin and
review unavoidable binary exceptions individually. Record why each remains.
Prove the result with a clean build, isolated runtime checks and matched
workloads. Distinguish automated evidence from pending physical acceptance.
RetroArch is one integration milestone. Apply the stages to every supported
component and core, including those whose existing interfaces we retain.

## Performance priorities

**The user never waits for work that can run in the background** (2026-12-21). Do only what the next screen or sound needs, then finish the rest
safely behind it. Work that protects data must survive the next action and hold
back power-off. [Saving behind the menu](docs/RETURN_PATH.md#saving-behind-the-menu)
is the model.

1. **Decrease latency everywhere.** Boot to usable controls, navigation,
   launch, gameplay, media response, return, wake and shutdown share one tier.
2. **Reduce memory usage.** Measure working sets, peaks and idle residency.
3. **Reduce battery consumption.** Measure energy for the same useful work
   and during idle or sleep.
4. **Reduce storage usage.** Count installed bytes, shared packs, caches and
   peak space required for a safe update.

A lower-priority gain cannot justify a higher-priority regression. Never
hide a delay by moving it to another interaction. Preserve accuracy, user
data, reliability, security, supported features and recovery at every stage.

## Engineering stages

Apply these stages to each workstream, boot and apps alike. Start at the highest layer that can
solve the problem. Follow evidence deeper and revisit earlier decisions as
needed. Workstreams can be at different stages simultaneously.

| Stage | Question | Typical intervention |
| --- | --- | --- |
| 1. System cohesion and integration | Who should own the capability? | Align firmware, services, apps and hardware. Give each resource a clear owner and failure path. |
| 2. Minimal system composition | What can safely disappear or become optional? | Remove redundant dependencies and separate meaningful capabilities into selectable packs. |
| 3. Execution and lifecycle | When must the work happen? | Eliminate waits, defer, overlap or reuse work across transitions. |
| 4. Hardware utilization | Which device resources suit the job? | Evaluate CPU, GPU, I/O, DMA, display and audio paths. |
| 5. Algorithms and data structures | Can we do less computation? | Compare codecs, indexing, verification and emulation strategies. |
| 6. Memory and data movement | Which transfers or allocations can we avoid? | Improve locality, buffer reuse, copies and working sets. |
| 7. Compilation and binary layout | What did the toolchain actually emit? | Compare compiler flags, linking, inlining and placement. |
| 8. Microarchitecture | How does the H700 execute the hot path? | Test scheduling, instruction alignment, cache effects and stalls. |

## Value and placement examples

Read each row across. Identify the outcome worth keeping, challenge how
we deliver it, then redesign the division of work. These are experiments
unless identified as existing behavior.

| Value to preserve | Assumption to challenge | Where the work could go | What would expose a bad move? |
| --- | --- | --- | --- |
| A usable first menu | All artwork has to arrive before the first frame. | [Pigeonholes](apps/pigeonholes/README.md) keeps Home in the program and reads the other pictures after applications are ready, checking input between reads. | A later first press, a blank tile with missing art, or a menu that keeps waking after the motion ends. |
| Correct controls and remaps | Each consumer must identify the built-in pad and parse a profile. | Compile one verified board definition into each consumer. Let the core consume button bits directly where possible. Apply remaps when they change and discover external pads on connection. | Lost overrides, stuck buttons after reconnect, slower navigation or gameplay input. |
| Accurate emulation and responsive audio | The frontend must receive and convert every audio block. | Let a core write into a bounded buffer owned by the audio backend. Keep proven pacing logic and perform any necessary conversion once at the output. | Underruns, drift, excess buffering, stale audio after pause or broken fast-forward. |
| Fast movie playback and reliable return | Each player must set the display mode again. | Test keeping the mode across handoff while transferring exclusive drawing rights. Let the next owner reconfigure on HDMI changes or invalid state. | A blank frame, delayed first input on return, or failure to recover after a player crash. |
| A current offline library | The device must discover every title during startup. | Let the installer generate catalog entries while it already handles files. Reconcile manual card edits in the background. Keep launch-time checks for missing content. | Stale games, missed offline additions, slower browsing or excessive writes. |
| Safe updates | Every boot must repeat all package preparation. | Build the file manifest during packaging and check staged bytes while writing them. Keep mandatory boot verification and activation safeguards. | Corruption after staging goes undetected, interrupted activation strands the device, or user data changes. |

Compare against the current path under matched conditions. Adopt a move
only with a measured gain in at least one [priority](#performance-priorities)
and no regression in a higher priority or another interaction's latency.
Report tradeoffs across all four and mark unmeasured effects explicitly.
Reject any design that breaks a required behavior. A surprising location
deserves the same test as a conventional one.

## Challenge the current design

**What would we build if we controlled both sides?** A caller may need a
file only because another component chose that interface. Trace the need
back to the user. Separate genuine constraints from choices we can change.

The early menu is the model. Browsing needs a catalog, working controls and
a drawable screen. Opening a game needs the file. birdOS puts the launcher
and a usable catalog in the early initramfs, accepts input while storage
comes online, and allows one cancellable selection. Moving the menu earlier
changed which work the user waits for. A static screenshot would fail the
same test because it cannot respond.

Apply the same test to [menu themes](docs/FRONTENDS.md#adding-a-look).
[Nightjar](apps/nightjar/README.md) can accept a selection before its
models or covers arrive. Measure the first usable frame, applications
ready and the response to a press during a picture read separately.
Compare a cold start with the return from a game, when the package is
already mounted.

Use these examples to generate alternatives. Proposed experiments still
need matched measurements before adoption.

| Stage | Example answer that crosses a boundary |
| --- | --- |
| 1. Integration | RetroArch needs the right settings. Could the build supply board defaults and the frontend layer user overrides directly? Compare against the generator after changing a controller and a core option. |
| 2. Composition | A handheld-only trace misses the TV user. Keep HDMI selectable. Test both profiles and switching back without losing settings. |
| 3. Lifecycle | A queued game needs its core before play. Could we prepare the selected core while storage finishes, leaving display and input with the menu? Test cancellation, contention and time to playable content. |
| 4. Hardware | SD reads and decoding share a CPU in the polling loader. Could independent transfers feed the decoder concurrently? Compare total load time including setup and error handling. Linux overlap alone cannot answer this. |
| 5. Algorithms | The library must reflect changes. Could installation supply an index and a background pass reconcile later card edits? Test stale entries, missing files and offline browsing before requiring a boot scan. |
| 6. Data movement | A new selection needs changed pixels. Can the renderer update the previous and next rows and reuse the rest? Compare pixels with a full redraw, including wrapping, view changes and recovery. |
| 7. Compilation | A faster render loop may enlarge the early image. Compare both linked launchers, compressed bytes, load time and response before changing flags globally. |
| 8. Microarchitecture | The wide decoder benefited from a four-byte shift in isolation. Inline barely changed. Compare final addresses and repeat across layouts before adopting padding or choosing a less sensitive implementation. |

When keeping an expensive step, explain which constraint rules out the
best alternative or what evidence is still missing. Count work moved onto
another path, including a user who cancels or never opens the app.

## Feature policy

Design for everyone who uses each supported device. A personal preset or a quiet trace cannot
establish that nobody needs a feature.

| Evidence | Decision |
| --- | --- |
| Required for normal operation, accessibility, integrity or recovery | Keep available. Protect rare failure paths. |
| No supported use after checking hardware, consumers, accessories, optional configurations and recovery | Remove with focused tests. Document the evidence. |
| Useful to some owners and substantial enough to affect capability, dependencies or compatibility | Offer a reversible choice on the [GitHub Pages configurator](configurator/README.md). Group related options into presets. |
| Routine preference or implementation detail | Keep everyday controls on device. Derive internal flags from selected capabilities. |
| Uncertain | Preserve the path and identify the test needed to decide. |

HDMI is already listed as untested. A meaningful emulator core or settings
profile could be a grouped choice. Avoid a switch for every core flag.
Validate add, omit, upgrade and re-enable paths, including shared dependencies.
Keep saves and preferences when a component is removed. Preserve existing
installs and distinguish planned options from published support.

## Promotion and evidence

Name the workload, stage, baseline, changed path and rollback boundary.
Compare matched devices, cards, builds, content and environmental conditions.
Use paired or alternating runs. Keep outliers. Separate warm counters, Linux
markers, isolated experiments and physical observations. Host results alone
cannot establish device latency. Monitor every affected transition.

For [PPSSPP](tools/psp-cpu/README.md), compare the provider with and
without its joined CPU patch using the same inputs. Check pictures, PCM
and machine state byte for byte. Report translation on picture 1 separately
and keep the slowest later picture. The isolated trial reduced processor
time on both threads. Check the integrated build for long frames and
driver waits on the same scenes before attributing that gain to it.

Use the metric definitions below. Establish margins from control variation and
instrument resolution. Screen with 20 boots, require at least 60 for boot
promotion, 100 events per UI scenario and repeated cold/warm provider runs
as applicable. Require a demonstrated target gain with higher priorities
and other latency paths preserved. Neutral correctness and measurement
work must preserve performance. Investigate missed milestones, duplicate
launches, ownership loss and failures before promotion. Fault-test recovery
separately. Follow [deployment rules](DEV_WORKFLOW.md) and the
[accepted behavior](REGRESSION_BASELINES.md).

**One build (2026-12-21).** A change that proves stable on a device
becomes the build, not an option beside it. Consolidate other work into
that one latest build, which then serves as its own recovery image. Keep a
previous build only while a change is being verified, then remove it.

Update each workstream in place with the latest result and next decision.
Use Git for history.

### Startup

Measure the usable menu, storage and application readiness on the same
start. [Trials from memory](kernel/uboot-fast/jump/README.md) can compare
read order and scheduling. Only a start from power can establish L1 from
the button. A card error or an unexpected return to the installed build
stops the series. Check the cause and the recovery path before resuming.

The [split kernel](docs/KERNEL_SPLIT.md) and the whole fallback belong to
one build. The [native entry and continuation](docs/NATIVE_EARLY_INIT.md)
start the menu, verify the ordinary release and hand it to PID 1.
The complete script still handles exceptional starts. Compare latency
through the first useful action, including the supervisor taking over
the menu. See the [scheduling evidence](docs/APPS_READY_PATH.md).

Evaluate kernel order, card reads, CPU and memory placement, driver deadlines,
mounts and PID 1 together. For each operation identify the earliest real
consumer. Retain the protected hardware timing windows and all verification,
shutdown and recovery guarantees. Do not overlap work with DRAM training.

### Metrics

All latency metrics form one tier. A candidate targeting one of them
promotes only if every other latency metric stays inside its margin.

| ID | Metric | Start | End |
|---|---|---|---|
| L1 | Power-to-usable | Power key edge (or SoC reset) | `usable_frame_ready` |
| L1a | Pre-kernel | SoC reset | Linux `start_kernel` |
| L1b | Kernel-to-usable | `start_kernel` | `usable_frame_ready` |
| L1c | Storage readiness | `start_kernel` | storage ready (gates early launches) |
| L1d | Application readiness | `start_kernel` | application readiness published |
| L2 | Shutdown | Bird accepts the shutdown action | Last kernel record before power-off |
| L2p | Perceived shutdown | Bird accepts the shutdown action | Backlight off |
| L3 | Content launch | evdev timestamp of the launching press | First content frame presented |
| L3c | First launch after boot | as L3, first launch of the boot | as L3 |
| L4 | Return to menu | evdev timestamp of the exit chord | Bird regains responsive input on a correct frame |
| L5 | Navigation | evdev timestamp of a D-pad press | Launcher framebuffer commit for that press |
| M1 | Menu-idle memory | `MemAvailable`, `Slab`, per-process PSS/USS at settled menu idle ([current state](docs/IDLE_MEMORY.md)) | |
| M2 | In-content memory | Same, during each provider's representative state | |
| M3 | Kernel footprint | Kernel `Memory:` line and reserved regions | |
| P1 | State energy | Battery-path average power per fixed state over ten-minute windows | |
| P2 | Wakeups | IRQs/s, context switches/s and per-task runtime | |

Report median and spread per metric. Report L3 and L4 per provider
(RetroArch with at least two cores, PPSSPP, DraStic, OpenBOR, MPV, one
native port), cold and warm separately.
