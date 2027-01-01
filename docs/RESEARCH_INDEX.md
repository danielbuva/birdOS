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
