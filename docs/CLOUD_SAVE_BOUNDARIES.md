# Save durability boundaries (task 39)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Host/experimental:** `tools/cloud/check-save-boundary.c` calls the real
`bird_save_begin`, `bird_save_chunk` and `bird_save_publish` in RAW mode.
Only the test translation unit wraps the file syscalls. It creates a named
fixture subdirectory from scratch and refuses to publish in an unseeded
directory. It writes an 8 KiB synthetic cartridge save first and a 64 KiB
synthetic state second. Each consists of two deterministic distinct chunks.
The checker reads exact complete bytes, rejects missing/partial files, and
rejects a new state with an old battery. The caller passes the minimum
expected generations from the last observed `SAVE_*_COMMITTED` markers
(0 = old, 1 = new). A visible rename is not a promised commit.

Compile the test-only fixture without `NDEBUG`:

```sh
cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror \
    tools/cloud/check-save-boundary.c -o /tmp/save-boundary
```

A clean normal run emits the number of observable before/after boundaries.
This host replay kills the publisher rather than a guest, so does not lose
the filesystem's page cache or establish media durability:

```python
import re, subprocess, tempfile
exe = "/tmp/save-boundary"
with tempfile.TemporaryDirectory() as directory:
    subprocess.run([exe, directory, "seed"], check=True)
    log = subprocess.check_output([exe, directory, "publish"], text=True)
steps = len(re.findall(r"^SAVE_STEP ", log, re.M))
assert steps > 0
for stop in range(steps):
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([exe, directory, "seed"], check=True)
        with subprocess.Popen([exe, directory, "publish", str(stop)],
                              stdout=subprocess.PIPE, text=True) as proc:
            observed = []
            for line in proc.stdout:
                observed.append(line.strip())
                if line.strip() == "SAVE_CUT":
                    proc.kill()
                    break
            assert "SAVE_CUT" in observed
            proc.wait(timeout=5)
        b = int("SAVE_BATTERY_COMMITTED" in observed)
        s = int("SAVE_STATE_COMMITTED" in observed)
        subprocess.run([exe, directory, "verify", str(b), str(s)], check=True)
```

**Guest plan, unverified:** reuse the task 47/35 pinned ARM64 guest
kernel and BusyBox, enabling `CONFIG_EXT4_FS=y` in that disposable kernel
configuration (verify resolved setting). Cross-compile the same helper
with `aarch64-linux-gnu-gcc -static` and the host flags above. Put it into
the existing small initramfs, not the production SYSTEM. The guest mounts a
regular-file-backed 64 MiB virtual SD on its fixture mountpoint; format
separate fresh sparse files with mkfs.exfat and mkfs.ext4. Never format a
physical disk or mount a host path.

1. Seed each filesystem in the guest, unmount and shut down. Make a
   private sparse copy for each trial. On a normal publish run capture
   the actual boundary count and both commit markers.
2. For each boundary on that filesystem start from its seeded copy and
   pass the numeric stop to `publish`. Kill **QEMU**, not just the
   publisher, when the serial console emits `SAVE_CUT`. Record the two
   commit markers seen before the stop; do not drain/shutdown/sync the VM
   after the cut.
3. On a fresh guest mount the same copy and run
   `verify B S` (where B/S are the last observed commit generations).
   Ext4 normal kernel journal replay belongs before the readback. Record
   any mount/readback failure rather than performing an unknown repair.
   Unmount, then check the disposable image read-only with fsck.exfat -n
   or e2fsck -fn. Keep the initial fsck result distinct from the final
   check. The checker is not permission to generalize fsck repairs to a
   user's card.

**Real exit writer remains open.** The RAW fixture above is not RZIP,
RetroArch, the battery/state derivation, immediate relaunch or the low-RAM
fallback. Use the existing actual Gambatte fixture and `check-handover.py`
(`Game`, `steps_of`, `plain`, `battery`, `coherent`) instead of inventing a
new emulator. For the real system guest, `check-behind-menu.py` already
freezes the state filesystem, restarts the menu service, relaunches the
game from RAM, and drains two writer claims in order.

Extend those tests in their disposable guest so Saves and States are on
the selected exFAT/ext4 SD volume. Adapt the existing test-only
`check-stop.c` checkpoint (currently SIGKILLs the process at CHECK_STOP)
to optionally signal a serial-console checkpoint and pause; the host then
kills QEMU. This needs coordination and a real source-built frontend, not a
parallel save implementation. Cover a normal exit, relaunch while the first
claim is waiting, two claims in order, and the low-memory synchronous path.
On restart, the RAM queue is gone: only states committed before the power
cut are owed. Validate battery/state correspondence through the existing
Game helpers, keep the user's old committed state or the whole newer one,
and do not claim an uncommitted RAM claim can survive total VM power loss.
Report every missing boundary, filesystem error and guest-only vs
hardware-only limitation. No production implementation or defaults changed.

## Whole-VM RAW fixture runner

