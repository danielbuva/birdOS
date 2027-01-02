# CC1 — four ordinary positive app fixtures on existing parallel scheduler

**Host evidence only (cloud Linux x86-64, GCC 14.2.0, 2027-01-02).**
No device timing, complete-suite timing, or general flake claim. The four
selected tests were absent from `PARALLEL` and therefore serial even when
more host-test workers were requested. They each compile and run the actual
entrypoint with private temporary files, panel and button FIFO via `try_app`.
Calculator has no remembered expression; Clock uses UTC relative calendar
views and unstarted timer drafts, no running timers or live RTC; Free Games
has an empty helper PATH and only fictional read-only card markers; Licenses
has original read-only notices. No saves, activation, network, fault probes,
service launch, protected tools, or real card. Relative-picture and unchanged
input checks run unchanged, including all existing exit codes.

The candidate only registers these exact names as reviewed `PARALLEL`
fixtures and starts the longest of these four first within the existing
`LONG` order. It does not alter the runner, checks, fixed waits, timing limits,
fixture data, compiler flags or logs. Four workers use one slot per fixture;
no additional WAITING/GREEDY/shared/network exemption. With one worker
serial discovery order remains exactly unchanged. No compiler cache or
shared object was added: the tests have different include/define sets and a
cache would require proving all transitive build inputs and failure behavior.

Reproduce from the repository root after applying the scheduler change; use
only these exact four test names:

```sh
D=$(mktemp -d)
for j in 1 4 2 4; do
    # Use one owned subdirectory per run.
    out=$(mktemp -d "$D/run-$j.XXXXXX")
    BIRD_TEST_JOBS="$j" BIRD_TEST_LOGS="$out/logs" BIRD_TEST_TIMES="$out/times.tsv" \
        ./run-host-tests.sh test-conformance-calculator.py \
        test-conformance-clock-navigation.py test-conformance-free-games-navigation.py \
        test-conformance-licenses.py
    cat "$out/times.tsv"
done
```

The original unmodified scheduling helper was copied to disposable scratch
for the serial baseline; the candidate copied helper received only the
whitelist and order addition, then ran the same repository entrypoints.
No test-relevant production/adapter sources changed during the comparison.

| Existing test (seconds) | Serial | 4 workers | 2 workers | 4 workers repeat |
|---|---:|---:|---:|---:|
| Calculator | 21.445 | 21.186 | 21.439 | 22.032 |
| Clock navigation | 6.592 | 7.399 | 7.088 | 7.631 |
| Free Games navigation | 4.929 | 5.058 | 4.861 | 5.203 |
| Licenses | 4.288 | 4.352 | 4.002 | 4.274 |
| Runner elapsed, rounded to seconds | **37** | **21** | **21** | **22** |

All 16 test invocations returned 0: four passes, zero failures, zero skips
in every run. All 12 candidate individual logs are byte-identical to their
matching serial logs (871 combined bytes per run), including the same PASS
observations. This is 15–16 seconds less wall elapsed on the selected
subset, around 41–43%; per-test times are not generally lower and the
concurrent runs can increase individual costs. The full suite and other
co-scheduled tests/providers remain unverified; no claim of a 19-minute
suite-wide gain. Since nothing changes at one worker, a serial run remains
available.

## CC2–CC4 cumulative ordinary fixture additions

Each group retained identical serial and parallel logs, exact default test
entrypoints, zero failures and zero skips. Host wall elapsed on each
selected group (not device speed or full suite elapsed):

| Group of independent ordinary fixtures | Serial | 2 workers | 3 workers |
|---|---:|---:|---:|
| Battery / Files / Notes read-only | 36s | 22s | 20s |
| Centered hints / calendar directions / clock fields / kit hints / wording (6) | 18s | 9s | 7s |
| Browser display / media text / empty text (3) | 34s | 17s | 15s |

The integrated three-worker run of all 16 selected entries at
59160122 passed 16/16 in 43s with no failures or skips. This is an
ordinary-fixture subset, not a full suite run. Individual elapsed seconds:

```
app-centered-hints 6
browser-display-ordinary 2
calendar-direction-hints 3
clock-centered 2
clock-fields-ordinary 0
conformance-battery-view 4
conformance-calculator 21
conformance-clock-navigation 7
conformance-files-navigation 5
conformance-free-games-navigation 5
conformance-licenses 4
conformance-notes-wrap-fit 17
kit-hint-ordinary 1
media-text-audit 17
ordinary-empty-text-audit 16
z1-translations 4
```

No new broadly safe unregistered default tests remained in the selected
ordinary read-only category. The full suite, race/fault tests, protected
owners and tests requiring unavailable inputs have not been rescheduled.
