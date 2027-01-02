# BA3: ordinary bidirectional Clock exchange

Run from the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-card-clock-roundtrip.py
```

The current Clock executable and the earlier executable built from
`c78ca27eb7e3f79cb8dd0194d360ef82574b8ffb` use the same disposable file
home in turn. In one chain, the current version creates a Calendar
preference, the earlier version reads and edits it, then the versions
alternate twice more. In the other, the earlier version edits an
eight-disabled-alarm fixture with a paused timer, followed by three
alternating edits. Each pressed X adds exactly 60,000 milliseconds; the
app does not start the timer. Calendar writes change the first weekday
only. Each paused write is followed by a normal exit and a reopen in
the same executable, reproducing its settled picture. Revisions are
not required to use the same artwork.

All state is new and disposable. Each write is produced by the real
UI, not by a helper invoking a private serializer. The external file
semantics and expected original data are in [MEANING](MEANING.md) and the
[reference](../../../../../docs/reference/card-app-state.md).
This verifies an ordinary historical/current cross-version roundtrip.
A future build, a card, an active alarm, a countdown, actual elapsed or
power-off behavior, interrupted writes and low-level storage guarantees
are not established by this test. It does not use a real RTC or any
audio/network/service endpoint. Missing historical source is an
explicit skip, not a pass.
