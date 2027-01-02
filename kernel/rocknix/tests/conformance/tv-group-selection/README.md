# CB TV ordinary group-selection work

**Host and ARM64 user guest, Jan 2 2027.** The actual parser counts
appended members of each group. A group-only selection can finish at the
last member with a local output counter; all-list and text-search paths
retain their original selection loop. No new retained index or state.
Only fictional channel lists and private rendered frames; no stream,
service, network, installed settings, device or user data.

`python3 -B kernel/rocknix/tests/test-tv-group-select.py` passed
360 exact row-order checks and 510 exact raster comparisons across ten
languages and three panel shapes. It tests ordinary replacement/reparse,
nonadjacent repeated groups and both supported group representations.

Reproduce the integrated first-picture comparison with pinned Clang/LLD
19.1.7 and QEMU user 10.0.13, both versions linked with the same kit:
```sh
git show 77f58533:apps/tv/app.c > /tmp/bird-tv-baseline.c
python3 -B kernel/rocknix/tests/compare-tv-group-route.py --repo . \
  --baseline-app /tmp/bird-tv-baseline.c --candidate-app apps/tv/app.c \
  --fixture kernel/rocknix/tests/tv-group-select-route-guest.c \
  --cc /path/to/arm64-clang --qemu /path/to/qemu-aarch64
```

All eight matched guest full-screen frames have identical bytes. The
first-picture interval begins at channel_list and ends at its first wait.
Integrated guest dispatches on the 10,002-channel / four-channel fixtures:
1: 937443 -> 827569, pixels_sha256=73913552eecd1f640b58ff81dcfef72cefc5d2e55838d205acff2dcbc8630174
2: 816514 -> 736502, pixels_sha256=1dad43d6ff679ea2791cc81e4a630320bf640e3d5175480779e6076ae0da7629
3: 985431 -> 935419, pixels_sha256=2c27d5ba15e01af496a4cae013fb29b5b39e351ca83ecae1bf842f3679dcf1d3
4: 793407 -> 743401, pixels_sha256=f692d05c01328c37bd1b0d9a03c86a20aeeb01feab941db884a2416ed9174807
5: 683429 -> 683395, pixels_sha256=f692d05c01328c37bd1b0d9a03c86a20aeeb01feab941db884a2416ed9174807
8: 683429 -> 683413, pixels_sha256=f692d05c01328c37bd1b0d9a03c86a20aeeb01feab941db884a2416ed9174807
all: 825312 -> 825312, pixels_sha256=2c27d5ba15e01af496a4cae013fb29b5b39e351ca83ecae1bf842f3679dcf1d3
search: 2555882 -> 2555884, pixels_sha256=2c27d5ba15e01af496a4cae013fb29b5b39e351ca83ecae1bf842f3679dcf1d3

Six actual normal group routes improve; All Channels is unchanged.
Search has +2 one-time dispatches in approximately 2.56 million
(0.00008%), no meaningful latency conclusion. Absolute counts can differ
with the guest invocation; these are not physical device timings.

Rejected: an earlier per-iteration bound regressed direct near-end
100129 to 130130 and last 60252 to 90260 dispatches. Append with the
existing rows counter, pointer-end, and density threshold variants also
regressed dense/last direct cases. The local counter version retains
the original unfiltered/search loop for other cases; a direct artificial
constant-null specialization still regresses dense 100129 to 110096
and a four-channel dynamic direct selector 282 to 291, whereas the
actual first-picture routes all improve. No search specialization
retained (larger and not validated on all routes).
