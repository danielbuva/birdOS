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

**The rule (dani, 2026-12-22).** Hardware discovery happens once, during
initial setup. After that its answer is fixed, so no start and no launch
spends time on a check. Hardware that is the same on every RG34XX-SP is
hardcoded and never checked.

| Kind | Examples | What we do |
| --- | --- | --- |
| Same on every unit | Input names, H700 controller addresses, screen size, paths, clocks, sysfs names | Write it into the [device contract](../launcher/bird-device-contract.h) or the source. No search, no fallback for another device |
| Differs between units | Panel version, CPU speed bin | Find out once in setup, store the answer on the card, read nothing afterwards |
| Comes and goes | SD cards, USB, Bluetooth, headphones, a TV | Not discovery. Keep watching events. SD power-up, card detect, negotiation, capacity, label checks and repair stay live |

* **RAM is the exception for now.** The loader is
  [`fe50103b`](../kernel/uboot-fast/README.md). It detects RAM type and
  geometry and calibrates reads at every start, so a replacement unit needs
  no record. Nothing about RAM is stored on a card. dani decided this earlier,
  and a wrong stored answer means no start at all. The
  [loader review](BOOT_CONTRACT.md#pre-release-architecture-pass-deferred)
  decides whether geometry moves to setup. Electrical timing never does.
  Written since, in no loader: [the size as a fixed fact, checked at every start](LPDDR3.md#trained-once).
* **A card moved to another handheld** carries the first one's answers. Setup
  must be able to run again without costing a normal start anything. [The
  proposal](UNIT_SETUP.md#a-card-moved-to-another-handheld) uses the L2 and R2 start.

An outside hardware probe, and what a port to other H700 handhelds could take
from it: [NachOS Probe](NACHOS_PROBE.md).

### Which panel (source and host only)

Two panels exist: the original (NV3052C, 60 and 120 Hz) and a revised one
(60 Hz only). [A, B and C](BASELINE.md#panels) all have the original. Each needs its
own start-up commands, which the display tree selects. So setup picks a tree,
and a start just uses it.

* [bird-panel](../launcher/bird-panel.c) runs in setup only. It reads the
  panel's ID, and only if that is not the original's it reads pin PE6. Both
  must say "revised" before it answers revised. If it can't tell, the original
  stays and setup asks again at the next start.
* [h700-panel-id.patch](../tools/system/h700-panel-id.patch) removes the two
  ID reads the panel driver made at every start. The ID is now a file that
  only setup opens: `/sys/bus/spi/devices/spi0.0/panel_id`.
* [kernel.sh](../tools/system/kernel.sh) builds a display tree for each panel.

Still to do, by the birdOS project: run bird-panel after `grow` in
[bird-card-mode.sh](../kernel/rocknix/stock-root/bird-card-mode.sh), sign both
trees, let the selector name either (as already decided for
[HDMI](OPTIONAL_HARDWARE.md), so panel and HDMI make four trees), and have the
updater and rescue tool keep the card's choice. The design is in
[UNIT_SETUP](UNIT_SETUP.md). Unknown: the ID a revised panel
gives, and that PE6 means what the vendor's loader takes it to mean.

### CPU boost step (source only)

Some H700 speed grades have no 1512 MHz step (0, 2 and 4), and Linux refuses the
switch for it. The first start with no answer asks Linux's list of boost steps,
after a game can already run, and stores `boost yes` or `boost no` in
`Bird/state/unit.txt` on BIRD-DATA. [bird-ready](../tools/system/bird-ready.c) does it.

| Case | What happens |
| --- | --- |
| New card, or a card updated from a build without the answer | Asked once at the end of that start |
| Later starts, 1512 MHz setting off (default) | Nothing is written to the switch: Linux starts with it off |
| Later starts, setting on | `boost yes` switches it on, `boost no` skips it |
| Card moved to a chip without the step | Default: nothing. Setting on: one refusal, the list is asked, `boost no` is stored |
| Card moved from a chip without the step to one with it | Runs at the normal 1416 MHz. The 1512 MHz setting does nothing until `unit.txt` is deleted |
| Chip has the step and still refuses | A real fault: the start-up scripts run, as before |

Host tests cover each row. Linux 7.0.11 in the emulator, with and without the step,
showed the refusal, the list, and that the switch starts off. The new program itself has
not run on a handheld. Panel and TV answers would join the same file
([proposal](UNIT_SETUP.md)); bird-ready must then accept their lines.

### Checks that still break the rule (source, 2026-12-22)

| Check | When | Fix |
| --- | --- | --- |
| [bird-perf.h](../tools/system/bird-perf.h) works out the CPU speed bin from the offered steps | Every launch in saver mode | Store the step in setup |
| [bird-deep.h](../tools/system/bird-deep.h) searches for the clock that can wake us | Every deep sleep, off by default | Fixed path |
| [bird-standby.c](../tools/system/bird-standby.c) reads every input's name, and the built-in pad's name and IDs, before it takes the buttons | Lid closed | Left: it decides which inputs can still wake the unit. Use the fixed numbers, with a lid trial of its own |
| The early `/init` ([builder](../kernel/rocknix/build-stock-root-early-initramfs.sh)) reads the volume keys' name before it samples them | Every start | Left: it is the way into recovery. Drop the name with the next `/init` change |
| [bird-rescue.c](../launcher/bird-rescue.c), [handheld.py](../kernel/rocknix/provision/handheld.py) and [import_screen.py](../kernel/rocknix/provision/import_screen.py) search for the built-in pad | Opening rescue, Tools > Update or Import saves | Left: no game or menu start runs them, and the guest tests give them a pad on another number. Open `BIRD_DEVICE_INPUT_NODE` |

Not breaking it: the 500 ms limit on the backlight in `bird-early.sh` waits for a
driver to finish, and the crash report reads the model and RAM size only after
a crash. The input tester still checks what each device says it is, because
that is its job.

The kernel gives the built-in inputs their numbers before `/init` runs, and
[check-boot-order.py](../tools/cloud/check-boot-order.py) holds each kernel to
[dev-table.txt](../tools/system/dev-table.txt): power key 0, headphone jack 1,
volume keys 2, lid 3, gamepad 4. Anything plugged in or paired comes later and
gets a higher number. So the menus, [button service](../kernel/rocknix/stock-root/bird-fixed-controls.c),
[video controls](../kernel/rocknix/stock-root/bird-mpv-controls.c), L2 and R2
check and the Tools screens open the fixed node and ask it nothing. If the node
is not there yet, the menus and both services wait for that one node only.

### Other unit data

* An SPL write can tear the only boot sector even with an unchanged
  eGON sum. Keep it out of normal updates. Require a verified reader
  restore and offline backup under the [bootloader procedure](../kernel/uboot-fast/README.md).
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
   Layout A keeps DATA on p2. The retired vendor layout used p6.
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

## Live RAM detection on the three spares

An earlier design cached the RAM geometry inside the first stage. A torn
write there can invalidate the only loader, so nothing is cached and every
start detects RAM live. In the pinned H700 source, board_init_f
runs sunxi_board_init and sunxi_dram_init before the relocated SPL
stack, and the SPL's card driver relies on BSS in DRAM. A separate record
could not be read earlier without a new SRAM-only reader.

A, B and C all reported 10 columns, 15 rows, two ranks and full width.
The controller and boot memory bank agreed on 2 GiB, Linux exposed
2,038,780 KiB, and each passed one 32 MiB memtester pass. The panel,
input names, H616 audio and SDIO device 0xc821 matched. Never force a smaller geometry to simulate another model.

The Mac reader restored the spare C's exact 1 MiB backup at byte 8192.
After unmount, the MBR, entire 16 MiB prefix and clean DATA boot sector
matched. The signed installation and state survived, USB returned and
the owner confirmed D-pad navigation. This rehearsed restoration of
identical bytes. A subsequent reader change from e739931c to 7b7ddd64
passed the same checks on Card C, including D-pad navigation on B.
The on-device screens then installed c87e6cbd and 250f2996, each with
a verified Mac backup and complete prefix readback. The signed return
from a maximum-size kernel test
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
