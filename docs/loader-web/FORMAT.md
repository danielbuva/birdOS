# Loader map format and models

See [the map guide](../LOADER_WEB.md) for commands, examples and ranked cuts.

## Read the tables

UTF-8 with tabs, decimal counters and hexadecimal addresses. Keys are
`stage:symbol` with a source path after @ for name collisions. Additional
stages can add IDs and replace boundary rows. Order starts at one.
A count is never elapsed time.

* **functions.tsv** lists linked functions and assembly entries. `own`
  counts visits charged to this symbol. `inclusive` sums whole invocations,
  including tail descendants. Do not add overlapping branches. `called`
  includes entries through jumps. `wait_us` counts explicit delay requests
  charged directly to their callers. `inclusive_wait_us` includes children.
  `own_` and `inclusive_` split CPU loads and stores into SRAM (on-chip
  static RAM including the stack), DRAM (dynamic RAM) and `reg`
  (memory-mapped hardware registers). Count data accesses, two for
  a load/store pair. Exclude fetches, maintenance, system registers and
  model activity. `card_bytes` charges sector requests once to the read
  entry, including repeated bytes. DMA is separate from CPU stores. `source` comes from ELF debug lines in
  the patched U-Boot tree for SPL and the verified reference index for BL31. Equal-address symbols share one row and cost.
  `spl:console_puts_select.part.0` aliases `spl:fputs.part.0` and either
  name works. Only verdict and reason are recommendations.
* **calls.tsv** groups transfers by caller, instruction site, type, callee
  and target address. `wait_us` is the request at this site. `own_wait_us`
  and `inclusive_wait_us` describe requests made inside the target. `first` is the event number, blank for zero hits.
  Own and inclusive costs charge the target invocation. Return edges
  carry no additional cost. Calls set a link register. Tails inherit it. Indirect targets come from
  execution. Returns name the actual destination. Entry, jump, reset and
  handoff describe transfers that do not return normally. Each invocation's
  outcome records the return convention or the closing handoff.
  A secure monitor call (`smc`) begins a separate request. `eret` records
  an exception return, `watchdog` the modeled expiry boundary and `wfi`
  the wait for interrupt where the model stops. Hardware endpoints have
  unknown target addresses. The call into a delay wrapper carries its
  converted request only on the final transfer to the timing routine.
* **order.tsv** keeps transfer order, logical depth and invocation costs.
  At a row with repeat R and span S, take that row and the following S−1
  rows as one block, emit it R times, then advance S rows. Add S to first
  for each repeat. The first stage folds identical adjacent groups up to
  256 events. Longer runs also use a `replay` row. Its target is a one-based
  **expanded event number**. Copy S earlier events there R times and
  advance one stored row. Depth, costs, sites, targets and outcomes must
  all match. `query.expand` is the reference decoder.
  Instructions between transfers remain in costs and the raw log.
