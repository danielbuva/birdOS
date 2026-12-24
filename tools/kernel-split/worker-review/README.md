# Version A bounded worker on the early private stack (guest diagnostic)

**Experimental host + guest, 2026-12-24.** This is a separate
non-returning, non-publishing diagnostic extending
[the exact entry probe](../entry-review/README.md). It uses one
fixed known frame from the actual matched late span; no arbitrary
external payload, executable output, fault resume, production
trust change or device use. Never select the patch in a normal
build. This is not completion of step 3 or tests b/c.

## Actual decoder and integrity result

Input is the matched f612f18 real-menu link b5ed29f... in
[the revised alias study](../../../docs/KERNEL_SPLIT_MENU_REVIEW.md#revised-alias-mapping-probe).
The first exact 128 KiB late span (Image offset 0x62b000) has SHA-256
`a52160239a84b6a2e144fcc6d4bbeec93915b704e5ab0d26d3f180b099e44532`
and compresses to 55,061 bytes with ordinary checked zstd1.5.7.
The private test fixture is generated locally, never a committed binary.

On the exact boot-CPU fault gate, the new diagnostic changes to a
16 KiB private stack per fixed CPU (bottom and active stack
checks), uses a preallocated 128 KiB decoder workspace and 128 KiB
ordinary NX data output. It claims a raw atomic named owner, checks
the architected counter's 3 s bound before/after its one bounded
decode and digest, validates exact decoded size and SHA, then releases
the owner and reaches a **non-returning** success marker. Failure
reaches a separate terminal marker. Nothing publishes or resumes.
Other-owner wait, nested self-miss recovery and background deadline
behavior are **not implemented in this diagnostic**.

This uses the actual kernel zstd 1.5.7 static context and the
existing integer SHA-256 block transform, not the generic SHA wrapper:
the ARM64 wrapper's may_use_simd/scoped_ksimd path can depend on
ordinary kernel context accounting; masking IRQ alone does not
establish it is safe before Linux's fault handling. The experiment
does not change any general crypto implementation or disable stack
protection. The scalar transform result matches the exact host
SHA-256. The compressed blob and expected digest are deliberately
fixed in this built diagnostic; an external transport still needs a
verified expected descriptor **before decoding**.

* **6/6** positive actual guest runs, both panels, 3 speeds:
  actual synthetic translation abort, actual kernel static decoder,
  SHA match and stack-bottom canary, dedicated success marker,
  zero late I/R/W; host stops before any publication.
* **8/8** negative fixture runs, both panels at speed 5: damaged
  frame, all-zero missing frame, zeroed last eight bytes (simulates
  a padded truncation, not a short reported byte count), and wrong
  expected SHA with the valid compressed frame. Each reaches only
  the failure marker, no additional abort or late accesses; two
  further wrong-digest runs through the reusable checker agree.
* **2/2** worker-only exact executed-instruction profiles, both
  panels, 54 named functions / 4,475 distinct instruction PCs,
  zero unattributed PCs, no named allocator/lock/scheduler/log/
  SIMD-context/preemption/RCU or stack-check failure routines
  observed. ZSTD_allocateLiteralsBuffer uses preallocated output
  or internal literal storage (source reviewed); ZSTD_freeDDict
  is observed but the NULL dictionary path returns without free.
  This is evidence for the exact bounded frame, **not** universal
  allocation-freedom of all possible decoder inputs.

Actual diagnostic image SHA-256
`f2ef7096217f7ea2b6cfccf0e726ff8f0e344c8e97981c9ba0814450caa6a765`.
Final linked-record gate 0 late / 12,594 alternatives, 1,025
switches, 20 runtime constants. The scratch link deliberately
places only the known artificial ret target in late. Normal
settled packed front 3,390,502 B includes the embedded 55,061 B
test blob (not a production size/timing estimate); 1,812,426 B
packed late. No memory was made executable by the worker.

## All-block host size analysis

Read-only measurement of the exact real-menu late span (4,526,080 B,
SHA `4906d8497fb31d9de93132d34efb56277a9e415cc62899c2f99677f47a092748`),
at most 128 KiB decoded per independent checked zstd frame. All
35 frames decode with matching expected digest and original bytes
in each comparison. Branch transform reversed over the complete
rejoined Image using the existing branch.py (global offset matters).

| Late payload | One frame B | 35 independent frames B | Extra B |
|---|---:|---:|---:|
| Raw | 1,951,339 | 2,118,345 | 167,006 |
| Existing branch transform | 1,812,367 | 1,999,340 | 186,973 |

Illustrative descriptor allowance 1,432 B (two lengths and SHA per
block, one overall digest), **not an approved wire format**.
Branch transform independent frames plus this allowance cost
84.07 ms of estimated transfer at 23,800 B/ms, about 7.9 ms
more than the whole-frame estimate, before decode/verify. Raw
independent frames 89.07 ms E. This is the cost of independently
decodable frames, not measured handheld or menu latency.

## Reproduce in disposable guest

K is the matched prepared kernel **after alias and entry diagnostic
patches**, C the exact real-menu settled Image, E its linked ELF,
W a new scratch directory, Q matched QEMU, INC QEMU include/qemu,
A static fixture initrd and D1/D2 matched panel DTBs.

    S=$PWD/tools/kernel-split/worker-review
    python3 -B "$S/measure-blocks.py" "$C" "$E"
    python3 -B "$S/make-fixture.py" "$C" "$E" "$K"
    patch -d "$K" -p1 --dry-run --fuzz=0 < "$S/guest-worker.patch"
    patch -d "$K" -p1 --fuzz=0 < "$S/guest-worker.patch"

Build with the same metadata and toolchain; repeat the
[exact test-only target placement](../entry-review/README.md#reproduce-the-diagnostic)
and audit. With worker Image I and its ELF V:

    cc -shared -fPIC -O2 -fvisibility=hidden -Wall -Wextra -Werror \
      -DBIRD_STOP_AT_ENTRY=1 -I"$INC" tools/kernel-split/delay-review/preinit-trace.c \
      -o "$W/trace.so"
    CHECK=$PWD/tools/kernel-split/entry-review/check-entry.py
    python3 -B "$CHECK" "$Q" "$I" "$V" "$A" "$D1" "$D2" "$W/trace.so" "$W/positive"
    python3 -B "$CHECK" --worker-profile --speed 5 \
      "$Q" "$I" "$V" "$A" "$D1" "$D2" "$W/trace.so" "$W/profile"
    for case in damaged-frame missing-frame-zero-fixture short-frame-zero-tail wrong-expected-digest; do
      python3 -B "$S/negative-fixture.py" "$I" "$V" "$W/$case.Image" "$case"
      python3 -B "$CHECK" --expect-reject --speed 5 \
        "$Q" "$W/$case.Image" "$V" "$A" "$D1" "$D2" "$W/trace.so" "$W/$case"
      rm "$W/$case.Image"
    done

The generator and negative copies require exact known local fixture
hashes and are not general image tools. Do not commit generated
inputs or images. The owner model and publication experiment remain
separate. Real step 3 needs immutable descriptor binding, a complete
preallocated worker loop with owner/self-miss/flag and background
deadline semantics, verified W→RO then RX publication and return on
all CPUs. No change to the loader, trust or release contract here.

## Guest: reserve page-table leaves before any fault

Experimental, unselected incremental patch `guest-prealloc.patch` applies
after the revised alias patch, independently of the entry and worker
diagnostics. The matched 4 KiB page-table build reserves empty high-address
leaf tables during initial mapping and uses ordinary 4 KiB RW/NX linear
leaves for the same span. The read-only guest gate verifies every high
leaf is empty and translation-faulting, and every direct leaf is present,
non-contiguous, writable and PXN/UXN. It does not change protection from
exception context or publish any executable page.

Matched real-menu guest fixture (source f612f18, both RG34XX-SP H700
panel models, speed 5): **2/2** reached the actual launcher marker with
the above gate and zero late instruction, read or write accesses. Image
SHA-256 `5884bfcb94517aacb1fcaefe2063889f9d19d4dc0af27a898d47474ca73c012a`;
ELF `6396b92198c91f075ac9525789c6c2ed94f75d853c88555177617fdad8fd7ec5`.
The matched front is 3,334,704 B versus 5,013,497 B all-loaded
(70.54 ms transfer estimate at 23,800 B/ms), late frame 1,812,264 B.
Linked patch-site audit still reports zero destinations in the late range
(12,593 alternatives, 1,025 switches, 20 constants).

This is a mapping prerequisite only. The bounded worker diagnostic has
not become a returning handler. The authenticated handoff, complete
publication/rollback protocol, concurrent access, real game and hardware
coherency evidence remain open. No target configuration changed.

## Analysis: remaining handler integration boundary

At main `094d9cfec557861faa93d1a3a2d0a8406355f69d`, the existing
[archive handoff](https://github.com/danielbuva/birdOS/blob/094d9cfec557861faa93d1a3a2d0a8406355f69d/tools/system/late-archive.patch#L71-L145)
is a process-context protocol: `bird_archive_finish` calls `ioremap`,
`wait_for_it` sleeps with `usleep_range`, and
`bird_archive_wait` waits for a completion. It is not reusable from
the pre-Linux-abort entry, which has demonstrably reached the private
stack without those facilities. The current loader contract describes
archive transport and integrity, not a verified descriptor for each
late executable block. The existing checksum/arrival markers are not
an approved release identity.

The synthetic fixed-digest worker passed because its expectation was
part of the known guest build; this does not establish that expectation
for a real arriving image. The required integration inputs are an
owner-reviewed immutable build/variant/block identity, a bounded
arrival/status interface usable from the early entry, and the
watchdog/unfinished-state handoff covering the entire late range.
Neither an ordinary archive wait nor the owner’s standalone publication
experiment demonstrates the integrated path. The fully loaded and
negative-map menu gate is verified; the returning handler, delayed
and concurrent misses, and fallback tests are not verified. Hold
publication until those interfaces are agreed; retain the ordinary
kernel and the existing verification and recovery path.
