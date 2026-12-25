# One loader for LPDDR3 and LPDDR4 units

State: **on A, B and C since 21 December 2026, and the only supported loader**
(dani, 2026-12-22). The loader is `fe50103b`, 474,169 bytes, from the pinned
toolchain, with the Linux device tree change on all three.

On B, an LPDDR4 unit: PH6 high, `vdd-dram` 1100000 uV, 2 GB and a training
record identical to the old loader's. 60 of 60 restarts came back. Linux starts
at 816.6 ms instead of 830.9 (medians, n=60 and 20), a usable menu 139 ms later
with both. The planned trial is complete with 5 power-ons by dani (21 December,
v6.23-i3fca818, menu shutdown, then the power button, on USB power). Each lost
its RAM contents, took the fast path and gave 2 GB, 1100000 uV, the same
training record and no failed service. Median [min–max] ms:

| Power-on, n=5 | `fe50103b` | Loader before it |
| --- | ---: | ---: |
| Counter start to first marker | 491.5 [489.9–508.3] | 519.7 [518.3–522.8] |
| Counter start to usable menu | 1089.8 [1088.2–1107.3] | 1311.6 [1310.0–1314.0] |

The old loader ran an older system, so the second row is not the loader's gain
alone. A cold start still costs about 120 ms more than a restart before the
first marker (371.8, n=60). Everything about LPDDR3 is still
source, host and emulator results: dani has only 2 GB LPDDR4 units.

A and C, also LPDDR4 with 2 GB, took it over USB with the written bytes read
back. Restarts on v6.23-iabd7fa4, counter start to usable menu, median
[min–max] ms:

| Unit | Before | `fe50103b` | Restarts back |
| --- | ---: | ---: | ---: |
| A | 1772.4 | 989.1 [986.8–992.7], n=20 | 37 of 37 |
| C | 1053.0 [1037.1–1068.5], n=5 | 1052.5 [1025.7–1077.2], n=20 | 29 of 29 |

A's gain is large because it still had a much older loader. RAM size and
1100000 uV are unchanged. One read-timing lane varies by one step between
starts, with the old loader on C too (5 of 16), because it is calibrated live.
A memory copy check found no wrong word in 672 GiB on A or 680 GiB on C.
A has since started from off to the menu with it at least twice. C started from off with it once.

