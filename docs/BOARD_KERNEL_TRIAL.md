# Board kernel step 6 — ext2 compatibility experiment

**History.** This kernel trial was rejected. The page records why.

**Rejected; baseline retained.** Review branch only. Source base 07646ac6;
installed Build 15 is 607a8df1 on A and C. The earlier 5,914,456→5,248,893 B
combined kernel comparison without vendor patches does not establish a gain
for any single change. No loader, panel, DRAM, device-number, recovery or
storage layout edits. The first independent candidate tested ext2 via the already built-in
ext4 driver, not a new first-use module. The candidate was rejected after
ordinary backward metadata readback failed; the branch restores the
original recipe. Commit 961b21b0 retains the exact trial selection for
reproduction, not deployment.

## Consumers and decisions (source analysis)

| Group | Actual consumer or outstanding dependency | Decision |
| --- | --- | --- |
| IPv6 | [Network settings](../kernel/rocknix/stock-root/bird-network.sh) writes automatic IPv6, and [PID1](../tools/system/bird-init.c) brings up loopback including ::1 for local software. USB developer link uses IPv4; this does not prove other consumers absent. | Keep built-in. |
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

## Matched rootless board kernel artifacts (host)

Both actual board configurations built and linked with Debian Clang/LLD
19.1.7 from the same prepared 7.0.11 tree, identical recipe build identity.
No Buildroot SDK equivalence or device timing is claimed. Compress with
lz4 1.10.0 `-9 -T1` and zstd 1.5.7 `-19 -T1 --check`.

| Output | Control | Trial | Difference |
| --- | ---: | ---: | ---: |
| Image | 15,259,656 | 15,259,656 | 0 |
| Image.lz4 | 7,998,388 | 7,962,329 | −36,059 |
| Image.zst | 5,816,305 | 5,790,686 | −25,619 |

Image SHA-256: control
`548567a4d20a3f75bd8938d71640a129c931700940babda15d09c07078340f91`,
trial `538b8bd3bd9fa048b7c87a78f25a6263c72faa306efd3d30755c1ebfd75d5416`.
lz4 control `fa6a05dcde44b92467cb41d39acd42ab5ae9da49370ca717e2b5ff3b7d7e84ea`,
trial `0cb8653786a8da50d0d204029ca6b5504c098614a11262ce36c30f5debe06000`.
zstd control `1cdff783ccdf17863c7763891508484cc41f1800b6f57b91855bf300f685f7e4`,
trial `982572d28a5e047d11367781d7bafafc8df0d9d032225f8bb0590f9d0a69d3c4`.
Both zstd round-trip checks pass. The only modules.builtin diff is removal
of `kernel/fs/ext2/ext2.ko`; ext4 stays. Both raw and overlayed panel DTBs
match each other and the exact recipe digests (overlayed normal
`cd9d26485537db23cc2404ad6ba29caf02b4c1c9874f88f3ea6efdd81cff9d26`,
revised `2b9331a6504551964d358a01ed8a87042f57920afd7777dce75d4a35e7f834de`).
No module tree rebuild/ABI, H700 registration trace or complete SYSTEM guest
is implied. This modest compressed difference is not justification to lose
an old-card mount policy.

## Ordinary old-card compatibility (guest): **reject**

The paired test kernels have the same guest-only PL011 console and virtio
MMIO/block additions; their resolved difference remains exactly the five
ext2 options above. Both built and started with QEMU 10.0.13 TCG, same
Cortex-A53 virt machine, 512 MiB. Guest Image SHA-256: control
`f6bbba9ca8510b0b5c14cb987eb6666e3c9e6bac7a05e5af2651f264abfd2ac5`,
trial `9a93f6944d9dffa687e2a4dc193417b2f783bdd128e48f43a8df7f166857461e`.
Debian GCC14.2 static ARM64 probe tests ordinary user xattr and named-reader
ACL, read/write identity checks, mode, data, sync, links and remount.
All disks are private regular files created with mke2fs 1.47.2 and checked
with e2fsck -fn; intermediate clean checks and feature lists pass
through the failure. No real card or game content involved.

