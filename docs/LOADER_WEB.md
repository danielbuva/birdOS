# Loader 2 call map

Start with [the first stage](loader-web/3b970cbb/SUMMARY.md), then
[BL31](loader-web/3b970cbb/bl31/SUMMARY.md). Secure firmware also handles
[restart](loader-web/3b970cbb/restart/SUMMARY.md) and
[power-off](loader-web/3b970cbb/power-off/SUMMARY.md). Each request begins
after an identical cold start and has its own counts. The [earlier
package](loader-web/0a16e23f/SUMMARY.md) keeps the first-stage banner.

Unicorn executed the linked instructions from 0x20000 through the exception
return to 0x4a000000. The boot ROM is closed. Registers, memory geometry,
time sources and peripheral replies are models. The traces show the order
and work under those inputs. Device latency, electrical behavior and the
physical outcome of a reset or shutdown remain unknown. No firmware changes.
See the [format, models and legend](loader-web/FORMAT.md).

## Use a clean checkout

```sh
q() { python3 -B tools/loader-web/query.py "$@"; }
python3 -B tools/loader-web/check.py
python3 -B tools/loader-web/test_query.py
python3 -B tools/loader-web/page.py
```

The reader, checks and offline HTML generator use only Python's standard
library. Open `kernel/work/loader-web/loader-web.html` directly. Use
`--loader spl`, `bl31`, `restart`, `power-off`, a digest or `DIGEST/SCENARIO` for one map, `--json` for rows and the omitted
count, and `--limit N` to change the default 20 rows. Default queries cover the cold path.
`q cost memcpy` lists matching IDs. `q cost memcpy --loader spl` selects
`spl:memcpy`. `q path rom:entry sunxi_pmic_setup` spans the handoff. Use
`q path request:smc64 sunxi_system_reset --loader restart` for a runtime path.
Trees and `without` use the root's own stage.
`q diff PREFIX PREFIX` compares all four tables, including cost and position.
`q diff 0a16e23f 3b970cbb --limit 12` shows 1,587 fewer instructions
(1,585 under `spl:puts` and two at its caller), 167 fewer events, 476 fewer
SRAM accesses and 53 fewer register reads and writes each. DRAM accesses,
requested delays and card bytes agree. Six functions move from ran to can run.
Callers, callees and tree include possible edges. Tree expands each ID once.
A path prefers a single witnessed stack, then follows possible calls.
A last resort labeled `address reference only` is not a dispatch.

### Where might time go?

`q slow` uses **own** counts so each operation appears once. Rank and
reason are judgments. Card transfers, live training and command polls
come first because the CPU depends on hardware progress. Then serial
transmit, fixed requests of at least 1,000 µs, the uncached copy, high-traffic BL31 tree helpers, shorter
waits, register traffic, DRAM and other work. Within a group, sort by
the corresponding signal, then ID. This is a review order. Poll trips,
cache misses and overlap on the device are unknown. No weighted score or
conversion of accesses to time. Use `q cost X` for inclusive counters.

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
   Removing that site loses one scheduling check and its timer loop, no
   exclusive functions. Keep the independent bus-error wait at 0x25b74.
   Absent from BOOT_AUDIT.
2. **Tree placement** — `spl:load_simple_fit` → `spl:memmove` at 0x2377c.
   The tree alone costs 26,913 inclusive instructions, shifting 35,848 bytes
   down eight bytes from 0x4a056840. Equal-address calls for the two other
   images cost 13 each. Matching transfer and final placement could remove
   all three moves and their three `spl:memcpy` calls. Seven unrelated
   copies remain. High risk. The controller needs alignment, BL31 needs
   the tree at the expected address and a failed read must leave no stale
   header. [Placement constraints](FIRST_STAGE_RESULTS.md#card-controller-reads).
   BOOT_AUDIT 9 covers later searches, not this move.
3. **Duplicate header read** — `spl:spl_mmc_load` → `spl:h_spl_load_read`
   at 0x23e18 starts with one sector. The next call at 0x2399c asks for
   the same sector plus two more. Reuse the first sector and fetch the
   continuation. Only one sector of transfer disappears. Both calls and
   the shared block driver may remain. Medium risk to length checks,
   buffer ownership and recovery. Absent from BOOT_AUDIT.
4. **Missing absolute positions** — `spl:load_simple_fit` →
   `spl:fit_image_get_data_position` at 0x2366c. All three calls miss,
   then `spl:fit_image_get_data_offset` succeeds. Dropping the absolute
   form removes the wrapper and three searches (6,792 inclusive
   instructions). All 13 helpers below it remain shared. Medium risk.
   Require the packager to guarantee offset-only images and retain bounds
   checks for all three destinations. Absent from BOOT_AUDIT.
5. **Empty schedule checks** — `spl:udelay` → `spl:schedule` at 0x250c0.
   All 109 calls precede card callback registration on this run and
   issue no callbacks. Removing just these checks excludes 2,180 own
   instructions with no descendants. Medium
   risk if delayed or retry paths need `spl:mmc_cyclic_cd_poll`.
   Absent from BOOT_AUDIT.
6. **Empty hooks** — `spl:board_init_f` → `spl:sunxi_sram_init`,
   `spl:clock_init` → `spl:gtbus_init` and `spl:clock_init_sec`,
   `spl:mmc_get_op_cond` → `spl:board_mmc_power_init`, and
   `spl:board_init_r` → `spl:spl_perform_arch_fixups`,
   `spl:spl_perform_board_fixups` and `spl:spl_board_prepare_for_boot`.
   Seven calls and seven immediate returns, no children or state outputs.
   Low value and low risk only while these hooks remain empty.
   Absent from BOOT_AUDIT.

Already gone in `3b970cbb` and ranked first on `0a16e23f` alone,
the banner in [BOOT_AUDIT 8](BOOT_AUDIT.md#to-the-menu) accounted for
53 serial writes. `spl:preloader_console_init` no longer calls `spl:puts`.
Serial setup and error output remain. Training stays live.
For any change to training, **dani decides** (BOOT_AUDIT 10).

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

## Rebuild from linked inputs

Use the [pinned recipe](FIRST_STAGE_RESULTS.md#decision-for-dani-on-loader-2)
for the named digest. PACKAGE contains `loader.bin`, `spl.elf`, `u-boot.elf` and
`bl31-reference.elf`. Use `--stage spl` with just the first pair or
`--stage bl31` for the three secure maps. Keep LLVM nm, objcopy and
addr2line on PATH or set CROSS_COMPILE to their common prefix.
The long runs compile a host counter with `cc`.

```sh
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with capstone==5.0.9 --with pyelftools==0.33 python -B tools/loader-web/build.py PACKAGE
```

The builder checks SHA-256, reconstructs the linked bytes before running,
replays twice and counts independently. The [input list](../tools/loader-web/inputs/3b970cbb.sha256)
pins this package. Both reviewed first stages are pinned. For another
compatible build supply `--loader-sha256` and `--elf-sha256`. A changed
secure binary, hardware interface or unrecognized handoff needs review.
Raw JSON, compressed for long runs, and generated HTML stay under ignored
`kernel/work/loader-web/`. The summaries record uncompressed log hashes.
