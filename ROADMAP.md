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

Apply these stages to each workstream. Start at the highest layer that can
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

## Active workstreams

**Start here — independent system composition and native emulation (1–2).**
Resume from the [source handoff](docs/SOURCE_SYSTEM_HANDOFF.md),
[C measurements](docs/BOOT_TO_GAME_HANDOFF.md), [source recipes](tools/system/README.md)
and [ownership map](ROCKNIX_AUDIT.md). Source-built RetroArch with
Gambatte and MPV with bird-kiosk ran in separate roots on C. Warm GB
selection to buffers was 884 [878–906] ms vs 1020 [999–1026] ms for
the reference, four each. The first corrected MPV run was slower at
1745 ms. Storage placement, settings and cache state differ. Keep the
installed paths. All 35 core candidates loaded, with gameplay and
persistence evidence limited to GB. Source services now reach application
readiness through the virtual FAT handoff (6a604d9). C ran isolated
KOReader page turns and the three hard-float core probes. Private
configurator packs and the separate signed restart and repair rehearsal
passed (212dfff, 015c30b). Lookup now opens one H700 profile instead of
scanning 517 when there are no overrides. C headless 60-frame process
lifetimes fell from 920 to 694 ms median, 12 each (ae087d9).

The source fallback now shares save routing, preserves failure status and
skips absent session deletes (13a17c9). C RAM misses fell from 72.8 to
48.1 ms median, eight each. Source DHCP ownership, USB SSH, Bluetooth
agent and bond path passed guest checks (433f9f6, 13a17c9). All 108 offline
codec outputs matched on C (b5ed86e). Radio, audible timing and installed
behavior remain open. Next challenge the need for persistent session
flags, launch-time discovery and multiple settings producers together.
Measure the surviving path on matched read-only roots through first frame,
save and return. Keep the installed trust policy unchanged.

**Input case study.** Compare the one-profile control with a built-in mapping
generated from the board contract. Keep device opening, reconnect, custom
bindings, accessibility, external pads and guest-specific semantics correct.
Trace through the core to the affected frame. Evaluate a thinner Libretro
path or direct calls where useful. Keep the same emulation code for comparison.
Check boot and menu latency independently. Avoid extra idle work or IPC.

| Workstream | Next decision |
| --- | --- |
| Application readiness and return | Compare native configuration layers with validated user overrides. Trace queued, cancelled, first, repeat and failed launches through input, sound and exact return. |
| Gaming | Compare pacing, input response, audio and sustained speed. Review each supported core for specialization. Preserve accuracy, states and saves. Avoid per-title fixes. |
| Listen, Watch, Read and ports | Measure first sound, seek, sync, readable page, resume, shared kiosk ownership and idle costs. Keep changes common across ports. |
| Boot and firmware | Continue clean early I-cache validation after the instrumented C result. Investigate SD stalls, overlap and handoff without weakening verification. Compare full journeys. |
| Power and controls | Investigate the unexplained rapid resuspend restart. Verify reconnect, charge policy, wake and shutdown across providers. |
| Configurator, updates and recovery | Verify [component sets](docs/COMPONENTS.md), [persistent state](docs/DATA_V1.md), signed migration, interruption and [repair](docs/OFFLINE_UPDATE.md). Resolve capacity, trust and recovery before provisioning. |

Use and improve the [A53 optimizer](tools/a53/README.md) across all stages.
Extend it for real gaps. Validate isolated findings on integrated workloads.
Keep analysis optional and timing flags advisory.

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
