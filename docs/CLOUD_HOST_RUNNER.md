# Host suite scheduling

## Run the tests

`./run-host-tests.sh` runs the tests in file name order. Set
`BIRD_TEST_JOBS=2` to overlap independent tests. The runner accepts one to
four workers. `BIRD_TEST_PART=1/4` selects a quarter of the suite. The other
three quarters still need to run.

With two or more workers, the longer independent tests start first.
The report and the time table stay in file name order. The list in
`kernel/rocknix/tests/host_schedule.py` names tests that can overlap.
Keep a test off the list if it uses a fixed port or socket, looks at
other processes, mounts files, or starts several large jobs of its own.
New tests run alone.

The runner prepares sample folders and cover tables the first time a
menu tour needs them. It generates the pictures locally. Tours use their
own copies and run the real menu each time. When the run ends, the runner
removes the shared files. Making a film outside the suite still uses the
usual sample library.

For a local change, preview the tests and then run them.

```sh
./run-host-tests.sh --list --changed HEAD
BIRD_TEST_JOBS=2 ./run-host-tests.sh --changed HEAD
```

Use a common ancestor in place of `HEAD` to include commits on your branch.
The comparison includes staged and unstaged edits. The rules in
`kernel/rocknix/tests/host_selection.py` list which tests read a file,
including checks that read many files. When you add a reader, add it to
the rule or drop the rule. A file without a rule, a new or missing file,
a rename, an incomplete checkout, a bad comparison or an empty change
list runs everything. Use the full run for a final check. Name filters
and parts cannot narrow a run with `--changed`.

To keep the times and logs from a run, choose a new folder outside the checkout.

```sh
out=$(mktemp -d)
BIRD_TEST_JOBS=2 BIRD_TEST_LOGS="$out/logs" BIRD_TEST_TIMES="$out/times.tsv" ./run-host-tests.sh
```

Each row in `times.tsv` gives the test path, exit code and elapsed seconds,
including setup and cleanup. Overlapping times do not add up to the wall
time in the summary. Exit 77 means the test could not run. Check the list
under `NOT TESTED` for missing sections of tests that passed, too.

The runner starts each test in its own process group with a private temporary
folder. It wakes when a child exits, a signal arrives or a deadline expires.
`BIRD_TEST_DEADLINE_SECONDS` sets the limit for one test, including its tools.
The default is six hours. A timeout stops the group and records exit 124.
An interrupted run keeps the logs. A failed test is never retried.

## Earlier measurements

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Verified host, 2026-12-22; task 55.** Run the full suite twice against
one immutable checkout, `3ccde20725a9fb5a5dc8dd4a7de7b91602e67135`,
with the same Linux x86-64 cloud environment: 9 vCPUs, 9 GiB RAM,
Debian GCC 14.2 and Clang 19.1.7, matching systemd and archive tools,
and Chromium headless shell. The same pinned inputs were present.
Only `BIRD_TEST_JOBS` and the log destination differed.

| Workers | Pass | Fail | Facility/input skips | Wall time |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 128 | 3 | 10 | 527 s |
| 4 | 128 | 3 | 10 | 492 s |

All 141 normalized per-test outcomes match, including failures and
skips. The observed saving is 35 seconds (6.6%); this is one matched
pair, not a statistically stable performance estimate. The opt-in
parallel runner overlaps only eleven reviewed independent fixtures.
The default is still serial.

Neither run is green. Failures were the display plane LeakSanitizer
facility, the memory-trial proc children facility, and the refresh-look
fixture's missing openat declaration. The first and third have since
received targeted test-only fixes; the memory-trial owner has been
notified. No failure was ignored to manufacture parity. Later main
revisions require fresh testing. Needs Mac: unrestricted sanitizer
and native host timing; no handheld latency claim.
