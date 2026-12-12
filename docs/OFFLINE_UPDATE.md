# Local update contract v1

The existing deployment tools verify a complete release before changing
extlinux.conf. That keeps a usable boot path through staging. The host
developer workflow assumes trusted inputs and previously had no signed
description of the exact transition. Keep production and dev tools
separate. This rehearsal targets only the A lab layout and one offline
operator with exclusive access. No public trust root exists.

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
components together. Unsupported epochs and state migrations stop
before any writes. A signed edge can be replayed only from its exact
base. This does not provide anti-rollback against access to the card.

## Commit and repair

1. Verify the signature and full payload, active selector and its
   targets, compatibility, space for each missing tree plus overhead.
2. Stage and reread DATA first, then BIRD. Only identical files may
   resume in the reserved .<id>.installing tree. Reserve .bird-write
   there and in extlinux for a single interrupted copy. Flush files
   and directories. The active release stays intact.
3. Revalidate both sets and replace the one selector last. A repeated
   install of the active target verifies it and does nothing.
4. Check reboot, input, storage, application readiness, settings,
   content, saves and return. Explicit accept rechecks the target
   and deletes only matching old inventory entries. Re-run accept
   after interrupted cleanup. Never delete user state or a modified
   artifact. Preserve the signed bundle through acceptance.

An exception at a boundary exercises restart logic. FAT and exFAT
power cuts can also tear directory entries or allocation metadata.
Physical power-cut validation remains open. If the selector is
damaged, stop. Back up DATA, check both filesystems unmounted, verify
the signed inventory externally, then restore the matching complete
selector from the chosen verified release with a Linux reader. Check
short names before reboot. A broken loader or unreadable boot files
may also require a reader. See kernel/uboot-fast/README.md. No retries,
fallback selector or attempt journal. A reader is necessary if the
kernel cannot reach card mode.

## Before network delivery

Provision a separate pinned root, an offline threshold of root keys
and delegated release signers. Require each consecutive root rotation
to satisfy both previous and new thresholds. Persist the highest
accepted metadata versions, enforce expiry with a trusted clock and
exercise revocation and lost-key recovery. Use an audited metadata
implementation following the [TUF specification](https://theupdateframework.github.io/specification/latest/).
The single, operator-pinned test key and epoch 1 reject rotation.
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
specific to the disposable 121,561,088-sector A fixture. Confirm the
spare separately by its USB host key and card identity. Check the
physical model, geometry and one-copy bootloader bytes before writing.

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
