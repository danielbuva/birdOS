# RG34XX-SP card trials

The old layout retained 8 GiB of vendor ROOTFS to avoid repartitioning
the working card. The current Linux command line selects an extlinux
release, with no root=p5. The generated device header names p5 but no
live C reader consumes the root constant. The stock-root mount hook uses
a loop image. post-flash and the card-mode updater name p6 directly.
The host production identity checker also requires p6 and the legacy
offsets. Keep that guard on the original deployment path. Do not run the
production or dev-current deploy commands against trial media.

| Layout | After 16 MiB prefix and 128 MiB FAT32 BIRD | Update boundary |
| --- | --- | --- |
| A | p2 exFAT, per-release SYSTEM and shared Bird/runtime/storage.ext4 | stage beside active, commit existing selector |
| B | p2 512 MiB squashfs, p3 256 MiB ext4, p4 exFAT | no inactive SYSTEM, reject in-place replacement |
| C | p2 and p3 512 MiB each, extended p4 with p5 1 GiB ext4 and p6 exFAT | p2 active, p3 reserved, no automatic retry or fallback |

The lab builds fixed mount paths into the two hooks, early init
and device contract. It keeps the FAT check, release
loader, read-only runtime validation, card mode, async storage publication
and application boundary. STORAGE is a 256 MiB seed. C grows its copy
offline and checks it before use. Its deploy manifest records the original
seed input, not the post-resize bytes. A serializes no MUOS directory.
The final partition uses all remaining sectors at provisioning. The MBR
limit is below 2^32 sectors of 512 bytes. This is not a minimum card
size recommendation.

## Staging budget

The full to split A trial has 79 files on each side of the boot
transaction, 12,151,908 and 12,153,483 bytes. Even charging 128 KiB
per file in addition to its length and reserving 4 MiB for staging,
the two sets fit on BIRD. The runtime payloads are 414,867,456 and
374,108,268 bytes. Counting the signed download on DATA as well as
both installed sets and STORAGE gives 1,443,690,099 bytes before
filesystem overhead and user content.

As a conservative size check, three copies of the full SYSTEM plus
the 23 locally available packs per copy, and one 256 MiB STORAGE,
total 1,889,812,480 bytes. This deliberately double-counts providers
already in the full SYSTEM. The 2 GiB DATA floor leaves 257,671,168
bytes for the bundle's boot tree, metadata, cluster rounding, margin
and content under those assumptions. That is too little to promise
future growth or a minimum supported card. Always check live free
space before staging. A can use additional free space on DATA as
software grows. On C, even an empty DATA partition cannot increase
the 512 MiB ceiling on each compressed SYSTEM.

## Local build

Use a private temporary directory for OUT. A Tier 1 example with verified
local inputs follows. SOURCE contains only the required pinned KERNEL
and dtb.img inputs, such as an already verified local build's card folder.
No mounted user card is needed.

```sh
python3 kernel/rocknix/storage_seed.py "$OUT/seed"
SYSTEM=$PWD/kernel/work/rocknix-source-trim1-uart-system-128k/SYSTEM
BIRD_KERNEL_AUTHORITY=source-trim1 BIRD_RELEASE_ID=v6.23-lab \
  SOURCE="$SOURCE" SYSTEM_SOURCE="$SYSTEM" STORAGE="$OUT/seed" \
  JOYPAD="$PWD/kernel/work/rocknix-source-trim1-prescan-a/build/rocknix-singleadc-joypad.ko" \
  SOURCE_KERNEL_AUTHORITY_RECORD="$PWD/kernel/rocknix/source-kernel-trim1-lz4.tsv" \
  OUTPUT="$OUT/lab" sh kernel/rocknix/build-stock-root-compat.sh
docker build -t bird-local-fs-check:1 kernel/rocknix/provision
python3 -m venv "$OUT/tools"
"$OUT/tools/bin/pip" install FATtools==1.1.23
"$OUT/tools/bin/python" kernel/rocknix/provision/image.py A 121561088 \
  "$OUT/lab" "$SYSTEM" "$OUT/seed" "$OUT/A.img"
```

Pass the actual sector count. The builder only creates a new sparse
regular file. Optional lab arguments are --game with one local .gb file
and --usb-public-key with one owner public key. Omit both for clean
fixtures. Never distribute these experiments. The generated launchers
embed an empty catalog, and the selected game's catalog lives on DATA.
The initial bootloader is the checked one-copy build at byte 8192
without a unit-specific DRAM record. A changed loader requires separate
recovery testing under kernel/uboot-fast/README.md.

The builder verifies each canonical file, rebuilds both launchers and the
overlay, regenerates the release inventory and .complete, writes FAT
with mtools, compares a full extraction and checks for duplicate short
names. DATA uses FATtools, SHA-256 readback and Linux fsck.exfat. The
final image passes sfdisk and the native Bird FAT checker. Changes to
the generated trial payload are local derivatives of the recorded source
build. They have no production acceptance. No disk writer is bundled.