**Host/experimental:** `tools/cloud/check-save-guest.py` now implements the
above guest plan on independently formatted 64 MiB regular-file-backed
virtual SD surfaces (raw filesystem, **not** a production partition layout).
It shares the `check-grow-guest.py` serial cut/boot and sparse copy helpers
and `check-rescue-guest.py` initramfs archive helper. It builds only the
static test fixture, never an OS build or release. It does not run a guest
unless explicitly invoked.

```sh
# Start with the same known guest kernel/BusyBox as task 47/35.
# Resolved guest config must also have CONFIG_EXT4_FS=y and CONFIG_EXFAT_FS=y.
# Use the rootless tool PATH, LD_LIBRARY_PATH, PYTHONPATH and QEMU_DATA,
# where those tools were installed privately in the cloud workspace.
python3 tools/cloud/check-save-guest.py /path/to/uncompressed/Image /path/to/busybox
# A smoke only (not a matrix pass): --filesystems ext4 --max-cuts 1
```

The guest sets a known save/state and two unrelated profile files, captures
both committed digests after a normal run, then cuts QEMU at each observed
boundary on fresh copies. For each cut it records precisely which successful
publication markers preceded that boundary; the same native checker reads
whole expected old/new bytes after reboot. It checks matching SHA-256
inventories (including the unchanged profile and fixture marker), permits
only named publisher staging files after interruption and reports their
digests separately. A normal retry must produce the complete new pair,
leave all unrelated bytes unchanged and not introduce new stale staging
files. A fresh reboot confirms the retry. Direct read-only `fsck` is recorded
before normal mount/journal replay, after readback/unmount and after retry.
An interrupted mount may be dirty before replay; success requires the
post-recovery and final checks to be clean. Missing cut markers, broken
mounts, unexpected state, data loss, and failed final checks are failures,
not skipped coverage. No automatic repair. This models loss of the guest,
not the QEMU host's page cache, SD controller cache, or physical torn writes.

**Host evidence only:** `./run-host-tests.sh save-guest-contract` (1 pass)
compiles the RAW fixture and verifies 32 probe boundaries, four selected
publisher-process kills, exact committed digest constraints, and rejection
of incomplete/duplicate markers, bad commit order, missing or changed
files, conflicting generations, and staging outside the known directory.
The ARM64 static helper built (779,440 bytes; glibc/GCC 14.2 cross toolchain)
and test initramfs archived (2,757,632 bytes); both new 64 MiB volumes passed
host read-only fsck (exfatprogs 1.2.9 and e2fsck 1.47.2). No whole-QEMU cut or
physical-device result is asserted here. The real RZIP/exit/low-memory
replay above remains a separate integration requirement.

## Verified guest result: preserve the durability gate (2026-12-22)

Pinned Linux 7.0.11 plus the birdOS exFAT directory plug patch, Clang
19.1.7, QEMU 10.0.13 TCG and a guest-only ext4/exFAT/SDHCI configuration
(Image SHA-256 `bc1a215850e2bc3d915592fa1215bd7214df81ff819fdc4bc31ebee3c7d15c4b`).
The initial ext4 uncut control was invalid at epoch-zero guest time;
setting a valid fixture timestamp before the first mount made the
normal control and bounded smoke pass without changing the production
publisher or repairing an image.

The full whole-guest RAW fixture subsequently exercised 32 write
boundaries per filesystem:

| Filesystem | Exact pair/readback + completed retry | Clean on normal recovery and after retry |
| --- | ---: | ---: |
| ext4 | 32/32 | 32/32 |
| exFAT | 32/32 | 13/32 |

The nineteen exFAT cases failed the independent filesystem-health
requirement after normal reboot and unmount, even though the exact
expected pair remained readable and the eventual retry reached a
clean final check. The full test therefore returned failure. No
assertion was waived and the original trial was not repaired.
This is a disposable guest fixture, not evidence that a specific
physical handheld card is damaged or that actual core state writers
have all been validated.

**Needs owner review:** preserve the last verified generation and
distinguish visible or uncertain publication from durable completion.
Evaluate the existing file/directory durability contract and a
possible volume-level barrier or other owner-approved recovery policy
against real paired writers and matched latency measurements. A
successful later save is not an acceptable substitute for clean
recovery of the preceding committed generation. Investigate
accessibility, storage compatibility and user recovery before any
layout/migration/default change. No production change follows from
this result, and task 39 remains open.

### Follow-up: classify the read-only filesystem diagnostics (guest)

Review of the retained transcript, not another experiment:

| Initial recovery classification | exFAT cases |
| --- | ---: |
| Clean check | 13 |
| Directory-entry type and checksum inconsistencies | 19 |
| Failure attributable solely to an allocation leak or dirty flag | 0 |

No duplicate cluster-ownership diagnostic appears in the retained
transcript. That is not proof that the entire volume is healthy.
These are metadata-integrity failures and remain hard failures even
though subsequent complete publication passed the fixture's byte
checks. A second mount/unmount without writing and a matched
unpatched-driver comparison have not been measured. No repair or
production change follows from the classification.

