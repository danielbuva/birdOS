# birdOS roadmap

Build one coherent console experience for RG34XX-SP owners. Start with the
whole interaction, from the user's action to the result they can see,
hear or control. Use the stages to decide where to intervene and the
performance priorities to judge the outcome.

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

Design for all RG34XX-SP owners. A personal preset or a quiet trace cannot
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

## Current state

| State | What it is |
| --- | --- |
| Installed reference | C runs `v6.23-packs1` with the one-copy loader. A and B are recorded as `v6.23-full`. B carries the experimental safe-mode loader `7b370b2a…` since 2026-12-19. The promoted release is in [ACTIVE_PATH.md](ACTIVE_PATH.md). |
| Integrated development build | The independent system, `239f7e24c6d0-multilib-a5c3eea0d1f6`. It passes host tests and virtual boots. Incremental, never installed or booted on a handheld. [State, limits and measurements](docs/SOURCE_SYSTEM_HANDOFF.md#state-on-15-december-2026). |
| Experiments | The loader candidate in the [boot contract](docs/BOOT_CONTRACT.md#cold-start-of-the-candidate-on-b-experimental) and single-core trials in the [runtime evidence](docs/BOOT_TO_GAME_HANDOFF.md). |

Stage 1 is open. The system has one owner per resource in source, but no
single build has yet been shown to boot, launch, save, update and recover
on a handheld.

## Active work

Ranked by demonstrated importance. Every item can proceed without dani
except where the last column says otherwise.

| # | Work | Why now | Next step | Needs |
| --- | --- | --- | --- | --- |
| 1 | **Save integrity** | [Mixed generations](docs/BOOT_TO_GAME_HANDOFF.md#mixed-save-generations), the [NGP and GBA flash losses](docs/DATA_V1.md#managed-core-ownership), nested managed saves and stale rewind records are fixed in source, not installed. The resume policy survived a kill before every file change in a container. PokeMini and Handy now use the same writer. DS, Dreamcast, arcade, disk-system and PICO-8 states now name the private files they belong with, including the shared Dreamcast cards and MAME's nested folders since 2026-12-19. Recovery is quiet outside test builds. Held and refused resumes now preserve the newer cartridge through a periodic save. | Fix DeSmuME writing old backup bytes on explicit slot load. Coherent exits on C are within noise, and a changed battery adds about 5 ms. Test real flash saves and power cuts on exFAT. Real DeSmuME, FinalBurn Neo and MAME cores passed in a container. Flycast resumes on C since 2026-12-19. | Autonomous on C |
| 2 | **Integrated build** | A [clean rebuild](docs/SOURCE_SYSTEM_HANDOFF.md#clean-rebuild-16-december) from empty volumes passes its guests and update rehearsals. It resolves a third of the symbols at game start with full RELRO kept. On C the earlier candidate was 51 ms slower than installed. The rebuild now runs [as a whole system](docs/BOOT_TO_GAME_HANDOFF.md#whole-source-system-on-c) from RAM on C, 2.3 s faster to apps on one CPU and 3.4 MB larger. | Recover the memory. Repeat C's process comparison with the rebuild, then replace the earlier candidate. | C time. dani for any installed trial |
| 3 | **Loader** | The [packaged candidate](docs/BOOT_CONTRACT.md#cold-start-of-the-candidate-on-b-experimental) cuts U-Boot entry to usable menu from 1299 to 839 ms on B with today's files, 739 ms with zstd. A later, unpackaged build with a faster CPU clock reaches 690 ms. Its faults are bounded. Its successor with [safe mode](docs/BOOT_CONTRACT.md#the-safe-mode-loader-on-b-experimental) takes 1312 ms from power-on counter start to menu on B, against 1766 for the original (n=5 each). | Try the [smaller source kernel and archive](kernel/uboot-fast/jump/README.md#smaller-files-for-the-source-kernel-experimental) on B. More everyday boots. Then other units. The cause of rare slow card reads stays open. | dani to write a loader or change RAM training. Physical |
| 4 | **Readiness by selected action** | The menu is usable at about 2.1 s and apps at 7.2 s from the counter. A game waits for services it may not use. | A prebuilt hwdb staged on C brought apps to 3.7 s from Linux, against 5.5 s installed. Entropy is the next limit, so try its read behind the menu. In source, a queued game now starts from [its own contract](docs/BOOT_TO_GAME_HANDOFF.md#two-step-replay-and-an-earlier-game-start), 1.8 s sooner on one CPU. With a smaller audio session and fewer units it is on screen 2.9 s sooner and apps take 3.6 s. A [native owner](tools/system/README.md#one-game-one-process) for direct games brings request to sound [from 995 to 553 ms](docs/BOOT_TO_GAME_HANDOFF.md#glue-in-front-of-a-warm-game) and cleanup from 166 to 6 ms on C, in an isolated trial. [Expedited grace periods](docs/BOOT_TO_GAME_HANDOFF.md#expedited-grace-periods) take a further 85 ms off a warm launch and 130 ms off a game queued at boot. [Dropping unused frontend setup](docs/BOOT_TO_GAME_HANDOFF.md#frontend-work-nobody-uses) takes another 64 ms. The same owner [starts PSP games](docs/BOOT_TO_GAME_HANDOFF.md#psp-games) with sound at 0.48 s instead of 1.80 s. [Ports](docs/BOOT_TO_GAME_HANDOFF.md#ports) reach sound at 0.50 s instead of 1.72 s with a stand-in, and their swapped face buttons are fixed in source. Play a real port next. [Start-up](docs/BOOT_TO_GAME_HANDOFF.md#what-start-up-still-waits-for) still spends 0.4 s in systemd before any work and 0.5 s on a speaker wait the patched kernel removes. Then narrow the frontend's video, font and audio start. | Autonomous on C |
| 5 | **Restore and core correctness** | Several cores report a successful load that lost state. Others fail only in one mode. | Fix by [evidence](docs/BOOT_TO_GAME_HANDOFF.md#other-replay-controls), starting with Nestopia input and sound history. Gambatte and PUAE now report refused loads in source. Require progress the program itself produces. | Autonomous |
| 6 | **Update and recovery** | Signed updates, repair and restart points pass in guests with lab keys, including [profile, language and pack changes](tools/system/README.md) around the two-ABI image. | Test real stops and full media. | dani for public trust, kernel-size limits, data migration and automatic rollback |
| 7 | **Independent construction** | The source build still imports compatibility binaries and closed components. | Retire or justify each [named import](docs/SOURCE_SYSTEM_HANDOFF.md#remaining-imports). | dani for licensing |
| 8 | **Graphics and audio as one path** | The first game sound can stall about 640 ms. The cause is a [700 ms sleep in the codec driver](docs/BOOT_TO_GAME_HANDOFF.md#first-sound), removed in the source kernel. MPV waits without display feedback. A callback does not prove a frame or sample reached the user. | Identify each frame and sample through birdArch, then the kiosk. The kiosk now offers presentation-time feedback, verified headless only. Run the patched codec driver on a device. | Physical light and sound |
| 9 | **Power** | Standby is fast in software. Deep sleep is unproven and C reset once for an unknown reason. | Simulate lifecycle and charge faults. Keep C's CPU mask fixed. | Natural 68% restart, real interrupts and any deep sleep trial are physical |
| 10 | **Emulator architecture** | Direct linking alone did not speed play. Startup tables and unused memory did matter. | Finish the [N64 ring](docs/BOOT_TO_GAME_HANDOFF.md#resident-core-pages) first-play check and FBNeo lazy names. Keep RetroArch as the control. | Autonomous |
| 11 | **Media, reading and ports** | Isolated gains exist for MPV and KOReader. Nothing is measured to first sound or first page on an installed system. | Measure the whole path in the integrated build. Keep one kiosk path for all ports. | Autonomous, then physical |
| 12 | **Configurator and distribution** | Plans, packs and repair work privately. No public image or trust root exists. | Verify add, omit and restore against the integrated build. | dani for release, redistribution and trust |

Settled for now: no silent audio prewake, no signed-offset opcode tables, no
O3 launcher, no OpenSSL digest in the service path, no global early-ready
flag, no blanket maximum state size and no automatic rollback journal. The
measurements are in the linked evidence. Reopen one only with a new reason.

## Decisions for dani

1. **Library binding.** Whether the independent system resolves library
   functions on first use. Recommended: yes. Starts are about 42 ms faster, and
   hardening matches the installed system instead of exceeding it.
2. **Loader on other cards.** B runs the safe-mode loader since 2026-12-19.
   Whether it goes to C, A or the first image.
3. **RAM training.** Only read calibration trains today. Full training needs
   a new SPL and checks on every unit.
4. **Save recovery wording.** The newer in-game save wins and the resume point
   moves to a numbered slot, as dani asked on 2026-12-15. Settled on 2026-12-18:
   the two on-screen messages are for development. Before a public release,
   normal play and exit must never reach that state, and users must not see
   them. Power loss can still cause it, so since 2026-12-19 every build except
   our test builds recovers quietly in source and keeps the state in a slot.
5. **Dreamcast cards.** All Dreamcast games share one set of memory cards, so
   saving in one moves another's resume point to a slot. Per-game cards would
   avoid that and need existing saves copied. Recommended: keep sharing for now.
6. **X and Y.** Three components disagree on which raw key is X. One labelled
   press on a device settles it. Favorites stay on Y.
7. **Boot files and records.** Contiguous boot files, a versioned boot record
   and SPL-to-Linux boot are [proposals](docs/BOOT_CONTRACT.md#open-decisions).
8. **Going public.** Trust root and rotation, redistribution of cores and
   firmware with mixed terms, and kernel room in the 128 MiB partition.

## Needs a person at the device

Cold boot from the power button, first light, first sound, button to pixel,
real lid and power interrupts, natural charge restart, HDMI, Bluetooth,
sustained play, other units and card removal. The list is in the
[physical checklist](docs/BOOT_TO_GAME_HANDOFF.md#deferred-physical-checklist).

## Promotion and evidence

Name the workload, stage, baseline, changed path and rollback boundary.
Compare matched devices, cards, builds, content and environmental conditions.
Use paired or alternating runs. Keep outliers. Separate warm counters, Linux
markers, isolated experiments and physical observations. Host results alone
cannot establish device latency. Monitor every affected transition.

Retain the existing [measurement definitions](docs/history/ROADMAP_2026-12.md#120-metrics)
and promotion safeguards. Establish margins from control variation and
instrument resolution. Screen with 20 boots, require at least 60 for boot
promotion, 100 events per UI scenario and repeated cold/warm provider runs
as applicable. Require a demonstrated target gain with higher priorities
and other latency paths preserved. Neutral correctness and measurement
work must preserve performance. Investigate missed milestones, duplicate
launches, ownership loss and failures before promotion. Fault-test recovery
separately. Follow [deployment rules](DEV_WORKFLOW.md) and the
[acceptance boundary](ACTIVE_PATH.md#acceptance-boundary).

Update each workstream in place with the latest result and next decision.
Use Git for history. The [previous roadmap](docs/history/ROADMAP_2026-12.md)
preserves the old stage numbers and trial evidence. Its priorities and
numbering are superseded. See [the history index](docs/history/README.md).
