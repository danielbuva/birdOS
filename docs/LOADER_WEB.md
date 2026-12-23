# Loader 2 call map

Read [the first stage](loader-web/3b970cbb/SUMMARY.md), [BL31](loader-web/3b970cbb/bl31/SUMMARY.md)
and the [bird-boot experiment](loader-web/15dfed5c/SUMMARY.md).
[Restart](loader-web/3b970cbb/restart/SUMMARY.md) and
[power-off](loader-web/3b970cbb/power-off/SUMMARY.md) are separate BL31 runs.
The [previous package](loader-web/0a16e23f/SUMMARY.md) still has the banner.

**Two paths end at 0x40200000.** The supplied `3b970cbb` uses
[U-Boot proper](loader-web/3b970cbb/proper/SUMMARY.md). For the comparison,
we substituted [bird-boot at d367b012](https://github.com/danielbuva/birdOS/tree/d367b012625fc47ea0ae6bee3beaeb2ee6a55f91/kernel/bird-boot)
and its 336-byte control tree in emulated RAM before BL31. Binary SHA-256
`15dfed5c4a9226c5559d30e65b466dca1a4a045e4cb6a227b693654a6cfdb418`.
The comparison uses 2 GiB and the same build 15 files for both paths.
The standalone SPL run uses 4 GiB. Cross-stage paths label the join.

Unicorn stopped before the first Linux instruction. Boot ROM internals,
physical timing, cache behavior, recovery and real reset or shutdown
remain unknown. No firmware changes. See [format, models and legend](loader-web/FORMAT.md).

**The mapped bird-boot is older than its safety fixes.** `8da1b452` came after
`d367b012`: it keeps the unfinished count for a Linux that says it runs, marks the last
word of every card piece and checks the card's reply. Those parts of `boot.c`,
`card.c` and `unpack.c` are not in this map. `5939d035` then moved the device
tree's searches and edits beside the kernel's read, so ranks 2 and 3 of bird-boot below
no longer cost time after the last read. Rebuild it for the file that goes on a card.

**Checked at the merge, 2026-12-23.** All 1,801 direct calls of the first stage, BL31 and
bird-boot match the instructions in the linked files (one more link is a fall-through). Our own replay of the first stage
gives the same count in 180 of 195 functions. The other 15 are delay helpers it
answers itself and start code it skips. A rebuild of `d367b012` has the same SHA-256.
The totals in [BOOT_AUDIT](BOOT_AUDIT.md) differ because its emulator models the card and
its waiting differently.

## Use a clean checkout

```sh
q() { python3 -B tools/loader-web/query.py "$@"; }
python3 -B tools/loader-web/check.py
python3 -B tools/loader-web/test_query.py
python3 -B tools/loader-web/page.py
```

These need only Python's standard library. Open `kernel/work/loader-web/loader-web.html`
directly. Default queries cover SPL, BL31 and the separate bird-boot experiment.
Use `--loader spl`, `bl31`, `bird-boot`, `restart`, `power-off`, a digest or
`DIGEST/SCENARIO` to scope a query. `--json` includes the omitted count.
`--limit N` defaults to 20.

- `q cost memcpy` lists matches. `q cost memcpy --loader spl` selects one.
- `q path rom:entry linux:entry --limit 80` spans the experimental join.
  `q path request:smc64 sunxi_system_reset --loader restart` follows a runtime request.
- `q proper` gives inclusive top-level totals. The scopes overlap.
  `q handoff --limit 100` compares entry, memory, tree edits and registers.
  Add `--json` for writer IDs and full SHA-256 digests.
- `q without card_read --site 0x4a0012a4` selects one branch. Omit the site
  for the entire function. Only recorded work can be charged. Tree and
  removal queries stay in the root's stage. Static calls and address
  references identify possible paths. Recorded paths use a single stack.
- `q diff 0a16e23f 3b970cbb --limit 12` compares all four tables. The final SPL
  saves 1,587 visits (1,585 under `spl:puts`), 167 transfers, 476 SRAM accesses
  and 53 register reads and writes each. Same DRAM, waits and sector bytes.

### Where might time go?

`q slow` lists **own** counts. Ranking and reason are judgments. Review card
traffic, overlapping decode and checksum work, live training, command polls,
serial output, waits of at least 1,000 µs, panel bus timing, uncached copies,
cached tree work, shorter waits and remaining traffic in that order. Within
a group sort by its signal, then ID. No conversion to elapsed time. Use
`q cost X` for inclusive counters.

## Ten questions answered by the checked-in map

| Ask | Answer for 3b970cbb unless selected |
|---|---|
| Who requested RAM setup first? `q callers spl:mctl_core_init --limit 1` | `spl:mctl_auto_detect_rank_width` at 0x2284c, event 790. Six other sites omitted. |
| What does console setup call? `q callees spl:preloader_console_init` | `spl:serial_init` at event 109. No call to `spl:puts`. |
| How does the image loader reach the copy? `q path spl:spl_load_simple_fit spl:memmove` | Through `spl:load_simple_fit` on a recorded stack. |
| What is one level under clock setup? `q tree spl:clock_init --depth 1` | `spl:clock_init_safe`, `spl:gtbus_init`, `spl:clock_init_uart`, `spl:clock_init_sec`. |
| What did moves cost? `q cost spl:memmove` | Three calls, 30 own instructions, 26,939 inclusive. |
| What goes with the banner? `q without spl:puts --loader 0a16e23f --limit 50` | Six exclusive functions, three shared, 1,585 observed instructions. Diagnostics still reference this code. |
| Which fixed waits ran for card setup? `q waits --loader spl --limit 100` | `spl:bird_wait` requested 3 × 50 µs. `spl:sunxi_mmc_core_init` requested 1, 10 and 300 µs. Total 461 µs. |
| What repeated? `q repeated --loader spl` | Among ten rows, `spl:mmc_update_clk` ran six times and `spl:h_spl_load_read` requested sector 96 twice. |
| Which values went unread? `q unread-state --loader spl` | The ROM recovery save and four overwritten read marks. Only the last read mark survives. |
| Where is the move? `q source spl:memmove` | `lib/string.c:599`, address 0x24eb8. |

## Ranked cuts for review

Ordered within each stage by likely time on a successful boot. These are proposals only.

### First stage

1. **Power bus reset** — `spl:twsi_i2c_init` → `spl:udelay` at 0x25db0
   (0x25db8 with banner). One 2,000 µs request follows the soft reset at
   0x07081418 before `spl:__twsi_i2c_set_bus_speed` programs 0x07081414.
   The guard gives the two-wire controller time to reset before the power
   chip is addressed. It is separate from voltage settling and RAM training.
   The [inherited comment](../kernel/uboot-fast/jump/patches/twsi-reset-2ms.patch)
   cites Marvell practice. [42 paired replays](FIRST_STAGE_RESULTS.md#power-bus-reset-in-spl)
   matched register behavior at 20,000 and 2,000 µs, including three recovery
   resets. [A ran with 2 ms](BOOT_STAGES.md#next-boot-work) on a different package.
   None establishes a minimum on H700. High risk to rail setup before RAM.
   Investigate readiness before shortening. A shorter wait keeps every call.
   Removing just the site covers 27 invocations of six shared functions.
   See `q without spl:udelay --site 0x25db0`. Keep the independent bus-error wait at 0x25b74.
   Absent from BOOT_AUDIT.
2. **Tree placement** — `spl:load_simple_fit` → `spl:memmove` at 0x2377c.
   The 35,848-byte tree moves down eight bytes from 0x4a056840
   (26,913 instructions). Two equal-address moves cost 13 each.
   Matching transfer and final placement could remove all three moves
   and their three `spl:memcpy` calls. Seven copies remain. High risk to
   alignment, BL31 discovery and retries after a failed read.
   [Placement constraints](FIRST_STAGE_RESULTS.md#card-controller-reads).
   BOOT_AUDIT 9 covers later searches only.
3. **Duplicate header** — `spl:spl_mmc_load` → `spl:h_spl_load_read`
   at 0x23e18 reads sector 96. The call at 0x2399c requests it again
   plus two more. Reuse saves one sector. Both calls and the driver
   may remain. Medium risk to bounds, ownership and recovery.
   Absent from BOOT_AUDIT.
4. **Absolute positions** — `spl:load_simple_fit` →
   `spl:fit_image_get_data_position` at 0x2366c. All three searches miss,
   then `spl:fit_image_get_data_offset` succeeds. Removing the wrapper and
   misses covers 6,792 instructions. All 13 helpers remain shared.
   Medium risk. Require offset-only images and retain all bounds checks.
   Absent from BOOT_AUDIT.
5. **Schedule checks** — `spl:udelay` → `spl:schedule` at 0x250c0.
   All 109 calls precede card callback registration and issue no callbacks.
   Removing those checks excludes 2,180 instructions and no descendants.
   Medium risk if retries need `spl:mmc_cyclic_cd_poll`. Absent from BOOT_AUDIT.
6. **Empty hooks** — `spl:board_init_f` → `spl:sunxi_sram_init`,
   `spl:clock_init` → `spl:gtbus_init` and `spl:clock_init_sec`,
   `spl:mmc_get_op_cond` → `spl:board_mmc_power_init`, and
   `spl:board_init_r` → `spl:spl_perform_arch_fixups`,
   `spl:spl_perform_board_fixups` and `spl:spl_board_prepare_for_boot`.
   Seven calls return immediately with no children or outputs. Low value
   and low risk while empty. Absent from BOOT_AUDIT.

The banner in [BOOT_AUDIT 8](BOOT_AUDIT.md#to-the-menu) accounted for
53 serial writes on `0a16e23f`. In `3b970cbb`, `spl:preloader_console_init`
no longer calls `spl:puts`. Serial setup and errors remain. Training stays
live. For any training change, **dani decides** (BOOT_AUDIT 10).

### BL31

1. `bl31:sunxi_pmic_setup` calls `bl31:fdt_node_offset_by_compatible`
   three times. The first two look for AXP806 and AXP313A and miss.
   Avoiding those walks would keep every shared helper, the third match,
   address and identity checks. High risk to `bl31:sunxi_power_down`,
   which reads chip 3 and address 0x34. BOOT_AUDIT 9 covers tree walks.
2. Seven calls to `bl31:memmove` under `bl31:sunxi_prepare_dtb` copy
   158,340 bytes to the same addresses. Only these leaf copies could go.
   Keep real moves for mapping insertion. Lower risk, compare packed
   bytes. [Previously counted](FIRST_STAGE_RESULTS.md#evidence), absent
   as a specific cut from BOOT_AUDIT.
3. `bl31:pmic_bus_init` calls `bl31:i2c_init` again. Reuse would drop
   the divider search and 210 µs of requests. High risk to chip access.
   The later shutdown cannot assume a preserved bus. Absent from BOOT_AUDIT.

### bird-boot

[The ranked sites](loader-web/15dfed5c/SUMMARY.md#bird-bootload--ranked-review-judgment-only)
are all shared. Use `q without CALLEE --loader bird-boot --site ADDRESS`
to list every affected ID and surviving caller.

| Rank and root call | Recorded subtree | Dependents and risk | BOOT_AUDIT |
| --- | --- | --- | --- |
| 1. `bird-boot:load` → `bird-boot:card_read` at 0x4a0012a4 | One command before panel work, 512 duplicate bytes, three panel polls | High. Reuse the first piece only if `bird-boot:unpack_kind` still protects recovery before touching the panel. | Absent |
| 2. `bird-boot:bird_panel_mark` → `bird-boot:fdt_node_offset_by_compatible` at 0x4a004408 | One post-read search, 29,470 calls across 15 IDs | High. Carry a validated supply reference from `bird-boot:bird_panel_which`. Preserve the check and new lookup after node edits. | Related to 9 |
| 3. `bird-boot:boot` → `bird-boot:fdt_path_offset` at 0x4a001958 | One /chosen walk, 12,479 calls across 12 IDs | High. Share a valid result with `bird-boot:bird_panel_fdt` and retain a lookup without panel reporting. Arguments and archive bounds depend on it. | Related to 9 |
| 4. `bird-boot:fdt_move` → `bird-boot:memmove` at 0x4a00f958 | One equal-address request for 49,524 bytes | Lower. Keep bounds checks in `bird-boot:fdt_open_into` and all moves between different addresses. | Absent |

Both readers request the same 13,315 file sectors. Bird-boot uses 14 reads
against 22 in U-Boot. Its 4,608 extra bytes are six additional boot-area
sectors, two allocation-table sectors and the repeated kernel sector.
The 397 decoder calls during kernel reads and 66 during archive reads
depend on modeled card progress. No decoder call remains after these reads.

**Review before claiming equivalent handoffs.** The same kernel and arguments
arrive with x0 = 0x4fa00000 and x1 through x3 zero. The archive moves
from 0x4ff00000 to 0x4f900000. Each tree gives the correct bounds. DAIF is 0x2c0 in
U-Boot and 0x3c0 here. Processor controls, card control, panel state and
diagnostic properties differ. The small tree still selects the power chip.
Testing the actual board and later consumers remains outside this map.

## Rebuild from linked inputs

PACKAGE is the [verified package](../tools/loader-web/inputs/3b970cbb.sha256).
Use `--stage spl` with just `loader.bin` and `spl.elf`, or `--stage bl31`
with `u-boot.elf` and `bl31-reference.elf` too. Use the [pinned recipe](FIRST_STAGE_RESULTS.md#decision-for-dani-on-loader-2).
Install LLVM nm, objcopy and addr2line on PATH or set CROSS_COMPILE
to their common prefix. The long traces use a host C compiler.

For the full run, fetch `origin main` if the pinned commit is absent.
Supply `PACKAGE/payload.bin`, a local arm64 `bird-source-boot:2025.02.20`
image with [these tools](../tools/loader-web/inputs/bird-boot-tools.sha256),
zstd, UBOOT_TGZ (v2026.01) and the read-only build 15 BOOT directory
with `extlinux/extlinux.conf`, `KERNEL`, `dtb.img` and `bird-initramfs.cpio.gz`.
[Input hashes](loader-web/15dfed5c/SUMMARY.md#bird-boot_start--verification)
are checked before use.

```sh
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with capstone==5.0.9 --with pyelftools==0.33 python -B tools/loader-web/build.py PACKAGE --boot-folder BOOT --uboot-archive UBOOT_TGZ
```

Drop the two options for SPL and BL31 alone. Add `--stage bird-boot` to
repeat just the EL2 comparison, or `--stage proper` with only `--boot-folder`
for U-Boot. Without `--uboot-archive` the experiment requires both pinned
ELFs, binaries, control trees and fallback copies in `kernel/work/loader-web/bird/`.
For another compatible first stage pass `--loader-sha256` and `--elf-sha256`.
Changed interfaces or secure code need review. The EL2 comparison is pinned
to `3b970cbb`. The builder matches linked bytes, repeats each run and counts
independently. Raw JSON and generated HTML stay in ignored
`kernel/work/loader-web/`. Each summary records the uncompressed log hash.
