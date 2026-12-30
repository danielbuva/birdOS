# Host suite scheduling

## Run the tests

`./run-host-tests.sh` runs the tests in file name order. Set
`BIRD_TEST_JOBS=4` to overlap tests. The runner accepts one to
four workers. `BIRD_TEST_PART=1/4` selects a quarter of the suite. The other
three quarters still need to run.

With two or more workers, the longer tests and those that mostly wait start
first. The report and the time table stay in file name order. The lists in
`kernel/rocknix/tests/host_schedule.py` say how a test runs:

| List | What it means |
| --- | --- |
| `PARALLEL` | It can overlap others. **A new test isn't on it and runs alone.** Add it once you have checked its files, sockets and child processes. |
| `WAITING` | It mostly waits, for a timer or a program's time limit, and uses about a third of a processor at most. Four of these take one job between them. |
| `ADDRESSES` | It uses an address that a computer has once, such as port 55355 or the menu's socket. It gets a network of its own. |
| `SHARED` | It makes the computer's own `system.slice`. These take turns. |
| `FIRST` | It measures the clock while it works. It goes ahead of the others at the processor. |
| `GREEDY` | It goes ahead and takes three processors, so nothing on `WAITING` runs beside it. |
| `DISK` | It needs its folder on a disk. |

**Run the suite as root on Linux for the short time.** Only root can keep each
test's folder in memory, give a test a network of its own and put one first.
The folders in memory are mounted for the run alone, under their usual names in
`/tmp`, and need 6 GB of free memory. `BIRD_TEST_DISK=1` keeps them on the disk.
Without root, tests that need the same address take turns, and those that
measure the clock run alone.

The menu tours run the real menu on a clock of our own. In the suite they make
no video: the film program writes a line for every frame, a sum of its pixels,
and a tour compares two films by these lines. **One pixel in one frame is
enough to fail.** Only the named pictures become PNG files. Sample folders,
cover tables and film programs are made once a run and shared. A tour's covers
are drawn here, not downloaded. Making a film outside the suite still uses the
usual sample library.

A theme's menu is built as it ships. Its early program, and a variant that a tour
only wants to see build, are built without the optimizer (`BIRD_LOOK_CHECK=1`,
`tools/look/build.sh`): the same warnings, code for the handheld and link.

## Write a test that doesn't wait longer than it must

- **An app on a pretend screen:** `App.press()` and `App.settle()` in
  `apps/kit/try_app.py` go on as soon as every thread of the app waits with no
  time limit. A helper that leaves the app's process tree can still draw.
  On Linux, it inherits a descriptor for the test folder, so the test waits
  for it too. Where the app's waits cannot be read, the test gives it the
  full time. Use `time.sleep` only where the test is that nothing happens.
- **Cases that wait for a program:** `host_beside.main()` in place of
  `unittest.main()` runs them side by side, each in its own process. `beside()` in
  `apps/kit/try_app.py` does the same for a script with a table of cases.
- **A card with the settings image:** `host_files.copytree()` and
  `host_files.inventory()` skip what was never written in it. Every byte still
  counts.

## Keep the times and logs

Choose a new folder outside the checkout.

```sh
out=$(mktemp -d)
BIRD_TEST_JOBS=4 BIRD_TEST_LOGS="$out/logs" BIRD_TEST_TIMES="$out/times.tsv" ./run-host-tests.sh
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


## Ordinary fixture scheduling (T1, host, 2026-12-30)

Matched run on the Linux cloud checkout at `f77e7767` plus the
`dot/stability` fixtures through Q7. Timings are **host only**, not
handheld measurements. The run deliberately selected 25 reviewed ordinary
positive fixtures (rendering, accounting, settings, generated libraries,
and idle observations); this is not a ranking of the entire repository.
Other tests need their own facility and scope review before benchmarking.

Same test entrypoints, inputs, assertions, 240-second per-test deadline and
toolchain in each run: serial (one worker) **119 s**, versus four workers
after admitting 23 additional named fixtures to the existing parallel
allowlist **36 s**. Both were 25 passed, 0 failed, 0 skipped. This is a
single matched pair, not a universal speed estimate. Some individual cases
take longer when workers compete; the overall run is approximately 3.3x
faster. No cases, repetitions or assertions were removed. The four memory
render groups start early; the 650 ms idle-poll observation remains serial.

Twenty slowest **within this selected set**, seconds:

| Test | Serial | Four workers (individual elapsed) |
|---|---:|---:|
| `test-app-tools-display-memory.py` | 22.360 | 26.804 |
| `test-app-settings-memory.py` | 20.078 | 21.340 |
| `test-app-media-display-memory.py` | 18.964 | 20.902 |
| `test-app-render-memory.py` | 17.627 | 18.304 |
| `test-menu-page-memory.py` | 5.541 | 5.585 |
| `test-game-choice-identity.py` | 4.089 | 4.450 |
| `test-game-choice-default.py` | 3.987 | 4.018 |
| `test-files-select-work.py` | 3.653 | 3.819 |
| `test-kit-idle-poll.py` | 3.210 | 3.407 |
| `test-shortcuts-first-picture.py` | 3.152 | 2.506 |
| `test-notes-first-picture.py` | 2.464 | 2.753 |
| `test-games-first-picture.py` | 2.249 | 2.867 |
| `test-calculator-first-picture.py` | 2.176 | 2.538 |
| `test-large-library-menu.py` | 2.122 | 2.592 |
| `test-stickless-navigation.py` | 2.003 | 1.939 |
| `test-guide-search-work.py` | 1.129 | 1.297 |
| `test-game-settings-reopen.py` | 0.877 | 1.020 |
| `test-stickless-inventory.py` | 0.864 | 0.759 |
| `test-game-provider-choice.py` | 0.696 | 0.879 |
| `test-photo-album-work.py` | 0.621 | 0.612 |

Other five included: `test-sync-display-memory.py`, `test-battery-title-work.py`, `test-stickless-defaults.py`, `test-idle-wait-inventory.py`, `test-game-settings-owners.py`.

The scheduling-only change relies on each admitted fixture having private
temporary output and process-local counts; no timing-sensitive case is
newly parallelized. No full-suite acceleration claim follows from this run.
