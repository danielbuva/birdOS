# Q6: app work before the first picture

All counts and times here are host evidence, not RG34XX-SP timing.
Boot/startup, theme, kernel and device behavior remain on their
owners' paths.

## Q6a — Battery: resolve a title once per contiguous play

**Verified / host.** Battery calls `load()` before the first
picture: it reads battery-log and play-log, sums the intervals, and
reads gauge capacity/status. The totals and history are needed; the
same play's title comparison on every gauge interval is not.
`history_sum` now caches the last play pointer and its resolved
title index, including the full-table outcome. The array and indices
remain live and stable during the sum. No extra allocation, lookup
table, persistent setting, file access, or data format change.

`python3 kernel/rocknix/tests/test-battery-title-work.py` uses ordinary
in-memory battery marks and play records. Compared the exact prior
header from main f77e776 with the new implementation using the same
Clang19, -O2, fixture and independent expected title order, per-title
time/percent, recent game totals and menu/sleep totals:

| Ordinary sessions / titles / intervals per session | Title string comparisons before | After | Host sum CPU median before / after |
| --- | ---: | ---: | --- |
| 64 / 64 / 16 | 33,216 | 2,016 | 148.591 / 36.023 us |
| 64 / 16 / 16 | 8,688 | 528 | 62.683 / 30.565 us |
| 140 / 140 / 4 (128 retained) | 39,040 | 9,664 | 190.764 / 86.178 us |

All totals/order match. The old implementation passes the accounting
oracle but fails the work bound. The optional measurement uses
`-DNO_COUNT -DREPORT_ONLY -DTIME_SUM` with independent before/current
builds, 41 alternating process pairs, timing only the sum with
CLOCK_PROCESS_CPUTIME_ID. It excludes setup, file opening, rendering
and instrumentation. The improvement is about path comparison work
and this host's accounting CPU, not application wall-clock latency.

The existing ordinary Battery app tests
`Battery.test_one_name_per_game_after_the_sessions_are_gone` and
`Battery.test_graph_keeps_an_interval_that_started_before_the_last_day`
also pass on their generated clean journals. No actual journal, game,
battery service or device is used. Unrelated fault cases were not run.

## Q6b — Photos: avoid unused path formatting, grow album array in batches

**Verified / host.** On opening Photos, current main enumerates
album directories and their names before the first album picture.
Known regular files require only their name/extension and the original
complete-path length bound. Skip formatting complete paths for those
files; unknown d_type still follows the original stat path, and known
directories are constructed when descending into them. Album storage
grows geometrically instead of requesting precisely one new record
per discovered album. The first album still requests one record.
No new directory reads or file decoding are introduced.

`python3 kernel/rocknix/tests/test-photo-album-work.py` runs the
actual native find_albums on original disposable directory trees
containing name-only placeholders (never decoded). The same fixture
compared the exact old/current source, with sorted titles and every
picture count checked:

| Generated case | Full path formats before / after | Album reallocs before / after |
| --- | --- | --- |
| One album, 4,000 named pictures | 4,000 / 0 | 1 / 1 |
| 1,000 albums, one named picture each | 2,000 / 1,000 | 1,000 / 11 |

The host reported no unknown d_type entries in these cases; the test
allows actual unknown entries to require paths. The new test also
checks an ordinary 1,010-byte folder path with one supported short
name and one beyond the pre-existing 1,024-byte total path bound.
Exactly one picture is counted. The old implementation fails the new
work ceilings, although both have the same count/order oracle.

The 1,000-album capacity is 1,024 entries, an additional 24 records
(about 576 bytes with the host's 24-byte album structure) and one
capacity counter. No extra records for the single album; no per-picture
allocation change. The gain is work avoided before album display,
not a hardware or wall-clock latency claim. The existing full Photos
host app test explicitly skipped because this VM lacks the matching
libjpeg-turbo/libpng/libwebp development facilities; no hardware or
decoder result claimed.
