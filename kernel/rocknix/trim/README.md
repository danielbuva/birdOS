# Fixed-device kernel trim (Stage 12, L1a)

U-Boot reads the LZ4 kernel from the card at about 21.8 MB/s, so every
megabyte of compressed kernel costs about 46 ms before Linux starts. The
generic ROCKNIX config builds in drivers for dozens of other boards. This
directory trims it to what the RG34XX-SP has and birdOS uses.

## Results (cloud cross-build, LZ4 -9 like the release)

| Candidate | Image | LZ4 frame | vs today | Est. load saved |
|---|---:|---:|---:|---:|
| Accepted fixed-XOR kernel | 30,926,856 | 17,564,725 | | |
| Tier 1 | 21,542,920 | 12,516,923 | −5.05 MB (−28.7%) | ~230 ms |
| **Tier 1 + pruned, uncompressed embedded initramfs** | 24,295,432 | 12,596,294 | −4.97 MB (−28.3%) | ~228 ms, plus no gunzip |
| Tier 2 (tier 1 + no USB host, no Bluetooth) | 20,414,472 | 11,959,659 | −5.61 MB (−31.9%) | ~257 ms |

The first row is the cloud rebuild of the accepted config: same Image byte
count as the Mac build (30,926,856), not byte-identical (different Ubuntu
vs Debian toolchain packaging). The LZ4 frame is within 744 bytes of the
accepted 17,563,981. The "load saved" column is bytes ÷ 21.8 MB/s and is an
estimate until the device measures it.

**Recommended first device candidate: tier 1 + pruned, uncompressed
initramfs.** It is 80 KB bigger than plain tier 1 but Linux no longer has to
gunzip 2.4 MB at boot. The muOS-era measurement put that unpack at
95–159 ms; the source kernel value is not measured yet. U-Boot decompresses
the extra ~3 MB of LZ4 output, which is much cheaper than gunzip.

## What each piece removes

- [`bird-trim-tier1.config`](bird-trim-tier1.config), no feature loss for
  birdOS. Other Allwinner SoCs' clocks and pin controllers, server ARM IP
  (SCMI, SMMU, CCI/CCN/CMN, OP-TEE, CryptoCell), KVM, NUMA, hibernation,
  kexec, PCI, MTD/NAND, Type-C, PS/2, Ethernet, cameras/TV/radio, staging,
  Btrfs/F2FS/NFS/NTFS/UDF/ISO9660/9P, MD/DM, router-grade networking,
  panel-simple, DSA/PTP, `KALLSYMS_ALL`, debugfs and KASLR. `NR_CPUS` goes
  from 256 to 4. Removing Btrfs also removes RAID6 and XOR from the kernel,
  so the boot-time work that FIXED_XOR and SKIP_RAID6_BENCHMARK shortened is
  gone entirely. The zstd compressor (zram only, which birdOS leaves off)
  becomes a module.
- [`bird-trim-tier2.config`](bird-trim-tier2.config), user-visible, needs
  dani's call: USB-C host mode (external pads, drives, USB audio through an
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
audio codec, Wi-Fi (rtw88 8821CS + firmware), USB-C gadget, AXP717
power/battery, RTC, thermal, watchdog, cpufreq, suspend, Panfrost, ext4,
vfat, exFAT, squashfs, overlayfs, FUSE, loop, IPv4/IPv6, netfilter, BPF,
cgroups, COMPAT (32-bit userspace), IKCONFIG and KALLSYMS.

HDMI cannot be dropped by config: the sun4i DRM driver binds every enabled
node of the display graph as one component group, and the stock DTB (kept
byte-identical) enables the HDMI encoder. Without `DRM_SUN8I_DW_HDMI` the
internal panel would stay blank as well.

Not trimmed yet, for later rounds: BPF (systemd uses it for device cgroups),
netfilter, `LOG_BUF_SHIFT`, IPv6. Each is worth less than 1% of the frame or
needs a userspace check first.

## Building

`build-source-reference.sh` takes three new switches on top of the accepted
fixed-XOR profile:

```sh
FIXED_XOR=1 DEFER_WIFI_PRESCAN_POWERUP=1 SKIP_RAID6_BENCHMARK=1 \
IRQ_GPIO_BUTTONS=1 FIXED_GPIO_FASTPATH=1 CHANGED_INPUT_SYNC=1 \
SINGLE_INPUT_SYNC=1 SINGLE_GPIO_READ=1 BUILTIN_JOYPAD=1 \
TRIM_TIER=1 PRUNE_EMBEDDED_INITRAMFS=1 EMBEDDED_INITRAMFS_COMPRESSION=none \
SHIPPING_KERNEL=kernel/work/rocknix-source-reference/shipping-KERNEL \
OUTPUT=kernel/work/rocknix-source-trim1-a \
sh kernel/rocknix/build-source-reference.sh
```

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

Only the canonical release tooling still pins exact sizes (the fixed-XOR
pair installer and its verifier). A trimmed kernel release profile needs the
hash pins from a Mac container build, see the handoff below.

## Device handoff (for the thread that holds the device)

Cloud-built artifacts are in the project files under `kernel-trim/`
(`KERNEL-trim1-pruned.lz4`, its `Image`, config, matching modules tarball,
`KERNEL-trim2.lz4` for size reference, `SHA256SUMS`).

1. Quick screen (optional): boot `KERNEL-trim1-pruned.lz4` in place of the
   release kernel through whatever dev path you use, then check: menu and
   input, games (RetroArch with and without Sway/bird-kiosk), audio and
   volume, brightness, Wi-Fi scan/connect, USB-C NCM and mass storage, a
   USB-C pad through OTG, suspend/resume, lid, power key, charging display,
   shutdown, HDMI out if a cable is handy. Then `bird-bench.py boot -n 20`
   and compare L1a/L1b with the fixed-XOR baseline. The SYSTEM image's
   modules were built for the untrimmed config; birdOS loads none of them on
   the normal path, but install `modules-trim1-pruned.tar.xz` before testing
   Bluetooth, USB Ethernet or WireGuard.
2. Canonical: on the Mac, run the build command above twice into `-a`/`-b`
   output directories and `cmp` the Images. No sudo is needed. Then add a
   `source-trim1` kernel authority to `build-and-deploy.sh` modeled on
   `source-fixed-xor` (pinned Image/LZ4 hashes from step 2). The joypad stays
   built in, so `build-stock-root-early-initramfs.sh` takes the same
   `EMBED_JOYPAD=0` branch as `source-fixed-xor`.
3. Rollback: put the previous KERNEL back. Nothing else on the card changes.
