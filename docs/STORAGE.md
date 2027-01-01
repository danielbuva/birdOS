# Writable storage v1

Besides your games and saves, birdOS keeps a small area of its own that programs can write to. This page says
what a new card starts with there.

The captured ROCKNIX filesystem supplied a configured desktop and all
application defaults before birdOS had its own setup. Do not clone it into
a fresh image. It contains a machine ID, password databases, a Syncthing
keypair, service configuration and caches. The unpacked SYSTEM inventory
uses symlinks for machine ID and shadow. USB setup needs an owner's public
key on DATA and creates the host key locally.

The canonical build creates `kernel/work/bird-storage-v1-locked.ext4` if absent.
To build separately use `python3 kernel/rocknix/storage_seed.py OUTPUT` with
e2fsprogs 1.47.4 and the pinned extracted SYSTEM. The compatibility builder
checks the output digest. Investigate any mismatch rather than updating the
pin to match the host. Never replace an installed filesystem with this seed.

The independent builder alone passes `--source`. Its blank STORAGE
(`5abb9fca7fde`, 21,889,024 bytes used) starts with the fixed panel
profiles, preferred display mode, RetroArch menu commands and Gambatte
default. The machine-ID file is empty. PID 1 creates a local ID on the
first boot. The [source rehearsal](../tools/system/updates.py) pins this
image separately. The stock seed and installed update policy stay unchanged.

To verify construction without a card, Docker or a preassembled SYSTEM:

```sh
export BIRD_SOURCE_DIR="$(mktemp -d)"
tools/system/build.sh fetch-seed  # online: curl, shasum; three locked sources
tools/system/build.sh check-seed  # offline: Python 3, mke2fs, debugfs, e2fsck
```

Where codeload.github.com is refused, as in some cloud sandboxes,
[storage-seed.sh](../tools/cloud/storage-seed.sh) fetches the same bytes with Git
and prints both digests of a checkout, which is what a new pin needs.

The check reads only the required files from the ROCKNIX board and hotkey
archives plus MAME high-score metadata. It verifies all 13 input defaults,
builds two temporary images with and without a parent build epoch, checks
both against `STORAGE_SHA`, reads the generated files back and checks that
identity, keys and optional app data are absent. It then separately exhausts
blocks and inodes, verifies allocation and budget failures, and rechecks
the marker and filesystem integrity. The sources stay in `BIRD_SOURCE_DIR`.
This is not a redistribution review or the installed-provider capacity test.

On Linux, bare numeric dates could become year 2463 in debugfs, and fast
zeroing changed ext4 lifetime-write counters. Explicit Unix timestamps, a
fixed child build epoch and ordinary zero writes reproduced the existing
`6d3953bc` image with e2fsprogs 1.47.4 and 1.47.2. Ubuntu Noble also omits
`metadata_csum_seed` and `orphan_file` from its default features. The latter
explains the older source image's 32 fewer blocks and one fewer inode.
Requesting both features explicitly also reproduced the pin with upstream
1.47.0 under Noble's configuration. The second test build exercises those
reduced defaults.

