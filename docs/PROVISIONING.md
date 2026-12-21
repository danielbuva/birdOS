# RG34XX-SP provisioning and recovery

The old development card grew from a vendor installation. Keep its
partition map and recovery inputs. Never use its STORAGE or a dump of
its bootloader as a template. The trial builder takes a target capacity
and generates fresh filesystems, a catalog-free launcher, a verified
loader at 8192 bytes and one immutable local release. Omit all optional
owner files on a clean fixture. The boot partition is always p1. Confirm
both card and handheld identity before maintenance. A volume label,
device name or template UUID alone is insufficient.

## Per-unit initialization

* Keep the RG34XX-SP panel, input names, H700 controller addresses,
  geometry and fixed paths in the device contract. Keep SD power-up,
  card detect, negotiation, capacity, label checks and repair live.
* The measured trial uses the known one-copy image e739931c without
  a cache slot. It does full detection. A replacement unit
  can train its own RAM. A cache-capable SPL must also check record
  magic, version, balance, geometry and all four live SID words before
  using the fast path, and run full detection on a mismatch or failed
  training. Compare the live controller map and actual kernel memory
  before recording. Never distribute a populated record. Test transfer
  in both directions and cold boot before enabling recording.
* An SPL write can tear the only boot sector even with an unchanged
  eGON sum. Keep it out of normal updates. Require a verified reader
  restore and offline backup under the [bootloader procedure](../kernel/uboot-fast/README.md).
  The loader digest in the A update contract deliberately excludes
  cache variants. A future cache-aware verifier must validate the
  record separately from all immutable bytes.
  On the second handheld, the existing recorder decoded the live
  controller and verified 2,048 MiB against the boot device tree.
  Linux reported 2,038,780 KiB. A RAM-only test created and parsed
  the SID-bound record, matched the geometry and returned it to its
  exact empty bytes. No identity was exported or recorded in SPL.
  The separate dd89f16c build already implements SID checks. Test it
  across units before considering that variant for fresh provisioning.
* Settings and game data follow the card. Unit-specific controller
  and battery calibration must be discarded or re-probed on a unit
  change. Mount secondary content by library identity. On replacement
  media renegotiate SD and provision to its actual capacity. Do not
  treat the fixed USB gadget strings as unique hardware IDs.
* The seed has no machine ID, owner keys, network profile, personal
  catalog or Syncthing material. USB development starts only with an
  owner public key and generates a host key locally. Keep independent
  known-host records for different installations. Never ship a key,
  captured service state, personal settings, preloaded ROM or log.
  The [account audit](STORAGE.md) covers the remaining provider default.
  A card transferred with its STORAGE retains that installation's
  identity. A transfer to another owner requires fresh trust provisioning.

## Recovery controls

The development updater historically used the handheld to write FAT
after ejection, avoiding macOS short-name collisions. Its staging plan
is unsigned. New A/B/C builds omit both bird-card-update.sh and
bird-card-apply.sh from the overlay. The existing missing-updater branch
continues to check FAT before reboot. USB export still exposes the whole
disk to a trusted operator. Do not infer secure boot or tamper resistance.
Use the signed offline transaction for release changes on A.

Readback of the new 62.2 GB pack trial confirmed the card script, button
reader and FAT checker with neither writer present. The original
development path, control image and already assembled A/B/C timing
images retain the old workflow. The physical packs1 overlay exported
the spare, passed external readback, and rebooted to the selected
release after whole-disk eject. No update plan was needed.

1. With a working OS use the USB link's card request. On the trial
   card check the actual layout marker and device path separately.
   The Mac production tool intentionally expects the original p6 map.
2. Hold L2 and R2 during power-on to request card mode after FAT setup
   but before release selection. Properly eject the whole USB disk.
   The device checks duplicate FAT short names before rebooting.
   A red screen requires host intervention. Never change DATA on a
   different card just because its label matches.
3. Earlier ROCKNIX recovery uses Volume Down during boot. It can
   expose **every** MMC disk. Remove any secondary card with the unit
   off first. Eject all exported volumes before Volume Up to reboot.
   Both methods still require a working bootloader, kernel and initramfs.
4. If those cannot load, power off and use an external reader. Preserve
   DATA, STORAGE and the raw prefix before repair. Check unmounted FAT
   and exFAT with the appropriate filesystem tools. On A check exFAT
   before the ext4 image. On B and C check the actual ext4 partition.
   Perform read-only checks first. Never initialize missing state as
   part of repair. Use the [signed repair procedure](OFFLINE_UPDATE.md)
   only for an eligible A selector. An intact verified release is
   required. Corruption outside those bounds requires a separate
   verified restore. No automatic rollback or boot retries exist.

A system reinstall replaces managed immutable components only. A
settings reset must operate on an explicit allowlist after a verified
backup and leave all saves, states, media, firmware, controller profiles,
theme sources, Favorites, ports and unknown files intact. Never implement
a factory reset by formatting DATA, replacing STORAGE or discarding the
entire cache. An owner handoff and a full erase require separate explicit
authorization. No reset UI is enabled.

The spare also passed an owner-observed power-off and manual restart
on packs1. The host measured 623 ms to the last USB reply. The first
boot after restart had Linux input/usable/storage/application/volume
at 204/206/644/5580/6240 ms, with 2062 ms from the ARM counter to usable.
This is one post-power-off sample. It establishes neither physical
button-to-photon time nor precise power-rail timing. Owner-key access,
the save checksum, Favorite, recent path and volume survived.
Physical recovery chords, damaged-media repair, mixed-unit transfers,
power cuts, reset and keyless cold start remain hardware gates.

