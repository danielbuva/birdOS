# Fixed-device kernel trim (L1a)

U-Boot reads the LZ4 kernel from the card at about 21.8 MB/s, so every
megabyte of compressed kernel costs about 46 ms before Linux starts. The
generic ROCKNIX config builds in drivers for dozens of other boards. This
directory trims it to what the RG34XX-SP has and birdOS uses.

## Results (cloud cross-build, LZ4 -9 like the release)

| Candidate | Image | LZ4 frame | vs today | Est. load saved |
|---|---:|---:|---:|---:|
| Accepted fixed-XOR kernel | 30,926,856 | 17,564,725 | | |
| Tier 1 + pruned, uncompressed embedded initramfs, USB host built in | 22,374,408 | 11,807,261 | −5.76 MB (−32.8%) | ~264 ms, plus no gunzip |
| Same, USB host as modules | 21,573,640 | 11,359,848 | −6.20 MB (−35.3%) | ~285 ms, plus no gunzip |
| Tier 2 (tier 1 + no USB host, no Bluetooth; gzip initramfs) | 18,690,056 | 11,220,513 | −6.34 MB (−36.1%) | ~291 ms |

The first row is the cloud rebuild of the accepted config: same Image byte
count as the Mac build (30,926,856), not byte-identical (Ubuntu vs Debian
toolchain packaging). Its LZ4 frame is within 744 bytes of the accepted
17,563,981. "Load saved" is bytes ÷ 21.8 MB/s, an estimate until the device
measures it.

Along the way: plain tier 1 with the stock gzip initramfs and Wi-Fi built in
was 12.52 MB; storing the pruned initramfs uncompressed costs about 80 KB of
LZ4 but removes the boot-time gunzip of 2.4 MB (95–159 ms in the muOS-era
measurement, not yet measured on the source kernel); moving Wi-Fi to modules
saved another 0.79 MB; dropping relocation saved 18 KB and the boot-time
relocation pass; moving USB host to modules saved another 0.45 MB.

Tier 1 keeps USB host and Bluetooth. The [local Tier 1 builds](#building)
use fixed UART types, the lean embedded archive, batched exFAT
directory reads and early panel orientation.

## What each piece removes

- [`bird-trim-tier1.config`](bird-trim-tier1.config), no feature loss for
  birdOS. Other Allwinner SoCs' clocks and pin controllers, server ARM IP
  (SCMI, SMMU, CCI/CCN/CMN, OP-TEE, CryptoCell), KVM, NUMA, hibernation,
  kexec, PCI, MTD/NAND, Type-C, PS/2, Ethernet, cameras/TV/radio, staging,
  Btrfs/F2FS/NFS/NTFS/UDF/ISO9660/9P, MD/DM, router-grade networking,
  panel-simple, DSA/PTP, `KALLSYMS_ALL`, debugfs and KASLR. `NR_CPUS` goes
  from 256 to 4. Removing Btrfs also removes RAID6 and XOR from the kernel,
  so the boot-time work that FIXED_XOR and SKIP_RAID6_BENCHMARK shortened is
  gone entirely. KASLR and relocation are off. The zstd compressor (zram
  only, which birdOS leaves off) becomes a module. Wi-Fi (cfg80211, mac80211,
  rtw88 8821cs) becomes modules and the Wi-Fi/Bluetooth firmware leaves the
  Image, so a card without the Wi-Fi pack never loads the driver
  (configurator device contract). The firmware must then be in /lib/firmware.
  USB host (EHCI/OHCI, usb-storage/UAS, SCSI disk, usbhid, USB audio, usbmon)
  becomes modules for a configurator "USB host" pack, so a card without the
  pack never probes the host controllers at boot. With the pack, udev loads
  them from the DTB's `ehci0`/`ohci0` nodes. The pack is the 16 modules in
  `usb-host-pack-modules.txt` (about 1.5 MB on disk, nothing in RAM until a
  device needs them). What stays built in, and why: USB core and MUSB
  dual-role (about 200 KB of code, roughly 0.1 MB of LZ4 or 4–5 ms of load).
  MUSB's dual-role mode needs USB core built in, and the USB-C gadget (NCM for
  SSH over USB, mass storage for card mode) has to work before any module can
  load. Making them modules would mean gadget-only MUSB, which drops OTG host
  for everyone, pack or not (that is what tier 2 does). HID core also stays
  for Bluetooth pads.
