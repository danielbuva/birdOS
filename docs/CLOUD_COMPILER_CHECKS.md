# Cloud compiler checks (task 51)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Verified host analysis, 2026-12-22**, exact source
`cb0c31c2a39b13cb28dba05ed0c7d0cfbfd269c7`, Debian x86-64 GCC
14.2 and Clang 19.1.7. Bounded sequential runs using existing
ordinary host fixture flags for the early volume helper
(`tools/system/early-blkid.c`) and recovery reporting
(`tools/system/bird-crashlog.c`).

| Component | Ordinary GCC/Clang builds | GCC analyzer | Clang analyzer |
| --- | --- | --- | --- |
| Early volume helper | 2/2 | One descriptor-lifetime diagnostic | Clean |
| Recovery reporting | 2/2 | Clean | Clean |

The first helper is a one-shot startup command; process teardown
closes its descriptors. This does not establish resource growth in
the current path. Needs owner review: explicitly document the
lifetime or use ordinary cleanup if the code becomes a reusable
helper. Do not suppress the analyzer globally. No inputs were
executed in this analysis, no full-system or device result and no
production modification. Partial task coverage only.
