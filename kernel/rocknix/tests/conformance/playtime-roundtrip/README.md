# BA3: ordinary playtime cross-version round trip

Run from the checkout root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-playtime-roundtrip.py
```

Requires native Linux C compiler, Git with the named previous revision
available locally, and tar. All programs run as an ordinary process on
temporary copies of fictional input data. No version-specific private
functions, structures or performance metrics are consulted.

The first complete boot is the existing [BA2 fictional journal](../library-state/playtime-ordinary/play-log).
Its [historical folded totals](../library-state/playtime-folded/playtime-totals)
were written by the actual prior full CLI, revision
`fbad8220adc54f65e3c86fc00beac6ea9eda2464`. The test builds that earlier
program from its Git archive in temporary storage, and today's complete
stand-alone CLI from the current checkout. Neither CLI is mocked.

For each direction (earlier writer → current reader, current writer →
earlier reader), the first program writes the initial totals, the
second reads the resulting ordinary history and the retained journal,
and then a second complete fictional boot is appended. The second
program folds that new history into the first one's output. Finally the
first program reads that combined history back. On the second day,
player 1 adds 20 seconds and player 2 adds 30 seconds. Shared day-2
screen time is 75 seconds and play time 50 seconds. Both people's
lifetime totals and launch dates, per-day records and folded boot
identities are specified in [meaning.json](meaning.json).

Check all 16 complete external reports and ordinary persisted totals
records. First-fold bytes equal the actual earlier fixture; final
totals bytes are identical in both directions, including the per-player
UTF-8 address and first/last play times. Reading the historical and
current history/journal together cannot double-count either complete
boot in this fixture.

These are comparisons of two real versions on a small normal
completed-log history, not prospective compatibility with an unknown
future writer. They establish ordinary logical read/write interoperability,
not physical power-loss durability, filesystem error handling, interrupted
writes, real saved games, or on-device profile/mount behavior. No such
experiments were performed.
