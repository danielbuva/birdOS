# Bluetooth

BlueZ keeps the radio, bonds and reconnection. [bird-bluetooth](../tools/system/bird-bluetooth.c)
replaces ROCKNIX's shell command and its permanent Python pairing agent. It
runs for one command and exits, so no birdOS process stays resident.

State: in the integrated build recipe, not installed. All results below are
from an emulated guest or the build host. Nothing has run on a handheld, and
the SYSTEM build with the pinned SDK has not run with this change.

## Commands

| Command | Does |
| --- | --- |
| `bird-bluetooth on`, `off` | Starts or stops the daemon and saves `controllers.bluetooth.enabled` |
| `start` | Starts the daemon if it was left on. For boot |
| `pair` | Pairs the first controller or keyboard in pairing mode. `pair ADDRESS` and `pair audio` choose another |
| `scan [SECONDS]` | Prints devices as they are found |
| `list` | Prints paired devices |
| `connect`, `disconnect`, `remove` `ADDRESS` | One paired device |

Output is one device a line: address, kind, state and name, separated by tabs.
Names come over the air, so control characters become spaces. The menu has no
Bluetooth screen yet; these lines are meant for one.

## What was wrong

1. **No controller could connect** (source, then confirmed in the guest). BlueZ
   5.79 hands controllers to `/dev/uhid`, and the kernel is built without
   `CONFIG_UHID`. Pairing worked, then the input profile failed with
   `bt_uhid_new_default: failed` and no gamepad appeared.
   [console.sh](../tools/system/console.sh) now sets `UserspaceHID=false`. The
   kernel's own `hidp` driver then carries each report from the radio to the
   game, without waking `bluetoothd`.
2. **Bluetooth did not return after a restart**, even when left on. Nothing in
   the image called the enable command. Hook 2 below fixes it.
3. **Anybody could pair at any time.** The agent accepted every request while
   it ran. Now BlueZ refuses to pair unless `pair` is running, and `pair` only
   accepts the device it chose.
4. **Every game took the slow launch path** when Bluetooth was on, to pause the
   agent. There is no agent, so the RetroArch path no longer looks at the
   setting. Hook 3 does the same for PSP.
5. Bonds were copied to `/storage/roms/backups/bluetooth.tar`, link keys
   included. They now stay in `/storage/.cache/bluetooth` only. An old archive
   is left alone and never restored over live bonds.

## Design

- Off costs nothing: no daemon, no agent, no D-Bus and, on a fresh boot, no
  radio driver. SYSTEM blacklists `hci_uart`, and `on` and `start` load it.
  Before, it loaded at boot, and with a silent chip it woke the machine ten
  times a second for as long as it was on (power not measured). Once loaded it
  stays until restart, because unloading it can crash (below).
- A paired device is marked trusted. It then reconnects by itself, without an
  agent, because the adapter keeps listening for devices it knows.
- `wireplumber-bluetooth` starts only for headphones: when they pair or
  connect, or with the daemon when a saved bond offers an audio sink.
  Controllers do not need it.
- A device that lost its half of the bond is paired afresh when `pair` hears
  it, after one try with the old bond.
- `remove` succeeds once BlueZ says the device is gone. BlueZ can answer while
  the link still closes and then keep the bond, so the request repeats.
- BlueZ's safe defaults stay: only bonded devices may open the input channels,
  and a changed bond is not accepted silently. ROCKNIX's image relaxed both.

## Results

`tools/cloud/bluetooth_guest.py check` runs the program, BlueZ 5.79 from Ubuntu
25.04 and the recipe's configuration on an emulated Cortex-A53, with BlueZ's
own emulated adapter and a gamepad ([check-bluetooth-pad.c](../tools/system/check-bluetooth-pad.c)).
It passes (n=4). It covers pairing, bond and trust on the card, buttons, the pad
leaving and returning, off and on, disconnect, connect, remove, a removed pad
being refused, and pairing again.

| Guest, emulated radio | Result |
| --- | ---: |
| `on` until it returns | 1.0–1.3 s |
| Pair and connect, pad already found | 0.4–0.5 s |
| Pad to kernel button event, median | 1.7–2.0 ms |
| `bluetoothd` work during 100 button events | 0 ticks |
| `bluetoothd` PSS | 5.0 MB |
| birdOS processes while on | none |

