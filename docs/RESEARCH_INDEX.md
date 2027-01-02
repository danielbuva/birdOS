# Engineering research and validation

These pages record measurements, source reviews, experiments and proposals.
Their own dates, evidence labels and dispositions apply; an experiment is
not necessarily in the current build or installed on a handheld. See the
[roadmap](../ROADMAP.md) for the current product state.

## Durable external contracts

- [Conformance references and card-file ownership](reference/README.md)
- [App conformance coverage](reference/app-conformance.md)
- [Supported game-system references](reference/systems/README.md)

- [H700 public facts and limits](reference/h700-public-facts.md)
- [Public H700 silicon and 12 handheld specifications](reference/bd-be-public-h700.md)
- [External multilingual screen audit](reference/bf-screen-audit.md)

- [Emulator diagnostic source and license inventory](reference/emulator-diagnostics.md)
- [Source-built native Jaxe raster witness](reference/emulator-diagnostics-native.md)

- [Nine-language menu terminology evidence](reference/menu-terminology.md)

## Build, delivery and startup

- [Host suite scheduling](CLOUD_HOST_RUNNER.md)
- [Composition reproducibility](COMPOSITION_REPRODUCIBILITY.md)
- [Signed three-build chain in an ARM64 guest](CLOUD_UPDATE_CHAIN.md)
- [Boot audit dependency disposition](BOOT_AUDIT_DEPENDENCIES.md)
- [SYSTEM dependency inventory](SYSTEMD_DEPENDENCIES.md)


### Startup scheduling: next matched comparison (AF1–AF7)

