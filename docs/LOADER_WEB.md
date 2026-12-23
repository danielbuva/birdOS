# Loader 2 call map

Start with [the first-stage summary](loader-web/0a16e23f/SUMMARY.md).
This is the proposed `0a16e23f` package with the banner. The only device
here is a model. The first instruction counted is the card image branch
at 0x20000. The last is the transfer to BL31. The ROM is opaque and no
BL31 instruction runs. No installation or change to firmware is implied.

## Use a clean checkout

```sh
q() { python3 -B tools/loader-web/query.py "$@"; }
python3 -B tools/loader-web/check.py
python3 -B tools/loader-web/test_query.py
python3 -B tools/loader-web/page.py 0a16e23f
```

The reader, checks and offline HTML generator use only Python's standard
library. Open `kernel/work/loader-web/0a16e23f.html` directly. Use
`--loader PREFIX` for a different map, `--json` for rows and the omitted
count, and `--limit N` to change the default 20 rows. Use full IDs.
`q diff PREFIX PREFIX` compares all four tables, including cost and position.
Callers, callees and tree include possible edges. Tree expands each ID once.
A path prefers a single witnessed stack, then follows possible calls.
A last resort labeled `address reference only` is not a dispatch.

## Ten questions answered by the checked-in map

| Ask | Answer for 0a16e23f |
|---|---|
| Who requested RAM setup first? `q callers spl:mctl_core_init --limit 1` | `spl:mctl_auto_detect_rank_width` at 0x2284c, event 957. Six other sites omitted. |
| What does console setup call? `q callees spl:preloader_console_init` | `spl:serial_init` at event 109, then a tail call to `spl:puts` at 121. |
| How does the image loader reach the copy? `q path spl:spl_load_simple_fit spl:memmove` | Through `spl:load_simple_fit` on a recorded stack. |
| What is one level under clock setup? `q tree spl:clock_init --depth 1` | `spl:clock_init_safe`, `spl:gtbus_init`, `spl:clock_init_uart`, `spl:clock_init_sec`. |
| What did moves cost? `q cost spl:memmove` | Three calls, 30 own instructions, 26,939 inclusive. |
| What goes with the banner? `q without spl:puts --limit 50` | Six exclusive functions, three shared, 1,585 observed instructions. Diagnostics still reference this code. |
| Which fixed waits ran for card setup? `q waits --limit 100` | `spl:bird_wait` requested 3 × 50 µs. `spl:sunxi_mmc_core_init` requested 1, 10 and 300 µs. Total 461 µs. |
| What repeated? `q repeated` | Among ten rows, `spl:mmc_update_clk` ran six times and `spl:h_spl_load_read` requested sector 96 twice. |
| Which values went unread? `q unread-state` | The ROM recovery save and four overwritten read marks. Only the last read mark survives. |
| Where is the move? `q source spl:memmove` | `lib/string.c:599`, address 0x24ec0. |

## Ranked cuts for review