- [`bird-trim-tier2.config`](bird-trim-tier2.config), user-visible, now only
  a size reference: USB-C host mode (external pads, drives, USB audio through an
  OTG adapter), Bluetooth and its firmware, and the ALSA MIDI sequencer.
  USB-C device mode (NCM networking, mass storage, charging) stays.
- [`prune-embedded-initramfs.py`](prune-embedded-initramfs.py) drops the
  six `.bdf` console fonts (setfont reads `.psfu`), avfsd + libfuse (ROCKNIX
  tar-update path) and rocknix-splash (Bird's init stubs `load_splash`). Kept
  entries are copied byte for byte, so the output SHA-256 is fixed:
  `49d3e90b…d6101925`, 7,474,688 → 5,459,456 bytes.
- [`make-lean-initramfs.py`](make-lean-initramfs.py) removes eight further
  entries from the exact pruned archive before the kernel links it. The
  optional FAT-only variant removes four additional ext repair entries.
  The [Zstandard build](#compressed-embedded-archive) retains early ext repair.

Kept on purpose: display (sun4i DRM, DE33, panel-mipi, PWM backlight),
**HDMI** (see below), input (built-in joypad, gpio-keys, evdev, uinput),
audio codec, USB-C gadget, AXP717
power/battery, RTC, thermal, watchdog, cpufreq, suspend, Panfrost, ext4,
vfat, exFAT, squashfs, overlayfs, FUSE, loop, IPv4/IPv6, netfilter, BPF,
cgroups, COMPAT (32-bit userspace), IKCONFIG and KALLSYMS.

HDMI cannot be dropped or made a module by config alone: the sun4i DRM
driver binds every enabled node of the display graph as one component group,
and the stock DTB enables the HDMI encoder. Without `DRM_SUN8I_DW_HDMI`, or
with it as a module that loads late, the internal panel would stay blank or
wait. The driver does skip disabled nodes, so
[`make-hdmi-off-dtb.py`](make-hdmi-off-dtb.py) derives an HDMI-off DTB
(`e6458c1f…`, pure Python, pinned both ways) that disables the HDMI encoder,
PHY, TV TCON, connector and HDMI sound card; the panel then binds alone. The
muOS-era kernel spent about 9 ms on HDMI/CEC init plus a few ms registering the
HDMI sound card, and dani counts 10 ms as worth it, so **HDMI-off is the release
default**: `build-stock-root-compat.sh` installs the HDMI-off DTB unless
`BIRD_HDMI=on` (`./build-and-deploy.sh --release --hdmi`). Because the next
build's source is the active release, the builder accepts either DTB there and
`--restore` rebuilds the exact shipping DTB when HDMI goes back on. The
manifest's `dtb.img` input record describes the card's DTB (provider suffix
`+bird-hdmi-off-v1`). HDMI-off cannot shrink the kernel while the HDMI-on DTB
needs the drivers built in. The saving is still unmeasured on the device.

Not trimmed yet, for later rounds: BPF (systemd uses it for device cgroups),
netfilter, `LOG_BUF_SHIFT`, IPv6. Each is worth less than 1% of the frame or
needs a userspace check first.

## Building

Use fresh outputs for the two Tier 1 builds. The source builder clears
each output's `build/` directory. Keep earlier builds available until
the comparison and physical gates pass. Use zstd 1.5.7 and lz4 1.10.0.
For the SD control set `variant=slab` and `defer_sd=0`. Keep
`defer_sd=0` for all earlier builds.
For the allocator control set `variant=zstd` and `omit_slab=0`. Keep
`omit_slab=0` for earlier builds.
For the raw archive control set `variant=panel` and `encoding=none`.
Keep `encoding=none` for all earlier builds. To reproduce the panel
control use `variant=plug` and `panel=0`. Keep `panel=0` and set `plug=0` for
earlier builds. Use `variant=lean` for the directory read control,
`variant=uart` and `lean=0` for the earlier UART control, or `variant=fat`
and `lean=fat` for the FAT-only experiment.

```sh
set -eu
variant=prescan
defer_sd=1
omit_slab=1
encoding=zstd
lean=1
plug=1
panel=1
base="$PWD/kernel/work/rocknix-source-trim1-$variant"
for suffix in a b; do
    out="$base-$suffix"
    mkdir "$out"
    FIXED_DW_UART=1 FIXED_XOR=1 DEFER_WIFI_PRESCAN_POWERUP=1 SKIP_RAID6_BENCHMARK=1 \
    IRQ_GPIO_BUTTONS=1 FIXED_GPIO_FASTPATH=1 CHANGED_INPUT_SYNC=1 \
    SINGLE_INPUT_SYNC=1 SINGLE_GPIO_READ=1 BUILTIN_JOYPAD=1 \
    TRIM_TIER=1 PRUNE_EMBEDDED_INITRAMFS=1 EMBEDDED_INITRAMFS_COMPRESSION="$encoding" \
    LEAN_EMBEDDED_INITRAMFS="$lean" EXFAT_DIR_PLUG="$plug" \
    EARLY_PANEL_ORIENTATION="$panel" OMIT_SLAB_SYSFS="$omit_slab" \
    DEFER_SD_PRESCAN_POWERUP="$defer_sd" \
    SHIPPING_KERNEL="$PWD/kernel/work/rocknix-source-reference/shipping-KERNEL" \
    OUTPUT="$out" sh kernel/rocknix/build-source-reference.sh
    lz4 -9 -T1 "$out/build/Image" "$out/build/KERNEL.lz4"
    lz4 -dc "$out/build/KERNEL.lz4" | cmp - "$out/build/Image"
done
for f in Image KERNEL.lz4 modules.tar.xz rocknix-singleadc-joypad.ko \
    sun50i-h700-anbernic-rg34xx-sp.dtb parity.tsv; do
    cmp "$base-a/build/$f" "$base-b/build/$f"
done
./run-host-tests.sh source-kernel-system fixed-xor uboot-dram-cache
```

Reuse the pinned 128 KiB SYSTEM if the modules, joypad and SYSTEM
hashes match its authority. For a fresh repack, use 128 KiB blocks.
The reference images use 1 MiB blocks for compression density. Smaller
blocks reduce the data decompressed for scattered reads during service
startup and the first game launch. Both use zstd level 19.

From the repository root, use the matching input image and
[Tier 1 authority](../source-kernel-trim1-lz4.tsv). The pinned base uses
the prune policy at `b8ed8b4`. New builds of the current policy also drop
four unused hardware database tables. Keep these two images separate.

```sh
trim1_value() {
    awk -F '\t' -v key="$1" '$1 == key { print $2 }' kernel/rocknix/source-kernel-trim1-lz4.tsv
}
SYSTEM_SOURCE="$PWD/kernel/work/rocknix-pruned-system-c697bc5e4cae/SYSTEM" \
SOURCE_BUILD="$PWD/kernel/work/rocknix-source-trim1-prescan-a/build" \
SYSTEM_BYTES=387805184 SYSTEM_BLOCK_BYTES="$(trim1_value system-block-bytes)" \
SYSTEM_SHA="$(trim1_value system-base-sha256)" \
MODULES_SHA="$(trim1_value modules-archive-sha256)" \
JOYPAD_SHA="$(trim1_value joypad-module-sha256)" \
sh kernel/rocknix/build-source-kernel-system.sh \
    --build "$PWD/kernel/work/rocknix-source-trim1-uart-system-128k"
./run-host-tests.sh source-kernel-system fixed-xor-provider
```

The repacker independently builds two copies, verifies their block size
and extracted inventories, then compares the images byte for byte.
Changing the layout requires a canonical release and fresh SYSTEM and
authority pins. It leaves the kernel, DTB and boot prefix untouched.

For the hardware database trial, run `build-pruned-system.sh` with output
`kernel/work/rocknix-pruned-system-1dcb5ce5c112` (absolute path). Use its
`SYSTEM`, 387870720 bytes and `output-system-sha256` from its `parity.tsv`
in the command above. Write to `rocknix-source-trim1-lean-system-128k`.
The two kernels have identical module and joypad hashes. The trial
SYSTEM is 414871552 bytes, SHA-256
`5a9a8c8f47bbfe3ac768a61352311c8577aedc1736ee12bcae9a73236f79ef90`.

Add `SYSTEM_PREBUILT_HWDB=1` to compile the vendor hwdb into the image
with the image's own compiler. The verifier then requires exactly that
one added file. It needs a new SYSTEM pin, so it is off by default.

With `TRIM_TIER` set, the config-drift gate compares the result with
[`expected/tier<N>-<gzip|none>.config`](expected/) instead of the shipping
config, so every trimmed symbol stays pinned. Those files were produced in
the cloud and normalized to the Mac container's toolchain strings; the same
normalization applied to the accepted config reproduces the Mac
`built.config` exactly. The RAID6 gate flips to "Btrfs and RAID6 are absent",
and the embedded-initramfs gate looks for the raw archive when it is
uncompressed. `parity.tsv` records the tier, the expected-config hash, the
pruning and the compression.

## Directory reads on BIRD-DATA

Linux 7.0.11 issues read-ahead for up to 128 KiB on a cold directory
lookup. On this card each 512-byte sector became a separate request.
The [directory patch](exfat-dir-plug.patch) uses the same block layer
batching as the exFAT bitmap reader. It changes submission timing only.
The filesystem still selects the sectors from the mounted volume and
waits for the requested data. There is no per-card offset table.

The source builder checks the exact driver input before applying the
patch. Both builds produced the same 20,523,016-byte Image and
10,924,579-byte LZ4 frame. Configuration, modules, DTB and joypad
are byte-identical to the lean control. The release keeps the same SYSTEM.

Run the paired test on a host with QEMU and both local builds.

```sh
python3 -I kernel/rocknix/trim/test-exfat-readahead.py \
    kernel/work/rocknix-source-trim1-lean-a/build/Image \
    kernel/work/rocknix-source-trim1-plug-a/build/Image
```

Each guest writes a disposable volume, detaches it, mounts it read-only
and measures cold lookups of the SYSTEM, storage and library paths.
The test reads back file contents through the original and bound paths.
With 4, 32, 128 and 256 KiB clusters, 56, 448, 1,792 and 1,792 loop
reads fell to 7, 7, 14 and 14. Sector totals stayed identical. These are
request counts on a merge-capable loop queue. Use the [device timings](../../../docs/history/ROADMAP_2026-12.md#1213-current-latency-priorities)
for latency.

## Panel orientation before registration

ROCKNIX's MIPI driver provides the panel orientation through its callback.
It also sets the property when enumerating modes for drivers that did
not query it during setup. The sun4i RGB driver took this late path,
creating and attaching an immutable property after DRM registration.
Both operations triggered warnings during framebuffer setup.

The [connector change](sun4i-panel-orientation.patch) queries that same
callback after connector initialization and before attaching the encoder.
The late call returns immediately on an already configured connector.
No orientation, timing or refresh rate is forced. For a hardware comparison,
check both DRM warnings in `dmesg`, the interval from DRM initialization
to fb0, `modetest -M sun4i-drm -c`, the framebuffer hash on a matching
menu and the usual boot milestones. QEMU lacks the handheld's display.

## U-Boot

No U-Boot change is needed to boot a smaller kernel:

- The accepted Bird U-Boot passes `kernel_comp_size` as the LZ4 input bound.
  LZ4 stops at the frame's end mark, and the fixed-XOR work already proved on
  the host (ASan/UBSan decoder test) that a frame smaller than the bound
  decodes to the identical Image without reading trailing bytes. Load time
  follows the file size, not the bound.
- The screened [one-copy bootloader](../../uboot-fast/README.md) with
  cache-enabled SPL keeps the fixed-XOR bound of 17,563,981 bytes. The
  earlier combined 63.5 MB experiment failed to boot and is excluded.

`verify-boot-prefix.py` checks the exact Tier 1 LZ4 kernel and 16 MiB
prefix captured before card mode. It accepts the pinned fixed-XOR prefix
or the screened one-copy build with cache-enabled SPL. For the latter it
checks the eGON checksum, exact record offset, format, geometry, check
and balance words. Only in memory, it substitutes the empty 40-byte record
to compare the whole prefix against its reference digest. The updater
also checks the original, unmodified digest. SPL still checks the chip
identity and trains memory on each boot. No unit's geometry is built in.

## Device handoff

Use `./build-and-deploy.sh --release --device --trim1-kernel` with USB SSH
available. The canonical release includes the matching modules and SYSTEM.
Keep HDMI off for the panel build. Use `--hdmi` for the separate HDMI
build. Do not swap kernels, DTBs or modules inside a verified release.
Repair through the canonical workflow if verification fails.

Check USB network and card mode, controls, games, audio, brightness,
suspend and lid, charging, shutdown, Wi-Fi, Bluetooth and USB host.
Compare at least 20 boots per build using `bird-bench.py boot -n 20`.
See [Stage 12](../../../docs/history/ROADMAP_2026-12.md#stage-12--fastest-os-program-defined-2026-12-11)
for the launch and return matrix, prior screening and physical gate.

## Boot initcall profile (2026-12-11)

`bird-initcall-profile.py` on the untrimmed v6.23 kernel: synchronous
initcalls total 379 ms. Tier 1 already removes several of the slow ones
(`nbd_init` 23.6 ms, `kvm_arm_init` 8.6 ms, `clk_debug_init` 8.2 ms via
DEBUG_FS, btrfs 1.3 ms) and moves the USB host controller (its 55.7 ms probe
was the last thing `/init` waited for) to a module. Tier 1 now also moves the
jitter entropy RNG and the default DRBG to modules: `jent_mod_init` was the
slowest initcall at 69 ms and was built in only through ECDH and echainiv.
The consolidated Tier 1 build boots with these drivers as modules, the
fixed UART type and two preallocated loops. The combined device result is
in historical roadmap §12.9.

The UART cost is found: the H700's DesignWare UARTs have no Component
Parameter Register, so the port type is not fixed and serial8250 autoconfig
runs `size_fifo()`, which busy-waits `mdelay(20)` per port to tell a 16550A
from a U6_16550A. The device reports "is a 16550A" for both ports with
about 20.4 ms of silence before each line. `FIXED_DW_UART=1`
(build-source-reference.sh, `transform-dw-uart-fixed-type.py`) states that
result (16550A, 16-byte FIFO and TX load, FIFO caps, DMA still off) and skips
autoconfig. The measured combined Tier 1 improvement includes this change.

`BLK_DEV_LOOP_MIN_COUNT` drops from 8 to 2 in tier 1: the boot uses exactly
loop0 (SYSTEM) and loop1 (storage), `/dev/loop-control` exists and BusyBox
1.36.1 allocates further loops through it on demand.

## SD-only boot slot experiment

The RG34XX-SP uses an SD memory card in TF1. Linux normally tries SDIO
before SD and can fall through to MMC on failure. Build an isolated DTB
candidate from either pinned display tree with a fresh output path.

```sh
python3 kernel/rocknix/trim/make-sd-only-dtb.py INPUT.dtb OUTPUT.dtb
```

Only `/soc/mmc@4020000` gains `no-sdio` and `no-mmc`. The Wi-Fi SDIO
controller and second slot keep their original properties. This is a
fixed slot policy for any supported SD card. Card presence, power-up,
readiness, identity and speed negotiation remain live. A saved card
profile cannot establish readiness after a power cycle or a card swap.

Host experiment only. The two output hashes match independent `fdtput`
outputs. Neither is an authorized release DTB. Do not replace files in a
verified release. See historical roadmap §12.10 for the physical gate.

## Smaller embedded initramfs

ROCKNIX ships shared libraries for its full early userspace and fonts for
several screen sizes. Tier 1 already removed the graphical splash. No
remaining embedded ELF needs libm, libpthread or librt, and the Bird
overlay executables are static. The four branches of `set_consolefont`
select 5×8, 6×12, 8×16 or 12×24. The lean build removes the three unused
libraries and their aliases plus the 16×32 and 32×64 fonts. It keeps all
filesystem checks, recovery tools, loader, libc and resolver files.

`LEAN_EMBEDDED_INITRAMFS=1` requires Tier 1 with pruning enabled and
Kbuild compression disabled. The builder verifies the original, pruned and
compact archives, checks that the linked kernel embeds the compact
archive exactly once and records `lean-v1` in `parity.tsv`. The helper
also supports offline comparisons using a padded Image. Keep that
mode outside the release path.

The CPIO shrank from 5,459,456 to 4,563,968 bytes. An independent archive
reader listed all 50 retained entries. All 11 embedded ELF files can
resolve their declared libraries from the remaining files. The three
executables originally in the early Bird overlay and the subsequent FIFO
helper are static. The two clean local
builds produced matching 20,588,552-byte Images and 10,924,656-byte LZ4
frames. This removes 412,102 bytes of SD reads from the previous Tier 1
kernel without changing its DTB, configuration or modules. The optional
QEMU check boots the actual embedded shell, blkid and e2fsck with a
small overlay. With the extracted SYSTEM present it also runs the
storage hook's BusyBox wrapper under the embedded dynamic loader.

The original trim checked embedded executables only. On `041322`, the
handheld mounted SYSTEM and the ext4 image and then failed during
storage policy setup. The watchdog powered it down after 30 seconds.
Before switch_root, even an absolute path into SYSTEM still uses the
initramfs loader. The exact SYSTEM BusyBox exited 127 in the lean
guest because it could not load `libm.so.6`. The hook now supplies
`/sysroot/usr/lib` only to that child. Keep both the library and the
larger BusyBox in SYSTEM. Release `081305` booted the same lean kernel
on the handheld with the repaired hook. Three warm boots reached
storage in 1786–1789 ms from Linux and all three published application
readiness. See [Stage 12.13](../../../docs/history/ROADMAP_2026-12.md#1213-current-latency-priorities).

### Compressed embedded archive

The raw archive avoided the original serial gzip cost but made U-Boot
read and decode all 4,563,968 bytes as part of the kernel. With
`EMBEDDED_INITRAMFS_COMPRESSION=zstd` the host runs `zstd -19 -T1`,
checks the pinned frame hash and verifies the entire decompressed
archive against the lean CPIO. Kbuild copies this frame verbatim.
The unchanged Tier 1 configuration already includes `CONFIG_RD_ZSTD`.
U-Boot still loads one independent-block LZ4 kernel. Linux detects the
inner frame and unpacks it asynchronously before the external gzip overlay.
The early shell, filesystem checkers and all their libraries remain intact.

| Bytes | Raw control | Zstandard |
| --- | ---: | ---: |
| Embedded archive | 4,563,968 | 1,654,840 |
| ARM64 Image | 20,523,016 | 17,639,432 |
| KERNEL on BIRD | 10,924,591 | 10,212,461 |

The linked direct LZ4 decoder used 482,732,640 → 382,286,592 QEMU guest
instructions. The inline variant used 60,886,208 → 48,419,024. Both
experiments verified every output byte before starting Linux. They omit
physical I/O and the installed bootloader's copy back to the entry address.
Use [bird-bench](../../../DEV_WORKFLOW.md) to check the pre-Linux offset,
external overlay start and gap to PID 1 alongside usable menu time.

### Allocator diagnostics

Linux normally publishes one directory or alias per allocator cache under
`/sys/kernel/slab` for inspection and tuning. The device had 315 entries
after boot. Its `slab_sysfs_init` ran on PID 1 just before deferred driver
probes and took 10.8 ms with profiling enabled. No birdOS component uses
that interface.

`OMIT_SLAB_SYSFS=1` selects Linux's existing no-sysfs stubs for cache
creation, aliasing and teardown together. Two counters used only by the
removed attributes are guarded with the same switch. General sysfs,
`/proc/slabinfo`, SLUB debugging and cache merging keep their Tier 1
configuration. Tools that require writable per-cache attributes need
the control build. The builder checks both source hashes before patching
and records the patch digest in `parity.tsv`. The guest test checks the
tree policy and reads real kmalloc records from procfs on both kernels.

Two clean builds matched. KERNEL shrank from 10,212,461 to 10,209,724
bytes. With the same release ID only KERNEL differed on the card. Both
[instrumented decoders](../../uboot-fast/README.md) produced the exact
Image and passed the guest boot check (382,108,960 direct and 48,396,608
inline guest instructions). The installed bootloader remains unchanged.

### SD host power-up

Linux normally powers a slot before registering its card-detect IRQ and
scheduling a scan. Both sunxi probes run asynchronously, but Linux waits
for them to finish before starting `/init`. The two voltage and clock
settling delays can outlast display and gamepad registration.

`DEFER_SD_PRESCAN_POWERUP=1` sets `MMC_CAP2_NO_PRESCAN_POWERUP` on
removable slots with a card-detect GPIO and no separate power sequencer.
On this board those are TF1 and TF2. The scan checks the GPIO and calls
`mmc_power_up` in `mmc_rescan_try_freq` before negotiating with a present
card. Empty slots retain their insertion IRQ. Card timing, retries,
identification, TF1 label verification and filesystem repair are unchanged.
The non-removable Wi-Fi controller keeps its own power sequence.

Compare the gamepad-to-`/init` interval and the usable menu milestone.
`sd_host` now marks an earlier point in the power sequence. Compare
`sd_partitions` on the Linux clock to detect any storage delay.

Two clean builds reproduced the 10,209,151-byte frame (573 bytes
smaller). Module ABI, modules, DTB, embedded archive and SYSTEM matched
the control. Both linked decoders produced the exact Image in QEMU
(382,165,520 direct and 48,399,728 inline guest instructions).
The [device comparison](../../../docs/history/ROADMAP_2026-12.md#1213-current-latency-priorities)
found a faster interactive menu and later storage readiness. Keep
the storage and physical checks open.

### FAT-only early repair candidate

The stock dispatcher supports ext partitions as boot targets. With
`boot=LABEL=BIRD disk=FILE=BIRD-STORAGE`, only the FAT boot partition
enters the early fsck list. Storage mounts from a file after SYSTEM.
`LEAN_EMBEDDED_INITRAMFS=fat` builds on the lean archive and leaves
`e2fsck` and its three ext aliases in SYSTEM alone. The pinned SYSTEM
inventory has the same 748,960-byte executable. The early recovery shell
loses ext repair before SYSTEM is available. Keep this experiment out of
release pins pending recovery and boot tests.

Two clean `lean-fat-v1` builds matched. The archive is 3,814,400 bytes,
the Image 19,867,656 and the LZ4 frame 10,523,610. That saves 401,046
compressed bytes over `lean-v1` and 813,148 over `034013`. Configuration,
DTB, modules and joypad match the pinned build.

### Packaged boot check

To exercise the packaged loader, supply the matching uncompressed Image
and the build directory containing `card/` and `deploy-manifest.tsv`.

```sh
python3 kernel/rocknix/trim/check-release-boot.py "$IMAGE" "$OUTPUT" \
    --system-root kernel/work/rocknix-system-exact-20260701
```

Linux unpacks the packaged gzip bytes followed by a separate test archive.
For a temporary comparison, add `--zstd` to recompress the same CPIO
with zstd level 19, verify a byte-for-byte round trip and boot it in the
guest. Nothing is written to the release. On the `e30d0f0` local builds,
the release overlay shrank from 597,015 to 530,697 bytes and profiling
from 613,343 to 543,794. Both formats passed with all three Tier 1
kernels. The release, dev tools and theme reader still use gzip. Check
the physical boot chain and decompression cost before changing formats.

The check runs the packaged init through launcher dispatch with the embedded
BusyBox in QEMU. It substitutes a panel, gamepad driver directory and
launcher to check the mounts, brightness, watchdog PID, startup FIFO and
launcher PID. The guest checks the four live filesystem types and options
in `/proc/mounts`, including the `/run` flags needed for systemd. Keep
explicit `rw` in the generated initramfs fstab. The pinned BusyBox passes
`defaults` to the kernel, which rejects it for devtmpfs, proc and sysfs.
The guest creates two disposable 128 MiB FAT volumes, seeds the second
with the package, runs the embedded FAT checker and verifies a read-only
FAT mount. For the fixed TF1 path it requires zero reads from the unrelated
volume. New packages also exercise an already visible partition, a
timeout and a delayed partition after an unrelated device event.

Once blkid confirms BIRD, the fixed path uses the dispatcher's exact
`fsck.vfat -p -a` command only with the five expected early mounts
(rootfs, devtmpfs, proc, sysfs and tmpfs). Any other layout keeps
`fsck -T -M` and its mounted-device check. The retry loop, repair policy
and error log are shared. On the guest fixture, the disk check read
6,352 sectors through the dispatcher and 4,256 directly in each of three
pairs. The guest checks the direct path's I/O against the two FAT tables
in this fixture. No physical card geometry is baked into the check.

After checking all three release binds the guest changes one byte and
requires the loader to unwind and
name the damaged file. New overlays also exercise on-demand recovery
progress and cursor helpers.

Include `--system-root` for release validation. The guest runs first setup
using the extracted SYSTEM BusyBox, libc and libm, catching the `041322`
failure that passed the loader-only check. It checks that the library path
stays out of PID 1. For releases with `bird-policy-check` the guest verifies
both policies, tests symlink rejection and removes the guest's SYSTEM
BusyBox before repeating the configured path through swap setup. It uses
temporary files and stubs the image mounts and library binds.

The exFAT mount and its image files are simulated. The check stops before
switch_root and cannot verify display output, input, card activation,
device timing or USB.
