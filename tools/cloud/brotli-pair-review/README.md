# Independent paired-decoder validation (host / guest, unselected)

The paired implementation already exists in main; this review does not
add a second decoder, change the loader or package a loader file. Tested
base 11b6fed26cbb781e5b3020033fce8cf338acdd28; current main6d40b86 has
the same tested loader and guest sources. Recreated the exact current
source preparation with default build switches plus held_core=1 and
late_archive=1 **only in a disposable copy**, original panel early=1.
GCC14.2 rootless Image 15,237,128 B, SHA-256
5208185de4a6c361d14bab82a750f6ae29ec4c723de3136055dac398deafa53a;
both overlaid DTB hashes exactly the current recipe's. Official pinned
Brotli 1.1.0 archive e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff
and U-Boot2026.01 archive 03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654
verified. H700 QEMU8.2.2 model built from the exact known archive and
current patch. No physical device, canonical Buildroot or release claim.

| Same exact kernel bytes | Packed B |
| --- | ---: |
| branch.py + Zstd19 checksum + 16 B marker | 5,587,989 |
| pair.py, 64 KiB turns | 5,146,591 |
| Difference | -441,398 (-7.90%) |

Packed lengths 2,576,984 and 2,569,543 B (difference 7,441 B), cut at
6,771,232 B. The existing encoder uses quality 11, window 24 and no
built-in word list. `pair-exact.py` is an independent inert host check
for the exact known Image: validate lengths/integrity, decode both
known streams into bounded buffers using system Brotli 1.1.0, undo
the branch transform, and compare every byte to the original.
This succeeds. No binary or compressed kernel is included here.

Existing guest check succeeded in all nine selected cases:

- branch-packed zstd control;
- paired, paired with fragmented card delivery, paired with late archive;
- first half damaged, second half damaged, sizes damaged, cut damaged;
- one-byte-short copy of the known pair (scratch short-case.patch).

All four valid starts reach Linux with the current harness checking
online cores and expected hold state. All five damaged/short cases
refuse to start and restart twice. That is **fail-closed, not usable
recovery**: the existing fallback U-Boot cannot read this paired file.
A verified recoverable normal kernel path remains an owner decision.
Do not enable while that is open. The emulator also does not establish
cache coherence, real read overlap, or physical latency.

Same disposable U-Boot proper input; bird-boot without Brotli
82,760 B (SHA5dac7c26…), with Brotli 120,328 B (SHAc186a006…);
+37,568 B. No installed loader change.

## Matched read-only instruction accounting

Compare the existing scattered branch-zstd case with the existing
scattered paired case. Both use the same optional Brotli-capable loader,
same source-built kernel and original-panel DTB, H700 QEMU single-thread
TCG with icount shift=0 and sleep off. Reuse only the exact previously
encoded known paired bytes for the instrumented check, after the
independent byte comparison. Both checks still pass.

| Loader entry to Linux start_kernel | Zstd | Pair |
| --- | ---: | ---: |
| Core 0 | 2,129,338,817 | 1,687,370,779 |
| Core 1 | 0 | 292,087,683 |
| Other cores | 0 | 0 |
| Sum | 2,129,338,817 | 1,979,458,462 |

Core0 -20.76%, sum -7.04%. The marker spans the **entire loader/card-wait
and kernel-entry window**, not pure decoder work, not elapsed time.
Model virtual card waits and instruction accounting are not device
timings. No conclusion about real card/CPU overlap without owner tests.

## Reuse the current checks

Run the existing tools/cloud/check-bird-boot.py with pinned
BROTLI_TGZ and an exact compatible Image, limiting ONLY to the named
cases if appropriate. To reproduce the extra short case, apply
short-case.patch only to a scratch copy of the existing guest test.
This adds only the ordinary truncation of the known valid fixture,
with the existing expected restart/refusal condition. No malformed
state is allowed to execute. Retain the existing assertions.

For inert equality, give pair-exact.py the kernel/bird-boot directory,
the source-built Image, and the exact known output from pair.py.
The same script checks lengths and both existing integrity fields
before calling a bounded host decoder.

For the counter, build pair-count.c as a shared plugin against
the same QEMU 8.2.2 plugin headers. Use the existing H700 check's
two matched scattered valid cases; append the read-only plugin with
start= the loader entry and entry= the actual start_kernel symbol
from that exact Image's System.map. Use single-thread TCG and the
same icount settings on both. Print the BIRD_PAIR_COUNT line from
the check's existing guest stderr. This changes no guest bytes.
Do not interpret any count for a guest that fails the existing checks.
