# Host suite scheduling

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
