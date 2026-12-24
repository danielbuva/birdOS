# The chip's own start-up: boot ROM and early memory set-up

Study, 2026-12-24. **Nothing here is installed, and only the read-only `rom-facts.py` ran on a handheld (A).** **R** is read or counted in the ROM's
code under [brom.py](../kernel/uboot-fast/check/brom.py), **M** measured on a unit earlier, **E** an estimate.

The ROM is the [H616 non-secure dump in smaeul/sunxi-blobs](https://github.com/smaeul/sunxi-blobs/tree/master/sun50iw9p1/nbrom)
(SHA-256 of its first 48 KB `a5b6de2a…4deec`). H700 is the same die family, but **that A has this ROM is not shown yet**:
[rom-facts.py](#what-a-has-to-answer) asks.

## In short

1. **The ROM leaves the card ready for data, and our first stage identifies it again.** Keeping the ROM's session would
   drop most of the 11 ms of card set-up (M). This is the one large gain found.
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
| `07000160` at reset | 4 ms if something of ours cleared bit 0 or 1. Linux's RTC clock driver can gate bit 0 (`iosc`), and by its tables keeps it on. Power-on value has both set (read from the D1, same layout). **Check on A** |
| Place | Sector 16 only. A bad or torn header there costs the retry |
| RTC `070001a0` | The ROM writes where it booted from and why a try failed, for this start and the last one |
| RTC words `07000100` to `0700013c` | **Not touched** (R), so the menu's [first picture](MENU.md#the-first-picture) may use them, once A's ROM is confirmed |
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

**Proposed fast path in the first stage:** set up pins and controller, four lines, CMD13 with that RCA. It must answer
"transfer" with no error bit. Then CMD6 to high speed, 50 MHz, and read. **Anything else runs today's full set-up**, which
begins with CMD0 and so recovers from any state. No card is written.

- **Gain:** up to about 10 of the 11 ms on A (E).
- **Open for the loader thread:** `struct mmc` needs capacity and a few fields that identification fills; the retry that
  checks for the same card needs the CID, which this path doesn't have; SDSC cards and a start over USB take the full path.
- **Replaces:** [`spl:card-25mhz`](../kernel/uboot-fast/README.md#build) on the fast path, and the reason for card set-up
  beside RAM training ([idea 5](LOADER_STUDY.md#ideas-by-gain)).
- It is a loader write: dani's typed words for the file, on A, with dani beside it.

A **small stub** that the ROM loads and that reads the rest faster saves less: today's first stage is nearly all RAM,
power and card code, which the stub would need too.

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
| `early_records=1` (written, off) | Zeroes the buffer once, and fewer records | Already owed on A |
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

**A's answers, 2026-12-24** (build 18, loader next-b, over SSH after a clean restart, n=1): `xo_ctrl` 083f10f7, so the ROM does not wait
the 4 ms. ROM checksum a5b6de2a, **the ROM this study read**. `rom_record` 000088ff. OCR and RCA both read 0 under Linux, with the
card at RCA 0001. By then that memory is cleared or no longer readable, so this neither confirms nor refutes the two
addresses. Only the first stage itself can, by reading them before anything else.

The words at `0x55198` could have been overwritten by the time Linux runs. A mismatch there doesn't kill the idea: the
first stage would read them before anything else does.

## How others do it

[BaseOS](BASEOS_BOOT.md) and [PaperPlane](PAPERPLANE_BOOT.md) take the same ROM as given (28.1 ms on B), and neither's
notes mention keeping its card session. Mainline U-Boot identifies the card again.