| Image format | Control write/read | Trial write/read | Trial reads control | Control reads trial |
| --- | --- | --- | --- | --- |
| 1 KiB / 128-byte inode | pass | pass | pass | pass |
| 4 KiB / 256-byte inode | pass | pass | pass | **fail: user xattr unavailable** |

Seven of eight initial guest starts pass. Last guest stops at
`read user xattr: No data available` on the old ext2 reader after a
trial-written image. Its first run timed out after guest PID1 exited;
a targeted 4 KiB rerun with explicit fail/poweroff repeats the same
metadata failure (three starts pass, fourth fails). The trial itself
can read the attribute; this is backward compatibility failure, **not**
evidence of damaged user contents or production loss. Pinned source
[ext4 xattr storage](https://github.com/gregkh/linux/blob/v7.0.11/fs/ext4/xattr.c#L10-L28)
allows in-inode attributes for larger inodes while
[ext2 xattr storage](https://github.com/gregkh/linux/blob/v7.0.11/fs/ext2/xattr.c#L10-L24)
uses an additional block. This is a source-consistent explanation, not
a claim that raw metadata placement was independently inspected.

All nine ordinary RO option probes return success on control for both
formats. Trial accepts oldalloc/orlov/reservation/noreservation/nobh
but kernel messages explicitly say they are ignored removed options.
Trial refuses xip, dax, nouser_xattr and noacl; mount acceptance alone
does not prove an option has the same behavior. Neither behavior is a
safe transparent substitute for legacy cards. A 25,619-byte compressed
saving cannot justify this compatibility loss, even if device read time
had improved. **Do not merge the ext2 removal or run it on A.** The
original configuration is restored; keep the harness and results for
future candidate evaluation. No kernel, device-number or latency change
is selected. FUSE/module proposals remain gated on actual user/first-use
evidence; the residual page wait and driver order are retained.

To reproduce with the two guest-only kernels and static probe, e.g. on a
disposable cloud fixture (not an installed card):

```sh
aarch64-linux-gnu-gcc -std=gnu11 -Wall -Wextra -Werror -O2 -static tools/cloud/ext2-compat-probe.c -o /tmp/ext2-probe
python3 -B tools/cloud/check-ext2-compat.py CONTROL_IMAGE TRIAL_IMAGE ARM64_BUSYBOX /tmp/ext2-probe
python3 -B tools/cloud/check-ext2-compat.py CONTROL_IMAGE TRIAL_IMAGE ARM64_BUSYBOX /tmp/ext2-probe --block-size 4096
```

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

For any later compatible replacement, owner canonical builds from control and branch; both profiles
`BIRD_PROFILE=console-full BIRD_GUEST_DIR=/tmp/board-full tools/system/build.sh boot-test`
and console-multilib in fresh separate directories. Existing full update,
power-cut and recovery guests; H700 patched `tools/cloud/check-boot-order.py`
both panel trees and HDMI choice, 23 numbered built-ins unchanged. Then
alternating A from-memory starts/first-use with same saved data and settings;
light with picture and usable menu separate. Reject latency, peripheral,
save, recovery, old-card functionality or device-order regression. Do not
promote just because compressed bytes shrink.

## Boot audit follow-up: N/M clock search (experimental, host)

Finding 3 in [BOOT_AUDIT](BOOT_AUDIT.md) attributes 92 million emulated
instructions to a repeated clock search during sound readiness; this is
not a hardware duration. The pinned Linux 7.0.11 implementation calls
`ccu_is_better_rate` for every N/M divider pair. That helper recomputes
the permitted rate range even though the search is pure arithmetic and
the common clock framework serializes rate and constraint changes under
its prepare lock (see `drivers/clk/clk.c`, `clk_core_get_boundaries`,
`clk_core_round_rate_nolock` and `clk_set_rate_range`). The trial takes
a local snapshot immediately before the N/M search and uses the same
predicate for each pair. The exported helper, rate constraints, actual
divider order, closest-rate mode, tie behavior and every other caller
are preserved. There is no cached state between searches, change to
clock programming, voltage, device-tree rates or allowed frequencies.

**Host:** apply the exact patch to the pinned source and compile the old
and new search bodies, not a hand-written approximation:

```sh
python3 -B tools/cloud/check-ccu-rate-range.py INPUTS/boot/linux.tar.xz
```

Optionally pass `--prepared PREPARED/boot/kernel` before applying the
trial patch to confirm the prepared vendor sources are byte-identical
for the four files used. GCC with undefined-behavior checking compared
26,514 ordinary searches with identical chosen rate, n and m. The matrix
includes exact and bounded rates, ties, both selection modes, ranges with
no eligible candidate, changing bounds between searches, and H616
audio/video factor ranges. Range lookups in that matrix fell from
741,300 to 26,514. An audio search with n=12..256 and m=1..64 changes
15,680 range queries to one; video n=12..256, m=1..2 changes 490 to one.
These are call counts, not cycles or milliseconds on the handheld.

**Other audit findings (analysis, no implementation selection):**

- 13: device-tree population already avoids unavailable nodes. Both panel
  variants have enabled nodes whose consumers must be checked; do not
  remove a node or change numbering merely from a trace of one start.
- 14: retain the default network randomization configuration and protection.
- 15: keep the existing PMIC/storage early-order barrier and deferred
  device handling. Prior driver-order experiments were not a sufficient
  improvement. Accessory and first-game readiness need paired owner
  observations before any further relocation.
- 16: the CPU OPP table enumeration and actual subsequent clock
  transitions are distinct. The pinned CPU PLL uses a separate direct
  multiply/divide path; parent-adjusting clock searches may call back into
  the framework. No generalized caching or CPU table changes from this
  trial. Need a per-function/caller breakdown before another experiment.

**Needs owner review:** a complete source SYSTEM build and both staged
guest profiles, update/recovery gates, then paired A starts with identical
selected clock rates, game/audio readiness, sound pitch and continuity,
CPU/GPU/HDMI/accessories, both panels and stable device IDs. Measure
`bird-ready`, playable picture and requested audio latency separately;
retain the baseline on any regression. The cloud host comparisons do not
verify H700 registers or physical clock stability.

### Matched ARM64 kernel build (host, experimental)

Using the prepared Linux 7.0.11 tree at review base 052f0c0b, the exact
kernel recipe config, Debian Clang/LLD 19.1.7, fixed build identity and
timestamp, baseline Image and both panel DTBs linked successfully. After
applying the zero-fuzz patch to the same tree, the clock objects and
complete Image relinked successfully. This is an incremental A/B build,
not an independent two-build reproducibility claim. Config, built-in
module inventory and both DTBs are byte-identical. No early archive,
loader or SYSTEM changes were made in this experiment.

| Host linked output | Baseline bytes | Trial bytes | Delta |
| --- | ---: | ---: | ---: |
| Image | 15,259,656 | 15,259,656 | 0 |
| Image.lz4 (1.10.0, -9 -T1) | 7,998,265 | 7,998,280 | +15 |
| Image.zst (1.5.7, -19 -T1 --check) | 5,815,627 | 5,815,959 | +332 |

Image SHA-256 (baseline):
`5c113512eaa24ef1c191a0e9ca29e5300abe3f58ff70bd69bf534a8b15e43a2c`.
Trial:
`cb71a4fe9a00428ef3779501d8ab4d5299530bb06d6238c9e34f2b0121b91d77`.
Both config SHA-256:
`e72243e64293ab089086b36f68a5260675785d5cc61567976556e5e769875721`.
Both raw panel DTB hashes:
`f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31`
and `4920d5051d5d139d33cb655bdaeae24071a32889302dd7f539a8938cb0cdde91`.
The modest size increase is a measured build cost, not a latency claim.
The exact linked kernel has not booted a complete canonical guest or
handheld. Integration and the physical readiness comparison remain
owner gates.
