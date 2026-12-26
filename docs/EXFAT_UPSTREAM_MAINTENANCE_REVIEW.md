# exFAT upstream maintenance (host source verification; proposed review)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Exact Linux7.0.11 locked archive, normal b2ebed3 source preparation
(23 vendor patches, all Bird patches/transforms, both panel hashes).
The eight defensive source reviews are separate, unselected and ordered
by dependencies. GPL-2.0-or-later directory driver files retain
upstream author/reviewer attribution. Official upstream source
commits and archive-patch SHA-256:

| order | commit | adapted responsibility | upstream patch SHA |
|---|---|---|---|
| 1 | 942296784b | preserve benign secondary metadata on rename/move | 67b7f29ee306283c8d05946aefd57e6235aae01747ef9a5e982bd52260ca12b5 |
| 2 | 896fcc9357 | preserve source until destination write completes | 5116b15aa2fffcfc954924e3293b8b84890d4a88affe37221d1659f531458a2b |
| 3 | cb9dbf8a4e | account allocated clusters consistently | f88f11e54a5cf6ae5810fae05bbc34844d0073bb1d3fb790d0a01a814d1ea3e8 |
| 4 | 48acff2eed | serialize free-space checks with allocation | 84c2110025ad1afbaa16cbcde5ff424435f8b59c3a145f3e7ead647f7e083882 |
| 5 | ce12a39bed | directory allocation cleanup | 0e3ea9e46fee37a407d715605c76bb0a9dd345224b0205c1bde8172f28e7b2bf |
| 6 | 0901a71e8c | entry creation cleanup | b4773795525283909a70d4ec4a3ab91bf1afb699d5c03a29a42a609cbdba6f60 |
| 7 | 7d390ca06f | remount dirty-state handling | 92acbba4f6013139a3656f3f2ab8bacc3536de60c963db9f581429f0e9550a2c |
| 8 | 3f5f8ee991 | entry lifetime maintenance | 672a755abcfcbbda22af8b92d8a5512d20fba2dc01ffdc9e97da860238980444 |

The first patch deliberately replaces the local shorter-name entry-count
assignment with upstream's count including retained secondary entries;
it must preserve the already verified local checksum behavior, not
revert it. Its local context comment/blank line were adapted. Apply
move ordering after that prerequisite. Accounting and bitmap-lock
adapt the older success path (num_alloc and no newer done label).
Entry cleanup applies after preservation. Others fit with context
offsets. No broader driver rewrite or production recipe selection.

`python3 tools/cloud/check-exfat-upstream-maintenance.py PREPARED_TREE`
copies only disposable source, applies each patch at zero fuzz and
verifies exact full C/header tree digest at every stage. Two applications
byte-identical. Actual pinned valid entry initialization, removal,
type conversion and checksum functions compiled together with the
actual directory entry struct and authored valid metadata:
in-place shrink with and without benign metadata, separate move with
larger name preserving both vendor entries exactly, independent
checksum and count, source unchanged before publication, zero disposal
calls for relocation, two deletion callbacks for final deletion.
Mock entry cache and disposal: no claim of physical clusters freed,
mounts or driver timing. Two host runs.
Actual per-stage target object rebuild and matched normal guest
filesystem control/candidate are separate pending checks. No malformed
image, exploit reproduction, real card, physical fault or release.

## Matched build and normal filesystem guest (verified)

The per-stage target rebuild and matched guest are now complete. An
initial scratch copy preserved timestamps so make incorrectly skipped
source changes; that identical no-op Image and unchanged size rows were
discarded before testing. Explicitly touched source/header files,
asserted ten actual compile records per stage, then linked distinct
guest Images. A missing FATtools import in the existing guest runner
was resolved with its pinned documented 1.1.23 dependency, no runner
change or skipped checks.

GCC14.2 ARM64, same resolved tier1 config
7433134d4582ff4830943201450336be665b1487fdd6b65182e62f0955a14e0a;
aggregate ten separate exFAT objects (not kernel compressed size):

| stage | text | data | BSS |
|---|---:|---:|---:|
| base | 63579 | 201 | 48 |
| preserve-secondary | 64334 | 213 | 48 |
| move-order | 64298 | 213 | 48 |
| cluster-accounting | 64298 | 213 | 48 |
| bitmap-lock | 64234 | 213 | 48 |
| dir-zero-cleanup | 64298 | 213 | 48 |
| entry-cleanup | 64458 | 213 | 48 |
| remount-dirty | 64490 | 213 | 48 |
| entry-lifetime | 64522 | 213 | 48 |