The arm64 Noble builder still produced `0bdfc442`. Only ten bytes differed
from the pin, the [directory hash flags](https://www.kernel.org/doc/html/latest/filesystems/ext4/super.html)
and checksums of the primary and backup superblocks. On a fresh empty
image, set signed hashing and [close with backups](https://man7.org/linux/man-pages/man8/debugfs.8.html)
before creating the files. The actual Noble 1.47.0 and Mac 1.47.4
builders now agree on `6d3953bc`, including readback and allocation tests.
Never apply this step to an existing filesystem.

| 256 MiB image | Allocated including metadata | Inodes |
| --- | ---: | ---: |
| Captured, SHA-256 prefix 12affdad7bc2042c | 221,278,208 B | 1,502 / 4,096 |
| A/B/C trial seed, 579edb6a | 21,999,616 B | 71 / 16,384 |
| Password-disabled seed, 6d3953bc | 22,003,712 B | 72 / 16,384 |
| The same with core parking off, d6d63598 | 22,003,712 B | 72 / 16,384 |
| Without the unread swap policy, 9df578fa | 21,999,616 B | 71 / 16,384 |
| Without `orphan_file`, 9f427051 | 21,868,544 B | 70 / 16,384 |
| Captured after offline reclamation | 101,314,560 B | 1,481 / 4,096 |

The seed includes the system settings and backup, fixed suspend
policy, controller and locale links, RetroArch and MPV defaults, overlay
upper/work directories and the configured marker. The marker prevents
userconfig-setup from copying the entire tree. The hostname and both
RetroArch configs prevent chksysconfig from restoring it. The stock
ldconfig cache can be generated on first use. No identity or home
directory is imported. The fixed filesystem UUID identifies a template,
never a unit. Mount by the selected path.

| Captured .config subtree | Bytes identical to upstream /usr/config | Owner |
| --- | ---: | --- |
| scummvm | 76,796,539 | pruned, no standalone consumer |
| ppsspp | 35,613,668 | PSP pack, start_ppsspp copies on first use |
| PortMaster | 24,124,102 | prepare-ports reads SYSTEM archive, installs on DATA |
| drastic | 20,198,284 | DS pack, start_drastic copies on first use |
| gzdoom | 15,044,106 | pruned |
| emulationstation | 13,242,176 | replaced by Bird, resources pruned |
| locale | 11,641,729 | immutable SYSTEM, directory link |
| amiberry | 9,401,568 | pruned |

The PSP and DS trees add about 56,471,552 B and 250 entries using 4 KiB
rounding. Reserve 80 MiB and 2,048 inodes before the 50% headroom check.
The allocated ext4 fixture with both actual default trees, another
24 MiB allocated and 1,024 empty files retained 164,831,232 bytes
(157.2 MiB, 61.4% of raw capacity) and 15,035 inodes (91.8%) free.
This supports retaining 256 MiB provisionally. Verify standalone
launches, save growth, shader accumulation and upgrades physically.
On dev-current 278a56af, df reported 239,236 KiB used, 12,492 KiB
available, 2,663 inodes used and 1,433 free. A non-recursive bind found
20,484 KiB of Gallium debug files, 5,460 KiB of Mesa cache, 1,468 KiB of
old Bird state and 552 KiB of tuple caches. Keep debug files off fresh
cards. Preserve unknown overrides. Watch shader caches, screenshots,
playlists, MPV resume files and standalone saves during endurance testing.
Journals and RetroArch logs have volatile targets. Compatibility logs and
the library index live on DATA. A tuple cache replaces the same entry.

### AE6: reserved capacity is not used data

**Source and historical fixture analysis (2027-01-01).** The current
[seed usage inspection](../kernel/rocknix/storage_seed.py) reads the
filesystem superblock and subtracts reserved blocks from free blocks.
The fresh seed uses zero percent reserved blocks (`mke2fs -m 0`);
do not assume the same for a migrated installation. The build budget
requires at least 208 MiB available (128 MiB half-capacity plus
80 MiB software reserve) and 10,240 free inodes before first use.
Calculating from the historical source seed above:

| Quantity | Bytes |
| --- | ---: |
| Raw writable image capacity | 268,435,456 |
| Allocated file and metadata blocks, historical fresh source seed | 21,889,024 |
| Free blocks at the same historical zero-reserve geometry | 246,546,432 |
| Required fresh available (policy, not a separate allocated file) | 218,103,808 |
| Margin above the fresh gate | 28,442,624 |
| Historical normal-use capacity fixture, available after defaults and additional allocations | 164,831,232 |

The 80 MiB is a first-use capacity allowance, not the DATA emergency
save reserve or update staging space. Do not add it again as occupied
on-card bytes. The later capacity fixture is not expected to pass the
fresh seed gate after normal allocations. For a privately built,
disposable seed only, the existing inspection reports used and
available bytes/inodes without building or mounting anything:

```sh
python3 -B kernel/rocknix/storage_seed.py /path/to/disposable-seed.ext4 --inspect
```

Alternatives to an embedded writable image include a shared filesystem
with explicit per-owner quotas, or immutable defaults plus ordinary
per-application writable deltas. Both require coordinated recovery,
allocation guarantees, migration and first-use latency measurement.
The latter already partly exists in the current default/source split;
measure a full real source build and its first-use copies before
considering moving more. An ordinary disk-backed image may show more
reclaimable cache than RAM backing (see [guest backing experiment](IDLE_MEMORY.md)),
so capacity accounting alone cannot justify a different format.
No fresh source seed, current card contents or reserve change is
claimed here. Do not implement a smaller image or a new layout from
these historical figures.

## Maintenance

Run `./bird-usb.sh ssh "$(cat kernel/rocknix/storage-audit.sh)"` at idle.
For reclamation, shut down and use a reader with STORAGE unmounted. Copy
MUOS/runtime/ROCKNIX-STORAGE to private host scratch, compare SHA-256,
verify a second restore copy and retain the original until acceptance.
Run `python3 kernel/rocknix/storage_migrate.py BACKUP NEW`. The tool
requires clean ext4 before and after, works on a new copy, and unlinks
only single-link files matching the exact pinned hashes. It leaves
personal data and even modified versions of redundant assets intact.
All 21 matched on the development unit. Never distribute this output.

Stage NEW beside the original, sync and compare the complete digest.
With the handheld off, rename the original aside, then NEW to the
original path, sync and reread. An interruption between renames requires
reader recovery. Restore the verified original before booting if either
check fails. Verify profiles, adjustable settings, a save and reload,
power-off, reboot and USB before retiring the old copy. Do not change the
partition table. No live swap or automated upgrade replaces STORAGE.

Both pins changed on 2026-12-22 with 21d896c (stock `6d3953bc` to `d6d63598`,
source `82c37386` to `df0e74fa`). Rebuilding with only
`system.suspend.park_cores` put back to 1 gives both old digests, so that line
in `system.cfg` and its backup is the whole difference. Older text on this
page names the digest it measured.

a0d3b7b changed them again (stock `d6d63598` to `9df578fa`, source `df0e74fa`
to `42cc4a72`): `.config/swap.conf` is no longer seeded, because only
ROCKNIX's memory manager read it and nothing starts that. It is the one
seeded file that changed, 4096 bytes and one inode fewer.

On 2026-12-24 they changed to `9f427051` (stock) and `5abb9fca` (source): no `orphan_file`, 32 blocks and
one inode fewer, the same files. The old recipe still gave both old digests on the same computer that day.
A card image for build 18 or older needs that build's own checkout and seed.

## `/storage` without `orphan_file`

ext4 keeps a list of files that are deleted but still open, so that a start after a power cut can free them. Our
images keep it in a file of 128 KB, made for servers that delete on many cores at once. Linux reads all of
it at every mount: 13 ms on A, 13 to 15 ms to gain (estimate). Without that file the list is in the superblock, as in every
ext4 before 2021. What a power cut can cost is the same.

**New cards** (on `main`, in no build yet): the seed is made without it.

**Cards in use: way A is on for the build after 20 (`closed_list` in [kernel.sh](../tools/system/kernel.sh)), installed nowhere.** It touches how a file system
with settings in it is opened, so it first passed the check of every recorded write below and eight clean starts [on A](SD_CARD.md#all-three-together-on-a).

| Way | What happens to the card | Judgment |
| --- | --- | --- |
| **A. Linux skips the empty list** | **Nothing is converted.** ext4 has a flag, `orphan_present`, which is set while the file system is in use and cleared when it is closed cleanly. Clear means that the list is empty. [A few lines](../tools/system/ext4-closed-list.patch) in the mount leave the file unread then, and Linux falls back to the list in the superblock by itself, code that is already there for a full file. After a power cut the flag is set, and that one start reads the file as today | **Recommended.** Works on every card, can be taken back with the kernel. Tried in a test Linux, see below |
| B. `tune2fs -O ^orphan_file` once | Several blocks of the file system change, while `/storage` is closed. A power cut in the middle needs an undo file and a repair at the next start. Can't run from the updater's screen, where `/storage` is open | Same gain, more that can go wrong |
| C. Leave it | | 13 ms at every start |

**Tried on 2026-12-24** with two test Linuxes ([check-ext4-orphans.py](../tools/cloud/check-ext4-orphans.py)): the mount reads 17 KB instead of 145. After 60 cuts
while open files were deleted, 15 of them with two more cuts during the next starts, the kernel with and the one without the change, in turn, opened the volume and freed those files. `e2fsck -fn` found
nothing. The flag is set before the first write, so the first idea, to ask for it where the list is read, came too late: the
mount itself has set it by then. These cuts keep all writes in order, which a card need not.

**With writes missing, repairs, a full volume and errors** (2026-12-24, emulator, [check-storage-list.py](../tools/cloud/check-storage-list.py)): no file damaged and no space
lost on 8,325 cards, each opened by both kernels, from 120 volumes that went through five sessions with either kernel. Up to three writes since the last flush were missing.
A kernel that never reads the list, made for a control, was caught at once. A [model](../tools/save-model/list.blood) of the list goes through
every order of these steps for two files, with either kernel at each start (2,724 states, three planted faults found). It holds for these reasons:

- The mark is written and flushed before the first commit, and taken away after the last one. Both kernels do so, so going back is safe.
- A volume that has the mark, a list in the superblock or a journal to replay is read as today.
- After the patch, deleted files go to the list in the superblock. That is journaled, and it is what new cards always do.
- An entry that stays in the file through an ext4 error can cost space until `e2fsck -f`, with or without the patch. It never deletes a file that a folder still names.

Found beside it, with or without the patch: after a cut, `e2fsck -p` 1.47.0 without `-f` frees the files on the list but leaves them on it, and Linux then notes an
error on the volume. Nothing of ours runs it on a used card. On a computer use `e2fsck -f`.

Limits: the cuts are at random writes, not at every one, and the volume lay on the emulated card itself, not in a file on exFAT as on ours.
What A still has to show: the mount reads no block of the list after a clean power off.

## `/storage` without a write when it opens

`late_super` in [kernel.sh](../tools/system/kernel.sh), 2026-12-27, **on for build 25**, tried on A from memory. When ext4 opens a volume to write on it, it first puts
a mark in its superblock, `needs_recovery`, and waits until the card has it. On A opening `/storage` takes 13 ms, and in 4 of 24
starts 28 to 60 ms more. In a complete emulated start this is the only write between the menu and ready applications, and a
card that writes also holds up every read behind it.

The mark matters only once the journal is used: without it, Linux throws away what the journal holds. So
[ext4-late-super.patch](../tools/system/ext4-late-super.patch) writes it **two seconds after opening, or before the first change, whichever comes first**.
Whoever makes that first change waits for the card then, as the start does today.

- Only for a volume that was closed cleanly. After a power cut everything is as before.
- ext4 also notes in the superblock where it was last mounted, at the first file that is opened. That note now waits for a real change.
- Turning the volume from read-only back to writable writes the mark at once, as before. The [model](../tools/save-model/list.blood) found
  that an error in the same moment could otherwise leave it without one.
- **What it takes away:** a card that can still be read but fails every write no longer stops the start with the notice. Two
  seconds later the failed mark is reported as an error of the file system, and nothing is committed without it. So it is not to go on
  without `write_errors`, with which [the menu tells the person](SD_CARD.md#a-card-that-refuses-writes). A card that says itself that it is read-only still stops the start.

| Check | Result |
| --- | --- |
| Complete emulated start with a real SYSTEM | No block is written between the menu and ready applications. The mark came 2.1 s after opening, by itself: nobody changes `/storage` earlier |
| [check-storage-mark.py](../tools/cloud/check-storage-mark.py): the mark against four programs that change something at the same moment, freezes, read-only turns and closing | 0 faults in 600 openings, with the two seconds cut to 20 ms so that everything meets. A kernel that only claims to have written the mark is caught at once. With a disk that fails every write the volume opens, whoever waits at `errors_count` is woken, and a new file is refused |
| [check-storage-list.py](../tools/cloud/check-storage-list.py): power cuts with writes missing, repairs, errors, kernels with and without the patch in turn | 0 faults: 60 volumes, 8,302 cut cards opened, 3,085 deleted or shortened files left to free |

**On A** (2026-12-27, 12 starts with and 12 without, by turns, build 23 from memory): opening takes 10.3 to 10.6 ms instead of 12.9 to 13.2, and `/storage` is ready at 160.5
instead of 163.0. No error, no recovery after a restart, the saves equal to their copy. The rare slow openings came in neither kind that day, so whether they are gone is open.
Owed: a full power off with it.

## Fresh-account audit

The Tier 1 SYSTEM symlinks /etc/shadow to STORAGE. Although sshd.service
is masked and the owner-enabled USB service uses key-only authentication,
upstream usercache-setup can copy a preset root password entry from
/usr/cache/shadow. An empty cache alone cannot prevent that. Seed
6d3953bc contains only a generated password-disabled root entry with
mode 0000. The exact upstream merge script preserved the entry with a
synthetic provider database in the regression test. No password or
personal account data is an input. The extra block costs 4 KiB.

A clean 8 GiB lab4 image without a game, owner key or personal catalog
passed the filesystem and readback gates. The matched physical A/B/C
experiments use the earlier seed. The separate [split SYSTEM](COMPONENTS.md) also disables the
provider default at its source. Before distribution audit all alternate
setup paths, verify fresh-account behavior and recheck key-only owner
access on the device. Never apply this initialization to existing cards.

On the second handheld the locked control and fresh A both reported
232,800 KiB and 16,183 inodes free after a game and 20 boots. The
locked account entry survived first setup. After the split update the
installed entry and the provider default both had password login
disabled. The separate authorized USB key still worked after power-off.
