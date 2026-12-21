# Local update contract v1

The existing deployment tools verify a complete release before changing
extlinux.conf. That keeps a usable boot path through staging. The host
developer workflow assumes trusted inputs and previously had no signed
description of the exact transition. Keep production and dev tools
separate. The [one-build design](ONE_BUILD_UPDATE.md) will replace the signed
old-and-new pairs described here. This rehearsal targets only the A lab layout and one offline
operator with exclusive access. No public trust root exists.

## Compatibility matrix: what changes without reflashing

**Verified (source and cloud fixtures).** Layout A uses a reserved 16 MiB
prefix, BIRD FAT32 starting at 16 MiB (128 MiB by default; 192 MiB is a
separate lab geometry), and exFAT DATA. BIRD contains the active
`extlinux/extlinux.conf` and immutable `bird-releases/<id>/` trees.
DATA contains immutable `Bird/runtime/<id>/` trees and the single mutable
`Bird/runtime/storage.ext4` backing `/storage`. Exact geometry is checked
against the independently identified lab card. See [boot contract](BOOT_CONTRACT.md)
and [data ownership](DATA_V1.md); these are not partitioning instructions. See the
[proposed update space budget](UPDATE_SPACE_BUDGET.md) for one- and
two-tree fixture margins.

| Case | Allowed changes | Rollback / recovery |
| --- | --- | --- |
| Signed Layout A update, exact base and approved loader/kernel/DTB/SYSTEM combination | Stage new boot and runtime trees; switch the selector last. Never write the raw prefix or partition map. | Before accept, explicitly revert to the verified previous trees. After retirement, repair needs the exact retained signed inventory and bytes; this is not automatic fallback. |
| Experimental loaders: `64155294` (466,433 bytes, earlier on B) and its successor `7b370b2a` (474,169 bytes, installed on B and C) | No signed OTA or trial activation. The lab updater recognizes either complete image only to report the block. Neither is one of the 411,977-byte lab allowlist images. [One-build bundles](ONE_BUILD_UPDATE.md) do admit `7b370b2a`. | Leave the prefix and OS unchanged; an edge signed for an older loader does not apply. Safe mode restarts the boot path; it is not an OS release rollback mechanism. |
| Same supported STORAGE and pack epochs | Keep the existing ext4 image and user DATA, including saves and settings. A new provider may use a distinct save namespace. | Keep edits made under either release; never restore a STORAGE snapshot as part of OS rollback. Provider save import requires explicit compatibility and copies, not an implicit merge. |
| Add-on plan, same release | The browser exports missing advertised packs and merged `BIRD/bird-config.json`. The export describes intent, not signed installed state or proof of live pack bytes. | The OTA does not rewrite the plan. Keep it byte-for-byte through update, reversion, and repair. Accepted signed selection remains authoritative. Do not reuse an old plan as proof of compatibility on a newer release. |
| Unknown STORAGE schema, pack epoch, loader, geometry, or base | Refuse unknown combinations before writing. The maintenance path cannot repartition, install another loader or reseed `/storage`. | Stop and keep the original. A future epoch migration needs a separate copy, free-space and rollback proof, and review before activation. |
| Missing or damaged selector | No guessed fallback, raw-sector repair, or write on an ambiguous base. | Recover with Linux and the exact verified inventory if on-device maintenance cannot boot; see [external repair](#external-selector-repair). |

**Experimental.** Run `./run-host-tests.sh data-preservation offline` for
signed fixtures, interruption/retry, and user edits on both sides of
reversion. The preservation test reads a disposable ext4 profile if
e2fsprogs is available and checks that a changed card export survives.
Host and guest results do not establish physical SD durability. See the
[pack release handoff](PACK_RELEASE_HANDOFF.md) and
[configurator add-on handoff](ADD_TO_CARD_HANDOFF.md) for separate host gates.

**Proposed.** Preserve a no-reflash path for supported migrations by
validating a detached copy and keeping both readers compatible over the
rollback window. **Needs-owner-review:** any schema or loader change,
automatic fallback, or public trust enrollment. Still needs a disposable
handheld/card: cold first boot and return, real card power cuts, legacy
save import on the matching provider, and recovery with actual SD media.
No new boot-time checks or work are introduced by this contract.

**Needs-owner-review (B).** Before adding the candidate to the signed
matrix, pin the exact candidate image length and digest and the independent
board, CID, MBR and complete 16 MiB prefix. On a disposable matched image,
prove the base and target run with their exact LZ4 kernel, DTB and SYSTEM,
both old-first and new-first FAT entry orders, contiguous and fragmented
files, and interruptions before and after the selector switch. Verify
explicit rollback and external selector repair, late save/settings edits
and the untouched prefix. Repeat the physical SD cut and cold start on
a spare before promoting. The boot team's
[safe-mode cold-start record](BOOT_CONTRACT.md#the-safe-mode-loader-on-b-experimental)
only covers the installed original OS on B; this update handoff has no
new hardware evidence.

## Inputs

Use kernel/rocknix/provision/offline.py with Python 3 and OpenSSL.
FLASH and DATA identify the two existing roots. BUNDLE has a boot/
directory containing one immutable bird-releases/<id> tree, including
its selector, inventory and completion marker. runtime/ has the exact
ROCKNIX-SYSTEM for that release and optionally components.json and
packs/<id>.birdpack. No STORAGE, development slot, per-unit files or
bootloader binary belongs in the bundle. Use a trusted, clean local
build tree. Sign only after checking the build authority, module ABI,
model, loader hash, kernel, device tree and SYSTEM as one tested set.

```sh
python3 kernel/rocknix/provision/offline.py sign FLASH DATA BUNDLE PRIVATE
python3 kernel/rocknix/provision/offline.py verify BUNDLE TRUSTED_PUBLIC
python3 kernel/rocknix/provision/offline.py plan FLASH DATA BUNDLE TRUSTED_PUBLIC
python3 kernel/rocknix/provision/offline.py install FLASH DATA BUNDLE TRUSTED_PUBLIC
# Separately boot and accept the new version on target before running this.
python3 kernel/rocknix/provision/offline.py accept FLASH DATA BUNDLE TRUSTED_PUBLIC
```

The sign step uses a disposable build fixture with the same base
inventory. Keep the private key off the device. Deliver the public key
independently over the existing trusted developer link. Never use a
key from a downloaded bundle. Run on disposable directories or in
maintenance on Linux. Never write BIRD through macOS FAT. Check the
physical bootloader prefix, device model and partition map separately.
The contract fields constrain the approved build family. The installer
checks the device contract files, ext4 size and magic and layout marker.
It cannot establish hardware identity from these files alone.

The signed, canonical JSON pins the base and target release IDs, every
artifact's byte length and SHA-256, device and layout, loader digest,
kernel and modules ABI, state, pack and signing epochs. The SYSTEM
digest covers its modules. Updates within this ABI can replace all
components together. Epochs and payload lengths must be integers, not
booleans or floating-point values. Unsupported epochs and state
migrations stop before any writes. A signed edge can be replayed only
from its exact base. This does not provide anti-rollback against access
to the card.

The optional read-only commands print JSON. `verify` checks the signed
download without a card. `plan` also checks the installed base and both
staging trees. It reports the target options, missing file and byte
counts, and required additional bytes by volume, or `already-active`.
Space includes 128 KiB per missing file and a 4 MiB margin for each
volume still needing writes. A regular scratch file can offset payload
bytes only to the extent of its own allocation. Rehearsal roots sharing
one filesystem use one free-space pool. A plan neither reserves space
nor authorizes installation. Install repeats the checks. An already-active
plan is not evidence of a durable flush, boot, or operator acceptance.

Add `--selection PATH` to verify, plan or install to require the signed
target to match a configurator selection. The selection never chooses
the trust key, adds package contents or relaxes compatibility checks.

In seven alternating host pairs, resuming a 16 MiB target with an
8 MiB interrupted scratch file read 100,685,327 rather than 109,073,935
bytes for hashing and attempted one unlink rather than 20. Published
bytes were identical. Keep the second check of already staged DATA:
eliding it saved about 12 ms on a separate warm 16 MiB case but wrote
12 BIRD files before detecting a change that previously stopped all
boot writes. Neither result predicts card latency.

## Commit and repair

1. Verify the signature and full payload, active selector and its
   targets, compatibility, space for each missing tree plus overhead.
2. Stage and reread DATA first, then BIRD. Only identical files may
   resume in the reserved .<id>.installing tree. Reserve .bird-write
   there and in extlinux for a single interrupted copy. Never reuse
   scratch as payload. Inspect ambiguous release or scratch names,
   unexpected directories, or a partial and a published tree for
   the same ID instead of deleting them automatically. Flush files
   and directories. Linux also flushes the containing volume with
   [syncfs](https://man7.org/linux/man-pages/man2/sync.2.html) before
   and after moving each completed file and tree. Stop on flush failure.
   The active release stays intact.
3. Revalidate both sets and replace the one selector last. A repeated
   install of the active target verifies it and retries both flushes.
4. Check reboot, input, storage, application readiness, settings,
   content, saves and return. Explicit accept rechecks the target
   and deletes only matching old inventory entries and their managed
   directories (including an empty builder-created packs directory).
   Both trees must be writable before cleanup starts. Recheck file
   identity and timestamps before each deletion. This catches late
   replacements but cannot detect every concurrent edit on FAT; keep
   exclusive access. Re-run accept after interrupted cleanup. Never
   delete user state or a modified artifact.
   Preserve the signed bundle through acceptance. Keep the
   two signed inventory files off-card for subsequent recovery. Two
   installations can share a boot manifest but differ in selected
   components. Restore stops on a surviving conflicting selection.
   If that metadata is lost, use the receipt for this exact installation,
   not just a download with the same release name.

Run `./run-host-tests.sh offline` for signed synthetic fixtures and real
process exits during publication of each staged file and tree, selector
change, reversion, repair, file and directory retirement, and restoration.
These exits do not discard filesystem or device caches. FAT and exFAT
power cuts can also tear directory entries or allocation metadata.
Physical power-cut validation remains open. If the selector is
damaged, stop. Back up DATA, check both filesystems unmounted, verify
the signed inventory externally, then restore the matching complete
selector from the chosen verified release with a Linux reader. Check
short names before reboot. A broken loader or unreadable boot files
may also require a reader. See kernel/uboot-fast/README.md. No retries,
fallback selector or attempt journal. A reader is necessary if the
kernel cannot reach card mode.

## Replaying guest-cache loss without a card

The optional amd64 Debian lab uses Python 3, OpenSSL, static BusyBox,
cpio, QEMU x86 (TCG), dosfstools, exfatprogs, a readable Debian kernel
and matching modules. Run as a regular user. No host mount, physical
drive, KVM, external image, network or existing key is used.

```sh
python3 -B kernel/rocknix/tests/offline-vm.py \
  --kernel "/boot/vmlinuz-$version" --modules "/usr/lib/modules/$version" \
  --all-ram --jobs 3
```

Set `version` to the installed guest kernel. Omit `--all-ram` to sample
each cut at one size or use `--cut activated` to focus on one boundary.
Each case starts from fresh copies of 128 MiB FAT32 and 384 MiB exFAT
images. Match the [boot contract](BOOT_CONTRACT.md#current-contract)
with 512-byte sectors, 1 KiB FAT clusters and 10,209,151-byte KERNEL
fixtures. These inert patterns are not bootable LZ4 frames. The guest uses
the real updater, synthetic OS pairings, a sparse STORAGE sentinel and a
new test signature. The host kills the emulator
without unmounting. Reject FAT short-name collisions or any exFAT error.
Allow only an isolated FAT dirty bit: run repair on a **second throwaway
copy**, verify exactly that one byte changed, then restart in another VM.
Never generalize this repair procedure to owner media.

Linux 6.12.117 and QEMU 10.0.13 passed nine cases at each of 512, 1024
and 2048 MiB: 27 recoveries, 30 abrupt stops including a second cut
during three retries. File, runtime, boot and pre-flush selector cuts
retained v1 here. After activation, retirement or a pre-flush revert,
v2 remained selected. Interrupted repair and restoration resumed.
Both read-only volume checks refused staging. A read-only DATA volume
at acceptance preserved the prior pair. All stops needed only the
dirty-bit repair. Repeated install and acceptance, save, unknown file,
settings sentinel and both final read-only filesystem checks passed.
Pre-flush visibility is not guaranteed. This tests neither booting
birdOS nor controller power loss, torn sectors or a physical card.

**Free bytes do not imply contiguous files.** Two more 128 MiB FAT32
guests each had 20,972,544 bytes free for the same signed fixture.
Create 320 × 128 KiB fillers and free the first 160 or every other one.
The v2 kernel occupied 9,970 clusters in one run versus 78 runs. Both
started at volume sector 22,086, neither 4 KiB aligned. The fragmented
case had at most 128 KiB contiguous while preserving v1 and existing
directories. Both installs verified. Treat [P2](BOOT_CONTRACT.md#p2-contiguous-aligned-boot-files-proposed-coordinate)
as an optional optimization, not an admission rule. This measured file
placement, not DMA performance, physical alignment or boot time.

### One-build guest replay (step 2)

**Guest (QEMU), synthetic inputs only.** The same lab can use independent
signed v1 and v2 descriptions rather than the paired-release fixture:

```sh
python3 -B kernel/rocknix/tests/offline-vm.py \
  --kernel "/boot/vmlinuz-$version" --modules "/usr/lib/modules/$version" \
  --one-build --jobs 3
```

This tests the existing updater, not a card or a running birdOS system.
It cuts after each install callback (including every file), each
retirement unlink callback, the switch-back rename and completion, and
each repair publication. Each trial starts on a disposable copy;
the host kills QEMU while the guest filesystems are mounted. The next
guest verifies the selected build and its inventory before rerunning
the same CLI command twice. Both volumes are checked read-only from
the host after recovery. Save, unknown file and STORAGE canaries must
survive. The signed component selections remain part of the verified
inventories.

Repair starts with an intentionally missing selector and missing v2
payload and description files. Until repair republishes the accepted
selector, the pre-retry outcome must be a refusal to treat the card as
bootable, with v1 still verifiable by name. This is not evidence of a
loader fallback. QEMU loses its guest cache here; the host page cache,
SD-controller behavior, brownouts and real media are not modeled.

On Linux 6.12.117 (matching Debian modules), QEMU 10.0.13 TCG and
exfatprogs 1.2.9, **45/45** cuts passed, sampling 512, 1024 and 2048 MiB
(15 cuts per size): 21 install, 2 switch-back, 17 retirement and 5 repair.
All filesystem checks needed at most the isolated FAT dirty-bit repair.
Four repair cuts stopped with no bootable selector as intended; the
fifth had a verified v2. Every retry completed with the expected intact
build and all canaries. Updater source under test: `b10748b`; none of its
files changed in the test commit.

## Private delivery rehearsal

The lab accepts an HTTPS release directory, a browser ZIP with HTTPS
metadata, or a disconnected copy of the same repository. All three
refresh [TUF metadata](https://theupdateframework.readthedocs.io/en/latest/api/tuf.ngclient.updater.html)
before import. Run on a trusted maintenance system with synchronized UTC,
Python 3.11+, python-tuf 7 (tested with 7.0.1), cryptography and OpenSSL.
Use one private persistent POSIX cache per channel. Keep the cache and
output off both card volumes. Provision the initial root and independent
OS public key out of band, outside the cache. Neither comes from a ZIP.

```sh
tool=kernel/rocknix/provision/delivery.py
python3 "$tool" pack BUNDLE TRUSTED_PUBLIC PRIVATE_ASSET_DIRECTORY
python3 "$tool" check FLASH DATA TRUSTED_PUBLIC ROOT CACHE HTTPS_DIRECTORY
python3 "$tool" check FLASH DATA TRUSTED_PUBLIC ROOT CACHE --offline MEDIA
python3 "$tool" receive FLASH DATA TRUSTED_PUBLIC ROOT CACHE NEW_BUNDLE HTTPS_DIRECTORY
# Use this form instead when the asset has already been downloaded.
python3 "$tool" receive FLASH DATA TRUSTED_PUBLIC ROOT CACHE NEW_BUNDLE HTTPS_DIRECTORY --asset DOWNLOAD.zip
# Disconnected: bring the release directory instead of supplying a URL.
python3 "$tool" receive FLASH DATA TRUSTED_PUBLIC ROOT CACHE NEW_BUNDLE --offline MEDIA
```

Copy the ZIP and current timestamp, snapshot, targets and consecutive
root rotations into MEDIA. Add `--asset PATH` if the ZIP was renamed or
stored separately. Keep the public key, independently provisioned root,
signed recovery receipt, cache and output outside that directory. The
new mode never falls back to networking. Both sources use the **same**
channel cache, root quorums, expiry, version floors and complete ZIP and
OS signature checks, including on retry. An expired timestamp needs fresh
signed metadata, not an expiration override. Offline media cannot reveal
a revocation newer than its metadata. A trustworthy clock and independent
enrollment still matter; a newly cleared cache is not a recovery method.

**Check before transferring.** `check` is a one-shot metadata request,
not an installed service. It verifies the installed base (or the saved
signed `--receipt`), refreshes the same persistent channel history as
`receive` and rechecks the base before returning. It never downloads
or opens a ZIP, prepares an output directory, repairs a card, or consumes
a partial transfer. Only the private trust cache advances. This is not
a cheap boot probe: a normal check reads the installed OS inventory.

In `bird-update-check-v1` JSON, `listed` gives the channel-signed
`archive_bytes` and `archive_sha256` of the exact routed ZIP. The size
excludes metadata and does not estimate remaining bytes on retry.
`unavailable` means there is no matching signed entry, not a network
failure. Both statuses exit successfully. Expired, malformed or stale
metadata and changed installations stop with an error. Neither status
verifies ZIP availability, OS eligibility, free space or permission
to activate. A caller can pass `--expect-sha256 DIGEST` to `receive`
to require the reviewed ZIP. It still refreshes and checks both layers;
a changed listing stops before transferring the replacement.

For a configured split build, give all three commands the same
`--selection PLAN.json`. Configured names use
`birdOS-<edge>-<plan>.zip`: SHA-256 of the canonical JSON object
containing `base` and `contract`, then SHA-256 of the canonical plan.
Boot manifests alone can collide across installed providers and loaders.
These hashes only route a request. The OS signature must bind the
approved split SYSTEM, options, components and provider files.
Fixed source profiles are not identified by the lab full SYSTEM digest.
Use the same plan to recover this variant with `--receipt`. For another
approved loader, pass the independently measured `--loader SHA256` at
each step. A ZIP, plan or release name cannot authorize a loader change.

**Retain the exact repair route.** Discovery is a moving name: two
different successors of one base and plan use the same ZIP name. For
each supported transition, run the same `pack` command again with
`--repair`. It verifies the bundle and writes identical ZIP bytes under
`birdOS-repair-<SHA256 of canonical update.json>.zip`. The digest covers
both inventories and the contract, not the ZIP or signature file.
Keep that name immutable. Include it in current signed TUF targets and
retain its bytes in the HTTPS or offline directory when the moving name
changes. Separate prepared directories avoid overwrites. Never append
a successor to an already signed publication.

Only `--receipt` requests this second name. Both `check` and `receive`
authenticate the saved OS signature and check the installed variant
before lookup. If fresh metadata lacks the repair entry, legacy channels
can still supply the moving name. A legacy listing alone does **not**
identify the accepted OS. A listed repair that is missing, damaged or
invalid never falls through to another name. Import always requires
the channel's ZIP length and hash, the OS signature and the **same
complete signed transition** as the receipt, including for `--asset`.
An unlisted retained file alone is not a trust source.

Use a fresh output path on a private POSIX working volume. The asset
directory contains timestamp.json, versioned snapshot, targets and
successive root files, plus the configured ZIPs or a legacy
`birdOS-<installed manifest SHA256>.zip` per manifest. The local test uses
two of three offline root keys and distinct keys for targets, snapshot
and timestamp. Rotation requires both quorums. The client checks target
length and hashes before reading the archive, reads only signed names
and verifies the exact base and complete target before exposing the
bundle. The reader must have exclusive access. File identities catch
changes during transfer but do not replace full installer verification.
Budget two asset lengths plus 32 MiB during automatic retrieval,
one plus 32 MiB for import in addition to the existing ZIP. The installer
rechecks both volumes before activation. Keep install, reboot, acceptance
and reader recovery separate as above.

Retry the same command after interruption. A private `.bird-receive-*`
sibling belongs to one output name and TUF ZIP digest. Each retry
refreshes metadata, resumes only an exact HTTPS range (or restarts on
a full response), checks the **whole** ZIP and reuses matching staged
files. Only uncompressed regular members are accepted. A completed
transfer failing TUF hash checks is discarded, never a supplied
browser file. Pack publishes the flushed ZIP by hard link; receive
renames the verified tree last.
Neither overwrites completed output. If a late stop leaves the bundle
visible, use `offline.py verify NEW_BUNDLE TRUSTED_PUBLIC` and check
applicability with `offline.py plan` before installing. Inspect abandoned
scratch separately after a changed target or interrupted cleanup.

The cloud loopback comparison used the same verifier, ephemeral keys
and an 8 MiB synthetic pack. With a halfway disconnect, the server sent
12,597,096 ZIP bytes on the `027e9ec` client versus 8,398,064 with
Range. The ZIP and 8,395,608 unpacked bytes were identical. Twelve
alternating pairs gave median normal/retry times of 68/87 versus
69/92 ms. The byte saving is repeatable; this is not a host speedup
or a device measurement. Separate process exits just after metadata
replacement and after 4 MiB of transfer preserved rollback checks and
resumed at the exact byte. Stops during extraction and before rename
reverified and reused the complete ZIP without a second request for it.
These stops did not simulate power loss.

Run test-delivery.py for a disposable loopback HTTPS repository with
throwaway keys. After rotation the server withheld the new root and
offered higher versions from retired signers. Both the enrolled client
and a clean client with an independently restored current root rejected
them. The current signers succeeded. Keep the original pin for this
cache. Every intermediate root must retain a quorum. A flushed
accepted.json records each successful refresh before any payload:
losing individual TUF files previously allowed version 2 after 4. The
client now rejects lower versions or changed content at the same version,
even across role rotations. Do not edit or reset the cache; losing all
of it also loses version history. An old bootstrap alone cannot establish
which keys have since been revoked. Restore trusted current metadata
independently before resuming. Nothing is published. The lab OS lacks
this on-demand client and trusted UTC. Unattended device OTA,
production key custody, secure re-enrollment and recovery after loss of
quorum remain open.

**Disconnected check.** The CLI imported both a cold directory and a
renamed ZIP with socket creation denied. Interrupted extraction resumed
only after fresh metadata and an intact ZIP. Tests also covered role
rotation, withheld updates from retired signers, cross-transport rollback
and repair of the exact signed source selection after acceptance. Ten
alternating warm-cache pairs for the same 8,398,064-byte local ZIP made
two loopback HTTPS metadata requests versus zero offline. The unpacked
8,395,608 bytes were identical. Shared-host medians of 151 and 175 ms
(ranges 81–279 and 88–237) do not establish a latency difference.

### Before copying a signed channel

Use `kernel/rocknix/provision/retention.py` on a **frozen local directory**.
It never signs, uploads, activates, or deletes old files. The inputs are a
flat, already signed TUF repository, a separately pinned root and OS public
key, and an independently maintained list of promises to existing owners.
A release listing cannot define that list: a missing archive could otherwise
erase its own obligation. Use one reviewed installed loader per channel and
the same `--loader SHA256` on both commands if not the control loader.

```sh
tool=kernel/rocknix/provision/retention.py
# Optional --selection applies only to an approved, configured split build.
python3 "$tool" entry RECEIPT PUBLIC REPAIR.zip --selection PLAN.json >row.json
python3 "$tool" review APPROVED.json PUBLIC ROOT CACHE STAGED \
  --previous LAST_APPROVED.json --export NEW_MIRROR
```

Pass the actual immutable ZIP path to `entry`. It checks the signed receipt
and reopens the whole archive. Preserve each approved row without editing it.
Alongside the ledger, keep `<transition>/update.json` and `update.sig` for
each supported row. The ledger is canonical JSON (use `offline.encode`):
`{"schema":"bird-repair-retention-v1","supported":[...],"withdrawn":[]}`.
Both arrays are sorted by transition digest and contain no duplicates.
For a deliberate withdrawal, replace the supported row with
`{"transition":"<digest>","reason":"<reviewed reason>"}` in `withdrawn`.
Keep earlier withdrawal decisions. Remove that repair name from the next
signed targets. Ending support does not revoke previously signed bytes.

Use a private persistent POSIX cache, independent of source, receipts
and output. Enroll a nonempty initial list without `--previous`; keep
each approved ledger independently. Two separately replaced local support
records protect against losing one file. If either is missing, or the first
review stopped after TUF refresh, supply the **latest independently verified**
approval. Every surviving copy still constrains the next review. Neither
copy protects against losing the whole cache or restoring a stale backup.
Signed metadata history alone cannot reconstruct support. Never clear
history to make a review pass.

A fresh verifier and the historical verifier must agree. The check covers
current signed targets, retained ZIP bytes and each complete signed repair,
including exact receipt signature and requested selection. Legacy discovery
alone is insufficient. Only flat birdOS update ZIPs are accepted. Optional
export copies the current metadata, root chain and all advertised archives
to a new directory, verifies the copy independently, then makes it visible.
Old debris stays out of the copy. Keep the source until that copy passes.
Budget room for the copy and one unpacked bundle at a time.
This does not measure a physical loader or authorize restoring a different
card. The receiving operator still checks the installed loader, layout,
variant and accepted transition using the independent receipt.

## Before enabling public delivery

**On-demand handoff, not an installed OTA service.** The maintenance client
does no work at boot. In ten alternating warm-cache host trials on an
8,398,064-byte test ZIP, HTTPS check made two metadata requests and no
ZIP request; disconnected check made zero network requests. HTTPS receive
made three requests, including one ZIP, and extracted 8,395,608 bytes.
A future device action can show the checked transfer size, receive and
verify the exact payload, then separately enter exclusive maintenance.
Keep the durable channel history on protected POSIX storage. The current
client requires file locking, atomic rename and symlinks, and refuses to
download into either card volume. Do not put the trust cache on exFAT or
shorten verification to fit the device. An already received bundle can
be installed offline against its exact signed base; the OS signature alone
does not recheck channel freshness or provide hardware anti-rollback.

Provision a separate pinned root, an offline threshold of root keys
and delegated release signers. Require each consecutive root rotation
to satisfy both previous and new thresholds. Persist the highest
accepted metadata versions, enforce expiry with a trusted clock and
exercise revocation and lost-key recovery. Use an audited metadata
implementation following the [TUF specification](https://theupdateframework.github.io/specification/latest/).
The inner OS signature still uses a single operator pin at epoch 1.
Rotating TUF keys does not rotate that pin.
Neither verified boot against a writable card nor automatic trust of
the existing unsigned developer card-update channel is provided.
Keep that channel and SSH development access out of distributable
images. Signing and verification add no ordinary boot tasks.

## Device rehearsal

BusyBox remount on this build changed the mount flags while the vfat
superblock remained read-only. Staging stopped at the first BIRD mkdir.
The old selector and both SYSTEM files remained intact. The device
entry point trial_update.py uses bird-card-sync.py's exclusive lock,
non-recursive view, Linux remount and read-only restoration. It is
restricted by default to the disposable 121,561,088-sector A fixture.
Confirm the spare separately by its USB host key and card identity.
Check the physical model, geometry and one-copy bootloader bytes before
writing.

For the other lab cards pass `--identity PRIVATE_FILE` to both steps.
Supply this private JSON separately from the bundle using the existing
lab inventory and a verified host backup. Use integer `sectors` and
lowercase SHA-256 strings for `board` (16 raw SID bytes), `card` (16
decoded CID bytes) and `prefix` (the complete original 16 MiB). The
device checks each pin, the exact layout A MBR at that capacity and the
installed loader before opening the transaction, under lock and after
protecting BIRD. Never derive pins from an incoming release. This does
not change identity checks for the original p6 workflow.

Stage the signed bundle on DATA. Deliver the trusted public key,
offline.py, trial_update.py, components.py, layout.py, catalog.json
and bird-card-sync.py separately into a private RAM directory over the
known development link. Run from that directory, first with install,
then after reboot and verification with accept.

```sh
python3 -B trial_update.py install "$BUNDLE" public bird-card-sync.py
python3 -B trial_update.py accept "$BUNDLE" public bird-card-sync.py
```

The physical A trial resumed from completed runtime staging, activated
lab2, returned BIRD to read-only and booted manifest 8808349a. One
boot gave input 197 ms, usable 199 ms, storage 1056 ms and application
6020 ms from Linux. Volume 55, the Favorite and the pre-update
auto-state SHA-256 survived. Gambatte loaded that state and returned
to the same selection in 578 ms after the exit helper request. This
trial replaced launcher and boot payloads and restaged identical SYSTEM
bytes. It does not measure a kernel ABI change or a physical power cut.
After explicit acceptance, the old boot tree and its SYSTEM were gone,
BIRD was read-only again and the shared STORAGE and Favorite remained.

### Replacement SYSTEM and interrupted retirement

On the same disposable card a fresh A full build (c9ca07a1) installed
the signed packs1 release (b69dec7e). It replaced a 414,867,456-byte
SYSTEM with the 372,379,648-byte split build and two packs. The first
boot after activation gave input 206 ms, usable 207 ms, storage 1040 ms
and application 5940 ms. The previous boot and runtime directories
remained through that boot. The new release retained the state digest,
volume 55, Favorite and recent entry. Both selected providers started
and returned. See [component evidence](COMPONENTS.md).

The USB session ended during acceptance. On reconnection the new
release was running and read-only BIRD had only packs1. The old SYSTEM
still existed on DATA. After a confirmed power-off and manual restart,
the same signed accept command reverified the active set and remaining
retirement candidate and reclaimed that SYSTEM. After separate verified
removal of the temporary download, external card mode matched the
signed target, original game, save and Favorite. Both retired paths
were absent. The cause of the first disconnect is unknown. No deliberate
power cut during a filesystem write was performed.

## External selector repair

With Linux and the A filesystems checked, backed up and offline from the
handheld, use the exact matching signed bundle and independently trusted
public key. Choose the release explicitly based on a verified configuration
and expected state schema. Preserve diagnostics outside the boot volume.

```sh
python3 kernel/rocknix/provision/offline.py repair FLASH DATA BUNDLE TRUSTED_PUBLIC --release v6.23-lab2
```

This maintenance action verifies the candidate boot tree, SYSTEM and
pack set before replacing only the damaged or missing selector. It refuses
a different intact selector, development state, unknown release or modified
candidate. It cannot fix corrupt filesystems, missing boot assets, a damaged
loader or an incompatible state migration. The signed local lab2 fixture
recovered its exact selector after truncation to 45 bytes. In a separate
read-only check over USB card mode, the actual spare's installed lab2
inventory and SYSTEM matched the signed target, and both retired paths
were absent. No physical corruption was induced.

In a second test Linux mtools replaced the selector with 45 bytes in
a disposable copy of the full A FAT32 image. The filesystem was clean
but the release check rejected the selector. The signed repair on the
extracted tree and Linux writeback restored all 89 files byte for byte.
FAT fsck, the short-name checker and the complete signed base inventory
passed on readback. This tests file damage, not physical write tearing.

### Returning from a failed first boot

An intact selector can still point to an OS that cannot start. Before
acceptance, on a checked Linux reader with exclusive access, use the
outbound transition to select its exact base again. Verify the card,
loader, backup and shared state compatibility first. Keep a separate
copy of update.json and update.sig with access to the trusted public
key. Both repair and revert work with just these two signed inventory
files when the payload download is gone.

```sh
python3 kernel/rocknix/provision/offline.py revert FLASH DATA BUNDLE TRUSTED_PUBLIC
```

Revert requires the exact signed target selector or an already selected
base. It verifies every installed base file and replaces only the selector.
Use explicit repair for a missing or torn selector. Neither path deletes
the failed target, rolls back saves or restores a retired base. Check the
restored boot and diagnose the failure before another install. Acceptance
checks both retirement trees for changes before deleting from either one.
The start of retirement ends the recovery window. This limited exception
to single-release operation adds no startup check or automatic retry.

### Repairing an accepted OS

When the old pair is gone, an intact filesystem can still contain
damaged files. Use the exact accepted update bundle on an exclusive
Linux reader after the checks and backup above. If the download is gone,
use its independently kept receipt directory (update.json and update.sig)
to retrieve the same transition. Both transports still require current
metadata from a trusted channel carrying that asset. A different signed
update from the same base cannot substitute.

```sh
tools=kernel/rocknix/provision
# Skip retrieval if the verified accepted bundle is already available.
python3 "$tools/delivery.py" receive FLASH DATA TRUSTED_PUBLIC ROOT CACHE BUNDLE HTTPS_DIRECTORY --receipt RECEIPT
# Or use --offline MEDIA instead of HTTPS_DIRECTORY. Add --asset DOWNLOAD.zip
# for a separately saved ZIP. Include --selection PLAN.json for a split plan.
python3 "$tools/offline.py" restore FLASH DATA BUNDLE TRUSTED_PUBLIC --release ACCEPTED_ID
```

The release's deploy-manifest.tsv or .complete must still match. Restore
rejects a different selected release, extra files, links and unexpected
directories. It budgets replacement space on both volumes before writing,
including space for a full SYSTEM when that file is damaged. Only missing
or mismatched OS files are replaced, using .bird-write inside each release
root as reserved scratch. After validating the entire pair it repairs a
torn selector last. Repeat the same command after interruption. Check
the filesystems, short names, readback and boot again. This cannot undo
a faulty signed build, reinstall an unidentified variant or repair DATA
filesystem damage. Keep a verified copy if the channel retires old assets.

## Two kernel builds on layout A

The earlier signed change replaced SYSTEM while keeping one kernel.
The additional lab path binds the exact installed loader and restricts
each target to these tested combinations. All use 7.0.11 and matching
module ABI. An ABI migration still needs separate evidence.

| Loader prefix | Compressed maximum | Eligible kernel / DTB / SYSTEM | Evidence |
|---|---:|---|---|
| e739931c | 17,563,981 | prescan / HDMI off / full or split, slab / board / full | Hardware on the 2 GiB spare |
| 7b7ddd64, c87e6cbd, 250f2996 | 65,011,712 | Same three sets | All booted packs1 on 2 GiB B. Wide and inline also ran the separate size diagnostic. Normal slab transitions on these three remain offline. |

These are the only SHA-256 values in the lab allowlist. The OS verifier
also matches the release binding in the overlay and supervisor. A
derivative that listed modules.tar.xz as a new manifest input stalled
in the guest because post-flash.sh rejects that row. Signing now checks
the hook's 14 required inputs and the optional trim1 authority, when
present. The slab fixture checks the module archive, symbol versions
and joypad against pinned build outputs separately. It drops the
inapplicable prescan authority. It inherits the signed full template's
build metadata and is only a local rehearsal.

Use fresh private directories, the previously verified full fixture and
its signed packs1 update. For a different trial loader substitute its
**full independently measured** SHA-256. The source edge still requires
the control. The helper generates a throwaway key, signs and activates
both directions on temporary directories, verifies the original and
then discards the private key. Keep the trusted public key separate.

```sh
loader=e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7
python3 kernel/rocknix/provision/kernel_trial.py --round-trip "$loader" \
  "$FULL_FLASH" "$FULL_DATA" "$SIGNED_PACKS1" "$PUBLIC" \
  kernel/work/rocknix-source-trim1-slab-a/build "$FRESH"
```

For physical work first verify the exact spare, board, prefix backup,
selector, power, available space, trusted key and both signatures. Check
that slab has no prior tree. Keep the original packs1 trees in place.
Pass the same `--loader` to offline.py and trial_update.py. The latter
checks the actual loader, exact MBR and whole 16 MiB prefix before and
under the lock and verifies the prefix again after read-only restoration.
Only install outbound. After boot and checks install homeward, reboot
and verify the original before accepting **homeward only**. Accepting
outbound would remove the original. A digest mismatch requires another
compatible OS edge or a separate reader procedure. Never send a loader
as an OS payload or infer permission to replace it from a signature.

Card C on handheld C ran packs1 → slab → packs1 on the live-probe
control. KERNEL changed from 10,209,151 to 10,209,724 bytes. The DTB
enabled HDMI and the overlay and SYSTEM both changed. On return the
original manifest b69dec7e, files, loader prefix, game, auto-state,
Favorites, recent entry, save profile and battery policy matched.
Both handoffs restored read-only BIRD and passed the FAT short-name
check. The launcher owned evdev and the 32 MiB memory pass succeeded
on slab. Linux input/usable/storage/application in ms, one warm boot
per direction, were 210/212/1070/5710 and 205/207/654/5360. These are
handoff checks only. Cold restart, play, cancellation and physical
interruption during this exact change remain open.

Both real trees passed guest checks on 512/1024/2048 MiB. Disposable
directory tests interrupted each direction after runtime staging, boot
staging, verification and activation, repaired a torn selector, then
resumed interrupted retirement of slab. All four digests passed the
two signed transitions offline. Booting simulated memory maps does
not exercise physical training or flash durability.

The optional process-exit test uses only the two signed bundles and
the trusted public key. It creates disposable copies and synthetic
settings, save and Favorites files. Run against the output of
`kernel_trial.py --round-trip` above. Add `--boundary-trial` only
for a signed size diagnostic with the matching loader pin.

```sh
python3 kernel/rocknix/tests/offline-crash.py --loader "$loader" \
  "$FRESH" "$FRESH/trust.pub"
```

The test stops workers without unwinding after partial SYSTEM and
kernel writes, during both selector writes, immediately after each
selector rename before directory sync, and on the first boot and
runtime deletions during reverse cleanup. After activation in each
direction, the harness also removes the selector on the disposable
copy. It interrupts signed repair after a partial copy and again
after rename before directory sync. The partial attempt must leave
the selector absent. The next repair reuses the same directory with
its stale scratch file. A final idempotent repair must match the full
pre-damage inventory.

Reader reversion stops before and after rename. After retirement the
test damages SYSTEM and removes the kernel and selector. Four more stops
exercise restoration during SYSTEM copy, after its rename and during
kernel and selector copies. Nine pairs passed all 18 stops each.
They covered full ↔ slab, packs1 ↔ slab and full ↔ lid1, lid2 and
lid3 on the control, the size fixture on all three wider loaders
and full ↔ hwdb signed for inline.
The restored inventories included the settings fixture, save and
Favorites. Process exit leaves filesystem caches intact.

Both the lid3 repeat and the inline hwdb run used private HTTPS
delivery of the trial and local ZIP import of the return. With the
previous pair retired on copies, each transport restored full from
an external signed receipt after another root rotation, a torn
selector, missing kernel and damaged SYSTEM. The original inventory
matched, including STORAGE, game, save, state, Favorites, battery
policy, save profile and custom labels. These were disposable keys
and local assets. No public repository or on-device OTA was used.

A separate Linux 6.12.76 ARM64 guest used a read-only tools disk and
signed packs1 and slab inputs. Each run started with private copies
of a 128 MiB FAT32 BIRD and 2 GiB exFAT DATA containing the 256 MiB
ext4 seed and synthetic user files. Terminate QEMU without unmounting
at the checkpoint. With file and directory fsync alone, a reset at
activation left an invalid FAT chain and exFAT directory checksum.
Flushing only at tree boundaries still lost staged clusters when the
temporary name was reused.

With volume flushes, 12 resets passed. Stops covered a partial SYSTEM,
file fsync on SYSTEM, kernel and both selector copies, both tree renames,
active selector rename, activation, retirement and both OS file
replacement renames during restoration. Read-only fsck showed 12 dirty
FAT flags and three stale free counts, zero lost chains and clean exFAT.
Run the early boot check (`fsck.fat -p -a` on the **unmounted copy**),
then recheck both images, remount in a new guest, retry, return and
compare files. Both filesystems passed final checks in every case.
The same 12 stops with B's exact full ↔ lid1 signed pair also passed,
with three stale free counts and no lost chains. This exercises loss
of guest caches. Physical power cuts, controller
write reordering and torn sectors remain unverified.

Two more resets used complete 8 GiB layout A images. Mount the actual
partitions in the guest, install full → slab and stop at activation.
After the same checks on restart, verify slab, return to full, accept
and compare inventories. Both the default 128 MiB BIRD and the opt-in
192 MiB image passed with their respective DATA offsets and unchanged
loader. On B, private RAM files mounted as FAT32 and exFAT also passed
packs1 → slab → packs1, retirement, intact restore and both unmounted
checks. The handheld's installed BIRD stayed read-only during this test.

On a separate FAT32 copy of B, one changed byte in the selected hwdb
kernel passed fsck but failed release verification. With only the signed
transition metadata, public key and intact base, reader reversion changed
only the selector. The complete boot inventory, damaged target included,
matched after writeback and extraction. Both fsck and short names passed.

On return BIRD had 116,327 KiB free. With 79 files including 1,944,332
non-kernel bytes the installer could budget 102,625,524 bytes for one
new kernel before applying the loader limit. For two equal-size future
trees that estimate becomes about 56.4 MB per kernel before rounding
and further growth. Always check live space on both volumes.

For fresh media, two consecutive maximum-size releases are a different
case. With the provisioner's 1 KiB clusters, one 66,954,143-byte boot
tree (including the 62 MiB diagnostic) and external selector left
66,153,472 bytes free on a 128 MiB FAT32 fixture. Staging an equal tree
requires 81,503,135 bytes with the current safety allowance. In file
images, two copies under different names passed full readback and fsck
with 65,738,752 bytes free at 192 MiB and 132,326,400 at 256 MiB.
These are space fixtures only. A larger BIRD moves p2 and requires new
geometry and identity checks, reader tests and a boot trial. Never move
an installed DATA partition to make an update fit.

### Separate reader comparison

The read-only lab helper takes regular files, never a disk node. Use
the original verified control-signed edge with its separately delivered
public key. Supply read-only copies of the mounted roots and original
16 MiB prefix and 1 MiB loader-area backup. Pass the actual new reader
capture and expected state independently. Run before maintenance with
`original`, after the candidate with `trial`, and after restoration
with `original` again. Verify physical identity and state separately.

```sh
python3 kernel/rocknix/provision/maintenance.py "$STATE" "$TRIAL_SHA256" \
  "$ORIGINAL_PREFIX" "$BACKUP" "$CANDIDATE" "$READER_CAPTURE" \
  "$FLASH" "$DATA" "$CONTROL_BUNDLE" "$PUBLIC"
```

For the 128 MiB layout A cards the default capacity is Card C's
121561088 sectors. Supply `--sectors 123473920` for Card B after
verifying the board, CID and capacity against the private inventory.
Never infer this argument from the capture being checked.

The helper requires an exact MBR, both loader pins, unchanged bytes
outside the replacement including the final partial sector, an exact
original backup and a selected OS eligible on both loaders. It checks
the signed installation against the control edge. A signed OS update
under a changed loader separately requires an edge signed for that
loader. With Card C's saved prefix, simulated sector-by-sector writes
for wide, direct and inline each yielded 562 intermediate captures
distinct from both endpoints. Every mixed capture failed both comparisons.
An unexpected capture requires diagnosis before further writes.

### Diagnostic limit image

The normal installer rejects the synthetic size test. For standalone
lab validation, generate a frame from the exact slab Image with
`kernel/uboot-fast/limit-fixture.py`. Pass the resulting KERNEL.lz4
as `--boundary-frame FILE` to the round-trip recipe, using an eligible
wide, direct or inline digest. The control cannot use it. The only
eligible diagnostic is v6.23-size with frame f598b165 (65,011,712
bytes), the board DTB and full SYSTEM. Its ARM64 image reserves the
zero-padded test area. The code is unchanged. This exercises capacity
and is unsuitable for latency comparisons.

Both signed directions use a separate contract with boundary_trial
enabled. Supply `--boundary-trial` and the full loader digest to verify
that pair. Ordinary signatures and the diagnostic signatures cannot be
interchanged. Use the signed reverse install and verify packs1 before
retiring size or restoring the control loader. The reader comparison
requires a normal OS that supports both loaders. Never restore the
smaller-limit control while size is selected.

The diagnostic and original packs1 release coexisted in a disposable
128 MiB FAT32 image, using 154,616 of 258,078 clusters of 512 bytes.
Linux mtools truncated the active selector to 45 bytes. The selected
release check rejected the damage even though FAT fsck passed. Signed
repair of the extracted tree for v6.23-size, followed by mtools
writeback and a fresh extraction, matched all 161 files. FAT fsck,
the short-name checker and the reverse install on the extracted trees
passed. This does not establish recovery from torn allocation metadata.

The exact-size slab frame and matching signed tree passed the linked
decoder and storage tests on 512/1024/2048 MiB under wide, direct and
inline. All nine combinations also ran the full SYSTEM Gambatte
core in a private guest test with 192 MiB of tmpfs pressure. Each
run produced 61 frames and 61 input polls and completed a 26,858-byte
in-memory state round trip. On the 512 MiB map, MemAvailable just
before launch was 237,536/245,776/241,548 KiB for wide/direct/inline.
These are single samples. This isolated core check bypasses the
frontend and physical I/O.

On B with Card C, the reader changed control to wide after verifying the
original signed packs1 installation and its card-specific backup. Both
the 16 MiB prefix and the DATA boot sector matched the expected bytes
on readback. The menu accepted a D-pad press. After 20 warm boots, the
signed diagnostic installed alongside packs1 with 50,894 KiB free on
BIRD. The selected kernel matched f598b165. Linux reported 2,038,780 KiB
and the same reserved ranges as the normal boot, with the ramdisk at
4ff00000–4ff6cae5 (exclusive). The launcher owned evdev and the display
buffer was 720×480.

One 32 MiB memtester pass completed. The signed return selected the
original packs1 tree before reboot and retired only the diagnostic
after verification. Read-only BIRD, FAT short names, original user files
and all 16 MiB of prefix including wide matched. Free space returned
to 116,327 KiB. Single outbound and return input/usable/storage/app
times were 214/216/663/5260 and 196/198/650/5380 ms from Linux.
The ARM counter offsets were 4124.21 and 1811.31 ms. These checks
used a synthetic kernel and do not estimate normal boot performance.

B with the combined inline loader repeated the same signed test with
a separately bound edge. The same size, reserved ranges, ramdisk,
memory total, free BIRD space and input ownership matched. The
32 MiB memory pass and return checks succeeded again with the
inline prefix unchanged. Outbound and return input/usable/storage/app
were 212/214/689/5330 and 202/204/666/5310 ms. Offsets were
4128.37 and 1441.64 ms. The diagnostic uses raw LZ4 blocks and
does not exercise the normal kernel's match-copy workload.
