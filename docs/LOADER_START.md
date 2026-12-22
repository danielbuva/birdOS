# A faster loader start

**Host only, 2026-12-22.** No loader with this change has been built on the Mac,
written to a card or started on a unit, and dani has approved none. It has
nothing to do with [deep sleep](DEEP_SLEEP.md): either can be taken without the
other.

## The decision for dani

**The question:** may this one loader, named by its digest, be written to B's
card to measure it? Not asked yet.

| | |
| --- | --- |
| Built on the Mac, on no card | `50e09ff40a20570e951d15e61e0a71d0408a615fa9a2654c60ee8e656c3fd7ff`, 475,136 bytes, two identical builds |
| Checked on the Mac | Both checks below pass: 35,848 bytes copied, 8 at a time, instead of 431,209 one at a time. First stage, BL31 and U-Boot proper equal today's byte for byte |
| What it may save | **Perhaps 60 to 125 ms on every start.** The amount of work saved is counted. The time per step is a guess, so only B can show the real gain |
| What changes | Where the loader's three parts lie in the file. The first stage, with RAM training and voltages, stays byte for byte the same. So do BL31 and U-Boot proper. The control DTB gets two unused properties |
| Size | About 700 bytes more than today's `fe50103b` |

| Risk | What happens | Way back |
| --- | --- | --- |
| It does not start | B stays dark | Put B's card in the Mac's reader and write `fe50103b` back |
| B misses updates | B refuses birdOS updates while another loader is on its card | The same |

**What dani needs to do:** approve the digest, be near the Mac's reader, and
press power for five cold starts per loader. A and C are not touched. USB cannot
measure this, because it skips the part that gets faster.

## Why it is slow today

The first stage (SPL) reads BL31, U-Boot proper and the control DTB from the
card into a buffer, then copies each to its address. It runs without caches, and
its `memmove` moves 8 bytes at a time only if both ends are 8-byte aligned. In
today's loader all three sit 4 bytes off, so it moves about 433,000 bytes one at a
time, in about 866,000 separate RAM accesses. At an assumed 70 to 150 ns each
that is 60 to 130 ms.

It is this way because U-Boot puts the parts inside the header of its container
(FIT) by default, and nobody chose the alignment.

## The change

[fit-direct.patch](../kernel/uboot-fast/jump/patches/fit-direct.patch) puts the
parts behind the header, each on its own card sector. The unchanged first stage
then reads BL31 and U-Boot proper straight to their final address.

| | Today | `fit-direct` |
| --- | --- | --- |
| Card reads | 2 | 5, for about one sector more in total |
| Bytes copied afterwards | All, 1 at a time | The DTB, about 36,000, 8 at a time |

An earlier version of this fix, `fit-align`, only shifted the parts by 4 bytes.
It kept an eighth of the accesses, so `fit-direct` replaces it.

**One difference on a bad card.** SPL ignores a failed read of the DTB when the
DTB is a read of its own. U-Boot proper then finds zeros instead of a DTB and
stops. Today the same failure stops one step earlier. Both end in a dark screen
until the next power-on. `spl-read.py` refuses a loader in which the zeros would
be missing.

## What was checked

With Ubuntu's compiler and a stand-in for BL31, so not a candidate:

- The first stage and U-Boot proper are identical with and without the patch.
- [spl-read.py](../kernel/uboot-fast/check/spl-read.py) ran the linked first stage
  on an emulated CPU with a scripted card: every part ends at the right address,
  in every card mode, and each failed read ends as described above. For this
  build its code addresses were adapted. On the Mac it runs as it is.
- [fel-image.py](../kernel/uboot-fast/check/fel-image.py) accepts the file, and
  `sunxi-fel`'s source handles parts behind the header.

## Build and trial

1. Done 2026-12-22. Build `direct` twice in a separate `OUT`: the item list of the
   [loader page](../kernel/uboot-fast/README.md#build) with `fit-direct` added
   after `package`. Keep `kernel/work/loader/loader.bin` as it is.
2. Done, both pass. Check both files:

   ```sh
   python3 -B kernel/uboot-fast/check/fel-image.py OUT/direct/loader.bin
   python3 -B kernel/uboot-fast/check/spl-read.py kernel/work/loader/loader.bin OUT/direct/loader.bin
   ```

   The first must report about 36,000 copied bytes, 8 at a time, or 0. The second must pass
   both files, with 5 reads for the new one. Compare U-Boot proper and BL31 with
   today's.
3. After dani approves that digest, write B's card under the
   [usual rules](../kernel/uboot-fast/README.md#writing-a-card).
4. Compare it with `fe50103b` on the same build: `bird-bench.py boot -n 20 --clock`
   and 5 power-ons each. The gain must show before the first firmware marker.
   Compare the training record with `dram-training.py`.
5. **Keep it if** all starts work and the first marker comes earlier in both
   kinds of start. Its digest then replaces `fe50103b` in the updater, the card
   image and the loader page in one change. Otherwise write `fe50103b` back.

## What else the first stage wastes

From source and the linked code. These need a new first stage, so they wait
until the trial above shows how much time is left. None is built. RAM training
and voltages stay as they are.

| Waste | Possible change | Worth |
| --- | --- | --- |
| Instructions come uncached from on-chip memory: nothing turns the instruction cache on | Turn it on after RAM setup, so that training runs as today | Unknown, helps the card loop below most |
| The CPU moves the card data itself, 4 bytes per step, about 108,000 steps | Let the card controller write to RAM | Unknown. At best the card's own 18 ms remain |
| Fixed card waits of 6 ms, and up to 1 ms between readiness checks | Shorter waits as in [card-quick](../kernel/uboot-fast/jump/patches/card-quick.patch). Here the card was just used by the boot ROM, but no failure history exists for it | Up to about 6 ms |
| The header sector is read twice | Keep the first copy | Under 1 ms |
| The first stage is padded from 37,840 to 40,960 bytes, which the ROM reads too | Smaller padding. It also moves everything behind it | Unknown, small |
