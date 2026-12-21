# Layout A update space budget

**Proposed, not a partition or loader decision.** This accounts for the
existing two-tree update protocol. It does not change installed media, the
integrated build, or any eligibility pin. The 128 MiB BIRD remains the
default; 192 MiB is a separate fresh-image trial geometry. An update must
never resize BIRD, move DATA or write the reserved 16 MiB prefix.

## What the reader and updater need

- **BIRD (FAT32)** holds the external `extlinux/extlinux.conf` and each
  immutable `bird-releases/<id>/` tree. U-Boot reads the external selector
  and only the chosen kernel, initramfs and DTB, in that order. It need not
  load both boot trees or read SYSTEM from DATA. Linux uses the rest of the
  selected boot inventory during handoff.
- **DATA (exFAT)** holds per-release `Bird/runtime/<id>/` SYSTEM and selected
  packs. The sibling `Bird/runtime/storage.ext4` is the existing writable
  256 MiB image behind `/storage`, not a second staged SYSTEM or a fresh
  seed. Saves, ROMs, media, configuration and unknown user files remain in
  place through staging, return, acceptance and repair.
- The installer verifies the exact installed base, loader and candidate
  combination, stages DATA then BIRD, re-verifies both, and publishes the
  selector last. Before acceptance, a reader can select the verified
  predecessor without rolling back user progress. Retire only the verified,
  accepted predecessor. After retirement, use the exact signed repair and
  retained bytes on separate media. A bad selector is a stop-and-repair
  condition, not automatic fallback.

See [boot layout](BOOT_CONTRACT.md#card-layout-verified),
[offline update](OFFLINE_UPDATE.md#compatibility-matrix-what-changes-without-reflashing),
[DATA ownership](DATA_V1.md) and [STORAGE](STORAGE.md).

## BIRD budget

**Analysis.** For a fresh incomplete tree, charge its payload plus 128 KiB
per missing file and 4 MiB for the volume, including selector scratch.
Do not subtract reclaimable files until the checked installer actually
accounts for them. DATA and BIRD have independent free space on the card;
the conservative host directory check charges both if they share a disk.

The ordinary sizing input is the largest compressed kernel in the
[measured rootless set](KERNEL_SPECIALIZATION.md#accelerator-and-combined-placement-task-2),
8,505,290 B; kernel plus the 371,283 B early **base** is 8,876,573 B.
Neither of those numbers is a complete boot tree. To model the release
overlay, DTB, hooks, manifest and other boot files **once**, use
1,942,431 non-kernel B and 79 total files, the shape of the
[historical large-tree space fixture](OFFLINE_UPDATE.md#two-kernel-builds-on-layout-a).
The early base is already budgeted within that non-kernel amount. A real
release must supply its own final inventory, allocation and live space.

| Kernel sizing input | One boot tree, payload | BIRD staging required (79 files) |
|---|---:|---:|
| Ordinary measured rootless candidate | 10,447,721 B | 24,996,713 B |
| Exact control-loader length ceiling (arithmetic only) | 19,506,412 B | 34,055,404 B |
| Wider lab length ceiling (62 MiB shape) | 66,954,143 B | 81,503,135 B |

The current verifier's 17,563,981 B control and 65,011,712 B wider lab
limits are **reader limits**, not storage guarantees. Only the exact pinned
reader and approved OS combinations can update. The wider row does not
authorize the experimental loader installed on B or a diagnostic release.

**Host fixture evidence.** FAT32 files used 512-byte sectors and 1 KiB
clusters (dosfstools 4.2, GNU mtools 4.0.48). Space already includes one
boot tree and the external selector. Ordinary and 192 MiB wider rows
copied an equal-size successor and passed read-only fsck. The 128 MiB
wider row is left with one tree because it fails preflight. No block device,
bootloader or actual release was touched.

| Synthetic case | Free before staging | Margin over staging check | Free after two trees |
|---|---:|---:|---:|
| Ordinary, 128 MiB BIRD | 122,624,000 B | +97,627,287 B | 112,091,136 B |
| Wider ceiling, 128 MiB BIRD | 66,117,632 B | −15,385,503 B | Not staged |
| Wider ceiling, 192 MiB BIRD | 132,706,304 B | +51,203,169 B | 65,667,072 B |

The old fixture reported 66,153,472 B free at 128 MiB, also below the
same threshold. Differences in allocation and directory inventory are
why the installer checks current free space, rather than relying on a
nominal partition size.

## DATA and private transport budget

The largest [documented retained multilib SYSTEM](SOURCE_SYSTEM_HANDOFF.md)
is 354,856,960 B. Two equal copies total 709,713,920 B before packs,
user files, the existing 256 MiB STORAGE image and filesystem overhead.
A single missing SYSTEM alone needs 359,182,336 B with this allowance.
The synthetic candidate, including its small placeholder packs and plan,
actually required **359,837,876 B** on DATA. Larger packs add their real
bytes and file allowances; these rows do not set a minimum SD-card size.

The wider synthetic ZIP was **421,837,062 B**, with stored members.
A fresh network receive budgets **877,228,556 B** (twice the ZIP plus
32 MiB); offline import of an already present ZIP budgets an additional
**455,391,494 B** (one ZIP plus 32 MiB). These numbers belong to the
trusted private work volume, not BIRD or DATA, and precede the signed
unpack check of the actual remaining inventory. Retention and export
need space for each distinct advertised archive, including a retained
repair as well as current discovery.

## Reproduce the host rehearsal

```sh
BIRD_BUDGET_FAT=1 python3 -B kernel/rocknix/tests/update-budget.py -v
```

Run with OpenSSL, the pinned host TUF Python dependencies and a few GiB
of temporary free space. Omit `BIRD_BUDGET_FAT` to run only the directory
rehearsal without mkfs.fat, mtools and fsck.fat. Both sized cases reject
one byte below the appropriate staged thresholds, leave the base and
selector unchanged on rejection, and accept the exact shared-disk
threshold. The ordinary case switches then reverts. The wider case verifies
and exports both local archives after root rotation, imports offline,
accepts and retires the predecessor, then repairs with the retained
archive. The complete STORAGE digest, configuration bytes and save marker
survive. Temporary test keys and synthetic bytes are not release inputs.
Neither this nor the FAT file experiment tests power loss or a live card.
