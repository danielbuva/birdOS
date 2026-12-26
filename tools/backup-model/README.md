# Can the second card give back the last save state?

A completed backup of a stable state should contain those bytes. A bad temporary must never
replace a good copy. Bringing a state back must leave one already here alone.

## Steps in the source

- **Compare** covers `tools/apps/sync/sync_spare.py` in `state_places`, `states`, `stale` and
  `back_up_states`. Equal size and dates within two seconds, inclusive, skip the copy.
  `apps/backup/backup_app.py` in `Backup.after` reports only the count left for lack of room.
  `tools/apps/sync/sync_screen.py` in `App.sync` and `report` finishes the run.
- **Copy, BadWrite, Verify, Replace, Sync** follow `back_up_states` and `write_on_card`,
  including `tools/apps/sync/sync_engine.py` in `write_new` and `sync_dir`. The card is
  asked to discard the cached bytes before the read. A bad read is an injected error.
- **Stop, Rollback, Retry** put a full card, pull, crash or power cut around those calls.
  A kill keeps visible names. At power loss a rename awaiting directory sync can also disappear.
  Retrying starts a new call with the same source and the surviving backup.
- **Missing, Returns, Bring** cover `Backup.bring`, `missing_states` and `bring_states`. A fresh
  first card needs the copy. An independent file may appear before the person confirms.

## Host result and scope

Blood 0.0.21 found the skipped state in one step. It found no violation with unambiguous
metadata (67 states) or the proposed byte comparison (110 states). Removing readback let bad
bytes take the name in four steps. Skipping the last existence check let a restore replace a
new state in eight steps. All five tests returned the expected verdicts.

One stable source, one destination, one retry and one restore. No concurrent writer inside the
last check and rename. Slow I/O allows interruption between steps. Assumes atomic replacement and
honest flushes. Restore publication uses the same helper and is collapsed to one successful call
or stop. Excludes directory damage, case collisions, mounts, player selection and in-game saves.
The [host probe](probe.py) uses only three-byte fixtures.

See [findings and suggested changes](FINDINGS.md).

## Run it

Blood 0.0.21, from this folder, one package at a time. The lockfile pins the same
`pkg/verify` as the existing models. [Limits and test conventions](../BLOOD_COVERAGE.md#limits).

```sh
python3 -B ../backup-model/limit.py "$HOME/.blood/bin/blood" test --show-output
```