### Cause and fix (2026-12-22)

**Reproduced and fixed in a guest.** The 19 cases match a mistake in the pinned driver, and
need no torn write. exFAT keeps a name in entries of 15 characters. A rename to a
name that needs fewer of them marks the spare entries deleted, but still counts
them in the file's checksum. The directory sync puts that wrong checksum on the
card. It is corrected only when the inode is written again, up to about half a
minute later, or at once by a clean shutdown.

Every publisher here writes a longer temporary name and renames it, so a save is
affected when the suffix crosses a multiple of 15 characters. Linux doesn't check
the checksum, so birdOS still reads the save. `fsck.exfat` calls the file corrupted
and its repair is to **delete** it. macOS and Windows were not tried.

[exfat-rename.patch](../tools/system/exfat-rename.patch) sets the count before the
checksum, as torvalds/linux does now. [check-exfat-rename.sh](../tools/cloud/check-exfat-rename.sh)
publishes a file on the pinned source with the kernel stopped right after the directory
sync: 4 of 8 cases damaged before, 0 of 8 after. The 32 cuts above then [all
passed](#verified-patched-kernel-regression-guest-2026-12-22). Left: check P4 on a unit.

### Verified patched-kernel regression (guest, 2026-12-22)

Using main `ab8c129` with the reviewed exFAT correction `d727405`,
the same Linux 7.0.11 AArch64 guest-only config
(SHA-256 `ca6c96e885bad34affd5f403b40f8d0247d17926756503fb9cc52fa3191a027d`)
built successfully with Clang 19.1.7. Patched Image SHA-256:
`afd7349195ac43d718ce8e2f6028238edb4287672c83c9d064fa478faf67faf0`.
QEMU 10.0.13 TCG, cross GCC 14.2.0 and exfatprogs 1.2.9.

| Covered scope | Strict recovery success |
| --- | ---: |
| exFAT before owner correction | 13/32 |
| exFAT with owner correction | **32/32** |
| ext4 earlier matched fixture | 32/32 |

All 32 selected exFAT cases recovered the expected whole pair and
unrelated profile bytes, completed their normal retry, and passed
every read-only filesystem-health check. Exit status zero; no failures.
The unfiltered two-filesystem invocation was not repeated; the
exFAT-only regression intentionally reports partial matrix scope.
This closes the requested guest regression, not validation of the
full H700 kernel, physical-media power loss or actual core-owned
RZIP/state writers. No production changes or relaxed checks in this run.

## Upstream exFAT maintenance slice (task 67, analysis)

Source at `ed71ae9`, pinned Linux 7.0.11. Official
[kernel.org release list](https://www.kernel.org/) and read-only
changeset metadata for
[stable v7.3.10](https://github.com/gregkh/linux/commits/v7.3.10/fs/exfat)
(`ea5adf2e`) and
[mainline v7.4](https://github.com/torvalds/linux/commits/v7.4/fs/exfat)
(`87b69755`), post-pin committer-date window.

| Observed path metadata | Records |
| --- | ---: |
| v7.0.14 | 0 |
| v7.3.10 | 43 (38 exFAT-specific) |
| v7.4 | 59 (44 exFAT-specific) |

This is a date-window path review, not an exhaustive exact graph
diff across stable/mainline branches. Broad maintenance areas
include allocation/accounting, ordinary write/read/sync and rename
durability, metadata and error handling, plus optional trim/swap
and direct-I/O paths. The ordinary birdOS DATA save/settings/catalog
and staging routes depend on the former; direct I/O, trim and swap
usage are not established for normal writers. BIRD FAT32 and the
nested ext4 STORAGE image have separate semantics.

Prioritize a maintained kernel comparison using matched normal
filesystem operations and strict read-only check/byte preservation;
keep the owner's already verified local rename correction and all
acceptance gates until equivalent coverage and hardware review.
No new affected-case claim, reproduction, patch adoption, speed
measurement or physical result follows from this metadata alone.

### Verified ordinary filesystem lifecycle controls (tasks 67/68)

Guest source base `bc26878` plus reliability and normal-fallback
fixture changes. The unchanged, verified patched Linux 7.0.11
AArch64 guest Image
`afd7349195ac43d718ce8e2f6028238edb4287672c83c9d064fa478faf67faf0`
and QEMU 10.0.13 TCG ran the same ordinary lifecycle helpers on
disposable 64 MiB exFAT and FAT32 images. Both passed their fresh
and post-clean-unmount read-only filesystem checks, with exact
expected normal create/reopen/rename/move/delete, valid UTF-8,
multi-entry directory, bounded ENOSPC refusal, unrelated/previous
bytes retained and normal retry after releasing space.

Two host regression tests passed (checked operation returns,
terminal acceptance, actual read-only check wiring and expected
Image hash). UML execution was not required; the rootless host's
ptrace capability is unavailable. The ordinary guest fallback
does not introduce or execute interruption tests. Existing
interruption evidence and failures stay separate. No new driver
patch, verified post-cut result, physical card or H700 claim.
