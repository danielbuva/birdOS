# CB1–CB3 — Picture per-game list: one filename suffix scan

Picture's ordinary read-only per-game list used `ends` for each of ten
sidebar extensions, recomputing the length of the entire filename each
time, then inspected it again for `.cue`. The same classification now
finds the final dot once, folds the extension initial and compares only
the relevant known whole suffix. Hidden/directory omission, existing
name acceptance, each exclusion, case-insensitive matching, `.cue` track
omission and the existing final sort remain unchanged. No file contents
are opened by this scan. No app write/save, look, theme or startup code
changed. There is no new persistent allocation, sorting or directory pass.

Reproduce the measured host comparison against the pre-change Picture
source (the tested checkpoint was `3b3800b4`):

```
git show 3b3800b4:apps/picture/picture.c > /tmp/picture-before.c
python3 -B kernel/rocknix/tests/conformance/picture/compare-game-suffix-work.py --before /tmp/picture-before.c
```

Use `--count-only` for the direct read-only actual `read_games` helper and
`--panels-only` for standalone external UI, optionally `--language en`.
The test uses the existing `try_app` panel/input fixture and actual
Picture source; all per-game routes only navigate, never choose an option
that changes a value. Fictional original filename markers only, including
mixed-case ordinary image/text/config sidecars, multi-dot names, a name
with no extension, and the ordinary paired `.cue`/`.bin` names. No actual
ROM/BIOS/saves or saved-file data. Input inventory and bytes unchanged.
The sorted helper output must match an independently specified expected
list, not just each other.

Jan 2 2027 cloud x86-64 GCC `-Os`, warm directory scans. External linked
calls from the actual helper are counted separately from timing; they
do not count libc's internal work or assert exact bytes read. `strlen`,
`strrchr`, `strcasecmp` below include the existing final sorted-list
preparation and unchanged `.bin` filtering. The new case dispatch adds
one folded initial per suffix. No measurement ceiling is relaxed.

| Directory entries | Cue | Visible list | strlen old / new | strrchr old / new | strcasecmp old / new |
|---:|---|---:|---:|---:|---:|
| 55 | no | 33 | 1,024 / 0 | 0 / 55 | 605 / 116 |
| 56 | yes | 33 | 1,114 / 34 | 0 / 56 | 653 / 155 |
| 4,061 | no | 2,503 | 76,428 / 0 | 0 / 4,061 | 53,007 / 16,352 |
| 4,062 | yes | 2,503 | 81,458 / 2,504 | 0 / 4,062 | 55,531 / 18,867 |

Uninstrumented native helper CPU-time medians (nine interleaved trials,
1,000 scans small / 100 scans large; milliseconds per group) were 22.97 / 10.68,
16.74 / 9.87, 140.56 / 85.95, 164.05 / 103.14, in the same order. Earlier
ordinary cue-only exploratory timings also showed less work on both sizes.
Timing is descriptive, not a flaky test threshold or physical-card access
measurement. The large cue folder removes 78,954 external length calls and
36,664 case comparisons; the ordinary no-cue folder removes every external
length call in the measured helper. No startup route is changed.

All 450 matched full standalone panels (three geometries, all ten languages,
15 read-only snapshots each) and 175,680,000 exact pixel positions agreed.
The existing native `picture-redraw-work-host.c` ordinary route fixture
also passed all 960 exact state/raster comparisons (10 languages × 3
sizes × 32 cases), with its prior value-callback counts unchanged; no
optional QEMU dispatch measurement. The actual default AArch64 package
recipe built with GCC 14.2 cloud toolchain: program 68,344→68,352 bytes,
ELF `size` text 54,011→53,957, data 3,416→3,344, BSS 1,393,472 identical.
Keep the reduced reader preparation work; its eight-byte stripped-file
layout difference is not a reason to trade away the measured latency work.
Host and build evidence only, not handheld timings or real-card tests.
