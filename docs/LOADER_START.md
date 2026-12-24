# A faster loader start

**Host only, 2026-12-22.** Built on the Mac, never written to a card or started on
a unit. **Saved for a later cycle:** it needs dani at B, and dani has not been
asked yet. It has nothing to do with [deep sleep](DEEP_SLEEP.md): either can be
taken without the other, and this one is tried first.

## The decision for dani

**The question:** may this one loader be written to B's card, to measure it?

`50e09ff40a20570e951d15e61e0a71d0408a615fa9a2654c60ee8e656c3fd7ff`, 475,136 bytes

| | |
| --- | --- |
| Why | **Every start may get 55 to 125 ms faster** ([the estimate](#the-estimate)). The work saved is counted, its time is a guess, and B's card is the only way to know |
| What changes | Where the loader's three parts lie in the file. RAM training, voltages and all code are byte for byte today's. The control DTB gets two unused properties |
| Checked | Two identical Mac builds. On an emulated CPU the real first stage puts every part in the right place |

| Risk | What happens | Way back |
| --- | --- | --- |
| It does not start | B stays dark | B's card goes into the Mac's reader and today's `fe50103b` is written back |
| B misses updates | B refuses birdOS updates while another loader is on its card | The same, or over USB while B still starts |
| The card has a slow spell | A start that is already 1 to 2.6 s late may lose the gain | None needed |

**What dani needs to do:** say yes to this digest, press power for five cold
starts, and put B's card in the Mac's reader if B stays dark. A and C are not
touched.

**If it works,** dani decides separately whether it becomes the loader of every
unit.

## Why it is slow today

The first stage (SPL) reads BL31, U-Boot proper and the control DTB from the
card into a buffer, then copies each to its address. It runs without caches, and
its `memmove` moves 8 bytes at a time only if both ends are 8-byte aligned. In
today's loader all three sit 4 bytes off, so it moves 431,209 bytes one at a
time, in 862,418 separate RAM accesses.

It is this way because U-Boot puts the parts inside the header of its container
(FIT) by default, and nobody chose the alignment.

## The change

[fit-direct.patch](../kernel/uboot-fast/jump/patches/fit-direct.patch) puts the
parts behind the header, each on its own card sector. The unchanged first stage
then reads BL31 and U-Boot proper straight to their final address.

| | Today | `fit-direct` |
| --- | --- | --- |
| Card reads | 2 | 5, for about one sector more in total |
| Bytes copied afterwards | 431,209, 1 at a time | 35,848 (the DTB), 8 at a time |

An earlier version of this fix, `fit-align`, only shifted the parts by 4 bytes.
It kept an eighth of the accesses, so `fit-direct` replaces it.

**One difference on a bad card.** SPL ignores a failed read of the DTB when the
DTB is a read of its own. U-Boot proper then finds zeros instead of a DTB and
stops. Today the same failure stops one step earlier. Both end in a dark screen
until the next power-on. `spl-read.py` refuses a loader in which the zeros would
be missing.

### The estimate

| | Count | Time |
| --- | --- | --- |
| Accesses no longer needed | 862,418, less 8,962 for the DTB | 60 to 128 ms saved, if one takes 70 to 150 ns. That is a guess. Less if the RAM controller buffers the writes, more because the loop's own instructions are uncached too |
| Three more card reads | 3 | 0.7 to 2.5 ms lost |
| **Net** | | **About 55 to 125 ms saved** |

Are five reads instead of two worth it? Yes, in an ordinary start. In U-Boot's
[ordinary traces on B](../kernel/uboot-fast/jump/README.md#bus-time-in-ordinary-reads)
a read costs 0.23 to 0.25 ms beyond its data (the small reads' total less their
frame time, over 27 and 45 reads). As an upper value, Linux's random 4 KiB reads take
0.83 ms at the [95th percentile](SD_CARD.md). The copy would have to run at about
3 ns per access for the extra reads to cancel the gain.

The exception is a rare slow spell of the card, where one
[unproven model](../kernel/uboot-fast/jump/README.md#where-to-look-for-a-pause)
adds about 30 ms to each read. Three more would cost about 90 ms and could
cancel the gain. Those starts were 885 to 2,619 ms late anyway.

## What was checked

On the Mac's build `50e09ff4`:

- First stage, BL31 and U-Boot proper equal today's byte for byte. The control
  DTB differs only by `fit,external-offset` and `fit,align`.
- [spl-read.py](../kernel/uboot-fast/check/spl-read.py) ran the first stage on an
  emulated CPU with a scripted card: 849 sectors in 5 reads against 848 in 2,
  every part at the right address in every card mode, and each failed read ends
  as described above.
- [fel-image.py](../kernel/uboot-fast/check/fel-image.py) accepts the file.

The emulator does not model time, the real card or RAM.

## Trial on B

**The trial moves to A** (2026-12-23), because PaperPlane stays on B. Read A for B in the
steps here and in the request above. It still needs dani's approval of the exact file. The five power-ons in step 4 are B's, so take
A's own with `fe50103b` first.

First rebuild the file on the Mac. This is the item list of the
[loader page](../kernel/uboot-fast/README.md#build) plus `fit-direct`:

```sh
OUT=$PWD/kernel/work/loader/direct sh kernel/uboot-fast/jump/build.sh \
    direct=harness-watchdog,ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick,jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,env:silent=1,cfg:CONFIG_ZSTD=y,cfg:CONFIG_ZSTD_LIB_MINIFY=n,cpu-clock,card-quick,safe,package,fit-direct,0110,0103
shasum -a 256 kernel/work/loader/direct/direct/loader.bin
python3 -B kernel/uboot-fast/check/fel-image.py kernel/work/loader/direct/direct/loader.bin
python3 -B kernel/uboot-fast/check/spl-read.py kernel/work/loader/loader.bin kernel/work/loader/direct/direct/loader.bin
```

The digest must be the one above. If the loader's sources or patches changed since,
it is another loader and needs its own request.

The build needs [what every loader build needs](../kernel/uboot-fast/README.md#build).
The script checks each file's digest. Keep `kernel/work/loader/loader.bin`, which
the trial falls back to.

1. **Before:** with `fe50103b`, run `bird-bench.py boot -n 20 --clock` and
   `dram-training.py` on B's current build.
2. **Write**, only after dani approves the digest above, under the
   [usual rules](../kernel/uboot-fast/README.md#writing-a-card).
3. **After:** the same two commands, then 5 power-ons by dani.
4. **Compare the first firmware marker.** Restarts against step 1. Power-ons
   against the five on B with `fe50103b`, 491.5 ms [489.9 to 508.3]
   ([LPDDR3](LPDDR3.md)): the marker comes before Linux, so the older system
   does not matter.
5. **It passes if** all 25 starts reach the menu, the training record is
   unchanged, and the marker comes earlier in both kinds of start, with ranges
   that do not overlap. Otherwise write `fe50103b` back.

If dani then takes it, its digest replaces `fe50103b` in the updater, the card
image and the loader page in one change. [Deep sleep](DEEP_SLEEP.md#trial-on-b)
is tried only after this trial has ended.

## What else the first stage wastes

From source and the linked code. These need a new first stage, so they wait
until the trial above shows how much time is left. None is built. RAM training
and voltages stay as they are.

| Waste | Possible change | Worth |
| --- | --- | --- |
| Instructions come uncached from on-chip memory: nothing turns the instruction cache on | Turn it on after RAM setup, so that training runs as today | Unknown, helps the card loop below most |
| The CPU moves the card data itself, 4 bytes per step, about 108,000 steps | Let the card controller write to RAM | Unknown. At best the card's own 18 ms remain |
| Fixed card waits of 6 ms, and up to 1 ms between readiness checks | Shorter waits as in [card-quick](../kernel/uboot-fast/jump/patches/card-quick.patch). Here the card was just used by the boot ROM, but no failure history exists for it | Up to about 6 ms |
| **Resetting the power chip's I2C bus waits 20 ms.** The source comment says 2 ms, and PaperPlane has the same wait | [twsi-reset-2ms](../kernel/uboot-fast/jump/patches/twsi-reset-2ms.patch), written, in no loader | 18 ms, from the linked code |
| The header sector is read twice | Keep the first copy | Under 1 ms |
| The first stage is padded from 37,840 to 40,960 bytes, which the ROM reads too | Smaller padding. It also moves everything behind it | Unknown, small |

### What PaperPlane's loader already does

PaperPlane (github.com/PaperPlaneOS/paperplane, read at 4c6443b on 2026-12-22)
boots the same RG34XX-SP with one loader for every H700 device: U-Boot 2026.01,
TF-A with the same suspend stub, built from ROCKNIX's recipe. Its README gives
0.8 to 0.9 s from the counter to the kernel on an RG SP. Ours is 0.93 s
([BOOT_STAGES](BOOT_STAGES.md)), so the patches below are not a large gap on
their own. They are listed because each one matches a step we measured or
still list as waste. Source only: none of them was built or timed here.

| PaperPlane patch (`chips/h700/loader/patches/`) | What it does | Here |
| --- | --- | --- |
| 2007-spl-icache-after-dram | First stage: instruction cache on after PMIC, RAM training and clock-up, off and invalidated again before BL31 | **New.** The first row of the table above. Training runs as today |
| 2008-proper-icache-before-relocation | U-Boot proper: instruction cache on at the first `board_init_f` call, and invalidated after relocation when only it is on | **Partly here.** Our early-caches window turns caches on from `initf_dm` to `console_init_f` only |
| 2009-no-device-scan-before-relocation | Skips the pre-relocation scan of the whole control tree, since no node is tagged for it and nothing in `board_f` uses what it binds | **New.** We made that scan cheaper with caches. PaperPlane skips it. Check our `board_f` for a user first |
| 2010-memmove-backward-in-words | Overlapping upward `memmove` in aligned words instead of bytes (libfdt moves the rest of the tree for each new node) | **New, likely small.** PaperPlane hit it about 100 times for its own `/bootstage` report. Count our tree edits before building it |
| 2004-no-kernel-move | `kernel_addr_r` 0x40200000, so `booti` runs the Image where it lands | Already here: `jump/build.sh` sets 0x40200000 |
| 2005-lz4-word-copies | U-Boot's LZ4 built without strict alignment, fixed-size copies inlined | Already replaced: our stream decoder decodes while the card reads, and zstd is a choice |

**Measured on B, 2026-12-22:** after a power-on PaperPlane reaches U-Boot proper
285 ms after the counter starts (n=1), `fe50103b` 492 ms (n=5). On restarts it is 169
against 372. Its parts are read straight to
their address and its first stage has the instruction cache on
([steps](PAPERPLANE_BOOT.md#their-first-stage-step-by-step)). `fit-direct` alone has not run.

PaperPlane is GPL-3.0-or-later, but its THIRD_PARTY.md says its U-Boot changes
keep their GPL-2.0 terms, the same as U-Boot. Check each patch's own header
before copying it.

**Proposed 2026-12-23:** try `fit-direct`, the instruction cache and the 2 ms wait as
[one file](PAPERPLANE_BOOT.md#1-one-first-stage-loader), so dani is needed once.

A new first stage still needs dani's approval of its exact digest, as above.
Deep sleep's loader ([DEEP_SLEEP](DEEP_SLEEP.md)) is the next time the first
stage is rebuilt, so 2007 and 2009 would ride with it rather than make a third
loader request.
