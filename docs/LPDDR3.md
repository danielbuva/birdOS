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
A has since started from off to the menu with it at least twice. C has not had a cold start with it yet.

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
that boots both types. Nobody has compared them with the boot0 of an
LPDDR3 RG34XX-SP yet.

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
   as root on B or C. Expect `PH6 high: LPDDR4` and 1100000 uV. Anything
   else means the strap is not what we think. Stop there.
2. Install the new Linux device tree with the current loader. Expect
   `vdd-dram` still at 1100000 uV.
3. Write the loader to B's card with its backup and restore script at hand,
   as [the loader page](../kernel/uboot-fast/README.md#writing-a-card) describes.
   Check that the RAM size, the rail and the [training record](../kernel/uboot-fast/check/dram-training.py)
   match the old loader. Compare 5 power-ons and 60 restarts with it.
4. **On an LPDDR3 unit**, first read the DRAM settings in boot0 on its stock
   card (type 7 is LPDDR3) and compare them with `lpddr3_para` in the patch.
   Then boot a card prepared the same way as B's. Expect 1200000 uV in Linux and the
   right RAM size.
5. Run [load.sh](../kernel/uboot-fast/check/load.sh) on the LPDDR3 unit, then
   cold starts, restarts and standby. Only that unit can qualify the LPDDR3
   settings.

Step 4 needs a spare 512 MB unit or a 1 GB unit from 2026.

A card with the old Linux device tree must not go into an LPDDR3 unit even
with the new loader: Linux would lower its RAM to 1.1 V while running.
