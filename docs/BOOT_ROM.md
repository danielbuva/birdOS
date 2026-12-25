# The chip's own start-up: boot ROM and early memory set-up

Study, 2026-12-24. **Nothing here is installed, and only the read-only `rom-facts.py` ran on a handheld (A).** **R** is read or counted in the ROM's
code under [brom.py](../kernel/uboot-fast/check/brom.py), **M** measured on a unit earlier, **E** an estimate.

The ROM is the [H616 non-secure dump in smaeul/sunxi-blobs](https://github.com/smaeul/sunxi-blobs/tree/master/sun50iw9p1/nbrom)
(SHA-256 of its first 48 KB `a5b6de2a…4deec`). H700 is the same die family, and **A has this very ROM** ([rom-facts.py](#what-a-has-to-answer), 2026-12-24).

## In short

1. **The ROM leaves the card ready for data, and our first stage identifies it again.** Keeping the ROM's session
   drops most of the 11 ms of card set-up (E). This is the one large gain found. It is
   [written](#keep-the-roms-card-session) and replayed, and in no loader.
2. **The ROM reads exactly as many bytes as our header says, at 12 MHz on four lines.** Every 8 KB less is 1.4 ms (R).
3. Nothing else in the ROM answers to us: it picks its own clocks, and the card in TF1 at sector 16 comes first.
4. In early Linux the 6 ms slice is memory being written. The one new cut found is small: the bounce buffer.

## What the ROM does

Caches off, CPU at 408 MHz (24 MHz for the first moments). About 42,000 instructions.

| Step | What | Time |
| --- | --- | --- |
| Start | Looks for a resume request and the FEL pin | small |
| Clocks | If RTC register `07000160` bits 0 and 1 are not both set, sets them and **waits 4 ms**. Then PLLs | 0.3 ms, or 4.3 |
| Where from | Efuse and boot pins pick a list. SD in TF1 is first in every list | - |
| Card, 400 kHz | CMD0, 800 µs, CMD8, ACMD41 until ready (800 µs between tries), CMD2, CMD3 | 1.7 ms bus, plus 1.3 ms for each "busy" |
| Card, 6 MHz | CMD9, 13, 7, SCR, **four lines** | 0.1 ms |
| Read, 12 MHz | Sector 16 alone (the header), then the whole length from sector 16 again | 0.1 + 7.0 ms for 40 KB |
| Check, jump | Checksum, pins back to idle, card clock off and controller in reset | small |

If sector 16 is bad it tries 6 MHz, then **sector 512** (256 KiB), then eMMC, SPI flash and so on, then USB (FEL). So
[BaseOS's observation](BASEOS_BOOT.md#for-the-loader) is in the code. It never asks the card for high speed (no CMD6).

### Against the 27.8 ms measured on A

| Part | ms | |
| --- | ---: | --- |
| Data and commands on the card's wires, shortest gaps | 8.9 | R |
| Fixed delays (without the 4 ms) | 1.9 | R |
| The card's own waiting: busy after CMD0, time to the first byte of each read | **not split** | most of the rest, E |
| Running 42,000 instructions uncached, and anything before the ROM's first instruction | **not split** | E: a few ms |

The counter's zero is the chip leaving reset. **Power button to that moment is the power chip's sequence**: apart from
the [hold time](POWER_KEY.md) nothing of ours was found to set it. At a switch-on the first stage starts about 117 ms
later than at a restart (M on B, [PaperPlane](PAPERPLANE_BOOT.md)). A card that
comes from no power and answers "busy" for longer would explain it. That is a guess, and another card would test it.

### What depends on us

| Thing | Effect |
| --- | --- |
| Length in the header (any whole number of sectors) | 0.087 ms per 512 bytes. 24 KB instead of 40 saves 2.8 ms, 8 KB saves 5.6 (R). A real card adds nothing per byte |
| `07000160` at reset | 4 ms if something of ours cleared bit 0 or 1. Linux's RTC clock driver can gate bit 0 (`iosc`), and by its tables keeps it on. Power-on value has both set (read from the D1, same layout). Both set on A after a restart |
| Place | Sector 16 only. A bad or torn header there costs the retry |
| RTC `070001a0` | The ROM writes where it booted from and why a try failed, for this start and the last one |
| RTC words `07000100` to `0700013c` | **Not touched** (R), so the menu's [first picture](MENU.md#the-first-picture) may use them |
| The card | Its busy time and read delay. A card choice, not code |

[rom-length.py](../kernel/uboot-fast/check/rom-length.py)'s question (does the time follow the length) is answered by the
code: yes, about 0.17 ms per KB, above the 0.1 that file set as the threshold. A trial would now only confirm it.

## Keep the ROM's card session

[FIRST_STAGE_RESULTS](FIRST_STAGE_RESULTS.md#continuing-the-rom-card-session) found no usable state contract. The code gives one:

| At our first instruction | |
| --- | --- |
| Card | Selected, transfer state, four lines, default speed, no transfer open (CMD12 sent) |
| Controller | Clock off, in reset, pins idle. Set up again from scratch |
| `0x551a4` (16 bits) | The card's RCA |
| `0x55198` | The card's OCR: bit 30 set means block addresses |

Both words are on the ROM's stack. Our SPL's stack starts at `0x52a00` and grows down, so they survive; read them first.
`bird-boot` already [continues the first stage's session](../kernel/bird-boot/README.md#what-it-does) on A, so the idea
works here once, one step later.

### Written: `spl:card-session`

[The patch](../kernel/uboot-fast/jump/patches/card-session.patch), after `spl:card-waits`, **in no loader and on no
unit**. The first thing the first stage does is copy the two words. It then takes the session only if the words name a
ready, block-addressed card, this start came from TF1 (either copy) and no start before this one is unfinished
(the count bird-boot and U-Boot keep in an RTC word). Without that last rule a session that served the first stage and
nothing after it would be taken at every restart, and after three starts the light would only blink
([loader model](../tools/loader-model/README.md)):

0. A word that isn't the count goes into the same RTC word (`0x42435301`, low byte not zero), and the watchdog runs, 16 s for the whole system.
   If the first stage or BL31 stops anywhere after that, the unit restarts by itself and that start takes no session. bird-boot takes both over at its first
   steps: it doesn't know the word, so it begins its count anew, and it sets the watchdog again. This is for what the replays can't show, since the first run on
   a unit is the loader write itself.
   [`spl:stage-watchdog`](../kernel/uboot-fast/README.md) replaces this step: the watchdog runs at every start and has a word of its own.
1. Host at 25 MHz. CMD13 with the ROM's address: **transfer state, ready, unlocked, no error bit**.
2. One line, deselect, then the usual set-up from where the address is known: CID by address (CMD10), CSD (it must be
   version 2, which is what block addressing means), select, SCR, the high-speed check, four lines, the high-speed switch.
3. 50 MHz and read, as today.

13 commands. No CMD0, no power-up wait, no card write, and no clock the card is not already run at today. The CID and CSD
are read so that the retry after a failed read can tell it is the same card, as today. `bird-boot` gets the same session
as before.

**Any doubt ends in today's set-up from CMD0**, short waits first and then the full ones, as `spl:card-waits` has it. A
refusal without a timeout adds the commands already sent, under 1 ms (E). A wait that runs out is cut at 20 ms, and a
card that also holds its data line can cost a second 20 ms in the clean-up, so **at most about 40 ms**. An adopted
session that goes wrong later, in a read, is recovered as today.

[The linked replay](../kernel/uboot-fast/check/spl_session.py) runs 75 hand-overs of the built first stage against a card
with states, plus 12 read faults after an adopted set-up: four or one line, default or high speed; byte addressing
claimed or real; idle, ready, identified, deselected, mid-read, mid-write, programming, locked, error bits; another
address; no card; the second copy at sector 512; each of the 13 commands answering wrongly or not at all; the
controller's clock update never finishing, with what the stage notes checked each time. A restart and a watchdog restart need no case of their own: the ROM runs
again and identifies the card from CMD0, so the hand-over is the same. A start over USB never gets to the card.
**Not covered:** what a real card does that the model doesn't, and whether the ROM's two words are still in memory at our
first instruction on a handheld ([under Linux they read zero on A](#what-a-has-to-answer)). If they are not, the session
is never taken and the start is today's; the card's share of the stage marks shows which happened.
The loader's earlier checks (IDMA faults, card set-up scripts, register replays) pass unchanged with the item on.

| | Saves, estimate |
| --- | ---: |
| Against the next first stage without `spl:card-25mhz` | about 10 ms |
| Against it with `spl:card-25mhz` | about 6 ms |

`spl:card-25mhz` speeds up the commands this path no longer sends. With both on, it only shortens the fall-back, so it
is not worth a trial of its own. The estimates come from [LOADER_STUDY](LOADER_STUDY.md#the-timeline)'s 11 ms;
the stage marks on A measure it. The stage stays 40,960 bytes, with 24 to spare (cloud GCC 13; the Mac's compiler left 488 before the watchdog), and with `card-25mhz` as well it no
longer fits (the build stops if the stage grows). **Leave `card-25mhz`
out.**

**The stage says what happened**, so that one start on a handheld answers it even if the session was not taken. It notes,
at `0x200a0` in the header's skipped bytes ([`bird_card_note.h`](../kernel/uboot-fast/jump/patches/card-session.patch)):
the two words as found, how far the session got, the card's answer to CMD13 and the [ROM's four time
stamps](#the-roms-own-time-stamps). `bird-boot` passes the eight words on as `/chosen/bird,spl-card`
([contract](BOOT_CONTRACT.md)), and `rom-facts.py` reads them out. Without the session the property is absent. U-Boot
proper, the fall-back from `bird-boot`, does not pass it on.

It is a loader write: dani's typed words for the file, on A, with dani beside it.

A **small stub** that the ROM loads and that reads the rest faster saves less: today's first stage is nearly all RAM,
power and card code, which the stub would need too.

### Could the first stage be smaller?

Of about 40.7 KB used (symbol sizes of the linked file, cloud GCC 13 build):

| Part | KB | Could go |
| --- | ---: | --- |
| Card driver and block reads | 10.8 | Little |
| RAM set-up | 9.3 | No: live training stays |
| Image and device tree reading (FIT) | 4.5 | Mostly, with a fixed table of where the three images are. A new loading path to prove |
| Console printing and its texts | about 3.5 | Mostly. A dead start then says nothing on the serial pads |
| Power chip and its bus | 2.4 | Little |
| eMMC support | 2.3 | Yes: this handheld starts from SD. Written as `spl:sd-only`, off: 2,360 bytes less, all card replays pass |
| The rest (clocks, entry, general) | 7 | Little |

A step pays 0.087 ms per 512 bytes, but only if the padding shrinks with it: the file is padded to 40,960 bytes now,
and the check requires that. eMMC alone is about 0.3 ms. **32 KB (1.4 ms) needs all three rows**, about 9 KB, and the
second image then moves 16 sectors up. That is a project for after the card session, not part of it.

## Early Linux

Build 13's kernel on QEMU's `virt` board (2 GB, Cortex-A53), with a plugin that counts every load and store up to the
clock's start and a simple model of the 512 KB cache. Real counts of work, **not** times; no virt-board result is a time on A.
For the [6.2 ms slice](LINUX_BEFORE_MENU.md#where-the-time-goes) it counts 2.56 million instructions, as the study did:

| Piece | Instructions | Written | Mostly |
| --- | ---: | ---: | --- |
| Bounce buffer and zone lists | 0.44 M | 4.1 MB | 2 MB buffer zeroed **twice** |
| Records of reserved memory, free blocks | 1.9 M | 2.4 MB | page records, freeing pages |
| Slab | 0.23 M | 0.3 MB | |

At A's 4.3 GB/s the 6.9 MB are 1.6 ms, and the instructions perhaps 2 (E). That is over half of 6.2; the rest is not
explained until A prints the `early_marks=1` lines. Caches are on here: the kernel turns them on before its first C code.

| Cut | Saves | |
| --- | --- | --- |
| `early_records=1` (on for the build after 20) | Zeroes the buffer once, and fewer records | Done on A |
| `swiotlb=512` on the command line | Buffer of 1 MB, not 2: 1 MB less zeroing, about 0.25 ms (E), 1 MB of memory | New. No build needed |
| `swiotlb=noforce` | No buffer: about 0.5 ms (E), 2 MB | New. Linux then rounds small allocations up to 64 bytes, so memory may not come out ahead |

All devices of this chip reach all 2 GB, so the buffer only serves small unaligned transfers. Nothing else in the slice
looked removable without the [cuts already written](LINUX_BEFORE_MENU.md#four-cuts-that-wait-for-a). The CRC that dominates
build 13 before this slice (12.6 million instructions) is gone with `tree_sum`.

## What A has to answer

One read-only command, any time A runs Linux, no card write:

```sh
python3 -B rom-facts.py --dump /tmp/rom.bin      # kernel/uboot-fast/check/rom-facts.py, as root
```

| Line | Decides |
| --- | --- |
| `xo_ctrl` | Whether every restart pays the 4 ms |
| `rom sha256` | Whether this study's ROM is A's. If not, run `brom.py` on the dump |
| `rom_ocr`, `rom_rca` | Whether the words survive. RCA should equal the number after `mmc0:` |
| `rom_record` | Which place the ROM booted from |
| `rom_tick` | **Where the 27.8 ms went** (below) |

**A's answers, 2026-12-24** (build 18, loader next-b, over SSH after a clean restart, n=1): `xo_ctrl` 083f10f7, so the ROM does not wait
the 4 ms. ROM checksum a5b6de2a, **the ROM this study read**. `rom_record` 000088ff. OCR and RCA both read 0 under Linux, with the
card at RCA 0001. By then that memory is cleared or no longer readable, so this neither confirms nor refutes the two
addresses. Only the first stage itself can, by reading them before anything else.

The words at `0x55198` could have been overwritten by the time Linux runs. A mismatch there doesn't kill the idea: the
first stage reads them before anything else does.

### The ROM's own time stamps

The ROM times its delays and timeouts on the 24 MHz counter that starts at reset, and the last reading at each depth of
its stack is still there afterwards. Emulated with its own delay running (`brom.py --ticks`), four of them mark stages:

| Word | Left by | So it is when |
| --- | --- | --- |
| `0x54e14` | The wait for the SCR | The card is identified, including all of its busy time |
| `0x54ea4` | The wait after setting four lines | 6 MHz set-up done |
| `0x54fec` | The stop command of the first read | The header is read |
| `0x5505c` | The stop command of the second read | The whole first stage is read |

With `bird,spl-ticks`'s first mark, our first instruction, this splits the 27.8 ms into five pieces. The fourth should be
about 7 ms for 40 KB, which checks the reading itself. **Not split:** the ROM's work before its first card command, and
the card's busy time, which both fall before the first mark. `rom-facts.py` says so if the four don't rise in order,
which means something has used that memory since. A's zeros at `rom_ocr` make that likely. So
`spl:card-session` copies all four at its first instruction, and `rom-facts.py` prints them as `first stage rom_tick`.

## How others do it

[BaseOS](BASEOS_BOOT.md) and [PaperPlane](PAPERPLANE_BOOT.md) take the same ROM as given (28.1 ms on B), and neither's
notes mention keeping its card session. Mainline U-Boot identifies the card again.