With BlueZ's default and no `uhid`, the same guest pairs and shows no gamepad.

The old agent woke twice a second to read a control file (source). Python with
its two D-Bus libraries uses about 36 MB PSS before doing any work, measured on
an x86-64 host, so expect a different figure on the device.

The guest says nothing about the RTL8821CS radio, its firmware, range, pairing
time or real latency.

## Hooks for bird-init

1. Remove `bluetooth-agent` from the table. Its program has left SYSTEM. Keep
   `bluetooth` and `wireplumber-bluetooth`; bird-bluetooth starts both by name.
2. Add an ignored-failure one-shot that runs `/usr/bin/bird-bluetooth start`
   after `bird-coldplug`, which loads the radio's driver. With Bluetooth off
   it reads one file and exits.
3. In `bird-run.h`, drop `controllers.bluetooth.enabled=1` from
   `default_settings`.

## Proposals

- `CONFIG_BT_LE` is off, so controllers that only speak Bluetooth Low Energy
  cannot work. Recent Xbox firmware is one. They also need `CONFIG_UHID`.
- `HID_NINTENDO`, `HID_SONY` and `HID_MICROSOFT` are off. Such pads get the
  generic driver at best, and Switch pads may send nothing. `HID_PLAYSTATION`
  is a module.
- `bluetoothd` has car-kit, phone and network plugins compiled in. Leaving them
  out of the build should save some of its 5 MB.

## Needs C

