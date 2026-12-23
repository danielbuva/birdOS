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
  all match. A `vary` row copies the same way, then replaces instruction
  counts in `own` and `inclusive` using space-separated `offset=value`
  pairs in those two columns. Offsets start at zero within the copied
  block. Apply replacements before repeating the block. This preserves
  the actual order even when two similar loops take different branches
  inside a function. No other event field may vary. The longest bird-boot
  phrase is capped at 864 events. `query.expand` is the reference decoder.
  Instructions between transfers remain in costs and the raw log.
* **state.tsv** separates data, registers, hardware, delay requests, polls,
  cache transitions, repeated setup, terminal stops, property lookups and unread values.
  A lookup records the node offset and result pointer. Zero means absent
  or an error. The address in a data row can refer to RAM or to code. Site is a code address for an observed
  operation or the named storage location for a handoff. Poll counts are
  tests, including successful ones. A blank or `none` records no fixed
  request. A recorded delay row totals the requests at that site. An
  unexecuted delay gives its static value per invocation. Policies and
  polls may give deadlines or retry limits. Do not add them to delays. References identify function pointers or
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
24 MHz. Stage samples are order tokens. The two-rank, full-width LPDDR4 model reports
4096 MiB in the simulated header. A four-line high-speed card answers
the first readiness poll. This capacity describes the fixture. Busy
cards, recovery, faults and electrical behavior are outside this trace. See [RAM probe limits](../BOOT_CONTRACT.md#dram-probe-failures-source-and-host-replay).

[BOOT_AUDIT](../BOOT_AUDIT.md#the-whole-start) reports a rounded 0.81 million
for a different image moving most card data through the CPU. Here the
controller moves 432,640 bytes and the CPU reads 512 words of firmware
through the queue. This changes the dominant branch. The exact earlier
trace is unavailable. The [post-RAM reader](../FIRST_STAGE_RESULTS.md#evidence) reproduces
84,663 visits on both packages. Each summary accounts for 2,251 more
after the board return due to different timer hooks. Through that return,
[3b970cbb](3b970cbb/SUMMARY.md) takes 23,931 visits and [0a16e23f](0a16e23f/SUMMARY.md)
takes 25,518. The full totals are 110,845 and 112,432 respectively.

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

## Two EL2 runs

The package goes to U-Boot proper. The separate bird-boot run uses
[main at d367b012](https://github.com/danielbuva/birdOS/tree/d367b012625fc47ea0ae6bee3beaeb2ee6a55f91/kernel/bird-boot).
Both start from the same verified `3b970cbb` SPL, BL31, modeled card
settings, initial supply and four build 15 files. Both replay SPL with
two ranks, full width, LPDDR4 geometry (10, 15, 2, 1) and 2 GiB. The
published standalone first stage uses 4 GiB. Changing the row count
changes that run from 110,845 to 110,833 visits. No training instructions
were patched. The SPL mark fixture uses 64-bit order tokens to exercise
both halves of each field. These two runs continue the counter from the
last token when entering BL31. The six values reach `bird,spl-ticks` in
increasing order before the first EL2 sample. They cannot measure time.

The packaged run passes SPL's actual payload and control tree to BL31.
For the experiment only, substitute the verified standalone bird-boot and
its own 336-byte control tree in simulated RAM **after** SPL, **before**
BL31. Record the resulting processor, peripheral and memory state at
`bl31:el3_exit`. Check power chip address 0x34 and the secure reservation
that BL31 added. This tests the real secure firmware with the new input.
It does not test reading a combined image from storage. No loader image
is made. A path that continues from the published SPL and BL31 maps to
bird-boot joins two scenarios. The query marks the join and the page labels
the experiment. Costs on either side describe their own run.

The [source manifest](../../tools/loader-web/inputs/bird-boot.sha256)
pins the main files. The build script extracts only the two relevant
trees from Git into the work area. It uses an existing arm64 toolchain
image with [tool binaries pinned by digest](../../tools/loader-web/inputs/bird-boot-tools.sha256), the v2026.01 U-Boot source archive, the final
`payload.bin` for the fallback checksum and sector 384 per that commit.
Both linked images, with and without debug information, must reproduce
the same release bytes and all file digests must match. Source locations
are the first linked instructions, sometimes a header or inlined function.
`u-boot-2026.01/` paths refer to that archive. For the assembly routine
`bird-boot:leave` the ID follows the executed copy. The raw histogram
indexes the linked address, while transfers keep the actual addresses.

The [sector model](../../tools/loader-web/volume.py) lays out a sparse
100 MiB FAT32 partition starting at sector 32768. Two sectors per cluster,
long file names, one contiguous extent per file. All bytes reside in
host memory. The fixture digest covers the sorted nonzero sectors, each
prefixed by its little-endian four-byte sector number. It includes only
the selector and its three files, plus filesystem metadata. The fallback
payload is a build input only. Card writes are rejected. Card detection,
identification and status are synthetic. CPU reads from the card data
register drain a ready queue. For DMA the model copies the sectors into
the programmed destinations and clears ownership on one descriptor per
four status reads. The regular path tests progress and overlaps decode
with reads. The `card sectors` rows count the 13,315 input file sectors
once each, then classify every extra sector. On this layout bird-boot
reads eight sectors of boot records, 56 allocation-table sectors, eight
directory sectors and the first kernel sector twice. U-Boot reads the
partition record and one boot record, 54 allocation-table sectors and
eight directory sectors with no duplicate kernel read. Fragmentation, stalls, damaged input and recovery were not run.

The clock model acknowledges a processor lock, a power-chip voltage
write and its readback. Panel power-mode input is 0x9c on the selected
original panel. A counter read advances by four ticks in the short panel
delay loop, 24 in bird-boot's voltage and clock functions and 2,400
elsewhere. Cache maintenance and controls are observed. No timing,
coherency, panel readiness, voltage stability, interrupt delivery or
physical watchdog behavior is proven. The two EL2 runs share the same
modeled board and file inputs. On reaching 0x40200000 they compare
the complete Image against an independent zstd decode and check
the initramfs, boot arguments, tree reservations, memory, final controls
and preserved 256 KiB secure region. The contents of that region differ between
runs at entry to EL2, so the check compares the range before and after
each individual run. No Linux instruction executes.
A reader named `linux:entry` indicates availability there. Consumption
after that point is unknown.

### U-Boot comparison

[totals.tsv](3b970cbb/proper/totals.tsv) is an aggregate ledger. The
first row is the whole interval, then one row per executed outer site
and target in order of first visit. These are the direct calls of startup,
`_main`, both board initializers, the main loop, `do_sysboot`, `label_boot`,
`do_booti` and `boot_jump_linux`, plus the streaming decoder boundary
for the audit. Calls through registers use observed destinations. Entry
through relocation and the branch into `board_init_r` are included.
`first_visit` is the one-based instruction ordinal of the site. Counters
begin after the call instruction and stop before the return address,
or include the final branch if the call reaches the Linux boundary.
`wait_us` counts calls to `udelay`. Costs are inclusive and can overlap.
U-Boot only has this ledger and [state.tsv](3b970cbb/proper/state.tsv).
Its state writer `proper:_start` means that whole program. The secure
map calls the same entry boundary `proper:entry`.

In both EL2 tables `tree` lists changes from the input Linux tree.
R and W mean read and write. BSS denotes storage cleared at startup.
FIFO is the first-in, first-out card data queue. Hashes cover raw property
bytes, including terminating zeros. A missing tree row means no change
from that input. `handoff` records selected register
values, with write count and last writer when available. `data` describes
the files, entry controls and preserved ranges. `q handoff` lines up
the three types by item, including an explicit unread size word when
only one side reads it. Register snapshots at the branch include x4 to
x30 for comparison. Only x0 through x3 are checked as arguments.
Model-dependent vectors may have different digests despite describing
equivalent slots. No equivalence is inferred
from a shared name.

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

FAT32 is the 32-bit file allocation table format. KiB and GiB mean
kibibytes and gibibytes. A sector is 512 bytes here. GPIO is a
general-purpose input/output pin. DAIF holds masks for debug, asynchronous
errors, ordinary interrupts and fast interrupts. HCR and CPTR control
virtualization and instruction traps. TTBR, TCR and MAIR are the
translation table base, translation control and memory attribute
registers. PLL is the phase-locked loop for a clock. Image denotes the
decoded kernel, initramfs the initial RAM filesystem and DTB a device
tree blob. Zstd is Zstandard, FSE finite state entropy, HUF Huffman
decoding and XXH64 the 64-bit xxHash checksum. CRC denotes a cyclic
redundancy check.
