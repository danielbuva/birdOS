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

A, B and C have no `hci0` on the installed release (v6.23-i08fe2b7), so no one
unit is faulty. The cause is not known yet.

The driver raises the chip's enable pin, waits half a second and then sends an
8-byte sync ten times a second, without end. It registers `hci0` only once the
chip answers, and logs nothing until then.

[check-bt-radio.py](../tools/system/check-bt-radio.py) on all three, read-only:

- The driver is bound and sending (about 390 bytes in 5 s) and nothing comes
  back. Each unit has 3 received bytes in its whole boot, all errors: noise from
  power-up, then silence.
- The pins are muxed to UART1, the Wi-Fi reset, wake and Bluetooth enable pins
  are high, the bank is at 1.8 V, the UART is at 8 bits even parity, and `vcc-wifi`
  and `avcc` are on. CTS reads asserted, which an unpowered line can also do.
- The 32 kHz output is on. C takes it from the 24 MHz crystal and A and B from
  the internal source (the register survives restarts, so something earlier
  set it). Both are silent, so the source alone is not the cause.

Also ruled out from source: the `aldo3` regulator (nothing uses it, and it goes
off long after the driver starts asking), the device tree's supplies and clock
(the upstream RG35XX Plus nodes), birdOS's Bluetooth and UART kernel options
and its [fixed UART type](../kernel/rocknix/transform-dw-uart-fixed-type.py).

The next build changes nothing on this path: no kernel, device tree or firmware
change since the installed release touches UART1 or the radio. Only the
driver's load moves from boot to `bird-bluetooth on`.

Left: the chip needs its enable after something that happens later in boot,
such as Wi-Fi starting; or the pins in the device tree are wrong for this board.
ROCKNIX lists Bluetooth as working on the RG34XX-SP, which is not checked here.

Next checks, smallest first:

1. `ssh UNIT python3 - --pulse-enable <tools/system/check-bt-radio.py`. About
   10 s, no reboot. It writes one bit: the enable pin goes low for 100 ms while
   the driver keeps asking. If `hci0` appears, it was timing, and a later load
   should fix it. If the chip stays silent, suspect the pins. Tried only on
   made-up registers.
2. If silent: compare the enable, wake and clock pins with the device tree in
   Anbernic's stock firmware for this model. No device is needed.

**Do not unbind the driver or unload `hci_uart` while there is no `hci0`.** The
kernel frees the adapter's memory before it stops the timer and work that still
use it (`hci_uart_unregister_device`), so it can crash.
