# Function split: first real link (host, experimental; size gate)

Board [prototype](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8005876024),
main `40c52c5`, source-only experiment. No installed or integrated change.
The proposed baseline in [KERNEL_SPLIT](KERNEL_SPLIT.md) uses the
branch-encoded zstd frame. Compare within **one** toolchain and config.

## Actual build and relink

Both locked Linux 7.0.11 and ROCKNIX vendor archives verified; current
`kernel.sh --prepare-only` passed. Native Debian Trixie GCC 14.2.0,
GNU ld 2.44, zstd 1.5.7; signed package index and package SHA checks.
Rootless, not canonical Buildroot SDK. Used normal config stage with
`nameless=1` only (KALLSYMS/DEBUG_BUGVERBOSE unset, TRIM_UNUSED_KSYMS
and MODVERSIONS retained), identical resolved config SHA
`a233f328d9f8a579431c06c245057016e5ebfb627a35d094a5384097c5a22739`.
Same `KCFLAGS=-ffunction-sections` baseline and candidate; baseline
Image and modules actually linked. This controls the section flag rather
than claiming the ordinary production build has the same bytes.

From actual partial-link ELF sections, match normalized names against
`ran.txt` (SHA 0e07d9731779aa2c83ae872aa651ade6445883ea9cd07ccb9060128c7e0c7bf6).
Conservatively retain all duplicate/observed names, aliases, unknown
sections, assembly and special section groups; all arch/core kernel, mm,
lib, init, crypto, security, firmware, IRQ/clock/watchdog/power-reset and
driver core objects. This is intentionally wider than an eventual
minimum and is **not** a proved fault/unpacker transitive closure.
All rodata, data, init and special text remain in their original group.
No new fault handler or executable mapping is created.

The ordinary C function groups were explicitly ordered in a scratch
linker script and `make Image` genuinely relinked (not a masked copy of
the old un-reordered Image). The resulting ELF has 39,319 function
symbols; 10,873 match normalized observed names, and **16,682** linked
functions in the late range, zero observed or duplicate names there.
No unclassified ordinary text after the range. Bounds are whole 4 KiB
pages at Image offsets 0x609000..0xa7a000: 4,657,152 B / 1,137 pages.
Both full linked Images 14,481,416 B:
control 7cb5360eec81678dee1df2eea47e61bbe18a7a3aad68b4bbe5a32820bee02a8d;
ordered da7105f22316aa28e4c622720311f0664e27e95dd9b1c36f5205a3bf18736961.

## Actual compression of the linked bytes

The first stream zero-fills only the page-aligned late range at its
real reordered coordinates; all other bytes remain, including data after
text. The second stream is the exact removed span. Concatenating the
prefix, second stream's original bytes and suffix restores the linked
Image. This is a packing-size experiment, not a bootable split protocol.
Both arms use identical zstd -19 -T1 --check. Separately, the existing
reversible branch transform is applied to the entire Image and verified
before dividing, so the comparison has identical original coordinates
and mark overhead on both sides.

| encoding | full control B | full reordered B | early B | late B | saved B | estimated read saving at 23,800 B/ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ordinary zstd | 5,380,459 | 5,402,003 | 3,436,116 | 2,057,144 | 1,944,343 | 81.695 ms |
| branch + zstd | 5,010,186 | 5,029,136 | 3,234,486 | 1,903,844 | 1,775,700 | 74.609 ms |

**Decision: stop before delayed-delivery prototype under the planned
branch+zstd baseline.** Ordinary zstd just passes 1.9 MB, the planned
encoding misses by 124,300 B (before descriptor/digest/alignment costs).
Do not count 81.7 ms against the 208-ms branch baseline. The next
decision is whether the ordinary encoding case is relevant or to
tighten the conservative grouping with an independently validated
critical closure. No runtime mapping, no page-table or fault path
changes, no new kernel.sh switch, no attempt to weaken protections.
The complete kernel remains available. No H700 guest/device timings,
menu wait claims, or canonical byte claim.

Reproduction: configure the exact prepared disposable tree as above,
build `make -j7 KCFLAGS=-ffunction-sections Image modules`, save its
Image/config, then use the companion host measurement helper to order,
relink and check the paired Image sizes. It keeps data and constants
early; it does not implement delayed execution, module fixups or recovery.
