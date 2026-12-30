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

## Q6c — Files: stop selecting when the exact requested name is found

**Verified / host.** When Files is opened with a requested filename
(e.g. a newly downloaded file), `start_at()` invokes `read_folder`,
which scans and sorts the directory and then finds the exact selected
name. A directory cannot contain two equal entry names, and the fixed
top-level names are unique. The new loop stops after the first exact
match instead of comparing every remaining name. Nothing changes in
metadata reads, sorting, default selection, case handling or storage.

`python3 kernel/rocknix/tests/test-files-select-work.py` creates 20,001
original name-only entries in a disposable Downloads directory, including
two ordinary names differing only by case. It runs the actual native
folder reader/sorter with four requested names and counts comparisons
against the requested name only. The exact same rows and names were
selected before/after:

| Requested row | Exact selection comparisons before / after |
| --- | --- |
| 0 | 20,001 / 1 |
| 10,000 | 20,001 / 10,001 |
| 20,000 | 20,001 / 20,001 |
| 10,001 (case-distinct) | 20,001 / 10,002 |

The old implementation's selection is correct but exceeds the work
ceiling for three cases. The new code retains no additional memory.
This is just the selection loop's work, not the dominant directory
scan/sort or measured app wall time. No actual user file, game,
device or destructive operation is involved; the mixed file-job test
is not needed for this independent read-only path.

## Q6d — Guide: defer candidate path formatting until necessary

**Verified / host.** The local title search now checks the same complete
path length bound, uses the directory entry's known type and title
first, and constructs the path only for a retained match or unknown type
that needs stat. The existence-only query does not need a retained
path. The existing optional page-drawer check, title normalization,
source order, limit, deduplication and sort stay unchanged. No additional
allocation or directory reads.

`python3 kernel/rocknix/tests/test-guide-search-work.py` compares the
native search on 10,000 original nonmatching text filenames and three
matching ordinary names (one directory, two files). Old/new actual
candidate path formats: 10,003 -> 3 for the exact same sorted match
list; existence lookup 1 -> 0 in the observed directory order.
No unknown d_type entries on this host (the test allows the real
unknown entries to require stat paths). A valid 1,008-byte folder path
retains the same bound with only the directory fitting. The test also
runs the native complete local lookup with a generated beside-game
guide and two shelf guides and checks its precedence, sort and
existence. No actual game or web operation.

The existing two ordinary Guide app tests were attempted: Clang's
sanitizer runtime is missing, and the available GCC sanitizer fails
because this cloud process's LeakSanitizer cannot operate under its
host tracing restrictions. Those app-test results are **blocked**, not
passing; the independent native lookup fixture above passed without
running those process-lifecycle cases. No sanitizer setting was changed
and no app or device wall-time claim is made.

## Q6e — Calculator: no app-specific preparation to remove

**Verified / host.** `python3 kernel/rocknix/tests/test-calculator-first-picture.py`
executes the actual Calculator entry with an in-memory kit owner,
counts its calls before the first requested wait, and returns Quit.
The first picture consists of one page, one help line, 20 key labels,
20 width measurements, 21 explicit fills (20 keys and the value
panel), and two right-aligned value lines. The initial zero has visible
ink before the only requested wait; then the app returns normally.

The app's source does not acquire a data file, child process or
timer before this picture beyond shared kit opening. The in-memory
fixture does not measure real kit opening/device setup; the 20
visible keys and panel are required by the first picture, so no
change to Calculator is warranted here. No hardware latency claim.

## Q6f — Notes: measure the required local read

**Verified / host.** `python3 kernel/rocknix/tests/test-notes-first-picture.py`
executes actual Notes entry for one original fictional game, using
two short original notes in a disposable normal directory and an
in-memory kit Back callback. The app opens the one file read-only,
checks it once with fstat, performs two read calls (43 bytes and EOF),
closes it, makes one ordinary owner-state query, draws both notes,
and waits once for Back. The fixture checks the complete original
file bytes and directory contents unchanged at return. No edit,
phone, worker or device route is used.

This data and the normal owner-state fact are needed for truthful
first display. No unnecessary app-specific wait or second file
read is established; no production change. Shared kit opening
and hardware I/O are not measured by this fixture.

## Q6g — Shortcuts: one ordinary settings read

**Verified / host.** `python3 kernel/rocknix/tests/test-shortcuts-first-picture.py`
opens the actual Shortcuts entry with an in-memory kit and an original
two-line assignment record. It reads one stream through the real
`bird_read` regular-file helper, consumes two recorded lines plus EOF,
closes it, resolves the chosen assignments and draws the complete
action list before the first requested wait. The record and directory
remain byte-exact at normal return. No write, reassignment, input
device or actual emulator is involved.

These are the values required by the first screen. There is no extra
app worker or waiting step before drawing; no product change made.
The counts exclude actual shared device/kit setup.

## Q6h — Free Games: catalogue is already resolved at build time

**Verified / host.** `python3 kernel/rocknix/tests/test-games-first-picture.py`
uses the existing catalogue packer to turn three original metadata-only
rows into two compiled shelves, then runs the actual app entry with a
disposable empty ROM directory and an in-memory kit. Both shelves
and their counts are drawn before the first requested wait. The
source reads the configured root name and compiled table; it opens
no runtime catalogue file, game, fetcher or Wi-Fi process for that
picture. The normal exit housekeeping request is observed after the
wait without unlinking a file; the original directory stays empty.
No URL is visited and no real game content exists in the fixture.

No product change: the existing build-time placement already
eliminates runtime catalogue processing. Device setup through the
shared kit and later shelf/download actions are not measured.
