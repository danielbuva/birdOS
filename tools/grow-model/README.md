# Can the first start always finish filling the card?

A new card's data partition is small, and `launcher/bird-grow.c` lets it fill the card at the first start.
`model.blood` describes that order with up to two power cuts anywhere, also in the middle of a write, on a card whose
first boot region is good or damaged.

It asks that one good boot region is always left, that the folder never names an unfinished map, that the partition
grows last, and that a growth that failed is tried again.

| Tried | Result |
| --- | --- |
| As it is | Holds, 105 states |
| The spare region always first | With a damaged first region and one cut, none is left |
| The entry before the map | It names an unfinished map |
| The partition length first | It is larger than its file system |
| The program is removed after a failure | The card stays small for good |

The second row was the code until 2026-12-26. The first region has to be damaged already when the card is new,
and a cut has to hit the 6 KiB of the spare. The real code is stopped at every one of its writes, with a
good card and with either region damaged, in `kernel/rocknix/tests/test-bird-grow.py`.

Not described: how exFAT is laid out (that test asks `fsck.exfat`), resizing the partition while Linux runs, and a card
that says a write is safe when it isn't.

Run it in a copy of this folder: `blood test --show-output`.
