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

The lab builds fixed mount paths into the two hooks, early init,
card-mode updater and device contract. It keeps the FAT check, release
loader, read-only runtime validation, card mode, async storage publication
and application boundary. STORAGE is a 256 MiB seed. C grows its copy
offline and checks it before use. Its deploy manifest records the original
seed input, not the post-resize bytes. A serializes no MUOS directory.
The final partition uses all remaining sectors at provisioning. The MBR
limit is below 2^32 sectors of 512 bytes. This is not a minimum card
size recommendation.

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
