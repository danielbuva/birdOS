# First loader stage on the RG34XX-SP

**Host work on `codex/first-stage` from `c14b54f`, 23 December 2026.**
[Loader 1](#decision-for-dani-on-loader-1) and
[Loader 2](#decision-for-dani-on-loader-2) have each been built twice,
checked and saved for review. The [offline study](#remaining-work-before-proper)
ranks the remaining work. Next is dani's separate decision on each
trial on B. Neither proposal has a measured boot time.
The installed and accepted loader remains `fe50103b`. No card or handheld
is involved in this run.

## Evidence

The endpoint is the first **U-Boot proper** marker on the ARM counter. The
[earlier B runs](PAPERPLANE_BOOT.md#measured-on-b-2026-12-22) used each
firmware's own marker. Keep cold starts separate. Emulation checks order,
placement and error paths. It cannot measure latency.

| Evidence | What | Result |
| --- | --- | --- |
| Measured | B, birdOS `fe50103b`, [dani and Claude's bench record](LPDDR3.md) | 371.8 ms median on 60 restarts. Five power-ons by dani gave 491.5 ms [489.9–508.3] |
| Measured | B, PaperPlane 0.1.0, [dani and Claude's SSH record](PAPERPLANE_BOOT.md#measured-on-b-2026-12-22) | 169 ms [168.7–169.4] on 12 restarts. One power-on gave 285 ms |
| Measured | B, same [PaperPlane restart record](PAPERPLANE_BOOT.md#their-first-stage-step-by-step) | ROM 28.1 ms, clocks and rails 22.5, RAM 22.4, card setup 22.5, reads 60.3, handover 5.3, BL31 to proper 7.9 |
| Measured | C alone, `fe50103b`, [dani's build 13 log](../kernel/boot-logs/README.md#build-13-on-c-stage-by-stage), USB restarts on external power | 451.0 ms [425.3–475.2], n=12. The difference from B's separate restart median is 79.2 ms |
| Counted | Rebuilt `fe50103b` on the Mac | 474,169 bytes. A 40,960-byte SPL followed by a 433,209-byte FIT |
| Counted | SPL header and link offsets | 37,560 bytes through the linked end, including the 96-byte eGON header. 3,400 bytes remain in the ROM read |
| Counted | Embedded images, SPL replay | 848 sectors in 2 reads. All 431,209 payload bytes copied one byte at a time |
| Counted | Saved SPL bus reset | Two linked sites request 20,000 µs, one on the setup path and one on bus recovery. Setup executes one reset in each register replay |
| Counted | `fit-direct` in isolation | 475,136 bytes. 849 sectors in 5 reads. Only the 35,848-byte control DTB moves, 8 bytes at a time |
| Counted | QEMU SD cases | 29 baseline and 53 direct, including each read failed separately in all 7 SD modes and a preinitialized control |
| Counted | Register replay of rebuilt `50e09ff4` | 42 starts from `_main` to BL31 or `hang`, with each read partly corrupted in each mode |
| Counted | SPL reset, `e8dcdf41` | 20,000 to 2,000 µs per call. 42 paired traces, including 3 with a second reset. Still 37,560 bytes used |
| Counted | `spl:card-icache` with the same direct FIT | 37,640 bytes through the SPL end, up 80. The pad is 3,320 bytes. Two writes to SCTLR_EL3, two IC IALLU instructions |
| Counted | Loader 1, two identical full builds | 475,136 bytes, 37,800 through the SPL end. The pad is 3,160 bytes. 10 counter reads for 6 samples on a normal start, 56 bytes of existing SRAM padding and a 48-byte property |
| Counted | Handoff compatibility for each proposal against `fe50103b` | 4 SRAM and proper combinations plus 8 absent or malformed records. Both bench readers agree on shared metrics |
| Counted | A53 layout of the accepted, reset, cache and marked SPLs | 34,448, 34,448, 34,528 and 34,688 bytes of linked text. The final two versions of proper both have 254,560 bytes of text across two sections |
| Counted | A53 instruction visits after RAM setup, one successful scripted SDHC start per build | 3,353,551 accepted, 791,911 direct, 791,911 reset, 791,931 cache, 791,992 Loader 1. CPU reads from the FIFO for firmware sectors rise from 108,544 to 108,672 words |
| Counted | Loader 1 plus SPL DMA, same scripted card | 39,440 SPL bytes used, 1,520 spare. 84,587 instruction visits, 512 FIFO words and 432,640 bytes via 15 descriptors. Still 849 sectors |
| Counted | Linked SPL `7a2c0421` | 42 RAM trace pairs, 42 SD register cases and 174 extra DMA replays passed |
| Counted | Quiet BL31, 41,065 bytes | Four changed instructions. Normal UART writes fell from 231 bytes to zero. With the tree missing the 30-byte diagnostic remains |
| Counted | BL31 reference ELF | 36,864 bytes of text. LLVM and the A53 optimizer agree on 936 branch targets, 367 backward targets and 266 call targets |
| Counted | A53 visits from `bl31_main` to GIC setup with a ready UART, excluding two extension calls | 19,839 to 5,091, same 5,091 outside the logger |
| Counted | A53 visits after DRAM and before the first sector request | Accepted 5,667, Loader 1 5,682, DMA 6,564. All three request 6,310 µs of delays here and none in the remaining SPL path |
| Counted | Short card waits, SPL `70f76880` | 39,744 bytes used, 1,216 spare. Six delay requests total 461 µs on the first ready reply, down 5,849 µs. Full attempt still requests 6,310 µs |
| Counted | A53 instruction visits, same SDHC model | 6,625 before the first request and 78,038 from there to BL31. Total 84,663, up 76 from the DMA build. BL31, FIFO and DMA counts unchanged |
| Counted | Loader 2, two identical full builds | 475,136 bytes. 42 RAM pairs, 42 SD cases, 176 extra DMA cases including two shared timeout checks, and 47 setup scripts passed |
| Counted | A53 placement stores, all four negotiated modes | Accepted 431,209 byte stores. Loader 2 made 4,481 eight-byte stores, all for the control tree. Its 434,688 transferred bytes include 3,415 outside the payloads |
| Counted | Loader 2 SD data frames, excluding commands and gaps | 884,658 clocks on four lines, 3,492,786 on one. Accepted 883,616 and 3,488,672 respectively |
| Counted | Separate pinned source builds for the RAM fixture | Four 40,960-byte SPLs. Seven geometries for both types, three slow strap replies and one refused voltage. The quiet strap SPL reproduced the accepted `029319b0` |
| Counted | Loader 2 payloads | 41,065 bytes of BL31, 354,360 of proper and 35,848 of control DTB. Respectively 81, 693 and 71 sectors |
| Counted | BL31 runtime tree fixup, seven moves with identical source and destination | Accepted 158,028 bytes and 1,082,844 instruction visits in the whole fixup. Both proposals 158,340 bytes and 1,084,404 visits |
| Counted | In-memory trial with 4,096 trailing zeros removed from the control tree | Eight fewer sectors needed. BL31 fixup 1,063,924 visits and 154,244 bytes moved in place. Same 31,746 packed bytes with either BL31 |
| Counted | Linked card identification through speed selection, first reply ready | 14 commands at the 400 kHz setting. 2,230 frame clocks with four lines selected, 2,614 with one |
| Counted | Inserting 54 busy ACMD41 replies in both four-line replays | 122 commands, 12,598 frame clocks. Delay requests total 60,310 µs on `fe50103b` and 3,161 µs on Loader 2 |
| Counted | Two modeled 2 GiB LPDDR4 shapes, accepted SPL through `board_init_f` | Four and five geometry attempts. Requested delays total 25,293 and 26,596 µs. Loader 2 requests 7,293 and 8,596 µs |
| Estimate | Sensitivity of `fe50103b` to 54 extra busy replies | 54 ms more requested waits plus 25.92 ms for the extra frames at 400 kHz. No observed poll count for either unit |
| Estimate | B restart floor in the [brief](FIRST_STAGE_BRIEF.md) | About 68 ms for ROM, live RAM and data frames alone (28 + 22 + 18). Of the remaining 32 ms to 100, clocks and rails, ready-card setup and quiet BL31 might use about 18 (4.5 + 6 + 7.9) |
| Estimate | Loader 2, ready four-line card | 5.575 ms of identification frames at 400 kHz plus 0.461 ms requested waits. Excludes idle clocks, turnaround and software costs |
| Estimate | Four-line 50 MHz data frames alone | 14.44 ms for proper, 1.48 ms for its tree. Removing 64 KiB would save 2.67 ms of frame time. Removing 4 KiB would save 0.17 ms |
| Estimate | Loader 2 frame time at the requested rate | 17.69 ms at four lines and 50 MHz, 35.39 ms at four and 25, 69.86 ms at one and 50, 139.71 ms at one and 25 |
| Estimate | Short card waits | Up to 6 ms from the brief. A second setup can cost more than the first saves |
| Estimate | Card controller reads | About 30 ms saved from the brief. No real card used here |
| Estimate | UART line time | About 20 ms for 231 bytes at 115,200 baud with 10 bits per byte. Device saving unmeasured |
| Estimate | Stage marks | Under 0.1 ms from the brief, unmeasured |
| Estimate | Instruction cache | No isolated time estimate. The model has no cache contents or device timings |
| Estimate | SPL reset on the normal path | 18 ms saved if the PMIC responds normally |
| Estimate | [Direct reads alone](LOADER_START.md#the-estimate) | 55 to 125 ms saved on an ordinary start |
| Estimate | B restart targets from the [brief](FIRST_STAGE_BRIEF.md#goal) | About 157 ms for Loader 1 and towards 100 ms for Loader 2 |

## Step 0 — reproduce the accepted loader

The [build recipe](../kernel/uboot-fast/README.md#build) uses the pinned
compiler, U-Boot and TF-A archives and ROCKNIX patches from the Mac.
Running it unchanged in this worktree gave
`fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe`.
`cmp` matched the saved file byte for byte. Both ROCKNIX reference checks
passed. The saved loader passed [FEL placement](../kernel/uboot-fast/check/fel-image.py) and
[SD replay](../kernel/uboot-fast/check/spl-read.py). I also failed each read
in each card mode and the preinitialized control. All stopped as expected.

The linked SPL reports `_end - _start = 0x9258` at file offset `0x170`.
The bytes after `0x60 + 0x9258` are all zero. This gives a different used
length from the brief. Keep the 40,960-byte limit and check each linked
image independently. The FIT starts at LBA 96.

## Loader 1

### Direct reads

I checked the existing [`fit-direct` proposal](LOADER_START.md#trial-on-b)
(`50e09ff40a20570e951d15e61e0a71d0408a615fa9a2654c60ee8e656c3fd7ff`)
against `fe50103b`. The SPL, BL31 and proper matched byte for byte. Only
`fit,align` and `fit,external-offset` changed in the control DTB. The old
embedded layout put each part four bytes off an eight-byte boundary. Sector
alignment now lets the same SPL read the executables directly.

The expanded SD replay found BL31 at `0x40000000`, proper at `0x4a000000`
and its tree at `0x4a056838`. Either header failure, a BL31 failure or a
proper failure returned an error. SPL ignores a failed tree read, but the
last sector of proper cleared even a pre-existing DTB header. Withholding
that sector tail in a negative control made the check fail. FEL placement
passed. The rebuild matched the saved proposal byte for byte.

For the second check, `spl-read.py --linked` takes a package directory.
It first matches the ELF to the SPL on disk, then runs both U-Boot
drivers against simulated I²C and Sunxi MMC registers. Only after the
linked DRAM code returns does the test replace the RAM address probes
with the actual scratch and load windows. The card supplies words through
the FIFO and an optional late CRC error with half of a read corrupted.
All seven choices of bus width and speed (including rejections) gave the
expected clock divisors and placement. Read failures reached the same
endpoints as in the QEMU test. I checked that restoring a stale tree
header or corrupting any one of the three images makes the test fail.

### Power bus reset in SPL

The previous builder applied `twsi-reset-2ms` in proper's tree. An independent
SPL build used only 0110 and 0103. The new `spl:twsi-reset-2ms` item targets
that independent build. It needs `package`. The builder now saves the
selected SPL's ELF next to the loader. The
[comparison](../kernel/uboot-fast/README.md#build) reproduces the flat
image before it uses any ELF symbol and requires the accepted SPL as
its reference.

Adding just that item to the direct-read recipe gave
`e8dcdf41d677e97fceb9d57cd9ca9c125e07278fb222d62e30dd1c0138491100`.
The whole FIT is identical. Only three words differ in the SPL, the
eGON checksum and two delay arguments. Disassembly at `0x25a88`
(recovery) and `0x25cc4` (setup) gave the same sequence in both places.

```asm
str wzr, [x19, #24]
mov x0, #2000          // d280fa00, previously d289c400 for 20000
bl  0x24fbc            // udelay
```

The packaged SPL `536a6490` passed against the accepted `029319b0`.
The comparison includes seven RAM geometries for each type, three
slow strap responses and a refused LPDDR3 supply, with STOP idle and
with its poll exhausted. Six more cases run the linked I²C driver down
to the registers, including a bus error that forces the recovery reset
and a rejected write to the RAM rail. All register accesses, PMIC
operations, RAM probes, geometry attempts, other delays and final sizes
matched. An unchanged delay and a stale ELF each failed their checks.
FEL placement and the 42 SD register replays also passed. A real PMIC's
readiness remains a question for B.

### Instruction cache during card setup and reads

The SPL-only build with `spl:card-icache` and the same FIT gave
`2522a4d973c5a600cc958d530bdaf8a524a2f949d9d7f806b38584b553b2d0ee`.
The [patch](../kernel/uboot-fast/jump/patches/card-icache.patch) brackets
`spl_mmc_load`. Starting at the card method keeps the live DRAM and FEL
paths outside it. A single exit restores the register even on an error.
There are no page tables or data-cache changes.

On both RAM types the [linked trace](../kernel/uboot-fast/check/spl_cache.py)
gave this order. Addresses below belong to this intermediate SPL `c799c798`.

```text
22dcc  board_init_f returned, RAM trained
23e50  DSB SY, IC IALLU, DSB SY, ISB
23e60  MRS, ORR #0x1000, MSR SCTLR_EL3 at 23e68, ISB
       LBA 96+1, 96+3, 792+81, 99+693, 873+71
23e80  DSB SY, MRS, AND ~0x1000, MSR SCTLR_EL3 at 23e8c, ISB
23e94  IC IALLU, DSB SY, ISB
40000000  BL31 entry
```

The [A53 manual](https://documentation-service.arm.com/static/5e9075f9c8052b1608761519#page=68)
describes IC IALLU. At the last invalidation the test already finds the
final executable bytes in RAM. All MMC accesses require I set and M and
C clear. The register replay checks the executed instructions against
the linked sequence, modeling SCTLR_EL3 because Unicorn lacks it. An
[independent QEMU guest](../kernel/uboot-fast/check/spl-cache.S) runs the
same wrapper at EL3 and reads the register in place of the callee. Only
bit 12 changes and all bits return to their initial values for success
and error. Omitting the final invalidate or the clear failed the tests.

All 42 RAM trace pairs, 42 SD register cases and FEL placement passed.
The simulated FEL path reached `return_to_fel` at `0x22d1c` on both RAM
types without touching MMC or cache controls. This proves the sequence.
Stale instruction behavior still needs B.

### Six stage marks

Previously the first sample came from U-Boot proper. The new
[patch](../kernel/uboot-fast/jump/patches/stage-marks.patch) keeps that
sample and [the old ABI](BOOT_CONTRACT.md#boot-report-abi-verified).
On the first Loader 1 build (`3fa22401`) the sample instructions are

```text
200e4  entry, MRRC CNTPCT in AArch32
22ff0  after PMIC and rail settling, before sunxi_dram_init
23010  after that call returned and stored the live RAM size
23d2c  after mmc_init
23bf4  after blk_dread, overwritten for each of five reads before any copy
2325c  jump_to_image, before completion word, DSB SY and branch
```

The ROM format and mode switch need branches at `0x20000` and `0x20060`.
The next instruction reads the [physical counter](https://documentation-service.arm.com/static/5f8daeb7f86e16515cdb8c4e#page=1539).
The [entry guest](../kernel/uboot-fast/check/spl-entry.S) ran the actual
branches, sample and FEL register save, bracketing the sample with
independent reads and checking SP, LR and CPSR. The SoC-specific rest of
the RMR switch matches the old bytes. A separate AArch64 replay consumes
the guest's eight bytes, injects ordered 64-bit counter values at the five
mark sites and checks every access to the record. The final read stamp
is cleared on failure. Neither a failed read nor FEL publishes a complete
record. RAM traces, cache sequence, all SD modes and FEL placement passed.

**SRAM lifetime.** Both instruction sets skip the zero-filled space
`[0x20068,0x200e0)`. The record uses `[0x20068,0x200a0)`. Every ROM load
replaces that entire range. In U-Boot's `include/sunxi_image.h`,
the ROM media word, RAM size, FEL fields and name pool all fit in the
96-byte header below it. The displacement at `0x200e0` still points
at the separate FEL save area (`0x291c0` here). The SPL stack begins at
`0x52a00` and moves to `0x4fe00000`. The BSS starts at `0x4ff80000`.
TF-A maps SRAM, but its H616 `platform.mk` selects `SUNXI_BL31_IN_DRAM`.
Its `common/include/platform_def.h` places BL31 including its writable
sections and stacks in `[0x40000000,0x40040000)`. The SRAM overwrite in
the other branch is absent. The board code in proper uses the header
for RAM size, boot source, FEL and DT name. Only the new fixup reads
the record. Its test maps this SRAM page read-only.

The [handoff check](../kernel/uboot-fast/check/spl_marks.py) matched both
ELFs to the packaged bytes. It ran the tick part of `ft_board_setup` and
linked libfdt on birdOS's 49,444-byte Linux DTB (`cd9d2648`) with
the configured 12 KiB pad. It also ran `fdt_initrd` with sample bounds,
`fdt_shrink_to_minimum` and the late fixups in `boot_jump_linux`, with
device teardown and print calls stubbed out. At the EL2 switch, x0
pointed to the fixed-up tree and x4 to `0x40200000`. The same six values
emerged from `/chosen/bird,spl-ticks` in the bench. Other properties
in that node, including the last writes through cached property pointers,
were identical with and without the record.

The [compatibility check](../kernel/uboot-fast/README.md#build)
(`spl-read.py --linked --compat`) verifies the reference loader and
bench reader by digest. For each proposal I replayed `fe50103b` and
the candidate from `_main` and crossed their resulting SRAM pages
with both versions of proper. Only the marked pair added the property.
An empty record, a missing completion word, a zero first tick and each
duplicated tick all suppressed it. The `c14b54f` bench reader gave
identical results on both trees. The new reader reproduced all old
metrics. All 72 bench tests passed, including `boot` over a simulated
transport. No Linux or device boot was run.

### Linked code review

I ran the [A53 optimizer](../tools/a53/README.md#split-u-boot-text)
on each linked step. I compared all direct branch targets with LLVM
disassembly for the accepted SPL and Loader 1. They agree on 813 and
815 distinct non-call targets respectively, 335 backward targets each,
and 191 and 192 call targets. The 896-byte legacy MMC command function
keeps its length. Both versions of proper also agree with LLVM.
`ft_board_setup` grows from 72 to 200 bytes within existing link
alignment. [Profiles](../tools/a53/profiles.json) refer to whole ELFs.
An ELF match is a byte check only.

The [new first-stage reader](../tools/a53/first_stage.py) shows which
work remains after `fit-direct`. With the same synthetic four-bit card,
`memcpy` accounts for 2,587,670 instruction visits in the accepted build
and 27,295 in Loader 1. The legacy Sunxi command function now accounts
for 715,988 visits, about 90% of the observed path. All five builds
request 6,310 µs in post-RAM delays. The timer functions are modeled.
There is no measurement of bus time or instruction fetch latency.
I also ran the newly supported embedded layout through 21 SD register
cases using the exact accepted bytes and the matching direct-build ELF.

The optimizer now ranks the first proper marker and reports its change
between clocked boot groups. It can compare individual intervals when
both groups have complete marks. I used synthetic groups to test the
reader, including overlap, a missing record, stale saved metrics and
duplicate boot IDs. No new device samples exist.

The independent repeat matched both ELFs, the configuration, item list,
FIT, proper payload and whole loader. Its own 42 RAM pairs and 42 card
cases passed, this time using a second RG34XX-SP Linux DTB (49,010 bytes,
`f3a42739`) for the final handoff. The copy for review matched both
builds and passed the FEL file check. The saved `fe50103b` still matches.

## Decision for dani on Loader 1

**Trial on A approved and passed, A keeps it (dani, 2026-12-23).** Results are in
[BOOT_STAGES](BOOT_STAGES.md). B, C and new cards keep `fe50103b`. What was asked:
approve or decline a trial of this exact file on B alone. Declining leaves `fe50103b` in place. A trial gives no approval for
production or another unit.

- `~/birdOS/kernel/work/loader/first-stage-1/loader.bin`, 475,136 bytes
- SHA-256 `3fa224016e3442a5b037fbf23c6a7c064ac5dfd444d54964b008344a8acd2533`
- With the [pinned inputs](../kernel/uboot-fast/README.md#build), run
  from this branch with a fresh output directory for each build.

```sh
OUT=$PWD/kernel/work/loader/one-a sh kernel/uboot-fast/jump/build.sh \
    first-stage-1=harness-watchdog,ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick,jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,env:silent=1,cfg:CONFIG_ZSTD=y,cfg:CONFIG_ZSTD_LIB_MINIFY=n,cpu-clock,card-quick,safe,package,fit-direct,0110,0103,spl:twsi-reset-2ms,spl:card-icache,spl:stage-marks,stage-marks
shasum -a 256 kernel/work/loader/one-a/first-stage-1/loader.bin
```

**Reason to try it.** Direct FIT reads, a shorter SPL bus reset and
cached instructions during card work could put B ahead of the 169 ms
comparison. The extra marks separate these costs. BL31 and the direct
control DTB are unchanged. Proper only gains the optional reporting path.
Both full builds matched byte for byte. The linked and guest proofs
above cover live RAM setup, read faults, cache order, the FEL layout
and the handoff. B's real power chip, clocks, caches and card still
need the [trial and recovery plan](#trial-and-recovery-on-b).

**Risks.** A slow PMIC, stale instructions, a counter problem at entry
or a failed firmware read could leave the screen dark before safe mode
can help. A failed final tree read reaches BL31 with no usable tree.
A slow card could lose the gain on the three extra reads. The marks
could be absent even on a working start. Builds up to 15 update only on `fe50103b`
([supported loaders](ONE_BUILD_UPDATE.md#supported-loaders)).

## Loader 2

### Card controller reads

I built the SPL with `spl:card-idma` added to Loader 1 and joined it to
Loader 1's exact FIT. The intermediate SHA-256 is
`6691e5553539c844ccb0e393a2371a59dcbab21a22610d2add1c3800ba596b52`.
The [patch](../kernel/uboot-fast/jump/patches/card-idma.patch) targets the
legacy MMC0 driver. Proper's streaming driver uses a different interface
and maintains a data cache. Here the MMU and data cache stay off. The
CPU negotiates the card and reads the two small headers through the FIFO.
Only the three aligned CMD18 payload reads use the controller.

The [H616 manual, §5.3.3.4](https://linux-sunxi.org/images/2/24/H616_User_Manual_V1.0_cleaned.pdf#page=356)
describes the chains. Use explicit lengths up to 32 KiB to avoid a
zero size. DLBA and both addresses in each descriptor use word units as
in proper. Only the last descriptor requests completion. The
[status bits](https://linux-sunxi.org/images/2/24/H616_User_Manual_V1.0_cleaned.pdf#page=381),
command and auto-stop completion, a clean response and ownership of
every descriptor must agree. The SPL checks for late errors on shutdown.

**Live memory.** The ELF puts the twelve-entry table at
`[0x4ff80040,0x4ff80100)`, between `mmc_devices` and `mmc_host` in
the cleared DRAM BSS. The stack and allocator are below `0x4fe00000`.
The [register replay](../kernel/uboot-fast/check/spl_idma.py) reads
the actual chains, checks every field and follows the links before
allowing a write. The three successive requests reuse the table.

```text
2 entries   [40000000,4000a200)   BL31, before it starts
11 entries  [4a000000,4a056a00)   proper, including its final sector tail
2 entries   [4a056840,4a05f640)   tree staging in that tail and free RAM
```

Proper ends at `0x4a056838`. Its sector tail leaves eight zero bytes
before the staging area, even on a failed tree read. The final copy
moves the tree down those eight bytes. The header scratch below
`0x4a000000`, allocator, stack and other BSS objects stay clear. The
test poisons each destination and watches for premature CPU accesses.

**Failure.** There is a 1,500 ms deadline for a whole DMA command.
Each reset poll has a 10 ms limit. The SPL masks interrupts, disables
and resets DMA, then aborts an issued read with CMD12 while the card
clock runs. The abort has 100 ms for the command and 600 ms overall
including card busy. A failed host reset escalates to MMC0's own
[bus reset](https://linux-sunxi.org/images/2/24/H616_User_Manual_V1.0_cleaned.pdf#page=99).
If even that cannot confirm shutdown the SPL halts without reusing
RAM. Otherwise it identifies the card again and requires the same CID,
capacity, addressing mode and sector size. One full retry and the
remaining reads use the CPU with a shared five-second polling budget
starting at re-identification. These limits come from the linked code.

Each payload recovered after CRC, bus error, stalled transfer and missing
ownership return in each SD mode. With the responsive scripted card,
the retry command always started within the test's 2,300 ms simulated
bound, including a stalled abort. Separate cases exercised every
interrupt error bit, early and missing completion indications, a hung
reset, changed or lost media and a bad FIFO during retry. The permanent
reset failure halted inside the driver. The table test rejected all 44
single-field corruptions of the longest chain. FEL, live RAM trace
comparison, cache order, SRAM marks and the Linux tree handoff passed.

I also checked the shared deadline across three successive CPU reads.
After a DMA fault on BL31 the script held each FIFO empty long enough
to make the total matter. With 1,400 ms per read all three images
arrived. With 1,650 ms per read, the five-second budget expired during
the tree read, before its own two-second limit. The tree header and
completion word stayed zero. Moving the deadline forward at the last
request in a negative control let that same tree arrive. These are
simulated waits and checks of the linked timeout logic.

**Optimizer.** `spl-card-idma` has 36,328 bytes of text. A53 and LLVM
agree on 860 distinct branch targets, 359 backward and 195 call targets.
The legacy command function grew from 896 to 2,172 bytes. Its visits
fell from 715,988 to 7,106 in the successful model. That model completes
one descriptor per poll. Real polling costs remain unknown. The largest
remaining group is `memcpy` at 27,295 visits. The 6,310 µs of explicit
post-RAM waits are unchanged.

### Quiet BL31

The [named item](../kernel/uboot-fast/jump/patches/quiet-bl31.py)
starts from the same verified TF-A 2.12.0 as every ordinary build,
`431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673`.
Dropping the global logging level would also change diagnostics and
code layout. The item replaces just four calls in a copy, producing
`68d1d8d46f4d7bf62250fb3925ec7537156d2010a72c9b5d0e66d217d263050a`.
LLVM disassembly differed only at these addresses. The complete files
match outside those words, including rodata, function tables and vectors.

```text
40001548  940019fe  bl 40007d40  -> d503201f nop   build version
4000155c  940019f9  bl 40007d40  -> d503201f nop   build date
40001658  940019ba  bl 40007d40  -> d503201f nop   SoC
400016cc  9400199d  bl 40007d40  -> d503201f nop   model
```

The [replay](../kernel/uboot-fast/check/bl31.py) runs early console
registration, then `bl31_main` through the control tree search and
notices, stopping before GIC setup. It skips the two architectural
extension calls, supplies SoC ID `0x1823` and models a ready 16550.
It executes TF-A's own libfdt, formatter and transmitter and counts CR
and LF. On both sides BL31 found this proper's tree at `0x4a056838`.
With an absent tree the call at `0x4000177c` remained live. On both
paths the non-logger instruction sequence, callee-saved registers,
global data, SoC register and UART configuration matched.

The pinned reference ELF reproduced all 41,065 bytes. The H616 platform
chooses native PSCI. I compared the SMC dispatcher, CPU-on and system
entry points, platform callbacks and PMIC code. The 176-byte native
table at `0x40009268` still points to `sunxi_pwr_domain_on` at
`0x40007ad8`, `sunxi_system_reset` at `0x40007ca4` and
`sunxi_system_off` at `0x40007c88`. The CPU-on call to
`sunxi_cpu_on`, watchdog reset writes, reset failure log and power-off
call to `sunxi_power_down` are byte-identical. This checks the code and
dispatch table. Only the proposed trial can establish actual board behavior.

For this first comparison I placed the quiet bytes in a copy of the
DMA experiment's FIT. The 16 changed bytes gave the whole file
`dfa5959c2aa623cd97f3de4ea5aafcc50d0c6351f4ec2673aa3db03d332040b2`.
Replaying the linked SPL with each RAM type and feeding the resulting
RAM contents to the console check produced zero UART bytes. The three
unchanged native pointers above were checked from the table itself.
The complete `jump/build.sh` build matched that file, its SPL ELF, both
other ELFs and the item list. The proper payload and configuration
matched Loader 1. All 42 RAM pairs, 42 SD cases, 174 additional DMA
cases, cache, FEL and handoff checks passed. The A53 SPL counts stayed
identical. The BL31 counts changed only in the logger.

### Loader 2 on A

**Measured on A, 2026-12-23**, build 15, `3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448`:
the items below plus `spl:quiet-spl` and `restart-bl31`. One switch-on after more than a minute
without power, then ten restarts. All came up with no failed service.

| ms on the loader's counter | Loader 1 | Loader 2 |
| --- | ---: | ---: |
| Reading the three images | 50.8 | 20.9 to 21.1 |
| Jump to U-Boot proper (BL31) | 28.0 | 6.6 |
| U-Boot proper reached, restart | 160.3 | 97.8 to 98.2 |
| U-Boot proper reached, switch-on | 177 (n=5) | 116.0 (n=1) |

The short read step shows that the controller's own copying ran, and the short jump that the new
BL31 reached RAM. What follows didn't change, kernel time: menu 139 to 141, storage 430 to 441,
applications 790 to 810 with two of ten at 870. By this sum the menu is usable about 628 ms after a
restart (690 with Loader 1, 900 with `fe50103b`). That total was not read off the counter.

`restart-bl31` ran on the normal way, where the timer is off. A restart with it running has not
been repeated with this loader.

### A restart that BL31 can miss

**Measured on A, 2026-12-23.** The first trial from memory left the 16 s
watchdog running and then restarted normally. A stayed dark, still powered and
attached to USB, until the reset button was pressed. `sunxi_system_reset()`
sets the limit to 0.5 s but never reloads the count, which Linux and U-Boot
do. [A test start](../kernel/uboot-fast/check/restart-init.c) that mounts
nothing repeated those writes 5 s after a feed: A was back 34 s after the
restart, and 13 s with the reload (n=1 each). The difference is the test's own
late reload, so the short limit was missed, and so was the old 16 s one.

Normal restarts run with the timer off and are not affected. At risk is a
kernel that crashes before Linux's watchdog driver has stopped the loader's
timer. `restart-bl31` adds the reload in five words that held the message
after a failed reset. Every other byte stays. It belongs in Loader 2.
`fe50103b` and Loader 1 have the fault.

### Short card waits

The A53 reader now splits work at entry to the first `h_spl_load_read`.
Before any change the linked DMA SPL requests 2,000, 1,000, 10, 300,
1,000 and 2,000 µs in that order with an immediately ready card. These
cover the power cycle, host reset, two hardware reset waits and the
waits around CMD0. Each busy reply to ACMD41 adds another 1,000 µs.
Re-identification after a forced DMA error repeated the full sequence.

The boot ROM has already fetched SPL from this card. The
[SPL patch](../kernel/uboot-fast/jump/patches/card-waits.patch) therefore
tries the shorter waits once. It keeps the pulses and threshold setup.
The linked sequence for an immediately ready controller and card is
50, 1, 10, 300, 50 and 50 µs. At `0x26054` the helper selects 50 or
the original delay with a byte at `0x4ff80024`. At `0x27c78` the host
reset loop requests 1 µs per poll up to 1,000 polls on the short attempt,
then 1,000 µs once on any later setup. Each requires the reset bits
to clear before driving the hardware reset line.

At first identification ACMD41 uses 50 µs between busy replies, with
a one-second deadline. The original 1,001 chances at 1 ms spacing
remain for the full attempt. The retry encloses all of `mmc_init`
through bus width and speed selection. Failure there also earns a full
setup before the normal mode search. The switch to full waits stays
set even on initial success, so subsequent DMA recovery pays the full
waits. A warm start begins afresh. With the BSS initially filled with
`0xa5`, the linked clear loop at `0x22e00` zeroed exactly
`[0x4ff80000,0x4ff80298)`, including the switch, table and PIO latch.

The [card scripts](../kernel/uboot-fast/check/spl_waits.py) include a
card that became ready on reply 401, one that exhausted the short
attempt and needed four more replies, and one that first succeeded on
the last full poll. A silent card, one busy through both attempts and
a stuck controller reset all reached `hang` without a firmware request
or a completed record. A reset clearing on poll 75, a failed first
reset and a host with residual configuration exercised the setup path.
I then failed each of the fourteen commands and each of the six clock
updates separately, including the final switch. Every isolated fault
led to one complete second setup with all fourteen commands and the
original waits. These are synthetic inputs. The scripts check ordering,
reset writes, poll limits and actual delay arguments.

The A53 optimizer and LLVM agree on 870 branch targets, 360 backward
targets and 196 call targets in 36,628 bytes of text. The SPL now uses
304 more bytes than the previous step. Its ROM read size stays fixed.
The packaged loader
`0a16e23f51cd4efda67ddf63b04b5ab25ffe56ea47eb0aef2328a00e931ef1d4`
matched the early SPL joined to the previous step's FIT, including
all three ELFs used for that check. Proper and the FIT stayed unchanged.
FEL placement, EL3 cache behavior, A32 entry, control tree placement,
BL31 and the marks in the Linux tree at the EL2 switch passed again.

The independent full build reproduced the whole file, FIT, payload,
configuration, item list, both U-Boot ELFs and reference BL31 ELF. Its
own replays passed against the accepted SPL and the 49,010-byte Linux
DTB. The A53 optimizer reproduced both profiles' instruction and
transfer counts. LLVM agreed on all the branch targets in the three
ELFs. The copy for review matched both builds and passed FEL placement.
The saved `fe50103b` still matches. The builds inherited two warnings
in proper's separate Sunxi driver, an unsigned conversion in
`bird_manual_stop` and an unused `dma`. The two proposals have the
same proper ELF and payload.

### First-stage banner

`spl:quiet-spl` leaves out the one line SPL still prints, 51 characters or
about 4.4 ms of line time (estimate, found by the [audit](BOOT_AUDIT.md)). Error
messages stay.

## Decision for dani on Loader 2

**Not asked yet (2026-12-23).** `0a16e23f` below lacks `spl:quiet-spl`, so one more
build follows, with `restart-bl31` too, and the trial goes on A, never B. The text below is the request as
Codex wrote it.


**Pending.** Approve or decline a separate trial of this exact file on
B alone. Declining leaves `fe50103b` in place. An approval for Loader 1
does not extend to this file or to adoption.

- `~/birdOS/kernel/work/loader/first-stage-2/loader.bin`, 475,136 bytes
- SHA-256 `0a16e23f51cd4efda67ddf63b04b5ab25ffe56ea47eb0aef2328a00e931ef1d4`
- Use the same [pinned inputs](../kernel/uboot-fast/README.md#build)
  from this branch and a fresh output directory for each build.

```sh
OUT=$PWD/kernel/work/loader/two-a sh kernel/uboot-fast/jump/build.sh \
    first-stage-2=harness-watchdog,ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick,jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,env:silent=1,cfg:CONFIG_ZSTD=y,cfg:CONFIG_ZSTD_LIB_MINIFY=n,cpu-clock,card-quick,safe,package,fit-direct,0110,0103,spl:twsi-reset-2ms,spl:card-icache,spl:stage-marks,stage-marks,spl:card-idma,quiet-bl31,spl:card-waits
shasum -a 256 kernel/work/loader/two-a/first-stage-2/loader.bin
```

**Reason to try it.** Keep Loader 1's changes and marks. Have MMC0 move
the three large images, silence four BL31 notices and shorten only the
first card setup. The 100 ms restart target remains an estimate. The
linked and guest checks cover live RAM setup, faults and bounded
recovery, cache order, FEL, PSCI code identity and the Linux handoff.

**Risks.** In addition to [Loader 1's risks](#decision-for-dani-on-loader-1),
real MMC0 transfer, reset or completion behavior could differ from
the model. A second setup or a CPU retry may take longer. A card that
changes identity, DMA that cannot be stopped or corrupt firmware can
leave B dark before safe mode. Four normal serial messages will be
absent. Require the [B trial and return to the verified prefix](#trial-and-recovery-on-b)
below, including the extra restarts for the shorter PMIC bus wait.

## Trial and recovery on B

Use this plan separately for each approved digest. Do not combine a
loader trial with any other change. The files are offline proposals.

1. On the same B, card, system and power conditions, record 20 restarts
   with `fe50103b` using `bird-bench.py boot -n 20 --clock`. Save B's
   [RAM training record](../kernel/uboot-fast/check/dram-training.py).
   Check the first proper marker (`uboot_init_f`), usable menu, clock
   and service health. For cold starts use the five by dani with
   `fe50103b` in the table above. Keep those samples separate.
2. Only with dani's approval, follow the [card rules](../kernel/uboot-fast/README.md#writing-a-card)
   and [strap checks](LPDDR3.md#before-writing-a-unit). Require stable
   power and write margin, B's SID, CID and capacity, PH6 high, set 15,
   1.1 V and 2 GiB. Verify B's two matching 16 MiB prefix reads and the
   saved `fe50103b` loader on the Mac before any write. Check the
   approved SHA-256 and the entire prefix readback before restarting.
3. Repeat the 20 restarts and training check with the candidate. Have
   dani make five power-ons. Record all six marks and compare the first
   proper marker, median and range, separately for each kind of start.
   Require every start to reach a usable menu, earlier non-overlapping
   ranges in both groups, normal `bird,boot-safe` (`0 1`), the same rail
   and RAM size, and unchanged training within the [existing gate tolerance](../kernel/uboot-fast/README.md#after-a-write).
   Keep slow starts in the results. Missing marks leave the split unproven.
4. Run a further 60 supervised restarts for the shorter I²C wait.
   Require 60 returns with the same health checks and training record.
   This cannot qualify an LPDDR3 board.
5. Stop on the first failure or loss of power margin. Restore B's
   verified `fe50103b` prefix under the same write rules when safe.
   If dark, dani puts B's card in the Mac reader for that restore.
   Recheck the full prefix, the menu and RAM. Return to `fe50103b`
   after the trial for normal updates. Adoption needs a separate decision.

## Remaining work before proper

**What to do next, in order**

1. **Localize the variance with the six marks.** The gap between
   units is much larger than plausible byte savings. Use the approved
   B trial first. C would need its own later authorization. The
   [existing samples](#why-c-takes-longer) do not identify the cause.
2. **Reduce transferred bytes.** Audit the control tree padding first,
   then unused commands in proper. The savings on the wire are small.
   The tree also causes repeated work inside BL31.
3. **Keep a fresh card setup.** ROM state reuse could be worth more
   than a small size cut. There is no demonstrated way to recover
   the required card state safely. Measure the setup interval before
   investing in a different handoff.
4. **Leave overlap with RAM out.** It violates the register constraint
   and requires a new driver path before DRAM is available.

The brief's 68 ms subtotal leaves out clocks and rails, card setup,
command gaps, FIT parsing, tree placement, BL31 and proper's entry
code before its first mark. As a scale check on **B only**, subtract
the shortened bus wait from the other firmware's clocks and rails
interval, allow about 6 ms for a ready card's frames and waits here,
and borrow its quiet BL31 interval. That would use about 18 ms of the
32 ms, before any slow polls or the other work. This is a budget
exercise across different builds. The marks will replace the guesses.

I extended the [A53 reader](../tools/a53/README.md#split-u-boot-text)
to replay the four possible width and clock combinations and count
placement stores. On both the accepted and Loader 2 builds, every mode
gave the same placement and sector counts as the other modes for that
build. The register traces verify the selected divisors in the model.
They tell us nothing about the clocks at B's or C's pins.

In Loader 2 the calls to `memmove` still happen for all three images.
At `0x24e5c` the linked `memcpy` compares the two addresses and returns
immediately when they match. For the tree it takes the eight-byte loop
at `0x24e84`. The observed stores matched the separate calculation from
the FEL file check. FIT overhead consists of the four header sectors
including the repeated first one, plus 1,367 bytes of sector tails.

### Fewer bytes in proper and its tree

Proper carries 254,560 bytes of text, 48,764 of read-only data, 8,552
of linker lists, 7,624 of data and GOT, 31,344 of relocations and
3,516 of gaps. I checked `llvm-size -A`, `llvm-readelf -r` and the
flat bytes against the linked symbols. The BSS overlaps the relocation
area in the link map and adds no card bytes. All 1,306 relocations are
relative. The fixup loop at `0x4a002880` reads each 24-byte record.
Removing that table would require a different relocation design.

I matched text symbols by start address to the pinned sources with
`llvm-nm -S` and `llvm-addr2line`, counting overlapping ranges once.
This attributed 250,920 bytes. The 47,208 attributed to `lib/zstd`
support the streaming decoder. Keep that, LZ4, the selector, safety
and recovery paths. Start an audit with `cmd/mmc.c` and `cmd/i2c.c`
(4,860 and 4,472 bytes). These are command handlers, distinct from the
drivers. Trace command and recovery use before considering any cut.
Even the two entire ranges together are only about 18 sectors. Changes
to linked sizes need fresh placement, fault and FEL proofs.

The control DTB has 168 nodes. Its 28,856 structure bytes include
4,144 under `/__symbols__`, 992 under `/binman` and 7,496 in 26
non-overlapping disabled subtrees. I counted tokens and padded values
and matched the structure length exactly. References and overlays
need checking before omitting any of those. The strings end at byte
31,746. All 4,102 remaining bytes are zero.

**First candidate for a smaller tree.** I shortened just an in-memory
copy by 4,096 bytes and set its FDT total size to 31,752. Both the
reference and quiet TF-A found the tree. In `sunxi_prepare_dtb` the
call at `0x40007a38` opens it in a 64 KiB window, then TF-A checks
the secure reservation, fixes L2 properties and packs it. The
[optimizer](../tools/a53/README.md#split-u-boot-text) now replays this
runtime step separately, skipping GIC and PMIC setup and supplying a
synthetic cache geometry to exercise the edits. The original and shorter
inputs gave four byte-identical outputs. No loader was built with the
shorter tree. It still needs a build and all the handoff checks.

**Why the tree still costs CPU work.** TF-A's `memmove` at
`0x40004c74` copies backward a byte at a time even for identical
addresses. All seven calls in this replay did so, including the full
input on opening and three moves of about 30 KiB apiece during L2
fixup. The store at `0x40004ca0` ran once per byte. The shorter input
removed 20,480 instruction visits. Both BL31 files keep the original
routine. SPL's earlier 8-byte placement offset protects the tree
header on failure. Merely padding proper to the next 64-byte boundary
would let a partial final read place a valid-looking header right at
the target. The loadable path in U-Boot 2026.01
`common/spl/spl_fit.c` ignores `spl_fit_append_fdt`'s return. First
require that failure to stop the boot if revisiting alignment.

### Continuing the ROM card session

**No usable state contract found** then. The ROM's code has since given one: [BOOT_ROM](BOOT_ROM.md#keep-the-roms-card-session). U-Boot's `include/sunxi_image.h`
gives the ROM a boot medium field. The linked eGON path at `0x202e0`
reads it from `0x20028`. It gives SPL the source and, with the SPL
length, the raw sector. It gives no RCA, CID, addressing mode, card
state, bus width or negotiated rate. A controller register alone
cannot establish that the card agrees. A fast path would have to
establish all of this before using a block address and before depending
on the same-card recovery check.

In a separate register replay I seeded the clock, gate, width, block
size, last argument and response before card setup. The empty and
preconfigured models both reset the controller and ran the same
commands. This tests what our code uses. Neither case claims to
describe what a real ROM leaves. The legacy path configures PF0–PF5
in `board_mmc_init`, writes the MMC0 gate and reset release at
`0x289fc` and `0x28a08`, selects the module clock, sets one line and
writes 7 to GCTRL at `0x27c68`. CMD0 returns the card to idle.

For a ready four-line high-speed card the actual sequence before the
first request was CMD0, CMD8, CMD55/ACMD41, CMD2, CMD3, CMD9, CMD7,
CMD55/ACMD51, CMD6, CMD55/ACMD6 and CMD6. The
[optimizer](../tools/a53/first_stage.py) uses the
[SD token format](https://users.ece.utexas.edu/~valvano/EE345M/SD_Physical_Layer_Spec.pdf#page=19)
and the command flags in `drivers/mmc/sunxi_mmc.h`. There are fourteen
48-bit commands, eleven 48-bit and two 136-bit responses. The 8-byte
SCR and two 64-byte status blocks take 82, 530 and 146 more clocks.
Only that last block uses four lines. The divider remains at the
identification rate until the final switch succeeds. Reusing a slower
ROM mode could cost more on the 849 data sectors than setup saves.

### Overlap with live RAM setup

**Excluded by the register constraint.** Even starting ACMD41 early
would introduce pin, clock, reset and card writes before the end of
DRAM setup. The allowed trace difference is the PMIC bus wait alone.
Furthermore, `mmc_start_init` drives the entire SD readiness loop in
`mmc_get_op_cond`. The later `mmc_complete_init` cannot hide that wait.
An earlier split would need a new SRAM-only command path and a way
to preserve and validate its state.

The linked Loader 2 calls `sunxi_dram_init` at `0x23004` and finishes
the CPU clock setup before returning to `0x22dd4`. Only then does
`arch/arm/lib/crt0_64.S` relocate the stack and clear BSS. I observed
SP `0x4fdffd90` at `mmc_initialize`, the device list at `0x4ff80028`,
`mmc_host` at `0x4ff80100` and the allocated card at `0x4fd00000`.
All are in DRAM. The existing driver cannot run in the proposed window.

### Why C takes longer

**Unresolved.** The two restart series used the same loader but
different units, cards and system builds. Neither series includes
an earlier birdOS mark. C's full range spans 49.9 ms before proper.
Its [later selector and kernel intervals](../kernel/boot-logs/README.md#loader-n--12)
each have a constant value to the recorded precision. A fast later
read cannot establish the state at ROM entry or the SPL bus mode.

Card readiness is the first hypothesis to check. For scale I ran
`tools/a53/first_stage.py` with `--busy-replies 54` and again with
zero and 1,000. Every additional CMD55/ACMD41 pair needs 192 frame
clocks. On `fe50103b` the nominal cost of 54 extra rounds is about
80 ms. I chose that count to test plausibility. Faster polling can
increase the number of rounds while the card becomes ready. A change
of bus mode is another possibility. At 50 MHz the old loader's
one-line frame floor exceeds the four-line one by about 52 ms. The
CPU's FIFO loop can hide some of that difference.

Both boards have [2 GiB LPDDR4](LPDDR3.md). I replayed ten column
bits with 15 row bits and two ranks, then 16 row bits and one rank.
The extra geometry attempt accounts for 1,303 µs of explicit waits.
These are model inputs. They neither identify either board's wiring
nor rule out a slow calibration, a bus recovery or a longer ROM path.
The large cold-start offset on B is a separate comparison.

Compare each unit's restart groups separately with
`tools/a53/tune.py profile`. Excess before `spl_entry` points to the
ROM and reset path. Entry to rails covers clocks and PMIC. Rails to
RAM covers live setup. RAM to card includes the CPU clock change,
stack move and identification. Card to read includes the transfers.
Read to jump covers the final tree move and cache shutdown. Jump to
`uboot_init_f` includes BL31 and early proper. These marks locate the
interval. Confirming a card cause would still need the negotiated
width, rate and ready-poll count from that same start.

## Host checks

I split the requested host-test selection to keep the brief's ban on
running `bird-fel.sh`, even with a stand-in. The image tests and digest
check in `test-uboot-fel.py` passed (13 cases). I did not run the ten
helper cases that invoke that script. The loader image check itself
reads a file on the Mac.

With the new SPL and A53 tests included, the other 15 suites reported
11 passes, three skips and one failure on this Mac. The fixed-XOR
decoder suite counted as a pass but skipped the actual decoder because
the exact old frame and kernel were unavailable. The LPDDR3, CPU-idle
and sleep source builds need a native cross GCC and SWIG. The latter
two also need the sleep inputs. With Homebrew's
libfdt available, Apple Clang 21 treats the existing 16-byte panel
magic initializer as an error under `-Werror`. The unchanged panel
fixture passed all 68,270 checks when rerun with
`-Wno-error=unterminated-string-initialization`.

The separate MMC run with AddressSanitizer passed the 35 reference,
35 bounded and 45 timed controller cases and the accepted SPL guest.
All 72 bench tests passed over simulated inputs. The old and new
readers also agreed on every shared property from Loader 2.

I covered the skipped LPDDR3 source check separately. I built the
four configurations in `spl-dram.py` one at a time with the pinned
GCC and source archive, verified the resolved configurations and ran
`spl-dram.py` with `--trees` on the Mac. LPDDR4, LPDDR3, strap and
quiet strap passed, including the DTB regulator limits and the extra
5,490 µs of requested waits on the low-strap path. This fixture
reports the last nonzero byte. The SPL lengths above use the linker
end, which includes the final zeros.
