# RG34XX-SP card trials

The [private installation on B and C](SOURCE_SYSTEM_HANDOFF.md#private-integration-at-08fe2b7)
used explicit authorization for original cards. The operator verified each
CID, capacity, MBR, recovery bytes and migrated profile offline, blocked
automount and read back both filesystems. B retained its prefix. C had a
separate loader qualification. This grants no general permission to
substitute a populated card for the expendable media in the trials below.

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

### Larger boot volume on fresh media

The 128 MiB default cannot stage a second maximum-size diagnostic
beside the first with the [installer's allowance](OFFLINE_UPDATE.md#two-kernel-builds-on-layout-a).
For a **new layout A file image** only, pass `--boot-mib 192` to
`image.py`. This moves DATA from sector 294912 to 425984, costs
64 MiB of content space and retains the 2 GiB staging floor. Never
resize an installed card during an OS update. For a later hardware
trial the private identity file must also pin `"boot_mib": 192`.
The updater checks p2, the entire MBR and prefix against those independent
pins. The default fixture and legacy production guards are unchanged.

On two 8 GiB images, all boot files and the live-probe loader matched.
An ARM64 Linux guest mounted the actual partitions and ran the same
signed full → slab → full transition on both, including retirement and
readback in new guests. Separate resets immediately after activation
also passed with the normal FAT preen. Prefix, STORAGE, test content,
settings and saves matched on return. This exercises Linux partition
and update handling. Hardware startup, card mode, reader compatibility
and physical power loss on the wider layout still need validation.

## Local build

The stock-root card folder recipe that fed `provision/image.py` was retired
with the stock release on 2026-12-20 (last source at commit `fc41e3c`).
Build images from the independent system as described under
[independent first boot](#independent-first-boot).

For `provision/image.py`, pass the actual sector count. It only creates a new sparse
regular file. Optional lab arguments are --game with one local .gb file
and --usb-public-key with one owner public key. Omit both for clean
fixtures. Never distribute these experiments. The generated launchers
embed an empty catalog, and the selected game's catalog lives on DATA.
The initial bootloader is the checked one-copy build at byte 8192
without a unit-specific DRAM record. A changed loader requires separate
recovery testing under kernel/uboot-fast/README.md.

For simultaneous development links, assign each lab image a different
`--usb-slot` from 1 through 9 alongside `--usb-public-key`. Slot 0 keeps the
original link. The slot is card data, `Bird/dev/usb-slot` beside the key, so
every unit runs the same signed boot files. The link reads it once at start
for the serial number, both MACs and the /30 network. On an installed card,
write the digit there instead.
Use the matching slot on the Mac for SSH and timing, for example

```sh
BIRD_USB_SLOT=1 ./bird-usb.sh ssh uname -r
BIRD_USB_SLOT=1 python3 bird-bench.py boot-sample --clock
```

Slots follow cards. Verify the chip and card before testing. A reimage can
replace SSH host keys. Check identity before enrolling a replacement key.
Slot selection does not target mounted volumes or make the normal deploy
workflow compatible with these images.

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

## Independent first boot

**Private regular-file rehearsal only.** First build both multilib images,
full and packs as in the [update rehearsal](../tools/system/README.md).
Use the FATtools environment and filesystem checker above, an existing
verified 16 MiB capture for the intended unit, and a new local output path.

```sh
tools/system/build.sh multilib-update-test --spare "$PREFIX" "$OUT/private.img"
```

The final restored multilib release must match the signed target. The
builder checks the layout A MBR, loader digest and padding, decodes the
kernel and checks the load map at 512, 1024 and 2048 MiB. It preserves the
complete prefix and reuses the FAT and exFAT checks above. A 2 GiB ARM64
guest then parses the MBR, mounts both filesystems and reaches the service
checks on a disposable copy before the output appears. The guest starts
at kernel entry, substitutes panel and input and skips physical power
controls. DATA starts with a blank storage seed, managed
save policy, committed namespace and a 70% charging cap. No games, user
profile, SSH key or signing key are copied. The private release has the
catalog-free launchers. An empty library is expected.

For a separate private development fixture, pass the assigned USB slot to
`updates.specialize` before generating the manifest. With an owner public
key staged on DATA, append `--lab-usb SLOT PUBLIC_KEY` to the multilib
`check-system.py --handoff --release … --spare IMAGE USED` check. It
compares the key bytes and substitutes a throwaway owner in the guest
copy for SSH and SFTP at that slot. The Mac private key stays on the Mac.
The blank spare still rejects a developer directory. Neither option grants
signed update eligibility to an experimental loader.

**Physical gate.** C has no tested return path from a failed kernel. Its
installed kernel has no verified kexec path. USB recovery needs a working boot path or
someone at the device. Keep the reference card, its backups and loader
unchanged. A supervised run needs a separate blank card of the verified
capacity and the owner's go-ahead. Never use a live unit as the writer.

1. Record the reference unit, card ID, selector, SYSTEM and prefix hashes.
   Verify the untouched reference starts and can be reached using its
   normal lab connection. Stop if that recovery check fails.
2. With power off, set the reference card aside. On a Linux host, use the
   existing lab imaging procedure on the identified spare only. Require
   an independent full readback, including the prefix, and clean FAT and
   exFAT checks. Reject a capacity mismatch or any difference.
3. On stable external power with the lid held open, observe cold start,
   first light, menu input, storage, the cap and health before content.
   Keep all CPUs online. Avoid lid, sleep and core cycling. This blank
   image has no SSH access. Arrange independent observation before boot.
4. Stop on a boot loop, lost input, missing storage or unsafe readings.
   Power down before swapping cards. Refit the original card and repeat
   the unit, card, hash, power and menu checks. Retain the spare for
   offline diagnosis. Never repair the reference from a trial image.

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

### Current build on the spare

The original development unit (278a56af, 20 boots) had medians of
2177 ms from the ARM counter to the menu, and 202/204/902/4030/4680 ms
from Linux to input, usable menu, storage, application and volume.
It has different media, RAM training state and content. The following
three runs used the cheaper spare and second unit.
Each had 20 distinct valid boots with a 13 s settle and no failed units.
All used the locked seed. The control and fresh A used the complete
Tier 1 SYSTEM. Fresh A adds the new save and recovery paths. Split A
is the signed update of fresh A with GB and music selected. The same
definitions and single-observation limitations apply as below.

| Second handheld | Legacy offsets, 83f90710 | Fresh A, c9ca07a1 | Split A, b69dec7e |
| --- | ---: | ---: | ---: |
| ARM counter minus Linux boottime, ms | 1830.11 | 1836.26 | 1832.69 |
| ARM counter to usable, ms | 2033.58 | 2043.11 | 2039.47 |
| Linux to input / usable, ms | 204 / 205 | 203 / 205 | 204 / 206 |
| Storage / application / volume, ms | 669.5 / 5635 / 6215 | 646.5 / 5610 / 6165 | 647 / 5545 / 6160 |
| Menu available / PSS / USS, KiB | 1870176 / 57006 / 42112 | 1852324 / 57098 / 42204 | 1840536 / 56942 / 42048 |
| Launch to observed KMS framebuffer log / return, ms | 2549 / 584 | 2569 / 583 | 2642 / 583 |
| Fast reboot acknowledgement to last USB reply, ms | 652 | 667 | 701 |
| 16 MiB STORAGE write+fsync / advised read, ms | 964 / 63 | 940 / 58 | 1338 / 63 |
| 16 MiB DATA write+fsync / advised read, ms | 1307 / 715 | 913 / 710 | 898 / 714 |

For fresh A minus control, counter-to-menu differed by +9.53 ms (95% bootstrap interval
−9.76 to +26.47 ms). Linux to interactive was unchanged at the median
(−2 to +2 ms). Storage was earlier by 23 ms (−28 to −18.5 ms).
Application readiness differed by −25 ms (−80 to +30 ms). These runs
do not establish equivalence. Both had two partition events beyond
900 ms. Those samples are included.

Split A minus fresh A measured −3.64 ms from counter to menu (−19.11
to +12.89 ms), +1 ms from Linux to menu (0 to +3 ms), +0.5 ms to
storage (−2.5 to +4 ms), −65 ms to application (−105 to +15 ms) and
−5 ms to volume (−70 to +60 ms). All 120 boots across the six series
were valid. No optional pack mounted during ordinary boot. The save
digest survived and STORAGE had 232,664 KiB and 16,154 inodes free.
The first GB launch after the split boot series took 73 ms longer than
the corresponding full A launch. The earlier [provider checks](COMPONENTS.md)
measured a separate first mount and reuse.
Repeat launches under controlled cache conditions before attributing
that difference to the split. See [provisioning](PROVISIONING.md) for
the separate manual restart check.

## Measured trial results

All three 62,239,277,056-byte images passed offline filesystem, partition,
inventory and readback checks. The separate 8 GiB A lab3 fixture had
no games, owner key or preloaded library. All three physical images below
use the earlier v6.23-lab payload, the same single GB game and the same
one-copy bootloader. Do not compare times directly against the owner's
different card, handheld, cached loader and 5,986-game catalog.

| Second handheld, 13 s settle, 20 valid warm boots | A | B | C |
| --- | ---: | ---: | ---: |
| ARM counter minus Linux boottime, ms | 1830.45 | 1832.33 | 1837.85 |
| ARM counter to usable, ms | 2036.68 | 2034.83 | 2042.35 |
| Linux to input / usable, ms | 203.5 / 205.5 | 201 / 202.5 | 202 / 204 |
| Storage / application / volume, ms | 667.5 / 5630 / 6195 | 644 / 5570 / 6240 | 647 / 5555 / 6140 |
| Menu available / PSS / USS, KiB | 1858712 / 57061 / 42172 | 1866464 / 57111 / 42220 | 1867168 / 56850 / 41960 |
| Launch to observed KMS framebuffer log / return, ms | 2549 / 582 | 2483 / 586 | 2506 / 546 |
| Fast reboot request acknowledgement to last USB reply, ms | 642 | 689 | 662 |
| 16 MiB STORAGE write+fsync / advised read, ms | 956 / 63 | 832 / 714 | 996 / 715 |
| 16 MiB DATA write+fsync / advised read, ms | 1290 / 713 | 1346 / 715 | 1212 / 713 |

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

All three retained volume 55, the Favorite and the same auto-state
through 20 boots, successfully loaded it and returned to the selection.
B had 232,792 KiB and 16,181 inodes available after the series. Its
23.5 ms lower median storage time cannot resolve the recovery constraint
of a single raw SYSTEM. C had 995,348 KiB and 65,333 inodes available.
Its slowest interactive frame took 1207 ms with partitions at 1197 ms.
The repeat C launch logged one dropped frame in 337 pushed.

Counter-to-menu interquartile ranges overlap (2025–2050 ms on A,
2018–2049 ms on B, 2030–2060 ms on C). For C minus A, resampling
20 boots independently within each series gave a 95% bootstrap
interval of −12 to +26 ms for the median difference. Storage and
application readiness favored C by 20.5 and 75 ms (intervals −26.5
to −15 and −115 to −20 ms). These are descriptive intervals from
20,000 resamples per metric with Python Random(612). The tests ran
in blocks. They cannot separate layout from test order or card state.
Do not infer repeatable launch, return or shutdown differences from
the single observations.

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
bytes before growth.

The physical spare subsequently passed this transition. A one-off
device experiment verified a separately signed C transition, the exact
loader and partition tables, the mounted base and an empty p3. After
syncing only 1 MiB to p3, the incomplete digest failed and the p2
release and selector still verified. The test restarted the copy from
p2, reread both digests, used the existing Linux card writer and lock,
staged lab3 and replaced only the selector. It returned FAT to read-only.
On reboot the mounted SquashFS device was 179:3 and STORAGE remained
on p5. Volume 55, the Favorite and the state digest survived. The game
loaded that state and returned in 582 ms. Both slots contained the same
SYSTEM bytes. There is no general raw installer in the repository.
Physical power removal was not tested.

## Layout decision

Choose A for new installations. Preserve the 16 MiB prefix, p1 at
16 MiB with 128 MiB FAT32 and p2 exFAT from 144 MiB to the capacity
reported at provisioning. Keep one journaled 256 MiB ext4 image and
separate immutable runtime directories. No legacy ROOTFS is needed.
Existing installations retain their offsets and writable paths.

B cannot replace its only raw SYSTEM while keeping the active one
intact. C isolates SYSTEM and STORAGE from the user volume, and its
earlier storage and application markers are worth retaining as targets.
However, its extra slot did not recover any additional interrupted
transaction in the tests. A also keeps both complete images during
activation. Both designs depend on one FAT selector, shared writable
state and external repair for damage to that selector. C reserves
2,050 MiB ahead of DATA beyond the common prefix and BIRD. A currently
uses about 652 MiB of DATA for SYSTEM and STORAGE before packs, can
stage arbitrarily sized replacements within available space and avoids
raw slot writes. The 512 MiB ceiling and extra reservation are hard to
undo. With no demonstrated improvement to interactive boot or distinct
selector recovery, do not commit installed cards to those offsets.
Retest after power interruption and host interoperability tests.

### Source-loader file rehearsal

**Host / experimental, not a release image.** On Linux, run
`python3 -B tools/cloud/check-card-image-file.py` with FATtools, clang,
mtools, dosfstools, exfatprogs and sfdisk available. It invokes the existing
assembler with ordinary files only, rejects the wrong loader digest and a
loader that overlaps BIRD, and compares the complete raw reservation after
assembly. No loop device, Docker, captured prefix or card is needed.

The optional `image.py --host-fs` runs the same filesystem checks directly
on Linux. For a source-loader rehearsal, the operator must supply
`--fresh-loader PATH --loader-sha256 SHA256`, an explicit sector count,
layout and BIRD size, and the usual verified build, SYSTEM and clean STORAGE
inputs. This route refuses the trial switches that inject a unit slot,
authorized key or game. A digest proves the requested loader bytes, not
compatibility with the selected SYSTEM or permission to publish it.

**Host result:** the synthetic command created and checked 15,624,999 and
499,997,951 sector files with 128 and 192 MiB BIRD respectively. FAT32
extraction matched the staged tree, exFAT directory and file readback
matched DATA, both filesystem checks and sfdisk passed, and DATA reached
the exact final sector. The source bytes were a diagnostic marker, not
U-Boot. No physical capacity or boot was tested.

**Still required for an alpha:** choose the loader and obtain the matching
canonical SYSTEM and clean STORAGE; compare the source-built loader against
that pair's boot contract and validated manifest; sign through the owner
workflow; audit the contents of SYSTEM, STORAGE and any staged components
for private data and game assets; verify the image from a guest or loopback
and use the per-unit probes and physical first boot. The command-line
injection guard and exact directory readback are not that full privacy audit.

**Guest / QEMU, separate scratch replay:** Ubuntu 6.14.0-15 mounted the
synthetic 8 and 256 GB files read-only over virtio and matched the partition
extents, exact file sets and SHA-256 values. The same checker refused a
synthetic extra ROM and altered contents at an allowed DATA path. The
current growable-image checker covers the separate first-start sizing path.

### Image from a signed build

`image.py --signed PUBLIC` takes a signed one-build bundle (`build.json`,
`build.sig`, `boot/`, `runtime/`), checks it with that trust file and lays the
card out as the updater would leave it, description included, so the card can
take later updates. It takes the one supported loader and the clean source
storage by digest, and refuses anything that would alter the build. The
`system` argument is unused:

```sh
python3 -B kernel/rocknix/provision/image.py A 4489216 BUNDLE - storage.ext4 out.img \
  --signed trust.pubs --fresh-loader loader.bin --loader-sha256 SHA256 \
  --boot-mib 128 --growable bird-grow
```

The exFAT upper-case table is fixed to Unicode. FATtools would otherwise take it
from the build machine's code page and pair é with Ú.

#### Putting birdOS on a card that held another system

Done on B on 2026-12-24 with build 18, over PaperPlane. Such a card
has its own partition table and loader, so the whole card is written:

1. Know the card by its own number (`AppleSDXCSlot` in `ioreg`, the Mac's built-in slot),
   its exact size (B: 63,218,647,040 bytes, 123,473,920 sectors) and a checksum of its first
   16 MiB, read before from the running unit. Never by disk number: the one B's card had
   before now belonged to another drive.
2. Make the image for that size: `image.py A 123473920 BUNDLE - storage.ext4 out.img`
   with the options above but without `--growable`. The seed and loader are checked by
   digest. Only the reported populated prefix has to be written (B: 715 MB, 26 s).
3. Write it as root and read it back, in one script that repeats every check after the
   password. A small DiskArbitration client refuses every mount of a disk of that size
   meanwhile, so macOS writes nothing to BIRD.
4. `Bird/dev` with the USB slot and the development key goes into the data folder before the
   image is made. `--signed` refuses both, so only a private wrapper adds them, and such an
   image is never published. B's games and saves, `kernel/work/paperplane/card-B`, the only
   copy, go back over USB. Don't copy the old `Bird/runtime`.
5. Start B, check its saves, and only then remove the copy.

### Finished-image privacy check

**Host / alpha gate:** use a Linux machine with FATtools, mtools,
unsquashfs and debugfs. Run this on the **finished uncompressed regular
image file**, not a mounted card or directory:

```sh
python3 -B tools/cloud/check-card-image-privacy.py /path/to/alpha.img
```

The script reads layout A, independently lists and copies BIRD by its VFAT
long names, reads its compressed early archive, walks DATA, and inspects the
selected SYSTEM SquashFS and STORAGE ext4 without mounting a volume. Only
category counts are printed. Exit 1 is a hit and exit 2 means inspection
was incomplete; neither is a pass. If the recipe intentionally includes a
stock hostname, give its exact value with `--stock-hostname`. Never allow
a tester's name. Uninspected birdpacks, an ambiguous SYSTEM/STORAGE pair
and read failures stop the audit rather than silently skipping a component.

`python3 -B tools/cloud/check-card-image-privacy-fixture.py` makes one
clean and one contaminated sparse fixture from scratch. Host with
FATtools 1.1.23, e2fsprogs 1.47.2 and Clang 19: clean passed; all 15 planted
indicators were reported across BIRD, the early archive, DATA, SYSTEM and
STORAGE. The fixture contains no real keys, credentials, games or saves.

This is a targeted indicator scan, not proof that arbitrary files contain
no hidden user data. It is not signature verification, source or license
clearance, or a physical boot. The Mac owner runs it on the exact candidate
plus the separate source inventory and first-boot checks.
