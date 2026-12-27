# D13: narrow unused storage-transport candidates (analysis + host)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Current main 8208acb; kernel recipe/seed read at 71bbf6f, unchanged
in relevant paths. No change to boot cuts, other workers' kernel
symbol/crypto/security decisions, or normal selection. The broad
[component row](COMPONENTS.md) and `tools/system/load-map.tsv` are
not permission to remove useful external storage, discs or diagnostic
support. Only two separable candidate groups are justified for review.

| proposed review arm | exact scope | rationale |
|---|---|---|
| SAS-only | SCSI_SAS_LIBSAS=m→n, SCSI_SAS_ATTRS=m→n (HOST_SMP helper disappears) | No selected board SAS HBA: PCI and ATA disabled, no selected SAS host adapter. SAS transport/domain helpers do not implement generic USB mass storage. |
| RAID transport class only | RAID_ATTRS=m→n | RAID transport visualization class; no selected Mylex/other RAID host adapter. Not a proposal to remove an external RAID enclosure presenting an ordinary block device. |

Pinned [SCSI Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/drivers/scsi/Kconfig#L277-L285),
[libsas Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/drivers/scsi/libsas/Kconfig#L9-L34),
[RAID class Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/drivers/scsi/Kconfig#L10-L16).
Actual source Makefiles emit `scsi_transport_sas`, `libsas`, and
`raid_class` objects. USB bulk-storage and UAS attach ordinary SCSI
hosts (usb.c:1155, uas.c:913/1056). The drive inside a USB enclosure
does not imply this handheld owns its SAS HBA. Preserve actual
USB Storage/UAS, SCSI core/common/MOD, SD/SR/SG, BSG/BSG_COMMON/
BSGLIB and ordinary optical and recovery routes. Do not extend
this to diagnostics USB_MON, networking, verification, bridges,
or unsupported assumptions about peripherals.

## Resolved host configuration, not production kernel

Raw official locked Linux7.0.11 source hash
e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304.
Resolved tier1 seed and separately executed current kernel recipe's
config-only statements (normal off-switches) on this raw source,
GCC14.2 ARM64. No full prepared H700 kernel or modules_install.
Exactly the same isolated semantic deltas in both baselines:

- SAS: SCSI_SAS_LIBSAS and SCSI_SAS_ATTRS m→n, HOST_SMP y disappears;
  BSGLIB remains y.
- RAID: exactly RAID_ATTRS m→n.
- The ten listed SCSI/USB/BSG guard options remain byte-for-byte
  equivalent in all three; no change to other settings.

Raw-source resolved normal SHA
5f80dfbbdbeff4ad923fcb67f4b3e06c5691e87cf83654736147123069d91aab,
SAS only 015f66f6f4cf5129b04e0dbaba8124088ce54bae8ef8c590a61fbbfec98e42a1,
RAID only 882d06a35a0ff14524775df6e24bc74323649a4d58e919d837ac4b84d5d41a77.
`check-kernel-storage-review.py LINUX NORMAL_CONFIG` resolves and checks
both options in independent temporary output directories; prefer
the canonical prepared source/normal resolved config for owner replay.

Actual baseline ARM64 objects (same raw-source normal config), stripped
debug and individually Zstd19-compressed. These are relocatable
**object proxies**, not final .ko or SYSTEM archive sizes:

| object | text | data | BSS | stripped object | Zstd proxy |
|---|---:|---:|---:|---:|---:|
| scsi_transport_sas | 17756 | 1152 | 0 | 50920 | 11560 |
| libsas composite | 48100 | 575 | 16 | 102672 | 30359 |
| raid_class | 1746 | 272 | 0 | 8840 | 2302 |

SAS proxy 41,919 compressed bytes; separate RAID 2,302.
No resident memory saving unless the baseline modules are actually
loaded; no boot latency improvement or final compressed-image
claim. Useful as small storage cleanup only after owner acceptance.

**Remaining gate:** canonical prepared config match, separate actual
installed stripped module inventory/dependency and compressed SYSTEM
comparison, no changed SCSI/USB identities. Ordinary disposable USB
bulk/UAS storage, optical/SG and external RAID enclosure reads, write/
fsck/eject/reconnect, recovery/hotplug and accessibility on supported
hardware; measure first-use and boot/app readiness to avoid latency
tradeoffs. No real media or device accessed; no default selection.
