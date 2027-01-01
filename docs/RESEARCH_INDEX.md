# Engineering research and validation

These pages record measurements, source reviews, experiments and proposals.
Their own dates, evidence labels and dispositions apply; an experiment is
not necessarily in the current build or installed on a handheld. See the
[roadmap](../ROADMAP.md) for the current product state.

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
