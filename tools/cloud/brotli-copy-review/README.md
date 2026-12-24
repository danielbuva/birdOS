# Paired decoder output copy review (host + ARM64 guest, experimental)

Board #5 task 7, from boot-audit branch dani/project-thread-277yhg at
8bd17696ca1a8d7004883eac81b877bc9f10f8ff. This is a scoped
`halves.h` review in the unselected paired decoder, no main, firmware,
loader file, physical device, release or fallback-policy change.
Owner review and matched full H700 boot gate remain.

## Change and correctness scope

Ordinary output copy only. The existing `put` first checks the same
remaining byte bound, handles the existing partial prefix and records
tail bytes exactly as before. For full words move the cursor once
per copying run; the output range/decoder memory and half metadata
are separate. Both BL and ADRP need `(word & 0x98000000) == 0x90000000`:
these bits are shared by the existing exact BL and ADRP tests. All
256 high-byte possibilities checked, all lower bits are ignored by
the three masks. Only potential matches call the *unchanged*
branch_undo; other words are identical. No new decoded-data storage,
no changed range, arrival, checksum, finish or fail conditions.
No concurrent owner, cache, executable handoff or verification changes.
`pair.c` is unchanged. Internal Brotli ProcessCommands untouched.

## Isolated ARM64 data-copy check (guest)

Compiled eight source forms with GCC14.2 and actual bird-boot
A53 freestanding -O2/no-builtin/general-regs-only flags. Model
QEMU 10.0.13 from signed Debian source and unchanged cycles.c with
its 34 controls; function-only attribution over four ordinary
copies of data from an actual source-built ARM64 diagnostic
`check-saturn` ELF .text (1118028 bytes, data-only),
branch.py forward/undo exact. Raw SHA
afe2c26d508ede61ea7cac032ee7cf85ee5b1395bf25d493e00c54370e1abfc4,
transformed 3497d2b31f45874a67576abfbd25b915073b32d12c23cd4d90e88d201ccc9f93.
Ordinary fragment lengths 1,2,3,4,7,17,8192,65536 and three appended
zero byte lengths 1–3 exercise prefix/tail handling; all eight forms
byte-identical on all 32 cases, tails included, no buffer growth.
Profiles compare 8192-byte ordinary fragments, not hardware clocks.

| Form | Function instruction count | Function modeled cycles | Isolated function text B |
|---|---:|---:|---:|
| base | 16193956 | 32244304 | 524 |
| local cursor/offset | 15074832 | 31537010 | 532 |
| unroll 4 | 12983468 | 30578728 | 1200 |
| cursor | 15075928 | 31544783 | 532 |
| guarded cursor | 15076476 | 31545154 | 520 |
| counted loop | 17309792 | 31167126 | 512 |
| common mask + cursor | 11700660 | 31522882 | 544 |
| **common mask + counted loop** | **11904812** | **30838458** | **532** |

Numbers for distinct scratch runs and simple source forms, same
input/flags; not cumulative optimizations. Selected form gives
-26.486% function instructions and -4.360% estimated cycles.
The largest loss remains memory; the common mask can increase
branch/guess losses. No separate reduction in load-use interlocks
was established. Unroll was rejected for code growth. The selected
form changes the actual linked loader size by zero below.

## Actual paired data-only decoder

Same locked Brotli 1.1.0 SHA
e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff,
built without external dictionary data as the loader does, and
actual U-Boot 2026.01 xxhash.c (verified archive SHA
03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654),
host compatibility headers only. Existing pair.py encoder/turns
and xxh64 helpers build two explicitly data-only test fixtures;
no held-core marker is added, no test input ever boots or runs.
Source-built Saturn .text above and independent Genesis .text
(1513592 B, raw SHA
e5c4bb50ffc5de3e96c796ed5daaa8e152b2dbac0230083984c6aa84a439dcd5);
paired local hashes respectively
200f0684d0fd914ceef357274573bb503cc1e3fd87e72b0c7da55d26d66ac7e5 and
a24b562eb30d3def17da8c73976baf3275f0b214a7e4c6a6e2153c2af586910e.
Ordinary bounded memory decode calls actual `halves_known`,
`half_begin`, `feed` for both pieces with their normal checks and
expected bytes, not a replacement validation or new wire format.

Both x86 host and ARM64 user guest, both inputs and both forms:
valid bytes exact, ordinary one-byte-short length and ordinary
checksum-mismatch controls refused; 8 valid and 16 refusal
observations. No corrupted executable image is published or run.
No general hostile-input or hardware cache clearance is claimed.
Normal data byte comparison, no executable publication.

| Data fixture | Local ELF model cycles baseline→candidate | Local ELF instructions baseline→candidate |
|---|---:|---:|
| Saturn text | 34137743→33582080 (-1.628%) | 31300270→30207590 (-3.491%) |
| Genesis text | 44668960→43893364 (-1.736%) | 40900339→39508553 (-3.403%) |

Includes actual decoder, hash and copying wrapper in the same
executable, excluding external library/loader attribution; ordinary
valid-only profile. Its inlined trial/feeding/copy wrapper went
3538693→3081259 cycles (-12.927%) and 4714820→4279474 (-9.234%).
Most work remains Brotli ProcessCommands. The test is not a real
kernel compression ratio or paired-core latency measurement.

## Actual loader full link (host)

Matched source build using branch's build.sh, exact U-Boot archive,
Brotli 1.1.0, GCC14.2 ARM64, dummy identical compile-time link input
(no valid U-Boot binary, link only). Both binary file lengths
**120328 B**; exactly text 119464, data 360, bss 286464 each.
Final source formatting/comment preserves candidate linked bytes.
No additional buffers, memory arena changes, code/data/bss growth.
No loader built for installation or published. Full H700 guest using
the real matched kernel and U-Boot recovery branch not rerun here;
existing source branch owner's normal and damaged card suite, cache
handoff and actual physical timings still required. Do not claim a
boot-path improvement from this data-only experiment.
