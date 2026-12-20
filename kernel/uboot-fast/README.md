# Fast-handoff U-Boot (L1a)

Use the [boot contract](../../docs/BOOT_CONTRACT.md) for addresses, limits
and open decisions. This page holds builds, trials and recovery.

| Build | State |
| --- | --- |
| One-copy control `e739931c` | Installed on C and the recovery build for B |
| Inline `250f2996` | Earlier B/B baseline, retained for recovery |
| Wide and direct | Isolated comparisons, not installed |
| [Jump candidate](jump/README.md#the-private-package) `64155294` | Previous experimental loader on B/B, superseded |
| [Safe mode](../../docs/BOOT_CONTRACT.md#the-safe-mode-loader-on-b-experimental) `7b370b2a` | Installed on B/B only. Experimental. No signed activation |
| [Original combined candidate](#original-combined-candidate) | Failed on hardware. Do not install it |

## Layout A development baseline and isolated limits

The one-copy build inherited a compressed bound matching an older file.
The earlier combined experiment changed more than that bound and failed
on hardware. Keep live RAM detection, card negotiation, diagnostics, BL31,
the selector and the clock unchanged for the next screen. Control remains
`e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7`.
Keep the one-copy control and inline image for recovery. Full SHA-256 pins
for this earlier comparison are in [headroom.py](headroom.py). Each file
is 411,977 bytes. The [warm reference](boot-baseline.json) used one full
release on B/B with uncached hwdb and predates the safe-mode loader.
No loader is frozen or approved for production.

| Build | Change from previous row | Input ceiling (bytes) | Guest decoder instructions, prescan |
|---|---|---:|---:|
| control e739931c | Live probe, one copy | 17,563,981 | 382,165,520–536 |
| wide 7b7ddd64 | Larger bound, output cap and block-header guard | 65,011,712 | 382,165,568 |
| direct c87e6cbd | Swap buffers, omit copy back | 65,011,712 | 382,165,552 |
| inline 250f2996 | Inline decoder copies | 65,011,712 | 45,738,960 |

The decoder interval excludes the copy back. With the instrumented
guest stub, placement from decoder return through booti_setup and the
last move took another 13,228,128 instructions on both one-copy builds
for the 17,637,384-byte Image. Direct and inline took 48–64 instructions.
The exact-size fixture took 48,758,832–48,758,848 on wide and 48–64 on direct
and inline. The guest timer rounds to 16 instructions. Neither interval
includes the reference check, physical memory timing or SD transfer.
U-Boot still loads the actual file via extlinux. Its decoder receives a ceiling, so the block
guard protects that window only. A truncated file can have unrelated
bytes after it in RAM. Verify the exact frame length, hashes, end marker,
output and ARM64 header before installation. The new builds bound writes
independently of input size. Keep the existing control restricted to
known validated payloads. Do not infer runtime integrity from a size cap.

All addresses below are hex and ends exclusive. The H700 RAM base is
40000000. Reserve 40000000–40040000 for secure firmware. Aligned Linux
starts at 40200000. Two equal 62 MiB buffers occupy 40200000–44000000
and 44000000–47e00000. The gap to the reserved page at 47fff000 could
fit another 2,093,056 compressed bytes in direct mode alone. The output
and its ARM64 reservation still have to fit the lower window. The
initial U-Boot image starts at 4a000000. Keep the DTB plus 3000 bytes
at 4fa00000, script, PXE file and overlay at 4fc00000, 4fd00000 and
4fe00000, and ramdisk at 4ff00000. SPL stack and BSS at 4fe00000 and
4ff80000 are no longer live. For 512/1024/2048 MiB, RAM ends at
60000000/80000000/c0000000. Exclude the top 96 MiB on each map for
relocation, 64.125 MiB malloc, stack, tables and high reservations.
This model includes the high Linux carveouts observed from bb600000
on 2 GiB. Verify actual LMB, relocation and DT reservations on smaller
devices. No smaller geometry is forced on real hardware.

The 10,209,151-byte kernel leaves 7,354,830 bytes on control or
54,802,561 at the experimental ceiling. The signed installer also
requires room beside the active tree. Compute free bytes less 4 MiB,
131,072 per missing file and all missing non-kernel bytes. Re-evaluate
on every update, separately on DATA. Two 62 MiB kernels plus payloads
and overhead cannot be assumed to fit the 128 MiB BIRD partition.

Use the pinned inputs in the build script, including the H700 toolchain.
Set OUTPUT to a local release build or a directory with card pointing at
a verified bundle's boot tree and deploy-manifest.tsv at its root. Use
fresh paths under ignored work space.

```sh
set -eu
image=kernel/work/rocknix-source-trim1-prescan-a/build
out="$PWD/kernel/work/bird-uboot-headroom"
for dest in "$out" "$out-check"; do
    OUT="$dest" kernel/uboot-fast/build-one-copy-dram.sh --headroom "$image/KERNEL.lz4"
done
diff -rq "$out" "$out-check"
python3 kernel/uboot-fast/limit-fixture.py "$image/Image" "$out-max"
for mode in control wide direct inline; do
    for ram in 512 1024 2048; do
        for dir in "$image" "$out-max"; do
            if [ "$mode" = control ] && [ "$dir" = "$out-max" ]; then continue; fi
            python3 kernel/rocknix/trim/check-release-boot.py --count-lz4 \
                --headroom "$out" --trial "$mode" --ram-mib "$ram" "$dir/Image" "$OUTPUT"
        done
    done
done
./run-host-tests.sh uboot-one-copy fixed-xor-decoder offline
```

Two builds matched across 13 outputs. All 21 placement and guest checks
passed, including the linked memmove for one-copy. The exact-size frame
uses independent raw blocks, an expanded 65,011,637-byte padded Image
and a 65,011,712-byte reservation. The prescan fixture is guest only.
The [signed slab diagnostic](../../docs/OFFLINE_UPDATE.md#diagnostic-limit-image)
has a separate exact digest and selector. The guest
checks a canary and every output byte before Linux. It substitutes the
test frame for the placement exercise and separately checks the unmodified
release inventory. It bypasses actual SD reads, SPL, BL31, U-Boot startup
and board peripherals. Wide and inline booted the exact
signed slab fixture on 2 GiB B with Card C. The board map and launcher
input matched. See the [physical check](../../docs/OFFLINE_UPDATE.md#diagnostic-limit-image).
A padded fixture cannot establish the performance or memory demands of
a future kernel. Paired cold starts and real smaller units remain open.

For compression, the same prescan Image passed byte comparison and guest
boot on the 512 MiB map under wide and inline. LZ4 1.10.0 with `-T1 -BI`
gave the following pairs of decoder instruction counts.

| Level | Bytes | Wide | Inline |
|---|---:|---:|---:|
| 9 or 9 --favor-decSpeed | 10,209,151 | 382,165,568 | 45,738,960 |
| 10 | 10,193,100 | 390,667,344 | 46,205,728 |
| 11 | 10,184,071 | 390,338,352 | 46,143,440 |
| 12 | 10,181,309 | 399,437,216 | 46,812,016 |
| 12 --favor-decSpeed | 10,252,935 | 390,004,240 | 44,352,368 |
| Aligned raw block | 10,204,913 | 376,703,856 | 46,102,864 |

Level 12 with decode preference saves 1.39 million instructions inline
but reads 43,784 extra bytes. The aligned block reduces both costs on
wide. Keep level 9 pending hardware timing. Encoding and trimming can
ship in a later matched OS update without changing the loader.

### Separating decoder layout from the limit

Wide added 44.85 ms to the warm control on B despite a nearly identical
guest instruction count. The two builds also moved the linked decoder
and its copy routines. [bench-decoder.py](bench-decoder.py) extracts the
code and constants from the four exact FIT payloads to test these effects
independently in Linux. Keep the test outside the installed OS and loader.

From the repository root, use the headroom and prescan directories above.
The host needs Clang and ld.lld.

```sh
python3 -B kernel/uboot-fast/bench-decoder.py prepare "$out" "$image/KERNEL.lz4" "$out-bench" >"$out-bench.sha256"
```

On the verified test unit, use a fresh readable directory in /run.
Copy the three outputs there and name the host checksum file
`checksums.sha256`. Check them before execution. Use the closed-lid
powersave state with one core at 480 MHz.

```sh
sha256sum -c checksums.sha256 &&
python3 -B bench.py measure limits 5 &&
python3 -B bench.py measure layout 2
```

Columns are round, build, code shift in bytes, input ceiling in bytes,
CPU kHz, decoder CPU ns and copy CPU ns. Zero means copy excluded.
Round 0 warms the buffers. Each pair then runs in reverse and forward
order. Every iteration checks frequency at both ends of the timing
window and hashes the resulting 17,637,384-byte Image. The host pins
the prescan frame.

On B with Card B, median process time in ms with range, ten samples
per cell. The two arguments vary together as in the two builds
(17,563,981 input with 10× output, or 62 MiB for both). Crossed
arguments are for this verified frame in separate buffers only.

| Linked code | Control arguments | Wide arguments | Median copy with native arguments |
|---|---:|---:|---:|
| Control | 790.53 (790.22–790.67) | 790.47 (790.29–790.78) | 23.01 |
| Wide | 868.04 (867.84–868.14) | 867.92 (867.67–868.08) | 21.87 |
| Direct | — | 868.32 (868.13–868.57) | omitted |
| Inline | — | 114.59 (114.40–114.73) | omitted |

Move only the instruction range containing the decoder and helpers.
Keep constants, relative calls, buffers and wide arguments fixed. Four
measured rounds per position, all outputs matched. At offsets 0/8/16/24
the wide medians were 867.80–868.25 ms. At 4/12/20/28 they fell to
793.07–793.40 ms. Inline spanned 113.82–114.73 ms across all eight.
Code alignment explains most of the isolated decoder difference.
The change in argument values shifted either median by less than
0.13 ms. Check alignment again when adding instrumentation. These
times exclude SD, firmware, actual U-Boot clocks and handoff. They
cannot assign the entire warm boot difference to the decoder.

In a separate ten-round userspace screen at the same frequency,
level 12 with decode preference took 110.00 ms inline against 114.46
for level 9. The aligned frame took 779.43 ms on control against 790.50.
Include transfer time at the actual clock before changing encoding.

### Offline control with stage timestamps

The earlier 0002 patch couples timing with a new Linux entry address.
For attribution on the one-copy control, rebuild the original FIT first.
Keep the counter hooks from 0002 and reapply only the three measurements
to the original booti. Use the paths from the headroom recipe.

```sh
profile="$PWD/kernel/work/bird-uboot-profile-control"
OUT="$profile" kernel/uboot-fast/build-one-copy-dram.sh --profile-control
for ram in 512 1024 2048; do
    python3 kernel/rocknix/trim/check-release-boot.py --count-lz4 \
        --headroom "$profile" --trial ticks --ram-mib "$ram" "$image/Image" "$OUTPUT"
done
```

The build emits a diagnostic FIT, guest entry stub, original SPL and
symbol maps. No combined card image or signed update pairing is created.
Keep `ticks` out of the installation allowlist. The FIT hash starts with
`7bc57410`. Two independent builds matched. SPL, BL31, board DT, boot
environment and both placement calls were unchanged. The FIT grew by
152 bytes. The linked decoder, memcpy and memmove each moved by 440 bytes,
preserving their addresses modulo eight. The guest runs the actual
linked decoder and copy routines. It omits the board counter calls
and cannot validate the exported timestamps. On all three guest maps,
control and diagnostic both took 382,165,520–536 decoder instructions
and 13,228,128 placement instructions. The physical stage breakdown,
instrumentation overhead and cold performance remain unmeasured.

### Inline stage diagnostic

The original timing FIT measures the one-copy control. The development
loader uses direct output and a different decoder. Neither clean firmware
exports ticks. A 1,443 ms offset from a clean boot cannot be divided using
the older raw-Image bootstage trace or a Linux decode time.

#### Critical path on the development loader

| Dependency in execution order | Resource and overlap constraint | Measurement |
|---|---|---|
| Counter origin → ROM, SPL, power, live DRAM, SD setup, FIT read, BL31, proper entry | The current MMC path needs DRAM. Loading the FIT depends on SD negotiation. Keep live detection. | First tick groups everything through entry to board_init_f. No reset calibration or split inside SPL. |
| board_init_f → relocation → board_init_r | Populate the new global data and relocate before using post-relocation drivers. | Three intervals ending at main_loop. Nested initr_mmc may finish before actual card negotiation. |
| main_loop → sysboot → extlinux.conf | TF1 FAT and selector choose the release. Resolve it before requesting any payload. | First file completion, including command dispatch. |
| KERNEL → initramfs → DTB | One host services all three. Each file is independent after selection, with distinct destinations. The CPU polls the FIFO and moves data. No concurrent transfer is armed during decode. | Separate getfile and successful block-read times, counts and bytes, including FAT metadata. Parser work falls between calls. |
| booti → image_decomp → placement | The complete frame precedes decode today. Read-ahead could occupy the idle SD host during decode if another engine services it. Inline already writes directly to the final address. | Separate booti setup, decoder wrapper, placement and image discovery. |
| Image reservation → board fixup → handoff → Linux clock origin | DTB edits require the selected data, initrd, memory map and validated placement. Finish reads and synchronize caches before entry. | The tail includes timestamp export itself, remaining fixups, jump and early kernel. |

Inspect the pinned v2026.01 sources in arch/arm/mach-sunxi/board.c,
common/board_{f,r}.c, boot/pxe_utils.c, drivers/mmc/{mmc,sunxi_mmc}.c,
cmd/booti.c and board/sunxi/board.c. The idle windows above follow from
control flow. There are no on-device FIFO occupancy traces or measured
secondary-core idle percentages. No secondary worker is scheduled in this
path. Starting one would require explicit ownership, synchronization,
bounded failure handling and restoring the Linux CPU entry contract.

#### Offline reproduction

Use the same pinned inputs as headroom and an absent output directory.
The build emits separate FITs, maps and guest stubs only. It cannot install
or sign a loader. Keep this diagnostic outside every loader and update list.

```sh
profile="$PWD/kernel/work/bird-uboot-profile-inline"
OUT="$profile" kernel/uboot-fast/build-one-copy-dram.sh --profile-inline
python3 -B kernel/uboot-fast/check-ticks.py "$profile" "$OUTPUT/card/dtb.img"
for ram in 512 1024 2048; do
    python3 -B kernel/rocknix/trim/check-release-boot.py --count-lz4 \
        --headroom "$profile" --trial timed --ram-mib "$ram" "$image/Image" "$OUTPUT"
done
python3 -B tools/a53/tune.py probes --profile-dir "$profile" --lab "$lab" --pairs 4 --no-pmu
```

The placement guest omits board hooks. The separate diskless
`check-ticks.py` guest uses Clang and LLD to call the pinned FIT's actual
pre-relocation recorder, ARM64 relocation routine, relocated read hooks
and FDT exporter. It opens the verified handoff DTB with 0x3000 bytes
of extra space. It reads back all three properties through the linked
libfdt and checks them with bird-bench at the guest's own clock rate.
The simulated command sequence includes reads between files. Only the
commands inside each file request should count. This exercises the
recorder ABI and retention, with no SD timing or board initialization.

The last command requires the [verified B/B lab](../../tools/a53/README.md).
It runs just the two extracted decoders in Linux, with no calls to firmware
entry points or boot probes. QEMU exercises the linked placement logic with
a reference Image and guest overlay. Neither exercises actual board ticks.

The clean rebuild must recover 250f2996, including 0105's truncated-block
check and 0104's clamp. Keep the original SPL, BL31, board DT and environment.
Apply the existing counter ABI without the old booti change, then 0106.
Two builds matched, timed FIT 66eb69a4, +304 bytes. Seven NOPs in the
final export preserved line offsets. An eight-NOP trial aligned the
decoder but shifted MMC and FAT by four bytes. With seven, MMC send,
FAT read, ulz4fn, memcpy and memmove moved by 768 each. booti_setup
stayed put. The decoder and both copy routines matched byte for byte.
The other differences were call and address immediates. This cannot
control every branch target or data address.

Both guest stubs passed on 512, 1024 and 2048 MiB with the packs1
overlay, including damage rejection. Approximate instruction counts
were 45,738,960 for decode and 64 for placement. On B/B at 480 MHz,
eight samples per extracted layout without counters, clean 114.905
(114.781–115.263) and timed 114.912 (114.718–115.016) ms. With counters
116.086 vs 116.170 and 54.502 vs 54.493 M cycles. Good control for
isolated layout. The physical comparison below tests total cost.

The extra big-endian `/chosen/bird,boot-detail` property has 19 64-bit cells.
The first three record initr_mmc entry and exit and image_decomp entry.
Each of four file groups records getfile entry, cumulative successful MMC
read ticks, bytes and command count. Timing surrounds commands, outside the
hot FIFO loop. It includes polling and may include protocol overhead. A
successful read command is one call to mmc_read_blocks, not a count of all
commands on the bus. Failed reads contribute to outer times only.

Use `python3 -B tools/a53/tune.py profile --boots CLEAN --after TIMED`
with separate bird-bench --clock series. Each must contain five or more
healthy distinct boots. Check loader, pairing, selected manifest, cache,
power, temperature, lid and settle conditions independently. The parser
requires the exact four lengths, counter rate, ordered ticks and bounded
subintervals. Nested times overlap the parent. The slowest column uses a
single boot so it can be summed. Compare the clean and timed distributions
before interpreting the breakdown. Match a clean return block too. A shift
in total cost, file throughput or tail warrants a second control.

The report subtracts measured MMC intervals from getfile within each
boot. Both the all-payload and auxiliary-only overlap ceilings assume an
independent transfer engine and zero startup cost. They share the same
decoder, so do not add them. The gap to 25 MB/s holds actual read bytes
fixed, including metadata. If the measured command spans are already
shorter than that ideal transfer, check the clock and byte accounting.
The gap does not represent a demonstrated speedup.

#### Hardware attribution on spare C

C/C, 2 GiB, packs1 b69dec7e alone, uncached hwdb, 70% policy,
closed lid, USB warm reboot, Wi-Fi down, bird-bench --clock, 15 s settle.
Ten valid boots with diagnostic 66eb69a4. All three properties survived
relocation and handoff at 24 MHz. The reference **1,442.98 ms is B/B**
with a different board, card and release. Never subtract a C interval
from that total to infer B's ROM time. The first interval includes
everything through board_init_f entry. It explains nearly all the
variation on C. The rest took 1093.982 ms (1093.549–1094.625).
Neither counter origin nor physical cold-start timing was calibrated.

| Sequential interval | Median ms | Range ms | Slowest whole boot, ms |
|---|---:|---:|---:|
| Counter origin to proper | 431.283 | 403.819–449.177 | 449.177 |
| board_init_f | 284.560 | 284.424–284.699 | 284.430 |
| Relocation | 8.565 | 8.562–8.567 | 8.562 |
| board_init_r to main_loop | 76.939 | 76.923–76.942 | 76.935 |
| Dispatch and selector | 28.517 | 28.508–28.522 | 28.517 |
| KERNEL | 432.980 | 432.978–432.982 | 432.979 |
| initramfs | 27.407 | 27.404–27.409 | 27.409 |
| DTB | 23.263 | 23.260–23.266 | 23.263 |
| Enter booti | 0.005 | 0.004–0.005 | 0.005 |
| booti through decode | 64.464 | 64.350–64.655 | 64.443 |
| Finish placement | 8.380 | 8.378–8.381 | 8.380 |
| Until board fixup | 12.144 | 12.142–12.145 | 12.142 |
| Fixup through Linux clock origin | 126.700 | 126.319–127.110 | 126.483 |
| **Total measured per boot** | **1525.272** | **1497.468–1542.726** | **1542.726** |

Five clean inline boots on each side of the series gave offset medians
1509.63 and 1510.58 ms, usable 1710.63 and 1711.58. Combined clean
offset 1510.10 [1493.21–1541.56]. The 0106 median was 15.17 ms higher.
Clean boots have no first tick. The variation ahead of that tick on
the instrumented run could account for the gap, but this comparison
cannot isolate absolute probe overhead. Use matched instrumentation
for changes below, without subtracting an assumed correction.

The last column is additive within rounding. The medians are independent.
The 8.38 ms placement interval includes other work after decompression.
Direct output already avoids a full Image move. The tail includes the
export itself, final cache and handoff work and early kernel time.

| Nested file work | File bytes | Read bytes | Reads | Read ms | getfile ms |
|---|---:|---:|---:|---:|---:|
| Selector | 318 | 10,240 | 8 | 1.968 | 23.430 |
| KERNEL | 10,209,151 | 10,259,456 | 23 | 427.077 | 427.747 |
| initramfs | 445,157 | 461,824 | 11 | 21.461 | 21.572 |
| DTB | 49,090 | 62,464 | 10 | 4.606 | 4.678 |

The selector spent 21.46 ms inside getfile outside recorded reads.
initr_mmc took 5.47 ms, so charging all card setup to it would be
misleading. The three payload intervals totaled 483.65 ms, including
453.145 in successful reads and 0.853 inside getfile outside them.
The remaining ~29.65 ms precedes the individual requests. It cannot
all be called FAT, parsing or removable work. The compressed bytes alone
understate traffic by 80,346 bytes across the three requests.

#### Separating initialization from bypass

Two more offline builds use the same clean comparator, file ABI and
post-link checks. Give each an absent OUT directory. Repeat the guest
commands above with its own profile directory. Do not mix diagnostic
ABIs within a single input block.

* `--profile-init` applies 0107 after 0106. FIT 83d0e15a appends
  16 cells to boot-detail, eight for each init phase. The report splits
  init_r around its original two MMC ticks. Unpack all 35 cells, check
  each boundary against its neighbors and the enclosing phase and reject
  partial or mixed instrumentation. These are intervals through the named
  calls. Some include other work.
* `--profile-icache` also applies 0108. FIT 64941ba4 is a fixed experiment.
  ARM64 start.S assumes both caches and the MMU off. Call the linked
  icache_enable after the entry tick. Disable and invalidate before
  the completion tick. The ARM64 relocation routine skips invalidation
  with D-cache off. Leave data caching, translation, stack setup and
  relocation unchanged. check-ticks runs this pair of cache transitions
  at EL2 in QEMU, checks that only SCTLR.I changed and verifies the
  register was restored before relocating. It cannot validate the
  physical start state or device drivers.

The second probe adds 128 bytes of code before the hot file and decoder
paths. The cache experiment adds 64 more including 13 padding instructions.
Relative to the init probe, board_init_f stayed at 0xd798 and grew by
64 bytes. board_init_r, dm_init_and_scan, serial_init, fdt_next_tag,
fdt_getprop, sunxi_mmc_send_cmd and ulz4fn each moved by 64 bytes.
Both FITs are 371,449 bytes. The linked decoder and copy routines
still match clean bytes. Offsets control one confounder. The internal
branches in the instrumented functions and absolute cache sets can change.

Both init profiles reproduced byte for byte. The guest exercised the
linked export and all three memory maps passed placement and release
damage checks. On C, the first five 0107 boots took 1094.36 ms from
proper entry to the Linux clock vs 1093.98 on 0106. The extra boundaries
did not reproduce the large isolated decoder alignment effect.

**Reliability event outside the boot series.** After those five 0107
boots, a software lid wake and immediate resuspend at ~49 s uptime
lost SSH. The boot ID changed without a requested reboot. exFAT reported
an unclean unmount and ext4 replayed its journal. No panic record survived.
A similar restart occurred on another loader in the earlier game return
test. The cause is unknown. Paused the experiment. Verified the prefix,
exported C via card mode, verified the signed original release and user
hashes twice and ran non-repairing checks on the ext4 file and both
partitions. All exited zero. The handheld clock led the Mac, so ext4
reported future timestamps. Eject returned clean mounts. No further
lid transitions during the comparison. Do not count that restart as a
warm sample or infer production reliability from requested reboots.

Five fresh matched boots per block after export. Same SPL, BL31, boot
environment, control DTB and signed OS. Only the middle block enabled
early I-cache. Medians in ms, with per-boot ranges for the primary endpoints.

| Interval | 0107 | 0108 | Restored 0107 |
|---|---:|---:|---:|
| Counter to entry | 409.90 | 409.94 | 425.23 |
| Early init | 284.58 | 157.91 | 284.59 |
| ↳ initf_dm | 164.07 | 87.79 | 164.08 |
| ↳ baud and serial_init | 104.28 | 55.41 | 104.28 |
| ↳ after console_init_f through dram_init | 12.57 | 12.26 | 12.57 |
| Late init | 76.94 | 76.94 | 76.93 |
| ↳ heap complete through initr_dm | 50.20 | 50.20 | 50.19 |
| Payload reads | 453.10 | 453.07 | 452.94 |
| image_decomp | 64.43 | 64.39 | 64.46 |
| Proper entry to Linux | 1094.39 [1094.16–1094.72] | 967.03 [966.75–967.81] | 1093.93 [1092.97–1094.55] |
| Counter to Linux | 1504.61 | 1377.13 | 1519.16 |
| Linux to input / usable | 198 / 200 | 203 / 205 | 199 / 201 |
| Counter to usable | 1704.61 [1692.97–1718.09] | 1582.13 [1569.75–1617.77] | 1720.16 [1708.19–1734.86] |

Early init fell by 126.67 ms. The two dominant calls together fell by
125.15 ms. Even the slowest trial reached usable sooner than either
control's fastest boot. The end-to-end median improved by 122.49 ms
against the first control and 138.03 against the return. Count the
Linux-side 5 ms regression against the first control. Preserve its
three late storage observations too. The loop-to-ext4 interval grew
to ~404 ms from ~23, well after usable. No storage win credited.
These measurements support a scoped instruction-fetch change. They
cannot establish exact stall counts, cold behavior or B performance.

All 50 requested warm boots returned with distinct IDs, valid samples
and no failed units or autostart steps. The 10 original one-copy boots
(five before, five restored) gave 2039.55 ms median counter to usable
vs 1711.10 on 10 clean inline boots. Both had Linux input 204 and usable
205.5. Restored the original C boot area, verified the whole 16 MiB
prefix against the retained backup and matched the OS and user hashes.
B and the signed loader list were untouched. A final monitored software
wake, 20 s pause, sync and resuspend on the restored loader kept the
same boot and protected USB guard. This did not repeat the immediate
resuspend condition.

#### Clean cache window, offline

The measured cache build also wrote stage properties. Separate those effects
with the same pinned build inputs and a new OUT directory.

```sh
OUT="$profile" kernel/uboot-fast/build-one-copy-dram.sh --clean-icache
for ram in 512 1024 2048; do
    python3 -B kernel/rocknix/trim/check-release-boot.py --count-lz4 \
        --headroom "$profile" --trial early --ram-mib "$ram" "$image/Image" "$OUTPUT"
done
```

0109 wraps only board_init_f. Two builds matched (early FIT 0c1c9390,
371,017 bytes, same size as clean inline). Check the direct calls around
driver discovery and serial in the pinned link. The first experiment
copied all 13 padding instructions from 0108. That moved MMC and FAT by
68 bytes while the decoder moved by 64. With 12, board_init_f grew from
1192 to 1256 bytes at 0xd4d0. Driver discovery, serial, MMC, FAT, LZ4
and both copies all shifted by 64. The last five matched byte for byte.
All three guest maps passed with packs1, including rejection of damaged
release data. Approximate instruction counts were 45,738,960 for LZ4
and 64 for placement.

The guest skips board initialization. This establishes layout and downstream
compatibility only. Keep this experiment separate from all combined images
and signed loader lists. Before crediting any latency, compare clean inline
and 0109 on a recoverable board with the same card. Check entry state,
cold boots, smaller memory, held recovery, signed return and suspend.

#### What to try first

1. **Initialization has the largest demonstrated gain.** Try the measured
   I-cache change without probes in a separate review. Preserve serial
   recovery and errors. Serial initialization includes device lookup and
   probe activity. It cannot be interpreted as UART transmission time.
   Investigate pre-relocation driver-model traversal and console discovery
   before removing drivers. initr_dm discards the early device model and
   scans again with different requirements. Confirm each necessary device
   before narrowing either scan. No payload transfer is in flight during
   the 285 ms early phase and the current driver depends on later setup.
2. **Bypass has the largest identifiable gross budget inside proper.**
   Startup through selector took 398.575 ms, still 271.891 ms with early
   I-cache. Those are upper bounds on that portion only. Do not add the
   cache win to the full bypass budget. Retain BL31, live RAM and card
   negotiation, recovery, selection, signed updates, bounds, decode,
   cache transitions and FDT fixups. Measure replacement cost and any
   change to SPL loading separately. Neither the first interval nor the
   final 126.7 ms can be credited wholesale to bypass.
3. **Overlap beats the throughput-only ceiling in replay.** During decode
   TF1 has no outstanding payload reads. A single async reader could
   overlap the next independent LZ4 block and finally the auxiliary files.
   At most 64.455 ms of decoder work or 26.068 ms with auxiliary reads
   alone could overlap on this trace. Deduct fill, drain, contention,
   synchronization and verification. The polling CPU is occupied during
   reads. No second transfer can use the same controller simultaneously.
   Validate bounds, block sizes, checksums and output before handoff.
   Abort and drain on short I/O, timeout or error. Quiesce DMA and ensure
   cache coherency before reusing memory. No DMA driver or secondary CPU
   handoff has been validated in this loader.
4. **Reads are long but close to the mode limit.** Payload commands moved
   10,783,744 bytes at 23.80 MB/s. C reported High Speed SDXC under Linux.
   Assuming the same [25 MB/s limit](https://www.sdcard.org/cms/wp-content/uploads/2022/01/GWSTaiwan2022-1.pdf#page=26),
   the gap at fixed traffic is 21.795 ms, before protocol costs. This
   calculation does not establish the firmware clock. A faster bus would
   need separate hardware evidence.
5. **Keep independent LZ4 B7.** Serial time adds transfer and decode.
   With overlap, the slower lane, fill, drain and contention matter.
   [Hardware replay](../../tools/a53/README.md#parallel-kernel-loading)
   saved 77.88 ms on B/B and 90.47 ms on restored C/C using Linux direct
   I/O at 480 MHz. In the B/B compression test a faster
   isolated decoder lost the advantage with overlap. Smaller blocks were
   slower. Those times cannot be transferred to firmware. The 17,637,384
   byte Image costs at least 297 ms more to read uncompressed than the
   10,209,151 byte frame at 25 MB/s, far above measured decode.

A hardware attribution trial requires a separately authorized diagnostic
target with verified reader recovery. Retain the original prefix off-card,
check the whole prefix and exact release on return and validate recovery
and a signed update round trip before considering any loader change. No
diagnostic writes to the development card belong in the tuning command.

## One-copy candidate

The accepted fixed-XOR U-Boot loads the compressed kernel at `0x40080000`,
decompresses to `0x44000000`, copies it back, then moves it to the aligned
Linux entry at `0x40200000`. Build the two-byte candidate directly from that
accepted image:

```sh
python3 kernel/uboot-fast/build-one-copy.py \
  kernel/work/bird-fixed-xor-pair/fixed-xor-pair.bin \
  PATH_TO_SELECTED_RELEASE/KERNEL \
  kernel/work/bird-uboot-one-copy.bin
```

Extlinux now loads the compressed file at `0x40200000`, so the copy back
from the decompression buffer puts Linux at its existing entry address.
U-Boot skips the second copy. The builder verifies the exact accepted
bootloader and checks that the selected LZ4 kernel fits and can run at that
address. With Tier 1, the skipped copy is 21,954,560 bytes. The candidate
retains the accepted serial output, firmware, Linux handoff and compressed
input bound. Run the builder against the selected kernel before using a new
kernel with this candidate.

Use the backup, install and USB checks below. Compare matched warm boots of
the same release with `bird-bench.py boot` and `bird-bench.py boot-clock`.
The one-copy build uses the accepted boot clock and has no custom
`bird,boot-ticks` properties.

On 2026-12-11, five matched warm boots per image on Tier 1 brought back USB
SSH on every candidate boot. The median pre-Linux counter offset fell from
2,293 ms to 2,162 ms, and the median kernel-to-usable time was 266 ms before
and 262 ms after. The installed candidate (`e739931c…`) kept Linux at
`0x40200000` with the same kernel bytes.

One matched cold boot per image on the same Tier 1 release confirmed USB
SSH returned on both. Each run used an orderly power-off, at least 10 seconds
without a USB gadget, and a physical Power press with USB connected. The
pre-Linux counter offset was 2,321.5 ms on fixed-XOR and 2,221.9 ms with the
one-copy build. Linux-to-usable was 268 and 261 ms, respectively, and
Linux-to-storage-ready was 1,973 and 2,024 ms. The counter-based comparison
excludes the physical Power-button hold. Formal release acceptance remains
pending.

## Direct LZ4 output experiment

The screened one-copy firmware loads the LZ4 frame at `0x40200000`,
decodes at `0x44000000` and copies the decoded bytes back. Its ARM64
reservation also includes space beyond the file. On the pinned Tier 1
kernel the final copy is 21,506,056 bytes and the reservation is
21,954,560 bytes.

The direct variant stages the frame at `0x44000000` and decompresses to
Linux's existing entry at `0x40200000`. The output limit stops at the
input buffer, 62 MiB above the entry. The 17,563,981-byte input limit
and the FDT, initrd, DFU and script addresses stay unchanged. Only the
fixed LZ4 path skips copy-back. The original ARM64 header checks, memory
reservation and relocation decisions still run.

Use the pinned toolchain and fresh output paths. This command only builds
host artifacts. It verifies the one-copy FIT rebuild before applying
[`0104-direct-lz4.patch`](optional/0104-direct-lz4.patch), then checks
the selected kernel and the cache-enabled control. The assembler starts
from an empty DRAM record, with no unit-specific geometry.

```sh
image=kernel/work/rocknix-source-trim1-uart-a/build
out="$PWD/kernel/work/bird-uboot-direct-lz4"
kernel/uboot-fast/build-one-copy-dram.sh --direct-lz4 "$image/KERNEL.lz4"
OUT="$out-check" kernel/uboot-fast/build-one-copy-dram.sh --direct-lz4 "$image/KERNEL.lz4"
diff -rq "$out" "$out-check"
./run-host-tests.sh uboot-one-copy uboot-dram-cache uboot-quiet fixed-xor-decoder
python3 kernel/rocknix/trim/check-release-boot.py --direct-lz4 "$out" "$image/Image" "$OUTPUT"
```

`OUTPUT` is a local release build directory. The guest uses the supplied
Image's sibling `KERNEL.lz4`. A separate test executable runs the placement
fragment from the patched `booti.c`, with both image moves treated as
failures. It calls the compiled U-Boot format detector, decoder and
ARM64 placement routine at their linked addresses. Linux starts only
after every decoded byte matches the reference Image. The test supplies
an emulated memory map and environment, bypassing SPL, BL31, hardware
initialization, extlinux reads, U-Boot relocation and the real board
handoff. The test executable is never part of the firmware.

Two clean builds matched on all six outputs. The 411,977-byte firmware
(`e5105e55…`) differs from the screened control only within U-Boot
proper. The DRAM-cache SPL, BL31, control DTB, FIT layout and serial
settings are unchanged. Both release and profile packages passed with
the pinned, lean and FAT-only kernels. With the final reference byte
changed, the guest stopped in the test executable before Linux entry.

Keep this variant outside release authority. Follow the physical backup
and recovery procedure below before any hardware trial. Compare the
one-copy and direct variants on the same release with equivalent DRAM
cache states and verify USB, usable input, storage and application
readiness on each boot. Keep cold and warm samples separate.

### Inline LZ4 copies

The upstream decoder uses fixed-size copies for common short sequences.
The freestanding build calls the generic `memcpy` four times for 16, 8,
8 and 2 bytes. That routine loops byte by byte if either address is
unaligned. The inline experiment changes only the compiler options for
`lib/lz4_wrapper.o` in U-Boot proper. It keeps the original LZ4 source,
including its bounds checks and ordered copies for overlapping matches.

This relies on the H700 boot path. BL31 initializes SCTLR_EL2 with
alignment checking off. U-Boot enables the MMU before the main loop,
and the sunxi DRAM mapping from `0x40000000` is Normal memory. Both
decoder buffers are inside it. Do not use these options globally or
before the MMU is active. SPL has no LZ4 decoder.

Build both variants together so each test stub links against the matching
U-Boot symbols. Set `TOOLCHAIN` to the pinned H700 toolchain directory
if it is outside the default ROCKNIX build tree. Use fresh output paths.

```sh
image=kernel/work/rocknix-source-trim1-uart-a/build
out="$PWD/kernel/work/bird-uboot-inline-lz4"
OUT="$out" kernel/uboot-fast/build-one-copy-dram.sh --inline-lz4 "$image/KERNEL.lz4"
OUT="$out-check" kernel/uboot-fast/build-one-copy-dram.sh --inline-lz4 "$image/KERNEL.lz4"
diff -rq "$out" "$out-check"
for mode in direct inline; do
    python3 kernel/rocknix/trim/check-release-boot.py --count-lz4 \
        "--$mode-lz4" "$out" "$image/Image" "$OUTPUT"
done
```

The QEMU-only stub samples the virtual timer around the linked `ulz4fn`
call. With `-icount shift=0` each guest instruction advances virtual time
by one nanosecond. The result is rounded to timer ticks. The separate
byte comparison and Linux boot run outside this interval. SD reads,
cache behavior and physical time need a handheld comparison.

With the same `-9` frames, these are guest instructions per decode.
All three decoded images matched byte for byte and ran the release check.

| Image | Direct | Inline |
| --- | ---: | ---: |
| UART Tier 1 | 497,562,512 | 62,779,216 |
| Lean | 483,036,144 | 60,918,528 |
| FAT-only | 464,392,528 | 58,626,928 |

On UART Tier 1, `-12 --favor-decSpeed` took 60,913,232 instructions
inline but added 56,912 bytes of SD traffic. Keep the pinned encoding
until end-to-end timings justify changing it. The firmware is offline
only and still needs the full backup and recovery procedure before a trial.

## Aligned kernel frame (offline)

Tier 1 normally compresses the entire Image with LZ4 level 9. The
embedded recovery archive already uses Zstandard. Encoding it again
adds literal lengths and makes the decoder walk mostly incompressible
data. `pack-aligned-lz4.py` uses a standard uncompressed LZ4 block for
the interior of that archive. It leaves the header and tail in ordinary
compressed blocks so the raw copy starts on an eight-byte boundary in
both buffers. No padding enters Linux. The single frame retains the
original content checksum and independent blocks.

Build from the two pinned Tier 1 outputs with LZ4 1.10.0. Choose fresh
output directories. `OUTPUT` is a packaged release as in the
[guest boot check](../rocknix/trim/README.md#packaged-boot-check).

```sh
set -eu
base=kernel/work/rocknix-source-trim1-prescan
trial=kernel/work/aligned-lz4
for suffix in a b; do
    python3 kernel/uboot-fast/pack-aligned-lz4.py "$base-$suffix/build" "$trial-$suffix"
    lz4 -dc "$trial-$suffix/KERNEL.lz4" | cmp - "$base-$suffix/build/Image"
done
cmp "$trial-a/KERNEL.lz4" "$trial-b/KERNEL.lz4"
./run-host-tests.sh fixed-xor-decoder
for mode in direct inline; do
    for image in "$base-a/build" "$trial-a"; do
        python3 kernel/rocknix/trim/check-release-boot.py --count-lz4 \
            "--$mode-lz4" kernel/work/bird-uboot-inline-lz4 "$image/Image" "$OUTPUT"
    done
done
```

Results with the `prescan` kernel and release launcher. The last two
columns count QEMU guest instructions inside the linked decoder.

| Encoding | Bytes | Direct | Inline |
| --- | ---: | ---: | ---: |
| Level 9 control | 10,209,151 | 382,165,520 | 48,399,728 |
| Level 12 | 10,181,309 | 399,437,168 | 49,547,408 |
| Level 9 with aligned raw block | 10,204,913 | 376,703,792 | 48,763,280 |

The raw block starts at frame offset 8,399,704 and Image offset
14,829,336. Splitting exactly at the archive boundaries left one end
unaligned and took 385,387,648 direct instructions. The aligned form
saved 1.43% on direct but cost 0.75% on inline. The exact decoder source
also passed the host sanitizer test at both the actual frame length
and the installed 17,563,981-byte bound. Keep the control pinned until
a separate hardware comparison covers SD transfer, decode and handoff.
This packer produces no bootloader, selector or deployment manifest.

## Original combined candidate

> Superseded. This build failed on hardware. Its estimates were replaced by
> the isolated trials above. Kept for the tick names, recovery and tooling.
>
> Likely cause: it also enabled the arm64 `memcpy` and `memmove`. In a QEMU
> A53 the early baud rate lookup copies seven bytes through them before the
> MMU is on and takes an alignment abort (ESR `0x96000021`). Generic copies
> got past it. The arm64 `memset` uses `dc zva`, which also faults on that
> memory. The configuration now keeps all three generic. Never traced on hardware.

This directory builds a faster birdOS U-Boot from upstream v2026.01, the ROCKNIX
H616 DRAM patch and two small birdOS patches. It replaces the hash-chained
transform scripts for new work: the accepted resolved config is
[`base.config`](base.config), and every birdOS change is a readable patch or a
line in [`bird.config`](bird.config).

## What it changes

| Change | Why | Expected effect (estimate until measured) |
|---|---|---|
| booti runs the kernel where LZ4 decompressed it (0x44000000) | Stock booti decompressed to 0x44000000, copied the 31 MB Image back to 0x40080000, then relocated it again to 0x40200000 with U-Boot's generic overlapping `memmove`, which copies **one byte at a time** | Two 31 MB copies gone, roughly −50 to −150 ms |
| Silent U-Boot console | 115200 baud costs about 87 µs per character and U-Boot printed about 1 KB per boot | Roughly −90 ms |
| `kernel_comp_size` fixed at 0x3f80000 | LZ4 stops at the frame end mark, so the bound only has to be large enough. The kernel sits at 0x40080000 and the output at 0x44000000, so any frame up to 63.5 MB fits | **Kernels no longer need a paired U-Boot.** The kernel-trim work can ship any size without touching the bootloader |
| `/chosen/bird,boot-ticks` | ARM counter values at each pre-kernel step, handed to Linux | Every boot reports its own pre-kernel breakdown in `bird-bench boot` (`uboot_*` metrics, ms from counter zero) |

SPL and BL31 are byte-identical to the accepted fixed-xor pair (SPL
`0bef5378…`, BL31 `43100931…`). DRAM init, the BROM-facing code and TF-A do
not change, so the realistic failure mode is U-Boot proper not reaching Linux.

The ticks, in order: `uboot_init_f` (reset to U-Boot proper: BROM, SPL, DRAM
init, FIT load, BL31), `uboot_init_f_done`, `uboot_init_r` (after relocation),
`uboot_main_loop`, `uboot_file0..` (each sysboot file finished loading:
extlinux.conf, then the kernel, initramfs and DTB on the pinned sysboot
path, with sizes in `/chosen/bird,boot-file-bytes`), `uboot_booti`,
`uboot_decompressed`, `uboot_kernel_placed`, `uboot_fdt_fixup` (just before
the jump).

On instrumented builds, bird-bench reports intervals between markers
from the same boot. For example, `uboot_file0_to_file1` includes parsing
the selector, opening the kernel and reading it. The report also names
the kernel, initramfs and DTB load intervals and the DTB-to-booti gap
when exactly four recorded lengths match the installed manifest in
sysboot order. These include intervening work, so they cannot isolate
SD transfer time. Partial series omit the affected intervals. `uboot_booti_to_decompressed`
includes booti setup before decoding. `uboot_decompressed_to_kernel_placed`
includes any remaining moves and image checks. `uboot_kernel_placed_to_fdt_fixup`
ends at the board fixup. The clock origin, first visible frame and
remaining handoff time require separate evidence. Missing markers have
no derived interval. A malformed or backwards record contributes no
stage metrics. The original raw properties remain in the JSON sample.

## Prebuilt images

Built in the cloud with Ubuntu's aarch64 GCC 13.3, from the accepted image
`ae2518e9…` (fixed-xor pair). Copies are in the project files under
`uboot-fast/`:

| File | SHA-256 |
|---|---|
| `bird-uboot-fast.bin` (silent) | `0509e57d3637c0334c0b3d1ced575d0518b5f9d6a24e1ea297255f7acea9ad0a` |
| `bird-uboot-verbose.bin` (same, serial console on, for debugging) | `02ff9c073bdb63caed4a2d89b1675b0ba28a58fef5a96d2580b888a4f0105154` |

Rebuild with `kernel/uboot-fast/build.sh` (see its header; Docker on macOS).
Two builds from the same inputs are byte-identical.

## Install on the device (no Mac card writes)

For layout A, verify board and card against the private inventory.
Check the selected signed OS on both loaders and compare the complete
16 MiB prefix with [the maintenance check](../../docs/OFFLINE_UPDATE.md#separate-reader-comparison).
Keep the original card-specific backup off-device. For B/B, use the
[installed experimental identity](../../docs/BOOT_CONTRACT.md#the-safe-mode-loader-on-b-experimental)
and keep the current loader. The inline hash identifies an earlier
recovery image. Neither ordinary updates nor the historical fixed-XOR
procedure below applies to B/B in its current state.

U-Boot lives in raw sectors from byte 8192 up to the first partition (16 MiB),
outside every filesystem. The device can rewrite it itself:

```sh
scp kernel/work/bird-uboot-one-copy.bin firmware/bird-uboot-flash.sh root@DEVICE:/run/
ssh root@DEVICE 'sh /run/bird-uboot-flash.sh write auto /run/bird-uboot-one-copy.bin'
scp 'root@DEVICE:/run/uboot-backup-*.bin' kernel/work/   # BEFORE rebooting
ssh root@DEVICE reboot
```

`write` refuses to run without first saving the current 1 MiB U-Boot area,
writes the new image padded with the card's own bytes, reads it back and
compares. `/run` is tmpfs, so copy the backup to the Mac before the reboot.
The same script works on the Mac with the card in a reader
(`sudo firmware/bird-uboot-flash.sh write /dev/rdiskN IMAGE`).
Use the one-copy image for the first retest. Keep the saved fixed-XOR image
available until the handheld boots to the menu and USB SSH responds.

## Verify

1. The device boots to the menu. If it does, U-Boot did its job.
2. `./bird-usb.sh snapshot` returns on a new boot ID with all readiness
   markers. On builds with tick instrumentation, the first 64-bit value
   in `/proc/device-tree/chosen/bird,boot-ticks` is 24000000.
3. Compare `./bird-bench.py boot -n 20` runs against the accepted U-Boot on
   the same release before production acceptance. The `uboot_*` rows on
   instrumented builds break down pre-kernel time.
4. Use `./bird-reset-origin.py -n 5` to check the counter origin separately
   when reporting absolute reset-to-Linux time.

The 2026-12-11 RG34XX-SP screen used Tier 1 release `v6.23-stage12-tier1` and
two identical local fast builds (`dd6732a1…`). The SPL, BL31 and control DTB
matched the fixed-XOR pair. The raw write verified, then the device timed out
after 120 seconds with no new boot ID or USB gadget. This run produced no
pre-kernel timing data. The recovery copy was saved and independently hashed
before the write. The DRAM-cache image stayed in the host workspace.

## Recovery

If the device does not reach the menu after the write (black screen, no USB):

1. Take the card out and put it in the Mac.
2. `diskutil list` to find the card (`/dev/diskN`).
3. `sudo firmware/bird-uboot-flash.sh restore /dev/rdiskN kernel/work/uboot-backup-….bin`

If the backup was lost, the accepted pair itself restores the old U-Boot:
`sudo firmware/bird-uboot-flash.sh write /dev/rdiskN kernel/work/bird-fixed-xor-pair/fixed-xor-pair.bin`
(its size bound is 0x10c014d, so pair it only with the matching kernel or a
smaller one), or the existing `mac-install-*` restore actions.
Nothing outside the U-Boot area is ever written, so the BIRD and STORAGE
partitions are untouched in every case.

## Is the boot clock right? (12.1 step 3)

The pre-kernel numbers so far all come from the ARM counter: the August
bootstage trace (2.63 s reset to `boot_jump_linux`) and the 2026-12-10
`boot-clock` offsets (2.78 s and 2.81 s from counter zero to Linux's boot
clock). Those two agree with each other. What does not fit is the 2.78 s
stopwatch for the whole power-to-usable path, which would leave only about
1.6 s before Linux. Either the counter does not start at SoC reset, or the
stopwatch started late (for example at the first light rather than the key
press).

`bird-reset-origin.py` settles it for warm resets without a stopwatch or video.
The device streams 1 ms heartbeats over USB SSH, syncs, remounts read-only and
resets itself with sysrq; the Mac stamps the last heartbeat on arrival. After
the reboot the Mac stamps a few boot-clock readings, which gives the true
reset-to-Linux time on the Mac's clock, and `bird-bench boot-clock` gives the
counter's claim. `counter_origin_error_ms` near zero means the counter starts
at reset and every `uboot_*` tick is an absolute time since reset. The PMIC
power-key path of a cold boot still needs the one 240 fps video from 12.1.

## Stage 2: probe DRAM once, then boot fast (optional, rebuilt SPL)

The H616 SPL auto-detects rank, bus width, columns and rows by running the
full DRAM controller and PHY training four to six times before the final one.
The RG34XX-SP ships in more than one RAM configuration, so the result cannot
be compiled in. Instead:

1. **First boot** detects as today. SPL carries an empty `BIRDDRAM` record.
2. **Linux records it once.** `bird-dram-cache.py record` (run as root on the
   device) reads the geometry SPL just configured back from the DRAM
   controller, and the SoC's unique ID from the SID block, both read-only
   through `/dev/mem`. It writes them into the record in the card's SPL.
   It is a no-op when the record is already current, so it can run on every
   boot.
3. **Every later boot** checks the record (magic, checksum, SoC ID matches
   this chip, plausible values), trains once with it, then checks for
   address wraparound at power-of-two offsets. SPL falls back to full
   detection when a check fails or training returns an error. Moving the
   card to another device fails the SoC ID check, so that device detects
   and records its own geometry.

Write safety: the record has a balance word that keeps the SPL's eGON checksum
unchanged, and is 64-byte aligned so it never straddles a sector. Recording is
one 512-byte sector write, read back afterwards. `bird-dram-cache.py clear`
returns the card to the exact original bytes. A second bootloader copy at
256 KiB (the boot ROM's fallback location) does not fit: the image is 407 KB
and would overlap the first copy.

Build from the verified one-copy image with `kernel/uboot-fast/build-one-copy-dram.sh`.
Set `TOOLCHAIN` to the accepted ROCKNIX H700 toolchain and `ONE_COPY` to
the verified image if using another path. The builder checks an exact
unmodified SPL rebuild first. It then combines the cache-enabled SPL with
the byte-identical one-copy FIT, including U-Boot proper, BL31 and the
control DTB. The output starts with an empty cache.

Save the installed 1 MiB bootloader area to the Mac before installing with
`bird-uboot-flash.sh write`. Cold boot with the empty cache and collect
`bird-bench.py boot-sample`, `bird-bench.py boot-clock` and
`bird-dram-cache.py status`. Run `bird-dram-cache.py record` once over SSH
and repeat the same cold boot. Confirm USB SSH returns both times and
compare the counter offset, the detected geometry and Linux's `MemTotal`.
The recorder cross-checks the controller against the memory size passed to
Linux. For recovery, restore the saved one-copy bootloader area on the Mac.

On 2026-12-11, the cache-capable image (`dd89f16c…`) passed a cold boot
with each record state on the same Tier 1 release. USB SSH and all readiness
markers returned both times. The live controller and the boot device tree
agreed on 2,048 MiB. Linux reported 2,038,716 kB of `MemTotal` in both boots.
The verified write modified only the cache record and preserved the eGON
checksum. The pre-Linux counter offset was 2,122.9 ms with an empty record
and 2,131.7 ms with the record populated. Linux-to-usable was 265 and 263 ms,
respectively. A complete 32 MiB `memtester` pass succeeded with the record
populated.

Four alternating warm boots per state returned USB SSH every time. The
median pre-Linux counter offset was 2,182.9 ms empty and 2,116.5 ms
populated. Median counter-to-usable was 2,443.9 and 2,390.1 ms, respectively,
and Linux-to-usable was 259.5 and 275.0 ms. The cold pair showed a 6.8 ms
increase in counter-to-usable and the warm series showed a 53.8 ms decrease.
Cold speedup remains unproven. The populated cache remains installed on the
test unit.

## Optional quiet SPL and BL31 comparison

The original experiment used the cache SPL. To isolate early logging
on the live-detection e739931c control, use the same toolchain and
TF-A sources below with `--quiet-live` in two fresh OUT directories.
The two local builds matched. The SPL-only (ea4d0300), BL31-only
(d22b552f) and both (d33e9a91) variants preserve the control U-Boot
proper and the 17,563,981-byte limit. The recipe compares the DRAM
object before and after and checks the live SPL, including an identical
eGON length, valid checksum and absence of cache records. The expected
success banners disappear and voltage and PMIC errors remain. Keep
these offline pending a hardware serial trace and matched cold timing.
They are outside the signed update verifier's trial loader list.

### Older cache-enabled experiment

The one-copy tests kept early serial output to diagnose failed boots. The
opt-in `--quiet-set` build removes the SPL banner, RAM size and boot-source
messages and lowers BL31 from notices to errors. It produces separate
`bird-uboot-quiet-spl.bin`, `bird-uboot-quiet-bl31.bin` and
`bird-uboot-quiet-both.bin` images for comparison. All start with an empty
DRAM record. The builder requires the exact cache-enabled control above,
an unchanged DRAM object and an exact rebuild of the original BL31. The
one-copy U-Boot, control DTB, FIT layout and Linux load address stay fixed.

The control's format strings predict 95 SPL and 231 BL31 serial bytes for
a successful 2 GiB TF1 boot including CRLF. That is 28.3 ms on the wire
at 115200 baud, 8N1. Actual output and overlap with boot work are unmeasured.

Use the same inputs as the cache build, the pinned local Docker image and
the [TF-A v2.12.0 tarball](https://codeload.github.com/ARM-software/arm-trusted-firmware/tar.gz/refs/tags/v2.12.0)
at `kernel/work/atf-2.12.0.tar.gz` or `ATF_SOURCE`. Start with fresh outputs.

```sh
kernel/uboot-fast/build-one-copy-dram.sh --quiet-set
OUT="$PWD/kernel/work/bird-uboot-quiet-check" kernel/uboot-fast/build-one-copy-dram.sh --quiet-set
diff -rq kernel/work/bird-uboot-quiet kernel/work/bird-uboot-quiet-check
./run-host-tests.sh uboot-quiet uboot-dram-cache uboot-one-copy
```

Two clean host builds matched on all nine files, including the screened
control (`dd89f16c…`) and combined quiet image (`31418e6f…`). The quiet SPL
moves the cache from byte 36,928 to 36,800. The recorder finds it by magic.
The Tier 1 release verifier still excludes all quiet variants.

Before a hardware trial, save and verify the current 1 MiB backup on
the Mac as above. Screen each stage separately before trying both. Compare
warm and cold `bird-bench.py` results on the same release with matching cache
states, checking memory size, interactive menu and USB SSH every time.
Restore the saved area including the original record after the trial.

## Findings that shape what comes next

- **Card throughput.** The live full DTB declares 150 MHz max, a four-bit
  bus and no 1.8 V switching. Linux reports High Speed. The mode limits
  the theoretical rate to 25 MB/s. The sunxi U-Boot driver uses PIO.
  The [C hardware measurements](#hardware-attribution-on-spare-c)
  include actual read time and byte counts. Recheck each pairing.
- **Kernel compression is open again.** With equal placement, a zstd kernel
  beat LZ4 on B with the jump candidate. See
  [P1b](../../docs/BOOT_CONTRACT.md#p1b-a-zstd-kernel-decoded-while-it-is-read-experimental-measured-on-b).
  Installed loaders need independent LZ4 blocks. For them keep level 9:
  level 12 saves 35 KB and adds 71,000 match sequences, with no paired
  hardware timing.
- **Falcon mode (SPL straight to Linux).** The [warm C screen](#what-to-try-first)
  exceeds the 150 ms investigation threshold. SPL is at 37 KB of a
  48 KB limit and runs without the data cache. Keep LZ4 and account
  for MMU setup. spl_atf passes the MPIDR to BL33 in x0, so the Linux
  entry and DTB handoff must change. Preserve dynamic bootargs, initrd
  range and detected memory. Never charge all of FAT and extlinux to
  bypass without measuring a compatible replacement.
- **Kernel side.** Tier 1 already disables KASLR and relocation. The
  screened one-copy and direct variants retain the original 17,563,981-byte
  compressed limit. The failed combined build and the new
  isolated limit trials are outside that hardware evidence.

## Closed-lid checks on the live-probe builds

For the [warm screen on B](../../docs/history/ROADMAP_2026-12.md#layout-a-bootloader-readiness-2026-12-12)
the 62 MiB one-copy build isolated the limit change, direct omitted
the final copy, and inline changed only decoder copy generation from
direct. The original OS and kernel were selected for all speed tests.
Do not use counter timings as power-button results.

After the final warm boot, direct and inline each reported 2,038,780 KiB
to Linux. Three bird-bench memory samples at 45/50/55 seconds on one
boot per build gave summed PSS in KiB of 66389/66388/66476 and
66462/66465/66538. Both had one core online and backlight power 4.
The launcher's ARM runtime harness passed on both builds
with simulated I/O, including queued launch, replacement and cancellation.
A separate reboot after the checks took 718/738 ms from SSH acknowledgement
to last USB reply. Neither time measures physical power loss.

With the lid closed the normal sleep helper grabs input, so a first
injected A press did nothing. On inline, a temporary wake through the
existing helper allowed a real menu test with the physical lid still
closed. Volatile copies covered save, auto-state and menu data. An
injected A press to the first observed KMS framebuffer log took 2558 ms.
RetroArch loaded the auto-state and reported 344 frames with zero drops.
The exit helper to menu marker took 542 ms. The same selection and evdev
ownership returned. A reboot released the open volatile state directory
and the original hashes matched. These are single functional checks.
The card's embedded catalog is empty until the card index loads.
Physical pre-storage selection, cancellation and button-to-photon
timing remain open.

The restored control repeated the same checks on B. PSS was
66734/66749/66822 KiB, simulated queued input passed, and the reboot
measurement was 753 ms. The game loaded a copy of the original save,
reached the framebuffer log at 2586 ms and returned to the same menu
selection in 542 ms with 341 frames and zero drops. The device then
restarted unexpectedly before the test could request its cleanup reboot.
USB timed out, the boot ID changed, exFAT reported an unclean unmount
and ext4 recovered its journal. No persistent panic record was available.
This occurred outside the 20 warm boots. The cause remains unknown.

After the restart all original game, save and state hashes matched and
the temporary mounts were absent. A separate OS-requested USB export
allowed read-only checks of the ext4 image, exFAT and FAT. All three
passed, as did the signed installation and user hashes before and after
the checks. Whole-disk eject automatically rebooted the unit with clean
mounts, intact prefix and correct input ownership. Before promotion,
isolate wake, game return and lid resuspend with external logging.

### Isolating the restart

With the original cards back in place, streamed kernel events and changes
in CPU, governor, display and game state to the Mac. B completed three
idle wake and resuspend cycles. Then B and C each ran one closed-lid game
cycle using the normal bird suspend wrapper, injected input and volatile
copies of game and menu state. Each stayed awake at the menu for 20 s
after exit, synced, resuspended to CPU0 and stayed on the same boot for
at least another 16 s. No warning or panic appeared in the streams.

| Pair | OS | Input to KMS log (ms) | Exit helper to menu (ms) | Frames pushed / dropped | Cleanup reboot Linux input / usable (ms) |
|---|---|---:|---:|---:|---:|
| B with B | full | 2646.50 | 587.22 | 324 / 0 | 198 / 200 |
| C with C | packs1 | 2585.37 | 583.42 | 343 / 1 | 204 / 206 |

Repeated once per pair without the 20 s pause. Read back the prefix
as the cores parked. B and C returned in 588.59 and 542.76 ms, with
336/0 and 339/1 frames pushed/dropped. Neither restarted unexpectedly.
Cleanup reboots reached input/usable in 201/203 and 204/206 ms.
Both returned to the previous selection with input ownership. Requested
reboots released the test mounts. The original data and prefixes matched.

One more cycle per original pair used the suspend provider directly
as in the failed run. After game exit, sync and immediate resuspend,
both stayed on the same boot. B and C returned in 541.29 and 582.66 ms,
with 338/0 and 343/0 frames pushed/dropped. The subsequent requested
reboots reached input/usable in 202/204 and 205/207 ms. No warning or
panic was captured. A USB stream can miss a final panic on reset.

The B with Card C repeat stopped before gameplay. SSH recognized
the host but declined the Mac's key, including after reboot. Held
recovery exported Card C. The authorized public key matched, signed
files and user hashes passed, and read-only checks of FAT, exFAT and
ext4 passed. Ejected the whole disk. No changes to authorization.
Back on the three matching pairs, SSH worked with the same key. The
previous SSH journal was volatile. Capture server diagnostics during
the next transfer before attempting another game. Keep the reader
available. Neither the restart nor the SSH refusal has a proven cause.
