# Fixed-device kernel trim (Stage 12, L1a)

U-Boot reads the LZ4 kernel from the card at about 21.8 MB/s, so every
megabyte of compressed kernel costs about 46 ms before Linux starts. The
generic ROCKNIX config builds in drivers for dozens of other boards. This
directory trims it to what the RG34XX-SP has and birdOS uses.

## Results (cloud cross-build, LZ4 -9 like the release)

| Candidate | Image | LZ4 frame | vs today | Est. load saved |
|---|---:|---:|---:|---:|
| Accepted fixed-XOR kernel | 30,926,856 | 17,564,725 | | |
| Tier 1 + pruned, uncompressed embedded initramfs, USB host built in | 22,374,408 | 11,807,261 | −5.76 MB (−32.8%) | ~264 ms, plus no gunzip |
| **Same, USB host as modules (current tier 1)** | 21,573,640 | 11,359,848 | −6.20 MB (−35.3%) | ~285 ms, plus no gunzip |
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

**Recommended first device candidate: tier 1 + pruned, uncompressed
initramfs** (the bold row, `KERNEL-trim1-usbmod.lz4`). It is within 0.14 MB of
tier 2 without dropping any feature: tier 2's remaining lead is mostly the USB
core and MUSB host code that stay built in (below) and the other boards'
panel firmware.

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
- `EMBEDDED_INITRAMFS_COMPRESSION=none` stores that archive raw in the Image.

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

The optional canonical Tier 1 build uses the pruned, uncompressed embedded
initramfs and fixed 16550A UARTs. Run the kernel build twice with separate
`OUTPUT` directories ending in `-a` and `-b` and compare `Image`,
`modules.tar.xz`, `rocknix-singleadc-joypad.ko`, the DTB and `parity.tsv`.

```sh
FIXED_DW_UART=1 FIXED_XOR=1 DEFER_WIFI_PRESCAN_POWERUP=1 SKIP_RAID6_BENCHMARK=1 \
IRQ_GPIO_BUTTONS=1 FIXED_GPIO_FASTPATH=1 CHANGED_INPUT_SYNC=1 \
SINGLE_INPUT_SYNC=1 SINGLE_GPIO_READ=1 BUILTIN_JOYPAD=1 \
TRIM_TIER=1 PRUNE_EMBEDDED_INITRAMFS=1 EMBEDDED_INITRAMFS_COMPRESSION=none \
SHIPPING_KERNEL="$PWD/kernel/work/rocknix-source-reference/shipping-KERNEL" \
OUTPUT="$PWD/kernel/work/rocknix-source-trim1-uart-a" \
sh kernel/rocknix/build-source-reference.sh
```

Compress the verified `Image` with `lz4 -9 -T1` to `KERNEL.lz4` in its
`build` directory. Repack the pinned pruned SYSTEM using
`build-source-kernel-system.sh --build "$PWD/kernel/work/rocknix-source-trim1-uart-system"`.
Pass the Tier 1 `build` directory as `SOURCE_BUILD` and the verified pruned
image as `SYSTEM_SOURCE`. The input size is 387805184 bytes. The `SYSTEM_SHA`,
`MODULES_SHA` and `JOYPAD_SHA` environment variables take the matching
`system-base-sha256`, `modules-archive-sha256` and `joypad-module-sha256`
values in [the Tier 1 authority](../source-kernel-trim1-lz4.tsv).
The SYSTEM repacker independently builds and verifies both copies.

With `TRIM_TIER` set, the config-drift gate compares the result with
[`expected/tier<N>-<gzip|none>.config`](expected/) instead of the shipping
config, so every trimmed symbol stays pinned. Those files were produced in
the cloud and normalized to the Mac container's toolchain strings; the same
normalization applied to the accepted config reproduces the Mac
`built.config` exactly. The RAID6 gate flips to "Btrfs and RAID6 are absent",
and the embedded-initramfs gate looks for the raw archive when it is
uncompressed. `parity.tsv` records the tier, the expected-config hash, the
pruning and the compression.