Why: [RG34XX-SP units with LPDDR3 ship](BOOT_CONTRACT.md#ram-types-in-shipping-units-public-sources)
and every earlier birdOS loader set up LPDDR4 only, so they stayed dark.

## What changes

| Stage | Change | Source |
| --- | --- | --- |
| First stage (SPL) | Reads Anbernic's RAM strap, then uses that type's supply and settings. Geometry detection and read calibration still run live on every boot. Nothing is cached | [0110-lpddr3-strap.patch](../kernel/uboot-fast/optional/0110-lpddr3-strap.patch) |
| U-Boot's device tree | `vdd-dram` becomes 1.1–1.2 V instead of exactly 1.1 V. U-Boot only sets a rail whose two limits are equal | same patch |
| Linux device tree | The same range. Linux keeps a voltage that is already inside it, and no driver requests another | [vdd-dram.dtso](../tools/system/vdd-dram.dtso), applied by [kernel.sh](../tools/system/kernel.sh) |

BL31 needs no change: v2.12.0 leaves the AXP717's regulators alone.

**Choosing the type.** The strap is PH6 with the pull-up on: high is
LPDDR4, low is LPDDR3, as Anbernic's boot0 reads it. The SPL turns the
pull-up on before it talks to the PMIC and reads the pin just before it
sets the DRAM supply. A high pin decides at once. A low pin is read again
for boot0's full 5 ms before it counts as LPDDR3. The type is therefore
known before the first voltage is written, so LPDDR4 is never given 1.2 V.
If the PMIC refuses 1.2 V, the SPL restarts instead of training LPDDR3
below its minimum.

**No second guess.** If the chosen type fails to train, the SPL stops as
today. Trying the other type would mean putting the wrong voltage on RAM.

**LPDDR3 settings.** 672 MHz and ROCKNIX's LPDDR3 values for these boards,
the same as in the [ROCKNIX fork](https://github.com/Jacob-Matthew-Cook/distribution/releases/tag/h700-dram-detect-20261006)
that boots both types. They match the LPDDR3 set in Anbernic's current
RG34XX-SP boot0 except for two trained delays, see
[below](#compared-with-knullis-march-fix).

## Trained once

**Not used: on 2026-12-25 dani decided against it.** Every unit keeps the full search at every start. The patch stays here, off.

**Written on 2026-12-24, in no loader, on no unit** (`spl:dram-known`,
[dram-known.patch](../kernel/uboot-fast/jump/patches/dram-known.patch)). dani approved writing it.

U-Boot sets the RAM up four times at every start: for ranks and width, for the columns, for the rows, then for good.
That is 16 to 17 of the 22 ms on A (estimate). The patch does it once, with the layout A, B and C all have (10
columns, 15 rows, two ranks, full width, 2 GiB), and then checks it. The training is live at every start, as before, and
none of it is stored.

**The size stands in the loader, not in a record on the card.** The search result would be the same on every unit we know:

| Where | Read before RAM works | What can go wrong |
| --- | --- | --- |
| **In the loader (chosen)** | Costs nothing | A unit with another size searches at every start and is about 5 ms (estimate) slower than today |
| A sector on the card | Needs a second card reader that lives in on-chip memory. 256 bytes are left there. The card's set-up would move ahead of the RAM's | A writer in Linux, power cuts while it writes, a card moved to another unit |
| Inside the first stage on the card | Costs nothing | A torn write leaves no loader |
| A word of the clock chip | Costs nothing, belongs to the unit, one write can't be torn | Nobody knows whether the ROM uses it ([M2](HANDHELD_CHECKS.md)). The best place if a unit with another size turns up |

**The check** puts marks at the start of RAM and at the end of each rank. No address bit may lead back to the
start, and all marks must still be there. Then it puts the old contents back, so the crash log survives. A
failed training, a failed check or an unfinished last start (0x07000118 not 0) means today's full search.
Not noticed: a chip with *more* columns or rows. A 4 GiB unit would run with 2 GiB. No RG34XX-SP with that is known.

**Does the last training need the three before it?** In the registers, no: from 80 random starting states the end
is the same. While it runs it sees switches the earlier ones left on, if the RAM block's reset does not clear them.
Two matter: calibrated reads (PHY 0x04, bit 5) and the lane delays (PHY 0x08, bit 3). Today's *first* set-up runs
without them and must pass for ranks and width to be found, and the new one writes exactly what that one writes, but
for the address wiring. So it should train. It could still settle on another read timing than today's
last pass, and the supply has had about 16 ms less to settle. Only a unit can show both.

**Host result:** [dram-known.py](../kernel/uboot-fast/check/dram-known.py) runs the linked first stages with and
without it, LPDDR4 and LPDDR3, eight other chips, a refused training, missing memory, a stuck bit and an unfinished
start. It also passes on top of the current first-stage items. 40,704 of 40,960 bytes are then used.

**A trial on A would have been:** `dram-training.py` after 20 restarts and 5 switch-ons against the same with today's
loader, first on the read timing (`gate`), then the RAM row of the stage marks, then the memory copy check for an hour. If the read
timing differs, setting the RAM up twice still saves half.

## Compared with Knulli's March fix

Analysis, 2026-12-22. No loader change follows from it.

Knulli fixed 1 GB units ([#481](https://github.com/knulli-cfw/distribution/issues/481))
by shipping a newer Anbernic boot0, not source: knulli-linux `d2c9262`
(17 March 2026, "Updated H700 boot0 and dts for new updated H700 devices
(different RAM config/speed)") replaced every H700 `boot0.img`. For the
RG34XX-SP, `572015ab…` became `9565c453…`. Knulli runs Anbernic's boot0 and
U-Boot from stock firmware, so there was no mainline change to copy.
[boot0-dram.py](../kernel/uboot-fast/check/boot0-dram.py) reads both:

* **Before:** strap selection off (DRAM.ext mode 0). boot0 always used its
  LPDDR4 header set, so an LPDDR3 unit stayed dark. That is the failure in #481.
* **After:** mode 1. boot0 reads PH6, PH7, PH8 and PH10 with pull-ups and takes
  set `PH6 | PH7 << 1 | PH8 << 2 | PH10 << 3`: 14 (PH6 low, the rest high) is
  LPDDR3, 15 (all high) is LPDDR4, 1 to 13 a generic DDR3 set at 792 MHz.
  This confirms that the new units are LPDDR3 and that PH6 low selects it.

The DRAM.ext layout comes from [SenkOS's notes](https://github.com/HookedBehemoth/SenkOS/blob/master/docs/straps.md)
and matches these files byte for byte.

| Field mainline uses | 0110 `lpddr3_para` | boot0 set 14 |
| --- | --- | --- |
| clk, type | 672, LPDDR3 | 672, LPDDR3 |
| dx_odt, dx_dri, ca_dri | 0x06060606, 0x0d0d0d0d, 0x1919 | same |
| odt_en | 0x9988eeee | same |
| tpr0–tpr3 | 0, 0, 0x1, 0 (default voltage) | same |
| tpr6 (vref) | 0x2fb08080 | same |
| tpr10 (training steps) | 0x402f4489 | same |
| tpr11 (write bit delays) | 0x10121013 | 0x0e0e0f0e |
| tpr12 (read bit delays) | 0x0d0e0d0e | 0x0f10110f |

We keep ROCKNIX's tpr11 and tpr12. boot0 trains both on every cold start and
writes the result back to its header: the same LPDDR4 field is 0 in set 15,
then 0x1c1f1f1b, 0x22262523 and 0x23262723 in the headers of three trained
images. So set 14 holds starting values. With tpr10 = 0x402f4489, mainline
applies tpr11 and tpr12 as fixed delays and runs only read calibration
(`dram_sun50i_h616.c`, v2026.01). It needs trained values, as our LPDDR4
`TPR11` 0x1b1f1e1c sits next to boot0's trained 0x1c1f1f1b. ROCKNIX's look
like trained values, and SenkOS reports that an LPDDR3 RG40XX H boots
mainline with them. That is another board, so only an LPDDR3 RG34XX-SP
can settle it.

**A sister model runs these settings** (read on 2026-12-24).
[nerves_system_rgsp](https://github.com/kek/nerves_system_rgsp) starts an Anbernic RG SP, an LPDDR3 board, with
mainline U-Boot at 672 MHz and 1.2 V, and its [`DRAM_VERIFIED`](https://github.com/kek/nerves_system_rgsp/tree/main/uboot)
gives the header that unit's boot0 had trained: the drive and termination values, tpr6 and tpr10 of our table,
tpr11 0x0f141213 and tpr12 0x0d0e0d0e. Ours are 0x10121013 and 0x0d0e0d0e, so they are trained values of
a unit like it, not starting values. It is one unit of another model, with no long memory check
and no word on its PH6.

Two more differences:

* **Mode registers: settled.** Set 14 holds MR1 0xc3, MR2 0x06, MR3 0x01, mainline
  writes MR1 0x83, MR2 0x1c (RL 14, WL 8), MR3 0x01. The trained header of the RG SP holds
  mainline's three, so boot0 computes them at run time.
* **Strap.** The SPL decides on PH6 alone. boot0 picks LPDDR3 only for set 14.
  A board with PH6 low and another pin low would get LPDDR3 from us and DDR3
  or LPDDR4 from boot0. No shipping SP is known to do that, and both
  choices would fail training rather than damage RAM, so the loader stays
  as it is. [strap.py](../kernel/uboot-fast/check/strap.py) now reads all
  four pins and says STOP if the two would disagree.

## Cost on LPDDR4 units

No waiting and no larger ROM read, but not literally zero instructions:

* The SPL file stays 40,960 bytes, so the ROM reads the same amount. The
  code grows by 800 bytes into existing padding (38,043 used, GCC 13).
* One pin adds 5 register reads and 4 writes. The runtime choice adds 444
  to 578 instructions to about 25,000, and no delay. Expect microseconds.
  Not measured on a device.
* [0103](../kernel/uboot-fast/optional/0103-quiet-spl.patch) removes the
  SPL's serial messages. Building both together should more than pay for the
  strap. That saving is also unmeasured.

An LPDDR3 unit spends 5.5 ms more than an LPDDR3-only loader would: the
5 ms strap wait and 0.5 ms for the rail to rise. Shorten both only with
measurements from a real unit.

## Evidence (host and emulator, 2026-12-21)

`./run-host-tests.sh lpddr3` builds four SPLs from the pinned source and
runs their linked code in a CPU emulator with modelled registers, RAM
wiring, strap and PMIC ([spl-dram.py](../kernel/uboot-fast/check/spl-dram.py)).
It needs an AArch64 GCC, `fdtget` and Python's `unicorn` and `setuptools`,
and takes about 90 s on four cores.

* **LPDDR4:** apart from the strap pin, every register write, PMIC write and
  delay is identical to today's SPL, in the same order, in seven memory
  shapes from 512 MiB to 4 GiB.
* **LPDDR3:** apart from the strap and the rail wait, they are identical to
  U-Boot's own LPDDR3-only build with ROCKNIX's settings.
* A pin that takes up to 4.9 ms to rise still reads as LPDDR4. A refused
  1.2 V write stops before any RAM access.
* The complete safe-mode loader built with this has the same 474,169 bytes.
  After the SPL it differs from the same build without it in 3 bytes, the
  voltage limit. U-Boot proper and BL31 are identical.
* On the shipping Linux device tree the overlay changes one value,
  `regulator-max-microvolt` of `vdd-dram`.

The emulator cannot show signal quality, real voltages, real delays or
whether the settings suit a real chip. These builds used Ubuntu's GCC 13.
An installable loader has to come from the pinned toolchain on the Mac.

## Building it

See [the loader](../kernel/uboot-fast/README.md#build).

## Before writing a unit

Everything is on the SD card. If a unit stays dark, put in another card, or
restore this one in a reader. Nothing is written to the handheld.

1. **Before any write**, run [strap.py](../kernel/uboot-fast/check/strap.py)
   as root on B or C. Expect `PH6 high: LPDDR4`, `boot0 set 15` and 1100000 uV.
   Anything else means the strap is not what we think. Stop there.
2. Install the new Linux device tree with the current loader. Expect
   `vdd-dram` still at 1100000 uV.
3. Write the loader to B's card with its backup and restore script at hand,
   as [the loader page](../kernel/uboot-fast/README.md#writing-a-card) describes.
   Check that the RAM size, the rail and the [training record](../kernel/uboot-fast/check/dram-training.py)
   match the old loader. Compare 5 power-ons and 60 restarts with it.
4. **On an LPDDR3 unit**, first run [boot0-dram.py](../kernel/uboot-fast/check/boot0-dram.py)
   on its stock card in the Mac's reader (`sudo python3 -B kernel/uboot-fast/check/boot0-dram.py /dev/rdiskN`).
   Expect `chosen when PH6 low, PH7 high, PH8 high, PH10 high` under set 14 and
   no difference but tpr11 and tpr12. If the stock card's header itself is
   type 7, its tpr11 and tpr12 are that unit's trained delays: note them.
   Then boot a card prepared the same way as B's and run strap.py: expect
   `PH6 low: LPDDR3`, `boot0 set 14`, 1200000 uV and 1024 MiB.
5. Run [load.sh](../kernel/uboot-fast/check/load.sh) on the LPDDR3 unit, then
   cold starts, restarts and standby. Only that unit can qualify the LPDDR3
   settings.

Step 4 needs a spare 512 MB unit or a 1 GB unit from 2026.

## Less memory after the loader

Checked on 2026-12-24 for 1 GB and 512 MB, in the emulator and from source, on no unit:

* **Addresses.** Every fixed one lies below 0x5a000000: the loader's buffers (0x40000000 to 0x50000000, all three
  sizes in [headroom.py](../kernel/uboot-fast/headroom.py)) and the crash log at 0x58000000. Our U-Boot proper starts Linux with 2 GB,
  1 GB and 512 MB, a 24 MB archive arrives undamaged, and Linux gets all of the RAM
  ([check-other-units.py](../tools/cloud/check-other-units.py)).
* **Fixed budgets.** Linux keeps 32 MB for devices (ordinary pages use it too) and about 61 MB free
  ([IDLE_MEMORY](IDLE_MEMORY.md)). That is 3% of 2 GB but about 12% of 512 MB.
* **Games.** 1 GB may be enough for all, and a trial on B with memory taken away is
  [written](IDLE_MEMORY.md). 512 MB was never tried: expect the heavy systems (PSP, Dreamcast, N64, ports) to run short.
* [bird-boot](../kernel/bird-boot/README.md) (experiment) assumes 2 GB. It notices less and leaves the start to U-Boot.
* PortMaster is told 0 GB on a 512 MB unit, because its number is rounded ([portmaster-control.txt](../tools/system/portmaster-control.txt)).
  Decide what ports get there once such a unit exists.

A card with the old Linux device tree must not go into an LPDDR3 unit even
with the new loader: Linux would lower its RAM to 1.1 V while running.