## Live-probe decision for the three spares

The old cache lived inside the SPL so it was accessible before DRAM.
A torn write there can invalidate the only loader. Leave it empty and
keep the one-copy live probe. In the pinned H700 source, board_init_f
runs sunxi_board_init and sunxi_dram_init before the relocated SPL
stack. The legacy SPL MMC loader initializes the card later. SPL_DM
and SPL_MMC_TINY are off. The sunxi host array, mmc_devices and static
device state rely on BSS at 0x4ff80000 in DRAM. Moving the existing call
earlier cannot safely read a separate record. An SRAM-only reader would
need bounded card operations, live renegotiation and a measured net gain.
The PHY calibration waits also need bounded failure and controller reset
before any fast path can promise fallback to full probing.

[Separate record experiment](../kernel/uboot-fast/optional/dram-record.c)
is freestanding test code only. It assigns no sector, installs no hook and
has no writer. The 512-byte input contains a versioned board/training
profile, four SID words, geometry and CRC32. A zero result requires
full detection. The host checks all 4,096 one-bit errors, short and
interrupted records, wrong units, invalid geometry, and simulated
capacity and training failures. CRC only detects accidental damage.
No actual SPL fallback, cold cache hit or power-cut safety is implied.

A, B and C all reported 10 columns, 15 rows, two ranks and full width.
The controller and boot memory bank agreed on 2 GiB, Linux exposed
2,038,780 KiB, and each passed one 32 MiB memtester pass. The panel,
input names, H616 audio and SDIO device 0xc821 matched. Each exercised
the old SID record in RAM only. The separate C routine also ran in RAM
on A, B and C using live controller and SID values with a simulated training
callback. Never force a smaller geometry to simulate another model.

The Mac reader restored the spare C's exact 1 MiB backup at byte 8192.
After unmount, the MBR, entire 16 MiB prefix and clean DATA boot sector
matched. The signed installation and state survived, USB returned and
the owner confirmed D-pad navigation. This rehearsed restoration of
identical bytes. A subsequent reader change from e739931c to 7b7ddd64
passed the same checks on Card C, including D-pad navigation on B.
The on-device screens then installed c87e6cbd and 250f2996, each with
a verified Mac backup and complete prefix readback. The signed return
from the [limit fixture](OFFLINE_UPDATE.md#diagnostic-limit-image)
restored packs1 on 250f2996. The reader matched that exact capture,
the signed original OS and the saved game, auto-state, Favorites,
recent entry, save profile and charge policy. It restored the original
1 MiB area on Card C. The complete 16 MiB prefix and clean DATA boot
sector matched byte for byte. B then booted packs1 on e739931c.

The first attempt at held recovery went to the menu. On B a live
D-pad check and shoulder probe distinguished Linux events 310 + 311
from 312 + 313. Only the latter made the installed `bird-card-keys`
helper succeed. Holding that pair through an orderly reboot produced
the blue screen and a whole-card USB export. The Mac reverified the
signed OS and user files and ejected the whole disk. B automatically
rebooted to the original release with matching prefix, evdev ownership
and a clean FAT short-name check. A then started from full power-off
with Card C and the confirmed shoulder pair. It entered blue-screen recovery, exported Card C with
the original signed installation and user data intact, and rebooted
after whole-disk eject. These checks do not cover power loss during
a write.

Never reuse a disk number. Verify the live
CID on the handheld, separately identify the reader and spare, compare
the entire expected prefix, unmount both volumes, and follow the
[U-Boot procedure](../kernel/uboot-fast/README.md). Check every byte
outside the intended image, the selected OS and owner data both ways.
Only consider maintenance for a serious boot or hardware defect or a
repeatable gain unavailable through an ordinary update. Explain the
risk of an unbootable card and the reader recovery requirement first.

### Card C transfer and return to matching installations

The restored card ran packs1 on the following route. These are single
samples in ms. The first A sample is the automatic reboot after cold
USB recovery. The remaining samples are ordinary starts. Offset is
the ARM counter minus Linux time. The other columns start at Linux.
None measures a physical button press.

| Board | Offset | Input | Usable | Storage | App |
|---|---:|---:|---:|---:|---:|
| B after reader | 1860.47 | 205 | 206 | 650 | 5580 |
| A after USB eject | 1834.25 | 199 | 201 | 646 | 5560 |
| C | 1842.95 | 205 | 206 | 660 | 5560 |
| A | 1849.17 | 205 | 207 | 652 | 5580 |
| B | 1858.29 | 200 | 202 | 647 | 5440 |
| C | 1810.37 | 204 | 206 | 646 | 5560 |

The board identity was verified separately from Card C on every
visit. All reported the same controller geometry, Linux RAM, panel,
input devices, codec and SDIO ID. The RAM record test used the live
chip identity in memory only. The card kept its exact prefix, OS
files, game, auto-state, Favorites, recent entry, save profile and
charge policy. The first return to C required a USB reconnection.
The comparisons establish no cross-unit calibration reuse.

These records are from the old stock-root release. The installed builds are in the
[device references](SOURCE_SYSTEM_HANDOFF.md#device-references).

Finally all three original pairs answered on their own USB slots.
Each matched its saved 16 MiB prefix, kernel, DTB, overlay and manifest.
All three passed the FAT short-name check, had working launcher input
descriptors, Wi-Fi down and the 70% charge policy active. A and B
retained full, C retained packs1. The charge policy runs under birdOS.
Battery levels above the threshold were observed following time away
from the running OS. Unplug powered-off units to avoid charging them.
