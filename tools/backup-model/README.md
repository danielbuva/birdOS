# Can the second card give back the last save state?

Backup (`tools/apps/sync/sync_spare.py`) copies save states to a card in the second slot, and brings back those
that are missing here. `model.blood` describes one state and one copy of it, with a bad write, a full or pulled card,
a crash or a power cut between any two steps, and one more try.

It asks that a finished backup holds the newest state, that a damaged copy never takes its name, and that bringing
back never replaces a state that is here.

| Tried | Result |
| --- | --- |
| As it is | Holds, 110 states |
| Two dates within two seconds are the same state | A changed state is skipped |
| What was written is not read back | Damaged bytes take the name |
| Bringing back trusts the list made before the question | A newer state is replaced |

The second row was the code until 2026-12-26: states of one game are often equally long, and a state saved again
within two seconds of the one on the card was taken for it. Now the dates have to agree as exactly as the card can
keep them. On a FAT card that is two seconds, so there the gap stays for two states saved in the same two seconds with
a backup in between, which nobody can do by hand. The real code is tried in
`kernel/rocknix/tests/test-app-backup.py` (`test_states`). A lookup that fails
cannot establish that a state is missing. The code stops before making a
copy in that case. `test_state_lookup_failure_is_not_an_empty_slot` checks
both cards, the folders and the last lookup after the question.

Not described: in-game saves (the [save model](../save-model/README.md)), damage to the card's folders, two programs
writing at once.

Run it in a copy of this folder: `blood test --show-output`.