* **state.tsv** separates data, registers, hardware, delay requests, polls,
  cache transitions, repeated setup, terminal stops, property lookups and unread values.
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
from the [handoff contract](../FIRST_STAGE_RESULTS.md#six-stage-marks).
A branch condition can be a local instruction guard, insufficient to
prove feasibility. A linked function pointer is a conservative possible
entry, never proof of an indirect call. Unknown targets stay unknown.
No path found is relative to these roots and edges. It cannot prove dead
code. `without` removes recorded subtrees, lists shared helpers and reports
incoming and state dependencies. It cannot predict a new binary, its
fallback behavior or a latency saving.

## First stage

Unicorn executes the 32-bit prefix and resumes in 64-bit mode at the
programmed reset address. Reset, privileged registers, exception level,
the A53 identity, counter reads, cache controls, power bus, serial readiness,
RAM aliasing and calibration results, card replies and transfer progress
are modeled. Ordinary timer reads advance by 2,400 ticks at a nominal
24 MHz. Stage samples are order tokens. A two-rank full-width LPDDR4
model reporting 4096 MiB in the simulated header and a four-line high-speed card answer the first readiness poll.
This capacity is a fixture, not a claim about a unit. Busy cards, recovery, faults and electrical behavior are
outside this trace. See [RAM probe limits](../BOOT_CONTRACT.md#dram-probe-failures-source-and-host-replay).

[BOOT_AUDIT](../BOOT_AUDIT.md#the-whole-start) reports a rounded 0.81 million
for a different image moving most card data through the CPU. Here the
controller moves 432,640 bytes and the CPU reads 512 words of firmware
through the queue. This changes the dominant branch. The exact earlier
trace is unavailable. For this digest the [post-RAM reader](../FIRST_STAGE_RESULTS.md#evidence)
reproduces 84,663 visits. The summary reconciles the additional 2,251
by function plus 25,518 through the earlier board return. Different
counter and register models can change instruction counts.

## Secure firmware

The [package](../../tools/loader-web/inputs/3b970cbb.sha256) contains a
**reference ELF** for TF-A. It precedes four [quiet notice edits](../../kernel/uboot-fast/jump/patches/quiet-bl31.py)
and the [five restart words](../../kernel/uboot-fast/jump/patches/restart-bl31.py).
The reader reconstructs both transformations in memory. It requires exact
equality to the final 41,065 bytes embedded in the image and executes and
disassembles those bytes. Reference lines name the enclosing function.
The nine sites are explicit binary rows in state.tsv. The linked proper
and SPL must independently match the package.

[Source locations](../../tools/loader-web/inputs/bl31-lines.tsv) were
obtained from an identical flat build with debug lines. Optionally
reproduce the lookup with `tools/loader-web/bl31-lines.sh` on the pinned
source cache and toolchain, then pass
`--bl31-debug kernel/work/loader-web/bl31-debug.elf` to the builder.
The index, ELF digest, symbol locations and flat reference are checked.

The model carries forward SPL registers, SRAM, loaded bytes and modeled
peripheral state. The 24 MHz counter advances by 2,400 ticks per read.
Interrupt distribution, processor identification, privileged state,
stack selection, cache controls, power-chip register 3 (0xff), immediate
two-wire acknowledgements and a ready serial port are modeled. Memory
access counts describe architectural reads and writes to address regions.
Cache misses, translation timing, and operations performed by the model
such as consistency maintenance and zeroing whole cache lines are excluded.
The program writes its real translation controls. The emulator does not
enforce translation or predict cache behavior.

After boot, each separate request issues a single synthetic SMC #0 at
0x41000000. Delivery from non-secure 64-bit state to the programmed vector
is modeled following Unicorn's exception. The sender is outside the
stage count. The vector, dispatch tables, indirect callbacks and terminal
instructions are recorded. No operating system ran. Restart starts with
15 s remaining on a modeled running watchdog. The model honors the
observed reload and stops on the first sample at the short limit. Power-off
acknowledges the bus write and allows core shutdown code to continue to WFI.
Only the synthetic input and terminal device responses are modeled on top
of the ordinary board model. No proof of the physical outcome follows.

The C visit hook snapshots transfer sites, their next instruction and
cumulative CPU data counts. A separate histogram cross-checks the owner
of every instruction. The independent pass uses a single count hook with
no call decoding or memory counts. `TAG.json.gz` contains these snapshots,
the peripheral trace, inputs and final handoff. Tags replace / by -.

## Legend

MMU means memory management unit, PMIC power management integrated circuit,
I²C the two-wire controller bus and SCTLR the system control register.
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

TF-A means Trusted Firmware for Arm, PSCI Power State Coordination
Interface, SMC secure monitor call, WFI wait for interrupt, GIC generic
interrupt controller and EL exception level. EL2h uses the EL2 stack.
VBAR, ESR, ELR, SPSR and SCR are the vector base, exception syndrome,
exception link, saved program status and secure configuration registers.
L2 means second-level cache. ms means milliseconds, s seconds, MHz
megahertz, and ns nanoseconds. TSV means tab-separated values.
