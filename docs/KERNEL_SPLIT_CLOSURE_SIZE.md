# Cost of keeping the all-reference union early (host + guest, analysis)

Board [measurement](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8014383928).
Runtime split stays paused. No loader, map permissions, early fixups,
trust or production changes. The earlier 74.6 ms estimate is not
measured startup latency.

## Matched source and actual relinks

Current main `466759b`: normal locked kernel preparation unchanged.
Row 5 and 6 trials reversed and exact original source bytes checked.
Rootless GCC14.2.0, ld2.44, zstd1.5.7, same nameless=1 and
`KCFLAGS=-ffunction-sections` config
`a233f328d9f8a579431c06c245057016e5ebfb627a35d094a5384097c5a22739`.
No canonical Buildroot SDK or installed byte claim.

Main's refreshed ran.txt SHA
`1f6591df30980a1673dfc42b4fbe2b9989ce6b58ed6dd44ab8e7fc4f10cdf705`,
all 58 prior observed names represented after normalizing compiler
clone suffixes (57 exact strings). Existing official full-start list
was used, with exact current source rebuilt. No full shipped
SYSTEM/menu archive available in this VM to regenerate its complete
trace independently; the fully loaded pre-/init check below is not
a substitute for that. Previous control and observed-name relink
reproduced byte-for-byte.

| Image (all 14,481,416 B full) | SHA-256 |
| --- | --- |
| control | 5bca509490d436fae1c6985af15acc8af60711a3687d59b563de0ad9202b7bff |
| A: current ran.txt | 6019ccf4b490a9b2b6b687dc703617ccf6bad2bde4f1db5065749b41d49fd343 |
| B: ran.txt + entire reached union | ff422ffb7d31c462f84e2734e1df40701ecb5e40be4cb80d26a1aef618aa643d |

From actual matched partial-link ELF: 382,128 allocated relocations,
1,427 critical roots (entry/arch/mm, IRQ, panic/restart, unpacker),
9,519 reached sections. Arm A includes two of the previous 2,151
all-reference candidates already in front, so the remaining union
is **2,149 sections / 704,236 raw B** (prior 704,548 B minus 312 B).
Direct call/jump-only union reaches 963 remaining sections (262,360 B).
Arm B moves the entire remaining all-reference list, SHA
`5595ebff381e8817fa33c15da4328481cb3a1ea953be3a81d244cd6ab56973a2`,
into the early part. Repeating the same analysis on B's selection
finds zero late sections reached by either static walk; 107 unresolved
names still exist and indirect/dynamic closure has not been proved.
Retain whole reference targets, not just direct calls.

## Actual packed bytes

Both arms use identical encoding and reversible branch transform
with checksum and mark, independently compressed measured linked bytes;
late range is zero-filled in the early stream. This measures size,
not a boot protocol or timing gate. Both arms have zero observed or
duplicate normalized function names in late text.

| branch + zstd | A | B | B minus A |
| --- | ---: | ---: | ---: |
| full ordered frame B | 5,029,136 | 5,030,262 | 1,126 |
| early B | 3,243,671 | 3,544,026 | **300,355** |
| late B | 1,894,672 | 1,590,788 | -303,884 |
| late raw B | 4,636,672 | 3,899,392 | -737,280 |
| late pages | 1,132 | 952 | -180 |
| early saving vs control 5,010,310 B | 1,766,639 | 1,466,284 | -300,355 |
| read saving estimate at 23,800 B/ms | 74.229 ms | 61.609 ms | **-12.620 ms** |

Ordinary zstd cross-check: control 5,380,677 B, A early 3,446,459 B,
B early 3,770,088 B. Cost 323,629 B (13.598 ms E).

So the conservative union costs **12.6 ms estimated** of the matched
74.2 ms, retaining 61.6 ms estimated. This is a size comparison only,
not a recommendation to omit the closure to recover that difference.

## Guest preflight (fully loaded Images)

Both actual QEMU H700 panel variants, existing signed-source model,
matched static BusyBox and normal UHID fixture: same pre-init profile
repeated on A and B; ordinary provider loaded and fixture completed.
No late instruction hits on either. A still reads 1 late page twice
and writes 4 late pages 15 times; B still reads 1 late page twice and
writes 4 late pages 13 times, both panels. Static reachability does
not settle the separately measured early alternative/fixup accesses
or actual waiting protocol. No new runtime fault/permission
implementation, no menu proof, no device claim.

## Reproduce

Use the [step 1 link helpers](https://github.com/danielbuva/birdOS/tree/040b9367139db6d62fe55121417b21ba0102781c/tools/kernel-split/link-review)
and the [step 2 preflight helpers](https://github.com/danielbuva/birdOS/tree/801d0bcc4b01c9be3f8a2bcf8e65b59e1dca3a35/tools/kernel-split/delay-review).
In scratch only, apply [retain-union.patch](../tools/kernel-split/closure-review/retain-union.patch)
to the copied check-critical-closure.py. Run the classifier on current
ran.txt; give the analyzer the prepared tree, late.txt, and a third
output path for the reached function names. Concatenate that output
to a scratch copy of ran.txt; classify and genuinely relink each
selection with identical compiler flags, restoring the original
linker script between arms. Compare using measure.py. The optional
output is simply the previously counted set; nothing changes in the
reference walk. All source-only, no output Image or raw trace in Git.