- The SYSTEM build and its two guests with the pinned SDK (needs Docker).
- The adapter, first. Nothing else matters until `/sys/class/bluetooth/hci0`
  exists. See [No adapter](#no-adapter).
- After a boot with Bluetooth off, `hci_uart` is not loaded.
- Pair a real controller, play, switch it off and on again, close and open the
  lid, and restart with Bluetooth left on (after hook 2).
- The pad gets its input properties and mapping when it connects after the
  idle `udevd` stop.
- Headphones: sound, volume, and back to the speaker when they leave.
- `off`: no `bluetoothd`, no `wireplumber-bluetooth`, memory back to before.
- Game launch time with Bluetooth on and off.

## No adapter

A, B and C had no `hci0` on any release that loads `hci_uart` at boot. **The
cause is not known.** Four checks on A got no answer from the chip: the driver
as booted, a new enable pulse, `wlan0` raised then a pulse, and the driver first
loaded after `wlan0` was up (after a restart, not a full power-off). The
received bytes are breaks from the port opening and the pin toggling.

A change that raised `wlan0` around the driver load (fc16423) was taken out
again: it added over 3 s to switching Bluetooth on and fixed nothing here.

What differs where Bluetooth works on this model:

| | birdOS | Anbernic stock | ReduxOS (mainline kernel) |
| --- | --- | --- | --- |
| 3.3 V supply (CLDO4) | on from power-up; nothing here switches it off | switched on by the Wi-Fi driver | switched off 500 ms by U-Boot, then on by Linux |
| Enable (PG19) while 3.3 V rises | not driven by us | driven low by the kernel before the radio is used | driven high by U-Boot |
| UART pin pull-ups | none | yes | yes |
| Host software | `hci_h5`, 115200 8E1 | `rtk_hciattach`, 115200 H5 | `hci_h5` |

The birdOS supply and enable rows are read from source, not measured. The stock
rows come from its device tree and a project note on its scripts.

Evidence, from another RG34XX-SP project's device benches
([ReduxOS](https://github.com/wilcox101-maker/ReduxOS-Allwinner-H700/blob/6bd8b7e/docs/hardware/rtl8821cs.md),
[status](https://github.com/wilcox101-maker/ReduxOS-Allwinner-H700/blob/6bd8b7e/docs/status.md)),
not repeated here:

- `hci0` came up on 0 of 17 cold boots when the driver started about 4.5 s after
  power-up. A later new enable and open brought it up at once. Pulsing the enable
  again at 4.5 s did not.
- With the driver loaded only after `wlan0` was up and settled: 10 of 10 cold
  boots. That build also changed power-up in U-Boot (PG19 high, the module's
  supply cycled), so the order alone is not proven to be enough.

Anbernic's stock device tree for this model (in
[Anbernic_RG34XXSP_Redux](https://github.com/wilcox101-maker/Anbernic_RG34XXSP_Redux),
`reference/stock-202505/board.dts`) matches ours on the enable (PG19), wake
(PG17), host wake (PG16), UART1 and 32 kHz pins, so the pins are not it. It
differs in pull-ups on the four UART pins, which ours lacks, and in having no
Wi-Fi reset on PG18.

On our units, [check-bt-radio.py](../tools/system/check-bt-radio.py) found the
driver sending, nothing coming back, and every pin, clock, UART and regulator
reading as set. Pulsing the enable on A with `wlan0` never raised brought 2
damaged bytes and no `hci0`.

[check-bt-radio.py](../tools/system/check-bt-radio.py) `--lines` on A: the chip
drives its TX high with the enable high and lets go with it low. **The Bluetooth
half is powered, awake and obeys PG19.** (Its RTS line reads low either way and
says nothing.) So the fault is in what reaches it, or in something it needs to
start talking.

At start-up this chip expects 115200 baud, even parity, no flow control: mainline
`h5_btrtl_open()` and Realtek's `rtk_hciattach` both use that, and our UART's
format register matches. The rate should be 24 MHz / 16 / 13 = 115385 (+0.16 %),
which nothing has measured on our units.

[check-bt-uart.py](../tools/system/check-bt-uart.py) on A: **the chip answers
the H5 sync at 115200 8E1** when the port is driven from userspace. It sent
115356 baud for 115385 asked. Wiring, supply, clock and chip are fine. (Its
other three settings are not trusted: only the first rate was timed.)

Ruled out from source (kernel 7.0.11) for the driver getting nothing:

- **Receive DMA.** The device tree names DMA channels, but `8250_dw` only uses
  them when the port has a FIFO size. H616 reports none (CPR reads 0) and the
  tree sets none. birdOS's [fixed type](../kernel/rocknix/transform-dw-uart-fixed-type.py)
  sets the size after that test, and no ROCKNIX patch touches the UART or DMA.
- **Baud change by the kernel.** `8250_dw` asks its clock for 16 times the
  baud, but the UART1 bus gate passes no rate change up, so APB2 stays 24 MHz.
- **Sync during the chip's start.** `h5_open()` pulses the enable before it
  starts the sync timer.

What the driver does differently from the script: it holds the wake line (PG17)
low while the enable is low, and keeps the enable low 100 ms, not 200.

That run on A got 20 answers for the driver's start-up and every variant, so
the sequence is not it. The difference is in the port as the kernel sets it up.
Read from source and cleared: FIFO and receive trigger (the fixed type ends up
as autoconfig would: 16 bytes, trigger 8), interrupts (the breaks are received
through them), MCR 0x0b, and no kernel trim touches this port.

**Left: the divisor, which nothing has shown.** The port opens at 9600 and
`h5_btrtl_open()` then asks for 115200. This DesignWare UART ignores a divisor
write while busy, and `8250_dw` then gives up without saying so. With the chip
disabled its TX, our RX, floats (no pull-up here; stock has one), which can
keep the UART busy. A port left at 9600 would send the same number of syncs,
show the same registers and get no answer. Not shown to happen.

Next check, about 10 s on a normal boot with the driver loaded and no `hci0`,
read-only: `check-bt-radio.py` now times each send by the UART's busy flag.

    ssh UNIT python3 - <tools/system/check-bt-radio.py

| `line:` says | Fix |
| --- | --- |
| not the 115200 asked for | pull-ups on PG6-PG9 as stock, and make the kernel retry or report the divisor write |
| as asked | the bytes on the wire need capturing in the kernel next |

Also seen there and not checked here: with Wi-Fi up, a connected Bluetooth
device can flood the log with `failed to send h2c` (their fix is
`rtw88_core disable_lps_deep=y`), and the kernel's serial Bluetooth setup has a
rare start-up race (their patch 0020).

**Do not unbind the driver or unload `hci_uart` while there is no `hci0`.** The
kernel frees the adapter's memory before it stops the timer and work that still
use it (`hci_uart_unregister_device`), so it can crash.
