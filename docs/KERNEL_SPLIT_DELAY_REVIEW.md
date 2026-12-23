# Kernel split step 2 preflight (guest + host, experimental)

Board [accepted 74.6 ms estimate](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8007416935).
That is the branch-encoded **estimated read saving** from step 1, not
measured startup latency. This review tests the fully loaded ordered
kernel and an ordinary delayed module protocol, before any change to
exception handling or executable mappings. Step 2's actual missing
built-in code and usable-menu gates remain open.

## Verified inputs

Main `7220def`, normal locked Linux 7.0.11 and vendor preparation;
GCC14.2.0/ld2.44 rootless, same config SHA
`a233f328d9f8a579431c06c245057016e5ebfb627a35d094a5384097c5a22739`,
nameless=1 and same `KCFLAGS=-ffunction-sections`. Both raw DTB and
four-overlay final DTB hashes equal the normal recipe. No canonical
Buildroot SDK, no physical card or installed build. Exact QEMU 8.2.2
release archive SHA
`847346c1b82c1a54b2c38f6edbd85549edeb17430b7d4d3da12620e2962bc4f3`
verified against the [official release key](https://www.qemu.org/download/)
CEACC9E15534EBABB82D3FA03353C9CEF108B584, existing H700 model patch
applied at zero fuzz. No new QEMU source change. BusyBox ARM64 1.37.0
from signed Debian index, SHA 7d93682be37cf6ed46699f6fff546b80bf133cf8ec342c2d04bc23387f78bc34.
Actual kernel and module link succeeded with strict kernel/module RWX,
MODVERSIONS, SMP, preemption and jump-label configuration unchanged.
First rootless DTC attempt failed because extracted system libfdt
header preceded in-tree header; corrected host include order to
`-idirafter`, then actual raw and overlay hashes matched.

| Linked Image | SHA-256 |
| --- | --- |
| control | 5bca509490d436fae1c6985af15acc8af60711a3687d59b563de0ad9202b7bff |
| first reordered | e6111692c85c5eaca6f8b23c073975875394f7af68932e97ebd6427248bbbe20 |
| reordered with observed 58 retained | 6019ccf4b490a9b2b6b687dc703617ccf6bad2bde4f1db5065749b41d49fd343 |

Actual built UHID module SHA
34e0dfbb68255ecf192115c78823f61860d9b041841e7f63eefdbf5a4263b088.

## Fully loaded kernel: pre-init trace and correction (guest)

With both panel DTBs and single-threaded TCG, a small read-only
[profile helper](../tools/kernel-split/delay-review/README.md) measures
unique instructions executed in the matched late range until the first
instruction of the exact static guest /init interpreter. It verifies
the synthetic guest completes, does not alter QEMU, kernel code, mappings
or timing. An additional pass observes access metadata (not memory contents).

| Full link | Panel 1 late pages / unique instructions / functions | Panel 2 |
| --- | --- | --- |
| original ordered | 35 / 3,179 / 58 | 35 / 3,179 / 58 |
| retain observed names, real relink | 0 / 0 / 0 | 0 / 0 / 0 |

The 58 identical [observed names](../tools/kernel-split/delay-review/observed-preinit.txt)
are a local profile supplement, not an update to the canonical ran.txt.
Among them are ordinary display setup, clocks, regulator and IRQ
functions. Zero unattributed instructions. The next link retained
21,848 B of ordinary C sections and left 16,624 candidate input sections
(16,625 linked function symbols, no observed/duplicate names there).
This proves the first candidate did execute some nominally late code
before synthetic /init; the corrected candidate did not on these two
traces. It does **not** cover actual menu, data references, IRQ-off
waits, other devices/conditions or missing code. Do not interpret zero
hits as a closure proof.

**Read/write preflight:** the revised matched link still has accesses
into the late span before first /init instruction, on **both** panels:
2 read accesses (1 page), 15 write accesses (4 pages), with zero late
instruction hits. Symbol attribution includes `filename_init` for
reads; `alt_cb_patch_nops`, `copy_to_kernel_nofault` and
`filename_init` for writes. These are observed source function
attributions, not a full cause or verification of a new patching
protocol. This establishes that a zero instruction trace alone cannot
justify making the range unavailable: existing early writes and reads
need an independently reviewed integrity-preserving disposition.
Do not simply hide the pages or omit the fixups.

The expanded group's actual matched branch+zstd early size is
3,243,671 B (control 5,010,310 B, late 1,894,672 B); 1,766,639 B
difference, 74.229 ms estimated on the new same-toolchain pair. The
owner's step-1 74.6 ms estimate remains the headline. This small
reclassification did not establish any actual timing gain.

## Normal delayed-provider protocol (guest)

Real matched UHID (ordinary optional controller interface) module
delivered through the unmodified Linux module loader after 0, 50, 150,
300 ms from fixture /init; initial absence, registered endpoint only
after matched fixture digest, and independent progress before later
load verified. Wrong digest, missing file and no completion each
refused without a loaded provider. Normal test expiry is a bounded
process-context loop, not a hard kernel 3 s deadline. No live input
events or physical devices. **14/14** per arm, 42 total across full
control, first relink, observed-name relink. On final arm progress
0–10 ms after /init marker, ordinary completion 60–390 ms, timeout
3,410–3,420 ms (guest clock, loop overhead included).
No user menu or built-in page-fault waiting in this test.

The existing unchanged strict boot-order guest on final fully loaded
relink compared against control, both panels, three bus speeds and
three repetitions, then reversed order: **72/72** virtual boots and
23 fixed built-in numbers plus complete reported device maps match.
Original-order /init median control/relink 1,059/1,212 ms (panel 1),
1,016/894 (panel 2); reverse-order 886/859 and 968/896. The spread and
direction change on panel 1 make a latency result inconclusive even in this
fixture; never call it actual device latency.

## Critical dependency check before runtime integration (host)

Conservative allocated-section relocation walk of current actual
`vmlinux.o` from entry/arch/mm, IRQ, panic/restart and unpacker
file groups. All direct and data references are followed in one bound;
direct call/jump relocations alone give a separate, weaker bound.
These are static reachability possibilities, not demonstrated waits;
merged shared data and assembly sections overapproximate, unresolved
and indirect dependencies remain.

| Root group | root sections | reachable | reached candidate late sections | bytes |
| --- | ---: | ---: | ---: | ---: |
| entry | 721 | 8,948 | 2,061 | 687,812 |
| IRQ | 415 | 8,676 | 2,048 | 685,304 |
| panic/restart | 126 | 8,663 | 2,136 | 701,432 |
| decode | 174 | 8,520 | 2,047 | 685,000 |
| union | 1,427 | 9,519 | 2,151 | 704,548 |

382,128 allocated relocations; direct call/jump union reaches
965 candidate sections (262,672 B). All-reference union has 107
unresolved symbol names. This explicitly does not establish the
required closure of a future wait implementation.

Source observation: the standard module path applies relocations and
ARM64 architecture finalization before normal formation/read-only
publication; early built-in initialization applies jump-label setup
before trap initialization. Those are different lifecycle contracts.
The ordinary module protocol passing does not permit bypassing
those fixups or weakening strict executable/read-only protections.
No IRQ-off wait completion or page-table mapping assertion has been
made. Before any actual delayed built-in trial, critical wait/IRQ/
panic/reset/decoder and pre-fault reachability, nonblocking independent
progress, bounded failure, and existing verification must be accounted
for; then use the actual usable menu in both panel variants. No
runtime patch, switch, loader, production trust or installed change.
