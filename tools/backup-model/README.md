# Can the second card give back the last save state?

Backup (`tools/apps/sync/sync_spare.py`) copies save states to a card in the second slot, and brings back those
that are missing here. `model.blood` describes one state and one copy of it, with a bad write, a full or pulled card,
a crash or a power cut between any two steps, and one more try.

It asks that a finished backup holds the newest state, that a damaged copy never takes its name, and that bringing
back never replaces a state that is here.

| Tried | Result |
| --- | --- |
| As it is | Holds, 110 states |
| Matching size and date are enough to skip a copy | A changed state is skipped |
| What was written is not read back | Damaged bytes take the name |
| Bringing back trusts the list made before the question | A newer state is replaced |

Two different states can have the same length and timestamp. The clock can
repeat, exFAT keeps hundredths of a second and FAT keeps even seconds. When
both fields match, Backup compares both files in 64 KiB pieces before it
skips the copy. A read error leaves the old copy in place and is reported.
This adds reads for apparently unchanged states on both cards. After a game,
only the selected titles take part. The host cases in
`kernel/rocknix/tests/test-app-backup.py` cover matching metadata, rounded
times, a difference beyond the first piece, a full card and failed reads.

A lookup that fails
cannot establish that a state is missing. The code stops before making a
copy in that case. `test_state_lookup_failure_is_not_an_empty_slot` checks
both cards, the folders and the last lookup after the question.

Not described: in-game saves (the [save model](../save-model/README.md)), damage to the card's folders, two programs
writing at once.

Run it in a copy of this folder: `blood test --show-output`.