1. **Banner** — `spl:preloader_console_init` → `spl:puts` at 0x2347c.
   This run loses that call, `spl:serial_puts`, `spl:eserial1_puts`,
   `spl:_serial_puts`, `spl:_serial_putc` and `spl:ns16550_putc`, including
   53 transmit writes. Console selection and scheduling remain shared.
   Keep serial setup for errors. Low risk except for losing the normal
   progress line. [BOOT_AUDIT 8](BOOT_AUDIT.md#to-the-menu) already names it.
2. **Tree placement** — `spl:load_simple_fit` → `spl:memmove` at 0x23784.
   The tree alone costs 26,913 inclusive instructions, shifting 35,848 bytes
   down eight bytes from 0x4a056840. Equal-address calls for the two other
   images cost 13 each. Matching transfer and final placement could remove
   all three moves and their three `spl:memcpy` calls. Seven unrelated
   copies remain. High risk. The controller needs alignment, BL31 needs
   the tree at the expected address and a failed read must leave no stale
   header. [Placement constraints](FIRST_STAGE_RESULTS.md#card-controller-reads).
   BOOT_AUDIT 9 covers later searches, not this move.
3. **Missing absolute positions** — `spl:load_simple_fit` →
   `spl:fit_image_get_data_position` at 0x23674. All three calls miss,
   then `spl:fit_image_get_data_offset` succeeds. Dropping the absolute
   form removes the wrapper and three searches (6,792 inclusive
   instructions). All 13 helpers below it remain shared. Medium risk.
   Require the packager to guarantee offset-only images and retain bounds
   checks for all three destinations. Absent from BOOT_AUDIT.
4. **Duplicate header read** — `spl:spl_mmc_load` → `spl:h_spl_load_read`
   at 0x23e20 starts with one sector. The next call at 0x239a4 asks for
   the same sector plus two more. Reuse the first sector and fetch the
   continuation. Only one sector of transfer disappears. Both calls and
   the shared block driver may remain. Medium risk to length checks,
   buffer ownership and recovery. Absent from BOOT_AUDIT.
5. **Empty schedule checks** — `spl:udelay` → `spl:schedule` at 0x250c8.
   All 109 calls precede card callback registration on this run and
   issue no callbacks. Removing just these checks excludes 2,180 own
   instructions with no descendants. Two serial checks remain. Medium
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

These are branch costs, not predicted savings. Training stays live.
For any change to training, **dani decides** (BOOT_AUDIT 10).

## Rebuild from linked inputs

Use the [pinned recipe](FIRST_STAGE_RESULTS.md#decision-for-dani-on-loader-2)
for the named digest. PACKAGE is a directory containing just the two required
inputs, `loader.bin` and its unstripped `spl.elf`. Keep LLVM nm, objcopy and
addr2line on PATH or set CROSS_COMPILE to their common prefix.

```sh
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with capstone==5.0.9 --with pyelftools==0.33 python -B tools/loader-web/build.py PACKAGE
```

The builder hashes both inputs, checks the boot header and compares the
flattened ELF including zero padding against the image after the 96-byte
header. The reviewed pair is pinned. Pass `--loader-sha256` and
`--elf-sha256` for independent pins on another build. Use the same command
for the banner-free revision. This reader expects the linked H700
stage-mark and card model interfaces. Changes to those interfaces, missing
symbols and unsupported exception transfers require review.
Two full traces must agree byte for byte and a separate pass counts
instruction visits without collecting a trace. Output goes to
`docs/loader-web/<first eight hex digits>/`. Raw JSON and HTML stay in
ignored `kernel/work/loader-web/`. SHA256SUMS covers the published text.
The summary records the two inputs and raw log hash.

## Read the tables

UTF-8 with tabs, decimal counters and hexadecimal addresses. Keys are
`stage:symbol` with a source path after @ for name collisions. Additional
stages can add IDs and replace boundary rows. Order starts at one.
A count is never elapsed time.

* **functions.tsv** lists linked functions and assembly entries. `own`
  counts visits charged to this symbol. `inclusive` sums whole invocations,
  including tail descendants. Do not add overlapping branches. `called`
  includes entries through jumps. `wait_us` counts explicit delay requests
  charged directly to their callers. `source` comes from ELF debug lines in
  the patched U-Boot tree. Equal-address symbols share one row and cost.
  `spl:console_puts_select.part.0` aliases `spl:fputs.part.0` and either
  name works. Only verdict and reason are recommendations.
* **calls.tsv** groups transfers by caller, instruction site, type, callee
  and target address. `first` is the event number, blank for zero hits.
  Own and inclusive costs charge the target invocation. Return edges
  carry no additional cost. Calls set a link register. Tails inherit it. Indirect targets come from
  execution. Returns name the actual destination. Entry, jump, reset and
  handoff describe transfers that do not return normally. Each invocation's
  outcome records the return convention or the closing handoff.
* **order.tsv** keeps transfer order, logical depth and invocation costs.
  At a row with repeat R and span S, take that row and the following S−1
  rows as one block, emit it R times, then advance S rows. Add S to first
  for each repeat. Only exactly equal groups up to 256 events fold.
  Instructions between transfers remain in costs and the raw log.
* **state.tsv** separates data, registers, hardware, delay requests, polls,
  repeated setup, terminal stops, property lookups and unread values.
  A lookup records the node offset and result pointer. Zero means absent
  or an error. The address in a data row can refer to RAM or to code. Site is a code address for an observed
  operation or the named storage location for a handoff. Poll counts are
  register tests, including successful ones. No fixed request is `none`.
  For an unexecuted delay the static value is per invocation. Policy rows
  give the full-retry arguments. References identify function pointers or
  address formation, with the image header as owner of linked constants.
  Unread is scoped to this run. A later reader can still exist.

Recorded means observed under this script. Static means decoded from the
linked image. Inferred means an interpretation such as a later consumer
from the [handoff contract](FIRST_STAGE_RESULTS.md#six-stage-marks).
A branch condition can be a local instruction guard, insufficient to
prove feasibility. A linked function pointer is a conservative possible
entry, never proof of an indirect call. Unknown targets stay unknown.
No path found is relative to these roots and edges. It cannot prove dead
code. `without` removes recorded subtrees, lists shared helpers and reports
incoming and state dependencies. It cannot predict a new binary, its
fallback behavior or a latency saving.

## Model and terms

Unicorn executes the 32-bit prefix and resumes in 64-bit mode at the
programmed reset address. Reset, privileged registers, exception level,
the A53 identity, counter reads, cache controls, power bus, serial readiness,
RAM aliasing and calibration results, card replies and transfer progress
are modeled. Ordinary timer reads advance by 2,400 ticks at a nominal
24 MHz. Stage samples are order tokens. A two-rank full-width LPDDR4
model reporting 4096 MiB in the simulated header and a four-line high-speed card answer the first readiness poll.
This capacity is a fixture, not a claim about a unit. Busy cards, recovery, faults and electrical behavior are
outside this trace. See [RAM probe limits](BOOT_CONTRACT.md#dram-probe-failures-source-and-host-replay).

[BOOT_AUDIT](BOOT_AUDIT.md#the-whole-start) reports a rounded 0.81 million
for a different image moving most card data through the CPU. Here the
controller moves 432,640 bytes and the CPU reads 512 words of firmware
through the queue. This changes the dominant branch. The exact earlier
trace is unavailable. For this digest the [post-RAM reader](FIRST_STAGE_RESULTS.md#evidence)
reproduces 84,663 visits. The summary reconciles the additional 2,251
by function plus 25,518 through the earlier board return. Different
counter and register models can change instruction counts.

ROM means boot read-only memory, SPL secondary program loader, BL31 the
secure runtime, ELF executable and linkable format, FIT firmware image tree,
FDT flattened device tree, RAM random access memory, LPDDR low-power
double data rate memory, MMC multimedia card, SD Secure Digital, DMA
direct memory access, CPU central processing unit, UART serial port,
FEL the ROM recovery service, PC program counter, µs or us microseconds
and MiB mebibytes. SDHC means high-capacity SD, SHA-256 the 256-bit
Secure Hash Algorithm, ACMD41 the SD initialization query, ID an identifier, and JSON JavaScript Object
Notation. eGON is the vendor header format. ATF denotes Arm Trusted
Firmware, A53 the Cortex-A53 processor, and x0–x4 its argument registers. Register and symbol spelling follows the linked image.
