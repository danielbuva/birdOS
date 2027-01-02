# CE dependency-set hoist — held (host analysis)

The same fixed built and shared sets are materialized for every offered row
in `choices()`. The candidate creates each once; no dependency policy,
validation, ordering or metadata operations change. For N offered rows, this
replaces 3N repeated fixed-set constructions with two. Input recipe and
content remain fictional; public metadata reconstruction only exercises
existing generated option/part records and is not a source build.

Paired nine alternating CPU medians (ms), original → candidate, runs A/B:
- public reconstruction, 77 parts/103 options: .265→.230 / .253→.279
- 103 fictional options: .333→.284 / .416→.342
- 500: .685→.617 / .443→.390
- 2000: 1.424→1.434 / 1.625→1.547
- 5000: 3.129→3.341 / 2.985→3.064
- 20000: 22.952→24.258 / 15.150→17.010

All JSON output bytes identical across matched pairs and replays. Traced
peak unchanged from 500 through 20,000; public fixture +216 bytes,
103 synthetic +280 bytes. Candidate is held: whole-function gain is
inconsistent, and larger runs regress. No production change.