## U-Boot

No U-Boot change is needed to boot a smaller kernel:

- The accepted Bird U-Boot passes `kernel_comp_size` as the LZ4 input bound.
  LZ4 stops at the frame's end mark, and the fixed-XOR work already proved on
  the host (ASan/UBSan decoder test) that a frame smaller than the bound
  decodes to the identical Image without reading trailing bytes. Load time
  follows the file size, not the bound.
- The new fast U-Boot (`kernel/uboot-fast`) fixes the bound at 0x3f80000
  (63.5 MB), so kernels no longer need a paired U-Boot at all.

The optional canonical installer verifies the fixed-XOR raw prefix over USB
before it stages the Tier 1 release. The CI decoder test uses the pinned
U-Boot decoder to check the Tier 1 frame under that prefix's 17,563,981-byte
bound when the Mac artifacts are available.

## Device handoff (for the thread that holds the device)

Cloud-built artifacts are in the project files under `kernel-trim/`:
`KERNEL-trim1-usbmod.lz4` (the recommended candidate), its
`Image-trim1-usbmod` and `config-trim1-usbmod`,
`modules-firmware-trim1-usbmod.tar.xz` (all 88 modules with `modules.dep`,
plus the Wi-Fi/BT firmware under `lib/firmware`), `usb-host-pack-modules.txt`,
the older `KERNEL-trim1.lz4` set (USB host built in),
`dtb-hdmi-off.dtb`, `KERNEL-trim2-size-reference.lz4` and `SHA256SUMS`.

1. Quick screen: boot `KERNEL-trim1-usbmod.lz4` in place of the release kernel
   through your dev path. No U-Boot change is needed. Check menu and input,
   games (RetroArch with and without Sway/bird-kiosk), audio and volume,
   brightness, USB-C NCM and mass storage, a pad through OTG, suspend/resume,
   lid, power key, charging display, shutdown, HDMI out. For the OTG pad,
   first `modprobe` (or `insmod` in `modules.dep` order) `ehci-platform`,
   `ohci-platform` and `usbhid` from the tarball, as the USB host pack would.
   Then
   `bird-bench.py boot -n 20` and compare L1a/L1b with the fixed-XOR baseline.
2. Wi-Fi on the quick screen: SYSTEM's modules were built for the old config
   and do not contain rtw88. Unpack the tarball to `/storage/trim1`, then
   `echo /storage/trim1/lib/firmware > /sys/module/firmware_class/parameters/path`
   and `insmod` in dependency order: `lib/crypto/libarc4.ko`,
   `net/wireless/cfg80211.ko`, `net/mac80211/mac80211.ko`, then `rtw88_core`,
   `rtw88_sdio`, `rtw88_8821c`, `rtw88_8821cs`. In a real release the modules
   and firmware go into SYSTEM or the Wi-Fi pack, and the network start code
   must `modprobe rtw88_8821cs` (udev also autoloads it when the SDIO card
   appears, if the module is in SYSTEM).
3. HDMI-off measurement: boot the same kernel with `dtb-hdmi-off.dtb` in
   place of `dtb.img` and compare boot-to-usable, idle power (untethered) and
   `MemAvailable` against the stock DTB. HDMI-off is already the release
   default (dani: 10 ms is worth it); the measurement fills in the real number.
4. Canonical: after the builds above, run
   `./build-and-deploy.sh --release --trim1-kernel --device`. The independent
   physical acceptance gate still applies. The release ships the matching
   module tree inside SYSTEM and the joypad stays built into the kernel.
5. Rollback: put the previous KERNEL (and dtb.img) back. Nothing else on the
   card changes.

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
in ROADMAP Stage 12.9.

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
verified release. See ROADMAP Stage 12.10 for the physical gate.
