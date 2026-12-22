# User state power-cut replay (board task 50)

**Analysis / proposed guest work**, checked against main `766d0f7` (the
writers below are unchanged from `f72aa8d`). One OS, no changed defaults
or installed card. A host process stop does not reproduce filesystem or
device power loss. A QEMU cut at a syscall boundary still does not model
an SD controller's cache, a torn sector, or the RG34XX-SP timing.

## Actual publishers and existing coverage

| Data and real path | Existing write and recovery contract | Existing test / remaining cut target |
| --- | --- | --- |
| Favorites, DATA `Bird/state/favorites.txt` | [`save_favorites()`](../launcher/bird-launcher.c#L3407) creates the sibling temp, writes visible paths in pages and appends unresolved old paths, fsyncs file, closes, renames, fsyncs directory. A negative return leaves old bytes; positive means visible rename but failed directory sync. | [Launcher host harness](../kernel/rocknix/tests/launcher-runtime-host.c) tests the actual branch with fake syscalls, unsupported/absent paths, read/write/rename/sync failures and rollback. Guest: use a synthetic runtime catalogue, favorites spanning several buffer writes, and one absent-but-well-formed path; old or new **complete** ordered lines and unchanged absent path after each cut. An intentionally empty favorite set is valid, never a claim about a half-written nonempty one. |
| Menu dim and power mode, DATA `Bird/state/menu-dim`, `power-mode` | [`store_setting()`](../launcher/bird-launcher.c#L5162) writes temp/fsync/close/rename/dir sync. [`change_tool_setting()`](../launcher/bird-launcher.c#L5191) writes `D10`/ `D11`, `performance`/ `saver`; balanced removes power-mode (absence intentionally means balanced). Directory sync errors after rename are not separately reported; balanced uses unlink without an explicit directory sync. | [`run_tool_setting_tests`](../kernel/rocknix/tests/launcher-runtime-host.c) covers byte values, rename failure, balanced unlink. Guest: each old/new exact persisted value plus the intentional absent case; no empty/partial text as a substitute. Do not equate old/new survival with an acknowledged edit being durable. |
| `system.cfg` live settings (e.g. volume and brightness), `/storage/.config/system/configs/system.cfg` | [`bird_edit_settings()`](../tools/system/retroarch-settings.sh#L3) takes directory flock, emits temp with noclobber, closes, `chmod --reference`, renames. There is no explicit file or directory fsync in this writer. [Volume key](../kernel/rocknix/stock-root/bird-volume.sh#L99) calls `set_setting`. The real production mount is the ext4 STORAGE image, not the outer exFAT card. | [`check-system.py` SETTINGS](../tools/system/check-system.py#L149) covers concurrent settings, delete/sort and process interruption before mv. Guest: drive the existing Bash function against disposable paths with GNU tools; old/new complete text and unknown lines. Primary production check on ext4-in-exFAT; direct FAT/exFAT is additional qualification, including unsupported chmod/flock outcomes, not an installed-layout assertion. |
| Shutdown settings checkpoint, `system.cfg.backup` | [`bird-save-config.sh`](../kernel/rocknix/stock-root/bird-save-config.sh#L72) exclusively allocates temp, copies and byte-compares nonempty source, syncs it, renames, then syncs directory. Live source remains unchanged. The append-only log is diagnostic, not the checkpoint. | [Host test](../kernel/rocknix/tests/test-stock-root-save-config.sh) already mocks copy truncation/failure, source race, rename/sync errors, missing paths and cleanup. Guest: real copy/sync/rename sequence on mounted ext4 (and FAT/exFAT fixture where supported), independent old/new comparison, not another mock run. |
| `BIRD/bird-config.json` (configurator intent) | [Add output](../site/index.html#L1291) serializes the merged plan into a ZIP; browser does **not** write a mounted card. [OTA contract](OFFLINE_UPDATE.md) says preserve this export byte-for-byte. Current alpha `Bird/choices.txt` is a different selector, owned by update and pack work. | [Add-to-card handoff](ADD_TO_CARD_HANDOFF.md), [`test-add-to-card.py`](../kernel/rocknix/tests/test-add-to-card.py) check export/import; [`test-data-preservation.py`](../kernel/rocknix/tests/test-data-preservation.py#L204) preserves changed config during signed updates. In the task 35 cut matrix, include exact config bytes as an invariant. **Question for board:** which on-card publisher, if any, should task 50 cut? Do not invent a direct browser/device write or teach a test helper to stand in for the real external copy. |
| Library catalogue / inventory / index state, DATA `Bird/state/library.catalog`, `Bird/library/inventory.tsv`, `index-state.json` | [`write_atomic()`](../generate-launcher-catalog.py#L946): sibling temp, write, flush, fsync, replace, attempt directory fsync (directory errors ignored). [Index publication](../bird-library-index.py#L639): catalog then inventory then cache state, with repair when old state points at a different new catalog ID. | [Indexer tests](../kernel/rocknix/tests/test-bird-library-index.py) already cover cache reuse, missing inventory, truncated catalog, explicit damaged-body repair and changed paths. New process-death test stops before/after each of the **three real publishers**, verifies per-file old/new bytes, reruns the indexer and verifies all new files plus unchanged ROM bytes. Guest: syscall-level cuts within each publisher, not simply these six boundaries. The report and append-only move journal are diagnostics with separate contracts; decide explicitly if included. |
| Crash note, DATA `Bird/log/session.txt` and `last-restart.txt` | [`write_note()`](../tools/system/bird-crashlog.c#L171) overwrites a 128-byte note in place and fsyncs. [`note_clean()`](../tools/system/bird-init.c#L557) writes seven bytes only when the current boot ID matches, after shutdown's first sync; shutdown syncs again. [Collector](../tools/system/bird-crashlog.c#L839) replaces last-restart summary, then changes the note, then frees RAM records; last summary uses `write_file(..., 0)` without explicit fsync. | [Host crashlog test](../kernel/rocknix/tests/test-crashlog.sh) covers classification, pruning, retaining failed RAM records, 128-byte note; [existing exFAT guest](../tools/system/check-session-note-qemu.py) replays eight whole boot endings, not cuts around writes; [docs](CRASH_LOG.md#checks) labels its kernel version. Guest: distinguish existing 128B note from first allocation; cut before/after the in-place note pwrite, 7B clean pwrite and sync, summary temp/create/write/close/rename, and RAM-record retirement. Check complete record bytes and previous boot identification; do not assume first creation or torn-sector physical behavior is safe. The existing owner decides any repair. |

Settings ownership is still changing. Do not edit launcher, standby,
audio, supervisor, signing or updater production code for this
qualification. If task 50 also means `recent.txt` (since the
[recent games list](RECENT_GAMES.md#the-log) one unsynced append at a launch,
and temp/fsync/rename when tidied), menu return checkpoint, report files or
`Bird/choices.txt`, add them explicitly with the same owner/recovery
contract rather than treating the list above as the whole filesystem.

## Reuse the guest cut mechanism

Re-use task 47's SDHCI QEMU card and serial cut protocol in
`tools/cloud/check-grow-guest.py` after it lands. Keep synthetic data
small, make one clean source image per writer/mount, then clone allocated
extents into disposable regular files before each cut. For VFAT and
exFAT, mount the target inside the guest; for STORAGE-specific settings,
also mount an ext4 image inside the DATA mount. Run the real writer once
without cuts to get a reference after-state and a count and order of
mutation boundaries. Record the exact writer/recipe commit, compiler,
resolved pinned Linux config, filesystem format and mount options.

For the launcher state publishers,
[`launcher-state-cut.c`](../tools/cloud/launcher-state-cut.c) is a
small guest-only entry point using the same production C and its
existing `BIRD_HOST_TEST` syscall seam, forwarding AArch64 guest
syscalls unchanged. It emits `STATE_STEP` before/after each selected
mutation call (open/truncate, write, fsync, close, rename/unlink); at
`STATE_CUT` it pauses for the parent to kill QEMU. This is not a
simulated syscall success. It calls only the actual favorite or shared
setting publisher; menu drawing is covered by the host runtime tests.

```sh
clang --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 \
  -ffreestanding -ffunction-sections -fdata-sections -fno-builtin \
  -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror \
  -Wno-unused-function -Wno-unused-variable -static -fuse-ld=lld \
  -Wl,--gc-sections,--build-id=none,-e,_start \
  tools/cloud/launcher-state-cut.c -o STATE_CUT_BINARY
```

Inside the **disposable guest** (standard fds open to console, target
mount bound at `/storage/bird-data`), invoke the binary with
`favorites|menu-dim|power-mode N`. Start with `N=-1` to enumerate
before/after boundaries and establish the new bytes; replay each
zero-based boundary and require `STATE_CUT`, not a timeout. Favorites
requires an independently generated synthetic runtime catalogue
(as in task 46), and seed enough favorites to force multi-page writes.
The other modes set `D11` and `saver` respectively; balanced deletion
needs an additional menu-action replay. Do not pass the actual card or
install this test binary.

For Python, shell and libc writers, the same serial-cut runner must
stop before/after **actual mutation syscalls** in the guest, not just
before calling a buffered Python write or a shell function. A test-only
owned-child syscall tracer in the disposable guest can cover actual
writes, flushes, truncation/create, replace/rename, directory sync,
unlink and close across the writer's own fork/exec children. Use the
reference execution's counted events, exclude stdout/diagnostic writes
from the target invariant, and document any additional writes. No
unrelated process tracing, no production binary injection, and no
handheld involvement. A process stop *between* complete publisher
calls is a useful separate layer but does not replace this guest cut.

For each trial, kill QEMU on the marker (no orderly sync), remount in
a second guest before retry and export exact old/new bytes and file
presence. Re-run the expected repair/next action and compare its
source and user files; run independent fsck read-only. Distinguish the
legitimate FAT dirty bit after a cut from corrupt metadata or an
unreadable file; do not repair the image before collecting the
counterexample. Repeated cuts and an intentionally empty/absent
initial value are separate fixtures. A fully acknowledged writer
must persist its final value in the matched no-cut/restart control.
Measure clean reference operations and cut counts, not handheld
latency under TCG or an instrumented process.

## Evidence so far

**Host verified (Python 3.12.16):** six process-death cases around
the real indexer atomic publication calls (before/after catalog,
inventory and state) preserved each old or new complete file and
both synthetic content files; rerunning the same ordinary index
restored the exact three new byte sequences. This test is separate
from task 46's mounted readback. It does not count the writes
inside `write_atomic` and does not establish guest power-cut behavior.

**Host build only (Clang/LLD 19.1.7):** the launcher guest-only helper
above compiled as a 541,072-byte static AArch64 ELF in a named scratch
directory, then the binary was removed. No guest executed for this
slice. The kernel, virtual SD mount, trace/cut driver and independent
filesystem checks remain to be exercised together.

**Needs Mac:** after the cloud matrix, use an owner-assigned disposable
physical card for matched settings/save persistence and actual
restart/cut validation. Neither a QEMU nor a synthetic host pass changes
the installed system.

### Launcher-only runner (experimental; host build verified)

`tools/cloud/check-launcher-state-guest.py KERNEL BUSYBOX` reuses the
grow guest's serial marker runner and rescue image/partition builders.
Use `--filesystems vfat --writers favorites --max-cuts 1` for a
partial smoke before the complete matrix. The fixture contains an
actual generated catalogue of 80 fictional games, 10,937 bytes of
old favorite lines (including an absent path), a settings value, a
config export and an unrelated save. It mirrors those files on the
other partition to check that unrelated data stays intact. The
favorite operation now requests one desired value, not an
unconditional toggle, so retry never undoes an already-completed
edit.

After each observed cut, the runner collects raw read-only fsck on
both partitions, mounts read-only to check every committed file
digest, retries the real publisher, checks final bytes and requires
independent volume checks. The selected publisher's own temp file may
be visible during interruption; it is never counted as committed
state. The owner-approved shared disposable-copy proof accepts only
a clean result or proven FAT dirty flag alone, separately before and
after retry. All other diagnostics remain failures. The original
card image is never normalized or repaired by the proof.

**Host only:** fixture generation uses the real indexer and generated
91 files per partition. Independent snapshot verification accepted
old/new exact bytes and a publication temp, and refused both a
changed target and a changed separate save for each of the three
publishers. Clang/LLD produced a 541,232-byte static guest test ELF
and 2,519,040-byte initrd. No guest boot or filesystem cut has run
for this runner yet. Remaining task 50 lanes (balanced unlink,
system.cfg, crash notes, indexer inner writes, and the config export
question) are unchanged.

### Crash note and live settings: reuse existing guest checks first

**Analysis / host check, no new guest run.** The existing session-note
guest boots real bird-init and bird-crashlog on one exFAT disk, with an
ext4 loop mounted as STORAGE. Extend that fixture rather than build a
second simulator. Its eight whole-boot endings previously checked
classification after the collector; the revised check additionally
reads and compares the entire 128-byte note from the mounted disk
*before* the collector runs and again after it. An early restart has
to leave the exact previous bytes; initial absence is legitimate; a
clean shutdown changes only the first seven bytes of the matching
boot's record. The original classification and fsck tests remain.
The nested loop layout is real for the guest, but its prior kernel
was not the pinned birdOS kernel.

For settings, the existing full-system guest's actual Bash publisher
test now uses a sibling fixture directory on the mounted STORAGE
rather than /tmp. It checks the same concurrent changes, interruption
before rename and retry, confirms the active configuration did not
change, and removes the fixture. The `--fresh --packs` source guest
can exercise ext4 (the ordinary profiles use tmpfs); this still lacks
the production nested exFAT-backed loop. Host extraction of that
existing test block passed against the real Bash publisher with a
disposable active configuration. The session-note guest C source
compiled for syntax and its host raw-record parser passed exact
before/after byte checks. Neither result is a power-cut pass.

**Proposed next sequential guest slice (no production changes):**

1. Repeat the existing eight session-note endings on the matched
   kernel, including exact pre-collector bytes. Then add narrow
   test-only write/flush markers to *only* the note publication in
   the collector and the matching-boot clean transition in bird-init;
   forward real filesystem calls unchanged and reuse the serial
   cut driver. Start from a complete running record and previous
   report, then use a separate first-creation seed with no note.
   For the established note require exact old or new 128 bytes after
   a cut; first creation may legitimately leave no file or an
   empty file before the first complete write. A partial or
   unrecognized record is incomplete evidence, not proof of a
   successful clean ending. Observe read-only bytes and filesystem
   status **before** running the next collector; record classification
   and retry separately. A temporary diagnostic file is not a
   committed previous report. Preserve unrelated settings and saves.
2. Reuse the nested STORAGE mount in that guest and extend its
   disposable root with the same Bash, coreutils, awk and flock
   implementations already exercised in the source-system guest.
   Seed a live config and a distinct prior backup, plus unrelated
   settings and save bytes. Run the actual `set_setting` and
   `del_setting` functions and the existing shutdown checkpoint
   script in separate cases. Trace only their own test-owned
   filesystem mutations with the shared guest serial-cut protocol.
   Compare pre-cut, post-cut and retry file contents with an independent
   reference; require absence of a legitimately deleted key, not a
   truncated file. Live edits and backup are different contracts:
   existing live writer does not explicitly flush the file or dir,
   while the backup verifies and flushes before publishing. The
   diagnostic shutdown log can differ; the active configuration and
   unrelated save bytes cannot. With the outer filesystem mounted
   read-only, export the nested image for an independent ext4 check
   without repairing it first; report journal-recovery requirements
   distinctly from actual loss or corruption. Use direct FAT/exFAT
   settings only as additional compatibility fixtures, since their
   directory locking and permission capabilities differ.

Do not report a kernel taint flag as a kernel oops, a guest reset
as proof against physical torn sectors, or host atomicity as
durability on the handheld. No experiment changes save policy.

## Verified patched guest results (2026-12-22)

At `9158815`, the pinned AArch64 Linux 7.0.11 guest kernel includes
the owner-reviewed exFAT correction `d727405` (Image SHA-256
`afd7349195ac43d718ce8e2f6028238edb4287672c83c9d064fa478faf67faf0`).
Clang 19.1.7, GCC 14.2 and QEMU 10.0.13 TCG. The full seeded
nonempty exFAT matrix passed all strict old-or-new, retry,
profile-preservation and read-only filesystem checks:

| Writer | exFAT strict recovery |
| --- | ---: |
| Favorites | 22/22 |
| Menu dim | 14/14 |
| Power mode | 14/14 |
| Total | **50/50** |

The VFAT smoke did not pass. The now-retained read-only checker
diagnostics identify a dirty/unmounted-state flag; no volume repair
was attempted and the nonzero strict result was retained. A
dirty-state report alone is not proof of clean metadata or permission
to relax the gate. Needs owner review: whether to use the existing
disposable-copy dirty-only proof already used by the update guest,
without mutating the original fixture or accepting any other
filesystem diagnostics. VFAT matrix, absent/empty cases and the
remaining independent user-state writers still require validation.
No real card or H700 hardware result.

### Verified follow-up: narrow FAT proof (guest, 2026-12-22)

Host mock confirms separate disposable extracted copies, unchanged
original card bytes, cleanup and propagation of any checker failure.
Patched Linux 7.0.11 guest Image and compiler as above; source base
`20448d3` plus the test-only proof change.

- VFAT smoke: one passed, dirty-only independently proven before and
  after retry. The expanded run completed 13 strict expected-state,
  readback and retry cases; all 13 pre/post checks classified only
  the flag. The next uncompleted trial produced an additional
  free-cluster accounting discrepancy; strict checker rejected it.
  This is not a matrix pass or proof of healthy FAT metadata.
- exFAT: 22/22 favorites and 10 additional menu-dim cases completed
  clean before a retry guest timed out. The separate selected
  menu-dim and power-mode replay passed all 28 cases clean.
  Combined coverage is 50 distinct completed cases across runs, not
  a single uninterrupted matrix; the timed-out invocation is not
  an accepted result. No dirty-flag exceptions were required.

The narrow rule did not waive other diagnostics or touch the
original trial media. VFAT's additional accounting discrepancy
remains a hard failure pending owner review. Absent/empty and
remaining user-state routes are separate work. No physical evidence.

### Verified recent-history normal controls (guest)

Source base `ed71ae9` plus test-only recent-history fixture.
Patched Linux 7.0.11 AArch64 guest and QEMU 10.0.13 TCG as above.
Four normal append/reopen journeys passed: existing and absent/empty
history on VFAT and exFAT. Actual recent-history writer used; exact
expected decoded view and committed record checked on fresh reopen,
all unrelated bytes including Favorites and saved progress retained,
normal read-only volume checks clean. Existing no-sync recent-history
behavior unchanged. This is an ordinary control, not power-cut
coverage; damaged/empty-after-interruption acceptance remains
separate from the strict Favorites/settings old-or-new contract.

### Verified ordinary absent/empty controls (guest)

At source base `bc26878` plus test-only controls fixture,
the same prior verified patched Linux 7.0.11 guest Image
(`afd7349195ac43d718ce8e2f6028238edb4287672c83c9d064fa478faf67faf0`)
completed four normal journeys (absent and empty initial history/
settings on both VFAT and exFAT). Real launcher writers add first/
remove last favorite, change dim state and cycle power to balanced;
fresh readback/decoded view and exact unrelated Favorites/save/
profile inventories passed. Valid empty favorite bytes and absent
balanced power setting retain their distinct semantics. All
normal post-edit read-only checks were clean. The seeded
interruption matrix is unchanged. No new cut/hardware result.

The existing real session-note fixture was separately attempted
with a disposable guest config adding virtio block and loop
support. Config and Image build passed but the first nested
STORAGE mount returned EBUSY, so the run ended before any accepted
note/volume comparator. This does not invalidate earlier owner
guest evidence or establish a production mount failure.

### FAT advisory accounting classification (task 50, QEMU guest)

Owner-approved test-only change `9292b2e` extends the launcher-state
observer to classify advisory FSInfo accounting separately from the
previous dirty-flag-only case. The proof is limited to a second
disposable copy, requires unchanged length and exact image equivalence
outside the specifically approved accounting fields/flag, then a
strict clean read-only checker result. Other callers and all actual
normalization paths remain unchanged. Targeted Linux host tests pass;
no real card repair or production policy was added.

On the existing patched Linux 7.0.11 AArch64 QEMU 10.0.13 guest and
normal fictional favorite/profile data, 19 interruption recovery
comparisons completed with exact old/new committed content and
unchanged unrelated data. Independent pre/post classifications:

| Class | Before retry | After retry |
| --- | ---: | ---: |
| Clean | 0 | 0 |
| Dirty flag only | 13 | 13 |
| Advisory FSInfo accounting only | 6 | 6 |

The expanded VFAT run then stopped on a structural filesystem
metadata repair outside the approved classes. This is a hard failure,
not a new accepted normalization class or a proof of intact data for
that observation. No production change follows. Keep the complete
VFAT matrix open; the earlier exFAT results stand separately.
Needs Mac/owner review: decide filesystem-level recovery policy with
matched physical-card evidence, retaining exact user data checks.

### Independent VFAT setting writers (task 50, QEMU guest)

Source `65ac133`, same ordinary disposable guest/kernel and strict
observation-only classification as above. The independent menu-dim
and power-mode writers completed eleven recovery comparisons each
before stopping on separate filesystem diagnostics outside the two
allowed metadata classes. Exact old/new committed data, unrelated
save/profile bytes and repeat checks passed for the completed cases.

| Writer | Completed | Dirty only before/after | Accounting only before/after |
| --- | ---: | ---: | ---: |
| Favorites (earlier run) | 19 | 13 / 13 | 6 / 6 |
| Menu dim | 11 | 5 / 5 | 6 / 6 |
| Power mode | 11 | 5 / 5 | 6 / 6 |
| Total distinct completed comparisons | 41 | 23 / 23 | 18 / 18 |

All three partial VFAT runs stopped at the strict structural metadata
boundary; none is a complete matrix or an authorization to normalize a
card. No further allowance, retry or production repair was added.
Earlier distinct exFAT results remain separate. Needs owner/Mac:
review the filesystem-level recovery policy and durability evidence
before a claim about all ordinary writes on a real card.
