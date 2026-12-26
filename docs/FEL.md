# Recovery and loader tests over USB (FEL)

State: **proposed, host-tested only.** Nothing here has run on an RG34XX-SP.
The [boot contract](BOOT_CONTRACT.md#ram-types-in-shipping-units-public-sources)
asks for a second recovery path for a wrong strap reading (card swap or FEL)
before release. Card swap already exists: the card goes into the Mac's reader
and [bird-uboot-flash.sh](../firmware/bird-uboot-flash.sh) restores the loader
area. This page adds the USB path, which also runs a loader from RAM without
writing any card.

FEL is the H700 boot ROM's USB download mode. When the ROM finds nothing to
boot, it waits on the USB OTG port for a host running `sunxi-fel` from
[sunxi-tools](https://github.com/linux-sunxi/sunxi-tools). Build that from Git
(`2549daa` checked): v1.4.2 lacks H616 and FIT support. The host can read
and write memory and registers, run our SPL, and load BL31 and U-Boot proper
into RAM. Nothing is written to a card.

## What runs where

| Step | Host side | Unit side | Touches a card |
| --- | --- | --- | --- |
| `firmware/bird-fel.sh check` | `sunxi-fel ver`, `sid` | boot ROM only | no |
| `firmware/bird-fel.sh strap` | three register writes, two reads, then the registers are put back | PH6, PH7, PH8 and PH10 with their pull-ups, as the SPL (PH6) and Anbernic's boot0 (all four) read them, before any RAM setup. It stops if the two would pick different RAM types, like [strap.py](../kernel/uboot-fast/check/strap.py) | no |
| `firmware/bird-fel.sh spl LOADER` | strap (a STOP ends it there), then `sunxi-fel spl`, then a RAM aliasing probe | our SPL: strap, PMIC rail, DRAM setup, then back to the ROM | no |
| `firmware/bird-fel.sh boot LOADER` | `sunxi-fel uboot` | SPL, BL31 and U-Boot proper from RAM. Proper then reads the card in TF1 as on a normal start | reads only |

`spl` and `boot` first run [fel-image.py](../kernel/uboot-fast/check/fel-image.py)
on LOADER. It replays sunxi-tools' own loading rules and refuses a loader
that FEL would place differently from SPL: a bad eGON header or checksum, an
SPL over FEL's 207,360-byte limit, a DT name with no matching FIT
configuration, compressed images, an entry point that would skip BL31, or a
U-Boot proper whose size is not a multiple of 8. sunxi-fel puts the control
DTB directly after proper, while SPL rounds that address up to 8 bytes, and
BL31 finds its PMIC node in that DTB (see [the boot contract](BOOT_CONTRACT.md) on power-off). It
also prints the proper payload's SHA-256, the same bytes that
[fit-payload.py](../kernel/uboot-fast/jump/fit-payload.py) gives birdjump.

`./run-host-tests.sh fel` runs the image check on synthetic loaders and runs
`bird-fel.sh` end to end against a stand-in for `sunxi-fel`.

## Getting a unit into FEL (unverified on the RG34XX-SP)

1. Turn the unit off. Take the card out of TF1, and out of TF2 too until
   step 5 of the device checks says whether the ROM looks there.
2. Connect the USB-C port to the Mac and press the power button. The screen
   stays dark.
3. The Mac should list USB device `1f3a:efe8`. `bird-fel.sh check` should
   print `soc=00001823` (the H616 family; the H700 is a package of it).
4. To leave FEL, hold the power button until the unit turns off.

Why this should work, from public sources:

* U-Boot's Allwinner page: the ROM enters FEL when no boot location has a
  valid image and listens on the USB OTG port as `1f3a:efe8`
  ([docs](https://docs.u-boot-project.org/en/latest/board/allwinner/sunxi.html)).
* The H700 Anbernic Type-C port is the OTG controller (`&usbotg`) in the
  mainline device tree ([LKML](https://lkml.iu.edu/hypermail/linux/kernel/2501.2/02847.html)).
  birdOS's own USB gadget already runs on that port.
* Others have booted mainline U-Boot over FEL on an RG35XX-H and an RG35XX
  Plus, with SPL reporting "Trying to boot from FEL" and BL31 "Allwinner H616
  SoC (1823)" ([RG35XX-H](https://gist.github.com/raqbit/165eaf49c739a28b604101f955781c70),
  [RG35XX Plus](https://gist.github.com/acmeplus/24290b784c727c015c5b44bc094baf0d)).
  Neither says how they entered FEL. No report covers the RG34XX-SP.

If the screen stays dark and no `1f3a:efe8` appears, sunxi-tools' magic FEL
image written to a spare card forces FEL. That writes a spare card, never a
unit's own, and is the owner's call.

## Recovery flows

**A unit stays dark after a loader write** (for example a wrong strap
reading on an LPDDR3 unit):

1. `strap` shows what the SPL and boot0 would have read, with no RAM involved.
2. `spl` with that card's loader shows whether RAM setup hands back to the
   ROM, and how much RAM it set up. A refused 1.2 V write makes our SPL
   restart, which drops the unit back into FEL with TF1 empty.
3. `boot` with a known-good loader file starts the card's own system from
   RAM. Putting a loader back on the card is still an ordinary loader write
   ([the loader page](../kernel/uboot-fast/README.md#writing-a-card)), or a
   card swap.

**Trying a loader on a unit without writing its card**, for example
[LPDDR3 step 4](LPDDR3.md#before-writing-a-unit): `spl` proves the strap and
RAM setup, `boot` the whole chain. A new loader is still the owner's decision,
because the card and the update verifier bind the installed one.

## How a FEL start differs from a card start

* The ROM and SPL do not read the card, so FEL times say nothing about cold
  start. Never compare them with `bird-bench.py` numbers.
* birdOS keeps no U-Boot environment (`ENV_IS_NOWHERE`) and its boot command
  names `mmc 0:1` directly, so proper should read the card the same way
  whatever the boot source. Device check 4 confirms it.
* Linux reports the loader prefix on the card, not the loader that ran from
  RAM. Never record a FEL start of another loader as that loader installed.
* None of the birdOS loader patches reads the boot source, so safe mode's
  counter and watchdog should behave as on a card start. Unchecked.
* The RAM probe only finds aliasing in the 3 GiB below 4 GiB. It checks no
  data and measures no timing.

## Device checks for the owner

Run `python3 -B kernel/uboot-fast/check/fel-image.py kernel/work/loader/loader.bin`
on the Mac first. If it refuses `fe50103b`, stop: `boot` would misplace
something. Then, on B with stable power, one unit at a time:

1. Enter FEL as above. Expect `1f3a:efe8` and `bird-fel.sh check` showing
   `soc=00001823` and a SID that matches B's private record.
2. `bird-fel.sh strap`. Expect `PH6 high: LPDDR4` and `boot0 set 15`, as
   `strap.py` reads them from Linux.
3. `bird-fel.sh spl kernel/work/loader/loader.bin`. Expect the first stage to
   hand back and `RAM: 2048 MiB`.
4. Hold power until off. Enter FEL again, then put B's card into TF1 and run
   `bird-fel.sh boot kernel/work/loader/loader.bin`. Expect a normal menu,
   `/chosen/bird,boot-safe` = `0 1`, 2 GB and `vdd-dram` at 1100000 uV. Then
   shut down from the menu and check that power really goes off, which shows
   BL31 found the PMIC node.
5. With TF1 empty and a card in TF2, does the unit still enter FEL? If it
   starts from TF2 instead, write that down: it is a second boot slot.
6. Note how long the power button must be held to leave FEL.

## Not done

* A button held at power-on that sends a card start into FEL would need SPL
  code, so a new loader: the owner's decision.
* `sunxi-fel` is not installed anywhere by these tools.
