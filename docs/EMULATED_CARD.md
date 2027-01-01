# The emulated board's card, with real waits

The emulated RG34XX-SP ([h700-qemu.patch](../tools/cloud/h700-qemu.patch)) can read from a card that takes as long as our own
test cards do, and that fails the way a bad card fails. **Off by default:** without the two variables below, a run is what it was before.
The processor's speed is not part of it. An emulated processor is slower than ours, by a different factor for every kind of work.

## Use

`H700_CARD=onn`, `kioxia` or `sdu1` before any program that starts the board. An unknown name stops QEMU.

| | onn (A) | Kioxia (C) | "SDU1" (B) |
| --- | ---: | ---: | ---: |
| From power to "ready" | 18 ms | 66 ms | 120 ms |
| To the first byte, in a row | 0.21 ms | 0.13 ms | 0.17 ms |
| To the first byte, elsewhere | 0.36 ms | 0.22 ms | 0.27 ms |
| One pause in a read of more than 8 KB, in a row / elsewhere | none | 0.24 / 0.16 ms | none |
| Bytes at 50 MHz, four lines | 23.8 MB/s | 24.2 MB/s | 24.2 MB/s |
| First answer after a start says "last command damaged" | no | yes | no |

A command and its answer take the time their bits need at the clock the registers set, and so do the bytes. "In a row" is a read that starts
where the last one ended.

**A card in the second slot (TF2)** is a drive at `if=sd,index=2`. Its controller takes 8 KB for each piece of a transfer, like the one that Linux's tree names there. With 64 KB Linux's memory was overwritten.

`H700_CARD_BAD=WHAT@SECTOR`, with or without `H700_CARD`: reads over that sector go wrong once. `x3` behind it means three times, `x0` always.
`+1` before that lets the first one be right.

| WHAT | What happens |
| --- | --- |
| `late:MS` | The first byte comes that much later |
| `none` | No answer to the command |
| `answer` | The answer arrives damaged |
| `crc` | The block at SECTOR arrives damaged, and the read ends there |
| `stop` | Nothing comes from SECTOR on, until the controller's own time limit |

After `crc` and `stop` the blocks before SECTOR are in RAM, and the card goes on sending until it is told to stop. A driver that forgets that fails here
too. With either variable the card also checks the number of lines: when card and controller use a different number, every read is damaged.

`H700_CARD_SLOW` multiplies all of the card's times. check-bird-boot.py sets it to 10, to keep the balance with the slow processor. For a comparison
of times it has to be 1.

A worn-out card that refuses or drops writes is a switch of its own: `H700_CARD_REFUSES=MS` and `H700_CARD_DROPS=MS`.

### The switch on the boot slot

An optional third patch for QEMU 8.2.2, [h700-late.patch](../tools/cloud/h700-late.patch),
goes after `h700-qemu.patch` and `h700-card-1v8.patch`. It lets the switch
and the card disagree during the [split start](KERNEL_SPLIT.md#the-boot-card-while-code-is-missing).

- `H700_TF1_ABSENT=N` makes the first N reads of PF6 say absent. Each
  later read says present. The card stays connected and there is no
  insertion interrupt. This counts samples, including any after a restart
  of the board. It models neither the length of a pulse nor a card pulled out.
- `H700_CARD_BAD=timeout@SECTORxN` withholds an answer N times. Only
  CMD17 or CMD18 **beginning** at that sector counts. Two packed blocks
  may share a sector, so a read passing through it has to work.
  With `timeout:BYTES@SECTORxN` the transfer size must match too.
  This tells apart two pieces beginning at one address even if the
  second one is requested first. No data reaches memory. The first timeout includes command complete (`0x104`),
  the rest give response timeout alone (`0x100`). These are inputs to
  the test. They cannot tell why a real command went unanswered.
- `H700_TF1_TRACE=1` prints each command on the first slot to standard
  error with its argument, byte count and the board's virtual time in
  nanoseconds. A zero byte count means a command without data. Separate
  lines record the actual samples and missed answers.

[Running the test](../tools/cloud/README.md#the-boot-card-during-the-split-start).

### The clock in the command trace

Keep elapsed times from the same clock together. In the H700 board
on QEMU 8.2.2 the SD controller records `QEMU_CLOCK_VIRTUAL` in ns.
The Arm counter reports 24 MHz to Linux. In this version
`gt_cntfrq_period_ns` takes the integer quotient of a billion and
24 million. Each tick takes 41 virtual ns. A second by the guest
counter takes **984 ms** on the card trace.

To place a command next to a Linux event in the same start, first
turn the virtual ns into ticks with `ns // 41`. For elapsed time
subtract the corresponding starting tick, then divide by 24,000
for guest ms. Record `cntvct_el0` beside a boot-time reading and
again beside a message to the kernel log. The two clocks have
different origins. Pair them anew on a restart. Check the timer
implementation again when changing QEMU. This conversion applies
only to the emulated board.

[An example with the menu and applications](APPS_READY_PATH.md#counting-the-card-commands)
compares the last late read with the time Linux finished that block.

## Where the numbers come from

- **Power to ready:** the time at which the boot ROM has the card, from the board's own clock, in starts from off: 27.4 to 32.0 ms (onn, n=4), 72.6 to
  80.2 (Kioxia, n=3), 130.5 and 139.6 (SDU1). The ROM needs 10.6 to 11.0 ms of it with a card that is already awake. A Kioxia card that had just
  been put in took 104 ms once. The table has the middle, not the spread.
- **Reads:** [card-request](../tools/bench/card-request.c) in Linux on A and C, and on A with B's card ([results](SD_CARD.md#what-one-card-request-costs)).
- **The Kioxia's pause:** what its longer reads take beyond the bytes. Where in the read it lies was not measured. The model puts it after the
  first 8 KB. On the handheld the first byte of a 16 KB read in a row came after 0.13 or after 0.36 ms. The model always takes 0.13.

## How far off it is

[check-card.py](../tools/cloud/check-card.py) asks the card without Linux in between. December 27, 2026, three runs:

- Reads of 4 KB to 4 MB: within 0.5% of the table plus the command's own 2 µs.
- Against the handhelds' whole starts, read by [bird-boot](../kernel/bird-boot/README.md):

| Time for 1 MB (10^6 bytes), unpacking included | Handheld | Emulated |
| --- | ---: | ---: |
| Linux, onn card | 44.3 ms | 44.2 ms |
| Linux, Kioxia card | 43.5 ms | 43.6 ms |
| Start archive, onn card | 42 ms | 42.9 ms |
| Start archive, Kioxia card | 42 ms | 42.3 ms |

  One start each. The files differ (4.16 MB of Linux and 0.52 MB of archive on the handhelds, 5.07 and 1.15 here), so only the time for each MB
  compares.
- **Under Linux a small read is far too slow:** 0.84 ms for 4 KB on the onn card, 0.44 on the handheld. The card is right, but the emulated
  processor adds about 0.4 ms to a request, and 0.65 at 128 KB. So use the model for how long the card works and in which order things finish,
  not for what a request costs in Linux.

## Not in it

- Writes, erasing and a card's own housekeeping. Writes keep the board's old even pace.
- The spread between two reads, and how long a card takes to get ready again after a reset command.
- A second card, 1.8 V and any clock at which a card would fail.