Guest-only grow-guest.config resolved SHA
ed95fe823e08f1e4a9d594ad6a7b22194c3cd1d5cfeac8af34b60f4c8eee43c6.
Matched baseline Image SHA
336a4bc2935e5debe0d693014746d279e9b5eb0a7cc54c78f839dfe8ba687992,
all-eight Image
8c659ec057d08ce602e0cff8674413fd11eb245fb1784694959a99e303efcced.
Exact existing `check-filesystem-normal-guest.py` against each Image,
QEMU10.0.13 TCG CPU A53, static BusyBox SHA
7d93682be37cf6ed46699f6fff546b80bf133cf8ec342c2d04bc23387f78bc34,
exfatprogs 1.2.9/dosfstools4.2. Both exFAT and VFAT 64 MiB scratch
cards passed all four actual guests, unique completion, fresh and
post-unmount strict read-only checks, create/reopen/rename/move/delete,
valid UTF-8/multi-entry directories, bounded ENOSPC refusal and retry
with previous/unrelated bytes preserved. No change to ordinary fixture.
This does not yet establish the separate save-publication cut matrix,
physical behavior, real controller errors/rail changes or canonical
kernel compatibility. Keep review-only until those gates and
owner acceptance.

### Existing RAW save-publication cut regression (verified guest)

After the ordinary runs, replayed the existing unmodified
`check-save-guest.py final.Image BUSYBOX --filesystems exfat` with
the all-eight Image SHA above. **32/32** selected before/after
publication boundaries recovered, no failed cuts. Every pre-inspect,
post-inspect and after-retry read-only fsck result was zero (32 groups
of 0/0/0). Expected old/new whole battery and state generations,
commit markers, unrelated profile bytes and complete retry plus
readback held in the fixture. This preserves the prior local
shorter-name checksum fix's exFAT regression gate; the ext4 cut matrix
was not rerun. This is the existing disposable virtual RAW publisher,
not the full production update path, actual core/RZIP behavior, real
torn-media/power loss or canonical H700/device acceptance.

## Recheck against build 20 source (host + guest, 2026-12-24)

Prepared source `4580ce033313267715d74af7c949db7056419fb8`,
locked Linux 7.0.11 and ROCKNIX archives, default panel_early=1.
Kernel recipe, pins, exFAT reviews and guest fixtures are unchanged
through current `f66f2b18`. **No option selected.**

All eight review patches apply in their documented order with
zero fuzz; namei offsets up to 72 lines reflect the selected
replacement change. The other seven maintenance patches (rows
2, 8, 3 in that order) also apply with zero fuzz, no rejects.
The old exact source oracle correctly refused the changed base;
the same existing valid metadata oracle against the actual
eight-patch tree reported normal_in_place=2, separate_move=1,
relocation_disposals=0, deletion_callbacks=2.

**The eight alone no longer compile.** The selected
[replacement patch](../tools/system/exfat-replace.patch) adds
`exfat_replace_file`, whose two helper calls still use the
old signatures after preserve-secondary changes them. The actual
compiler reports both too-few-arguments calls in namei.c (lines
1240 and 1253 of the prepared eight-patch tree). Zero-fuzz
application is not a link gate.

Experimental, **unselected**
[compatibility bridge](../tools/system/exfat-review-replace-bridge.patch)
applies after all eight. It uses their existing extra-entry count
for both source and destination before any modification. A
nonempty valid secondary set goes to the ordinary reviewed
metadata-preserving path, and an inconsistent count returns EIO.
For the ordinary fast path, the new helper arguments describe
zero benign entries and no benign-cluster disposal. Existing
write, flush, replacement and publication order stays unchanged.
This is a candidate integration patch, not a proof of actual
vendor-extension recovery.

### Matched guest matrix

GCC 14.2, ARM64 virtual guest via QEMU10.0.13 TCG, exfatprogs
1.2.9, static BusyBox SHA-256
`7d93682be37cf6ed46699f6fff546b80bf133cf8ec342c2d04bc23387f78bc34`.
Both linked Images 6,793,224 B, identical resolved grow+update
guest config SHA
`e43ff4ac3f15053a9cf6dbffe929b7fcc978ad1441c74d5c24f1ff48c3bba841`.
All ten exFAT objects were actually rebuilt across the candidate
compile and bridge retry.

| Existing test | Selected baseline | Eight reviews + bridge |
|---|---:|---:|
| RAW exFAT save publication cuts recovered | 32/32 | 32/32 |
| All three strict read-only fsck checks per cut | 0/0/0 in all 32 | 0/0/0 in all 32 |
| Replacement matrix (24 saves replaced twice) | 3,026 cards, 390 writes | 3,026 cards, 390 writes |
| Missing / duplicate / marked-free / damaged / checksum | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 |
| Later-save rollback | 0 | 0 |

Baseline Image SHA-256
`2a2f166c93f09e7c50f2cf0b394fc311f29eb7414a31ac335835ef8289980d58`;
eight plus bridge
`6ead457521ec096a7c8a694c1d4a44dd5a894dccdc504520cddd0d840ca51544`.
Existing `check-save-guest.py IMAGE BUSYBOX --filesystems exfat`
and `check-exfat-replace.py IMAGE` ran unchanged. No loss observed
on either. The RAW runner's final PARTIAL label is intentional:
all exFAT cuts selected, other filesystems not rerun. Real
vendor-secondary cases, physical power cuts, controller/DMA
behavior, and the canonical full build remain separate gates.
