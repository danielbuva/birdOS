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
cause is not known.** One lead is order: one RTL8821CS holds both radios, and
another project found its Bluetooth half silent after a cold start unless the
Wi-Fi half had powered on first. birdOS never raised `wlan0` unless the network
was asked for.

On A, raising `wlan0` and then pulsing the enable, with `hci_uart` loaded since
boot, did **not** bring `hci0`: one break at 0.05 s, then silence. That rules
out repairing a running driver this way. It does not test the order itself,
powering Wi-Fi before the driver first opens the port.

`bird-bluetooth on` and `start` now do that: raise `wlan0`, wait 3 s, load
`hci_uart`, and put `wlan0` down again once `hci0` is there, unless the network
is in use. This adds over 3 s to switching Bluetooth on, and nothing to boot or
the menu. If it does not help on a unit, remove it.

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

Next check, on the installed release. `/etc/modprobe.d` is
`/storage/.config/modprobe.d`, so the driver can be kept from loading for one
boot without unloading anything:

    echo 'blacklist hci_uart' >/storage/.config/modprobe.d/zz-bt-test.conf
    reboot
    # after it is back: this must print nothing
    grep '^hci_uart ' /proc/modules
    rfkill unblock wifi; ip link set wlan0 up; sleep 3; modprobe hci_uart; sleep 10
    ls /sys/class/bluetooth; grep '^1:' /proc/tty/driver/serial; dmesg | grep -i hci0
    ip link set wlan0 down
    rm /storage/.config/modprobe.d/zz-bt-test.conf

If `hci0` appears, the order is the cause; then check that it survives `wlan0`
going down, and a cold start. If not, a failure after a restart is weaker
evidence than one after a full power-off. Then try a Wi-Fi scan running during
the load, which keeps the chip out of its idle power save, then the power-up
changes in U-Boot.

Also seen there and not checked here: with Wi-Fi up, a connected Bluetooth
device can flood the log with `failed to send h2c` (their fix is
`rtw88_core disable_lps_deep=y`), and the kernel's serial Bluetooth setup has a
rare start-up race (their patch 0020).

**Do not unbind the driver or unload `hci_uart` while there is no `hci0`.** The
kernel frees the adapter's memory before it stops the timer and work that still
use it (`hci_uart_unregister_device`), so it can crash.