**Analysis, proposed / needs-owner-review, 2027-01-01.** The active
HARD-start revision already reviews 22 candidate startup changes. Its
[pinned comparison](https://github.com/danielbuva/birdOS/blob/878f4fb53dc8685377969cbe7bb0dbda0ff4cbf7/docs/APPS_READY_PATH.md#L848-L869)
counts 16,335,165 → 3,602,371 user instructions (-77.95%), 4,351 → 1,765
system calls (-59.4%) and 72 → 69 ordinary read requests (-4.17%), one
guest run per arm, zero writes. The
[method](https://github.com/danielbuva/birdOS/blob/878f4fb53dc8685377969cbe7bb0dbda0ff4cbf7/docs/APPS_READY_PATH.md#L464-L514)
counts early `/init` up to final PID 1 entry, not ready applications. It
excludes Linux work and uses the same single-TCG-thread configuration.
The owner's historical paired unit trials have storage earlier 12/12
but a longer storage-to-app stamp 12/12. Do not count guest instructions
or earlier storage as a completed readiness improvement.

A new source inventory of the
[early warmer](https://github.com/danielbuva/birdOS/blob/878f4fb53dc8685377969cbe7bb0dbda0ff4cbf7/tools/system/early-warm.c#L61-L82)
and
[later warmer](https://github.com/danielbuva/birdOS/blob/878f4fb53dc8685377969cbe7bb0dbda0ff4cbf7/tools/system/bird-ready.c#L604-L625)
finds 26 of 28 planned later path operations overlap: 15 of 17 content
paths and 11 of 11 metadata paths (normalize the existing pico-8 alias).
Only `bird-controller-profile` and `bird-sleep.conf` are unique content
paths in the later warmer. Early readahead/lstat and later
load/readlink/stat are not the same calls, and overlapping hints are not
evidence of duplicated physical reads. Earlier documented secondary
warming was associated with 26 ms versus 58 ms mount duration; benefit
at the actual consumer is unknown.

After consolidation, compare ordinary matched guests with both warmers
versus early-only (hint/lookup operations, not the actual storage/config
checks). Keep verification, fallback, exact input/menu behavior and all
electrical windows. Measure requested bytes, card commands, first
interactive menu, storage ready, app stamp, first picture and sound
separately. Compare a queued utility and ordinary emulator launch too:
common idle-priority game prefetch does not use all of the selected-game
foreground cancellation conditions. A consumer-aware schedule could
suppress unneeded hints without moving verification or waking another
process. The current start model excludes card contention and elapsed
time; only deterministic consumer-order checks belong in it. No startup
source changed; the active owner must integrate and validate any trial.

## Device, storage and idle behavior

- [Late Bluetooth LE gamepad after pairing](BLUETOOTH_LE_PAIRING.md)
- [exFAT upstream maintenance](EXFAT_UPSTREAM_MAINTENANCE_REVIEW.md)
- [Maintenance sequence](MAINTENANCE_ORDER_REVIEW.md)
- [MMC host and SD cache maintenance](MMC_HOST_MAINTENANCE_REVIEW.md)
- [MMC new-request reset](MMC_REQUEST_REVIEW.md)
- [SDIO driver reliability](RTW88_SDIO_MAINTENANCE_REVIEW.md)
- [Idle timer attribution](IDLE_TIMER_ATTRIBUTION.md)
- [Idle deadlines and wake-up work](IDLE_WAITS.md)
- [PipeWire ALSA quantum-growth wake correction](PIPEWIRE_WAKE_REVIEW.md)

## Games, graphics and emulators

- [First-game prefetch: rejected broad-warmup trial](FIRST_GAME_PREFETCH.md)
- [First Game Boy launch: library byte budget](FIRST_GAME_LIBRARIES.md)
- [Game settings owners](GAME_SETTINGS_OWNERS.md)
- [Flycast AICA logical flags](FLYCAST_ARM7_REVIEW.md)
- [Flycast depth-only comparison](FLYCAST_DEPTH_REVIEW.md)
- [Gearsystem fresh-ROM initialization](GEARSYSTEM_STARTUP_TRIAL.md)
- [Panfrost GPU texture copy](MESA_GPU_COPY_REVIEW.md)
- [Mesa indexed-draw investigation](MESA_INDEX_TRIAL.md)
- [Panfrost cached CPU mapping](MESA_MAPPED_BO_REVIEW.md)
- [Emulator defaults on a stickless handheld](STICKLESS_EMULATORS.md)

## Interface and display

- [Sideways panel proposal](ROTATED_PANEL_PROPOSAL.md)
- [Screen-sized art and generators](SCREEN_ART_DIMENSIONS.md)
- [Native text layout audit](SCREEN_TEXT_AUDIT.md)
- [Translation key inventory](SCREEN_TRANSLATION_INVENTORY.md)
- [Square 720×720 game-picture geometry](SQUARE_GAME_FIT.md)

## Model coverage during consolidation (AG2)

**Host/source audit, needs-owner-review.** At the January 1 cutoff,
twenty tracked Blood-model mark manifests cover 691 saved keys. The
current registration has 689, with the sole missing registrations
`tools/pip/bird-pip.c:forget_sticks` (78572f4c985a2278) and
`stick_move` (a25543fb8f923d5b). Both remain in the source and their
hashes match the recorded keys. The [game-model notes](../tools/game-model/README.md)
still explicitly describe their stick/standby behavior. The GPU model is
the sole Blood directory without a marks manifest. The existing freshness
command checks only current keys, so it misses these removed bindings.

On the independent review branch, AA3b changed only the scan bound
spelling in `volume_pressed`; the generated contracts and matched
ARM64 builds retain the same behavior. Refresh that one source mark.
`python3 -B tools/model-marks.py`, `python3 -B tools/start-model/gen.py --check`
and the ordinary device-contract gate pass. This is not a Blood replay.
Re-register the two PiP keys and require exact saved/current key parity
after the startup owner's concurrent marks-tool integration. Do not
re-mark unrelated models without matching their actual source contracts.

**Post-consolidation check (main 11c4929f, merge 66a3317d).**
The owner has restored both PiP registrations. The exact recorded/current
key and value comparison now matches all 712 keys (648 non-start and 64
start), and both freshness commands pass. The GPU model directory still
has no marks manifest; this is a source-coverage follow-up, not proof of
model correctness. No replay was run.

**AG2/AG3/AG4, host source check (current main feaacd2b).** The same
648 ordinary model bindings and 64 startup bindings match exactly
after the second consolidation. Both existing freshness commands
now compare the saved and current key sets in both directions, not
only the current keys, so the previously observed two missing
registrations could not silently disappear from the check again.
No model contract, source implementation or saved digest was changed.

The existing startup service table models owner/readiness order;
the game model owns menu overlap/return and the jobs model owns
background download and radio-page suspension. These model boundaries
do not by themselves express simultaneous full-system page-cache
pressure across processes. The capacity observations in
[Idle memory](IDLE_MEMORY.md), ordinary app/return fixtures and
[launch policy](COMPONENTS.md#integrated-early-graphics-with-optional-providers-ab7)
check independent contracts, not a combined proof. A positive
matched disposable source-system replay should cover one accepted
game while a normal background job yields, then ordinary exit,
restored menu and job continuation. Repeat at both RAM capacities
with the same user-visible outputs and unchanged owner identities.
This needs the actual integrated SYSTEM/approved replay environment;
no new Blood execution, fault injection or shutdown/save-owner
experiment was run. Retain the GPU binding gap rather than invent
unreviewed source hashes.

## Architecture-first closeout (AA–AH, 2027-01-01)

**Analysis / needs-owner-review.** The independent review of the current
order is complete at main `feaacd2b`. This is a ranked set of remaining
engineering opportunities, not a statement that any of these designs
are installed or that cloud counts predict handheld milliseconds.

| Rank | Boundary to reconsider | Different architecture and why | Next evidence / owner |
| --- | --- | --- | --- |
| 1, latency | Boot work and consumer scheduling | Instead of adding another warmer, have a single consumer-aware hint plan, with foreground demand able to suppress work that is no longer useful. 26/28 later hint paths overlapped early ones; the earlier instruction reduction did not establish app readiness. | AF comparison above: same verified image, card reads, menu input, storage, application and game-ready stamps, old/new boot owner. Keep verification and hardware timing intact. |
| 2, latency | Game launch, resource and provider ownership | Pass selected, verified provider capability through the existing launch plan, rather than inferring it from a path or repeating configuration reconstruction. Let native and packed providers share the same legitimate fast eligibility; preserve live optional settings. Retain reusable resources only when ordinary return and the first subsequent request improve. | [AB launch work](APPS.md#launch-work-ab1ab7), [integrated pack policy](COMPONENTS.md#integrated-early-graphics-with-optional-providers-ab7). Actual verified SYSTEM/provider launch and return, sound/graphics/controller ownership, normal save drain and exact compatibility need integrated owner trials. |
| 3, latency/memory | Cross-device specialization | Generate compile-time facts from existing reviewed device contract, not runtime device names. Share source algorithm, not unused asset sets or executable paths. H/28 equal-display narrow groups and SP label-only control were exact across 90 links; SP no-stick/menu-M differences are intentional. | [Device contracts](../devices/README.md). Per-device complete inventories, panel/revision, PortMaster and PPSSPP physical behavior, existing input-tester size gate. |
| 4, latency/memory/storage | Optional dependencies and build phases | Close selected consumers before acquisition/compilation, emit only the selected verified artifacts; one shared dependency closure rather than provider copies or runtime discovery. Reader/DS fetch now omit 20 unrelated input checks each. Guide rich-page and SDL-extension split still need explicit build selection instead of ambient source cache; no fake removal of shared dependencies. | [Build inputs](BUILDING.md), [components](COMPONENTS.md). Buildroot show-info and installed selected-provider/ABI/manifests from actual independent SYSTEM, with smallest and largest approved selections. |
| 5, memory/latency | Process resources and filesystem backing | Borrow unchanged pixels/directly consume the final representation before adding caching or a persistent process. Photos exact identity removed scratch and reduced scaled work; Moonlight eliminated repeated canvas calls. RAM backing vs reclaimable disk cache is a separate choice; the language slice was rejected for guest memory regression. | [Memory/backing](IDLE_MEMORY.md), [Photos evidence](../apps/photos/README.md). Measure actual cold/warm peak, mapped vs unmapped cache, renderer and decoder correctness; existing full-system V4 ceilings remain. |
| 6, battery while preserving latency | Repeating foreground/background work | Subscribe to the already-owned progress/child transition or use the next real deadline, not a generic interval; keep audio warm only for its deliberate consumer. Guide's 150 ms recurring wait was removed; Battery and paused Clock probes found quiet existing behavior. | [Idle waits](IDLE_WAITS.md). Real service lifecycle and accessory/panel activity, suspend/return, actual energy and first request. No new electrical or hardware power policy. |
| 7, storage | Writable ownership and data movement | Keep immutable defaults in their verified provider and measure mutable owner deltas, not raw image length; hardlink accounting separates shared file bodies from equal independent copies. Consider a per-owner quota architecture only after full allocation/recovery comparison. | [Storage](STORAGE.md) and [components](COMPONENTS.md); actual per-device allocated bytes, update and emergency reserve, ordinary progress/recovery. No partition or production trust change. |
| 8, verification | Separate work counters, concurrency and latency | Reuse the new [first-screen paired harness](../tools/apps/first-screen/README.md) for real first picture and input markers rather than treating a synthetic dispatch total as elapsed time. Combine ordinary source model guards with matched actual integration; do not invent a new model framework. | Hosted matched 78/78; seven earlier regular host failures pass local replay on newer integration. Actual full newer hosted run, GPU source bindings, and whole-system ordinary concurrent memory/ownership replay remain. |

**Queue disposition.** AA cross-device audits/checks, AB isolated
ordinary selection and policy improvements, AC rendering/memory,
AD quiet activity, AE selection/footprint, AF startup analysis and AG
verification are recorded in their existing engineering pages. AC1
(language compacting), two small-player alternatives and several
Photos alternatives were explicitly rejected against the existing
latency/memory gates; earlier broad prefetch remains rejected.
The actionable independent cloud queue is exhausted. Complete Y1/Y3,
actual built 1/2 GiB and per-device SYSTEM images, native packed
provider execution, source dependency closure/SDK builds, and
combined startup/pressure/return ownership remain dependent on
approved integrated inputs or owner-run hardware trials. Do not
claim these passed or change protected behavior just to clear the list.
