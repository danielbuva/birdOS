# Board kernel step 6 — ext2 compatibility experiment

**Experimental, not selected.** Review branch only. Source base 07646ac6;
installed Build 15 is 607a8df1 on A and C. The earlier 5,914,456→5,248,893 B
combined kernel comparison without vendor patches does not establish a gain
for any single change. No loader, panel, DRAM, device-number, recovery or
storage layout edits. The first independent candidate keeps ext2 support via
the already built-in ext4 driver, not a new first-use module.

## Consumers and decisions (source analysis)

| Group | Actual consumer or outstanding dependency | Decision |
| --- | --- | --- |
| IPv6 | [Network settings](../tools/system/bird-network.sh) writes automatic IPv6, and [PID1](../tools/system/bird-init.c) brings up loopback including ::1 for local software. USB developer link uses IPv4; this does not prove other consumers absent. | Keep built-in. |
| Conntrack, NAT, xtables | No direct calls found in reviewed project-owned scripts. NetworkManager, installed ports, routing and filtering are not fully traced. | Keep; never disable protections to save bytes. |
| FUSE/CUSE | PID1 uses depmod modules.devname to create static nodes; /dev/fuse stays 0666. [units.sh](../tools/system/units.sh) only omits fusectl control mount. PortMaster/user applications may depend on FUSE. | Separate later module-only arm, retaining fixed minor, devname/modprobe paths, passthrough/uring if supported, ordinary open, accessibility and first-launch checks. |
| Media | [Video decoder experiment](VIDEO_DECODE.md) lists its module consumers; media controller also supports USB audio. | Keep until decoder/accessory tests and owner agreement. |
| PHY/MDIO/fixed PHY | No built-in Ethernet port; external USB Ethernet modules, PHY/mii/phylink consumers may exist. NCM developer gadget must remain. | Keep until exact dependency and accessory evidence. |
| EXT2 | Old TF/USB media or ports can use ext2; stock layout names vfat, exfat and ext4. Linux [ext4 Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/fs/ext4/Kconfig#L37-L47) and [registration](https://github.com/gregkh/linux/blob/v7.0.11/fs/ext4/super.c#L7423-L7440) preserve filesystem name ext2 if the standalone driver is disabled. | Trial only: EXT2_FS=n, EXT4_USE_FOR_EXT2=y; existing ext4 ACL/security stays built-in. |
| BPF syscall | cgroup BPF and JIT already removed from the recipe, not the basic syscall. SYSTEM/ports/filter consumers not exhausted. | Keep. |

Old-card compatibility is not a free replacement: [ext2's own parser](https://github.com/gregkh/linux/blob/v7.0.11/fs/ext2/super.c#L445-L469)
and [ext4's parser](https://github.com/gregkh/linux/blob/v7.0.11/fs/ext4/super.c#L1751-L1771)
differ. Oldalloc/orlov are actual ext2 allocation policies but removed options
in ext4. Reservation/noreservation, XIP and DAX have other differences.
A successful mount can ignore a policy. User-configured options need explicit
handling; reject if a supported workflow loses meaning or functionality.
Retain native display, audio, GPU, pad, thermal, power, HID/accessibility,
peripheral and recovery paths.

## Residual memory wait and device order (source analysis)

The recipe already enables and asserts DEFERRED_STRUCT_PAGE_INIT; old expected
configs predate this. Build 13 log records 524,288 pages (2 GiB) and 17 ms
deferred initialization at 23.246 ms, not a new Build 15 measurement.
Linux 7.0.11 [init sequence](https://github.com/gregkh/linux/blob/v7.0.11/init/main.c#L1680-L1691)
calls page_alloc_init_late after SMP and before basic setup.
[Deferred worker](https://github.com/gregkh/linux/blob/v7.0.11/mm/mm_init.c#L2112-L2169)
uses padata across the node CPU mask.
[Completion](https://github.com/gregkh/linux/blob/v7.0.11/mm/mm_init.c#L2312-L2355)
precedes disabling on-demand init, recalculating limits, memblock discard,
memory accounting, buffers, contiguous zones and page extensions/sysctls.
Do not remove or arbitrarily relocate this barrier. Nothing here changes live
DRAM training. A trial instrumenting the unchanged wait needs matched
Build 15+ trace; prior speculative driver-core overlap was guest noise.
[Existing boot-order patch](../tools/system/boot-order.patch) preserves
DRM, power key, audio/volume/lid/pad/input, UART and storage order; earlier
async trial lost ttyS0 at slow bus. Preserve existing barriers and verify
[device contract](../launcher/bird-device-contract.h) and
[dev table](../tools/system/dev-table.txt) against all 23 declared built-ins
in the H700-specific guest, HDMI on/off and both panel DTs. Generic virt
QEMU does not implement an H700 device-number proof.

## Host preparation and projection

Exact locked linux-7.0.11.tar.xz
(`e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304`)
and 3e4ee585 ROCKNIX patches
(`2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8`)
verified. Existing `tools/system/kernel.sh --prepare-only` completed
unaltered vendor/own patches and source checks. Rootless Clang/LLD 19.1.7,
exact recipe configuration blocks extracted from the control and review
branch; only container input path replaced, no baseline hand-edits.
Both `make olddefconfig` completed. Their exact resolved diff:

```
-EXT2_FS_POSIX_ACL y
-EXT2_FS_SECURITY y
-EXT2_FS_XATTR y
 EXT2_FS y -> n
+EXT4_USE_FOR_EXT2 y
```

EXT4_FS, EXT4_FS_POSIX_ACL and EXT4_FS_SECURITY remain y; no other
resolved config changes. This is configuration evidence, not an actual
compatibility or size result. The disposable guest harness
[check-ext2-compat.py](../tools/cloud/check-ext2-compat.py) syntax-checks and
its [metadata probe](../tools/cloud/ext2-compat-probe.c) compiles ARM64 static
with rootless GCC 14.2; no execution claim yet. Host source-system and
doc-links pass (2/2).

## Acceptance

Use same pinned source, build flags, identity and toolchain. Compare Image,
Image.lz4, Image.zst, linked sizes, module inventory and both DTBs
(byte equality); early archive unchanged. Run disposable regular-file ext2
images for 1 KiB/128-byte inode and 4 KiB/256-byte inode formats: clean fsck,
rw create/rename/link/fsync/xattr/ACL, RO remount readback, legacy option
comparison, baseline reading candidate-written image, clean fsck. No
physical devices or host card mounts. Preserve ext2 feature bits and
metadata. Generic virt guest needs separate guest-only config and is not
physical device-number/timing evidence.

Owner canonical builds from control and branch; both profiles
`BIRD_PROFILE=console-full BIRD_GUEST_DIR=/tmp/board-full tools/system/build.sh boot-test`
and console-multilib in fresh separate directories. Existing full update,
power-cut and recovery guests; H700 patched `tools/cloud/check-boot-order.py`
both panel trees and HDMI choice, 23 numbered built-ins unchanged. Then
alternating A from-memory starts/first-use with same saved data and settings;
light with picture and usable menu separate. Reject latency, peripheral,
save, recovery, old-card functionality or device-order regression. Do not
promote just because compressed bytes shrink.
