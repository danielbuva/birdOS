# Task 38 — defensive qualification inventory (analysis only)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Reviewed main 812a93cf9ad82db94c0be06dffbcbb73529650fc. No parser audit,
mutation/fuzz campaign, new input generation or device execution was
performed here. This inventory cites checked-in unit/guest coverage and
proposes ordinary validity and preservation assertions for owner review.
It does not claim task 38 acceptance, exhaustive test coverage or
production security clearance.

| Input boundary | Existing test/source evidence | Proposed benign acceptance / rejection invariants |
| --- | --- | --- |
| Card library catalog and index | docs/LIBRARY_INDEX.md; kernel/rocknix/tests/test-launcher-catalog.py (normal format, deterministic output, supported capacity and identity); test-bird-library-index.py (empty card, generated header identity, 10k paths, add/remove, unchanged reuse, interrupted publication); launcher-runtime-host.c's card-catalog test seam; tools/cloud/library-catalog-host.c and check-library-guest.py test actual loader/path lookups from genuine generated catalogs. Task 46 recorded nine cases each on VFAT and exFAT and independent filesystem checks. | For supported ordinary writer output, generated file, host loader and installed readback yield the same entries, order, display names and identities. Empty and small library fixtures remain usable; unsupported documented versions are reported and do not substitute unaccepted table data or change the previous usable catalog. Repeated acceptance/reload preserves user Favorites and settings. Use normal generated catalogs, not bespoke reader inputs. |
| Signed OS build description and rescue | kernel/rocknix/tests/test-offline-build.py (trusted-key fixture, OpenSSL signature parity, loader compatibility, complete update/retry/repair and unchanged refusals); test-bird-rescue.py (updater/rescue agreement, normal repair, unchanged card refusal, trusted key replacement, offline spare, variant/data preservation); test-offline-transaction.py and docs/OFFLINE_UPDATE.md; current Task 35 signed synthetic chain guest is a distinct lifecycle gate, still in progress per board. | Compare Python and rescue clients on one canonical generated description for an approved build and one normally generated but unsupported release or configuration. They agree on supported compatibility and authorization while independently retaining signature verification. A read-only decision never mutates the card, trust, selection or receipt; unsupported/stale update preserves the complete prior accepted state. Repeat accepted repair with an ordinary retained receipt and verify identical file inventory and user bytes. No production trust or keys. |
| Pack manifest / managed component header | kernel/rocknix/tests/test-offline.py (pack assembly, dependencies, signed metadata, compatibility and native provider routes); test-release-pack-assets.py (exact staged asset inventory and manifest publication gates); test-delivery.py (selected release, offline import/retry, replaced signers and atomic package handling); docs/COMPONENTS.md. Board task 44 also verified seven extracted mixed-compression archives using the generated inventory, but that is not a runtime-launch replay. | Canonical package generated from reviewed selection mounts only the intended compatible managed provider and matches its manifest identity; selected dependencies and metadata travel together. Missing optional selection is normal, not implicit authorization. A package for a different supported configuration or version is declined without changing the previous provider, data directory or selection. Normal remove/reselect or offline reinstall preserves ownership. Keep transport metadata and runtime matching independently checked. |
| Save/state header and provider compatibility | tools/system/check-save.c and check-resume.c (existing host publisher/main-thread fixtures invoked by test-source-system.sh); check-saves.py, check-pairs.py (authored game progress, paired state and battery data through actual frontend), check-migrate.py, check-drastic-save.c, test-state-formats.py and docs/DATA_V1.md. Documented arm64 container migration across earlier authored build outputs covered NGP/mGBA/PokeMini/Handy; not a real card or all cores. Task 39 RAW boundary cases cover publisher interruption, not serialization/header acceptance for other formats. | Round trip using authentic state written by the supported frontend/core on disposable profile, assert battery and state identities, normal reopen and exact prior bytes. Match provider/state ABI explicitly; normally generated state from an incompatible provider/declared format is refused while original progress remains intact. If a complete newer battery file is selected, preserve the older state as specified; do not silently combine unrelated progress. For same-provider supported restore, compare meaningful progress and original bytes, not just success status. Confirm per-core compatibility with owning session. |

Owner review still required:
- Catalog owner: reconcile generated-format contract with native adoption and
  visible recovery message, including preservation of last usable table.
- Updater/rescue owner: establish canonical-fixture agreement in both
  independent verification paths with current supported versions and retained
  receipt, and complete guest lifecycle/readback evidence.
- Component owner: actual canonical split image/native pack acceptance,
  selected provider and dependency pairing, configuration/data preservation.
- Save owners: authentic per-format examples, versioning decision and
  provider migration/rollback behavior. Do not infer all-core compatibility
  from one core or a publisher-only test.
- Across paths, distinguish unsupported documented input/outcome, ordinary
  I/O failure and facility skip; retain previous data and report errors
  independently. Record test revision and host/guest environment. Do not
  label these checks a fuzz campaign or measured parser assurance.

All evidence is source/board analysis except explicitly cited earlier
verified host/guest results. No new executions or production edits.