Compare A/B/C on the same spare, with the same game, power and settle
time. Capture 20 warm boots, memory, launch, return and shutdown per
layout, plus cold start, controls, recovery, save reload and transfer
tests. Confirm the inactive C slot can be targeted from a separate
versioned release before considering C. Never experiment on the original.

## Same-card control

Use `control` as the layout argument with a current full compatibility
build. This reproduces the previous p1, p5 and p6 offsets and sizes up
to the variable DATA tail. It reserves p5 without importing any vendor
files. Both extended records fit in the gap before p5. It verifies
byte-identical post-flash and STORAGE hooks and device contract from
the build, and retains MUOS/runtime/ROCKNIX-STORAGE and the former save
policy. Like the layout trials it uses the uncached loader, an empty
embedded catalog and one indexed GB title. It has no production deploy
authority. Never bypass the original card identity check to deploy it.

The 62,239,277,056-byte local control from e6fb17a passed partition
and filesystem checks. It uses the later locked seed and launcher with
unavailable Favorites retention. A/B/C use an earlier common revision.
Use the control to assess the performance of the full build on this
card. Only compare layout effects within the matched A/B/C group.

## Measured trial results

All three 62,239,277,056-byte images passed offline filesystem, partition,
inventory and readback checks. The separate 8 GiB A lab3 fixture had
no games, owner key or preloaded library. All compared physical images
use the earlier v6.23-lab payload, the same single GB game and the same
one-copy bootloader. Do not compare times directly against the owner's
different card, handheld, cached loader and 5,986-game catalog.

| Second handheld, 13 s settle, 20 valid warm boots | A | B |
| --- | ---: | ---: |
| ARM counter minus Linux boottime, ms | 1830.45 | 1832.33 |
| ARM counter to usable, ms | 2036.68 | 2034.83 |
| Linux to input / usable, ms | 203.5 / 205.5 | 201 / 202.5 |
| Storage / application / volume, ms | 667.5 / 5630 / 6195 | 644 / 5570 / 6240 |
| Menu available / PSS / USS, KiB | 1858712 / 57061 / 42172 | 1866464 / 57111 / 42220 |
| Launch to observed KMS framebuffer log / return, ms | 2549 / 582 | 2483 / 586 |
| Fast reboot request acknowledgement to last USB reply, ms | 642 | 689 |
| 16 MiB STORAGE write+fsync / advised read, ms | 956 / 63 | 832 / 714 |
| 16 MiB DATA write+fsync / advised read, ms | 1290 / 713 | 1346 / 715 |

Boot rows are medians. A's usable maximum was 1201 ms from Linux,
with partition readiness at 1190 ms in the same sample. B also had
a late partition event at 1191 ms. Its menu was usable at 201 ms
and storage ready at 2009 ms. Both observations remain in the data.
The offset includes pre-Linux work beyond the loader. Other
rows are single observations after the 20 boots. Launch starts at
injected evdev A and ends at the first 10 ms poll observing RetroArch's
new framebuffer log. Return uses the exit helper after nine seconds.
Neither measures physical button-to-photon latency. Reboot does not
establish power removal. The read includes byte comparison after a
DONTNEED hint and can hit lower-layer caches, especially on loop devices.

Both A and B retained volume 55, the Favorite and the same auto-state
through 20 boots, successfully loaded it and returned to the selection.
B had 232,792 KiB and 16,181 inodes available after the series. Its
23.5 ms lower median storage time cannot resolve the recovery constraint
of a single raw SYSTEM. The two counter-to-menu interquartile ranges
overlap (2025–2050 ms on A, 2018–2049 ms on B).

## C selector rehearsal

Prepare a second local release with payload.prepare and alternate=True
on layout C. Its verified post-flash hook binds p3. This is rejected
for A and B. Extract the original C boot FAT with Linux mcopy. Run

```sh
python3 kernel/rocknix/provision/slot_trial.py "$OUT/C.img" "$EXTRACTED" \
  "$NEXT/boot/bird-releases/v6.23-lab3" "$SYSTEM"
```

Only temporary regular files are written. The rehearsal checks the C
partition tables, reads p2 from the actual image, interrupts a simulated
p3 write and FAT staging, verifies both release inventories, then
switches the selector once. The lab to lab3 transition passed with
414,867,456 bytes in a 536,870,912-byte slot. That leaves 122,003,456
bytes before growth. This exercises slot targeting, separate from the A
signature test. No active card writer for C exists. C still needs a
physical p3 boot, signed install and externally verified power-cut
recovery. B's one raw SYSTEM slot cannot retain an intact active image
during replacement. A staged file or additional slot would change that
design. C's second slot buys an isolated raw write, with no protection
against damage to the shared FAT selector or STORAGE.
