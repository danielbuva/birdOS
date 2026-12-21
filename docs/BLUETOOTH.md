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

- Off costs nothing: no daemon, no agent, no D-Bus.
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
  exists. See [No adapter on C](#no-adapter-on-c).
- Pair a real controller, play, switch it off and on again, close and open the
  lid, and restart with Bluetooth left on (after hook 2).
- The pad gets its input properties and mapping when it connects after the
  idle `udevd` stop.
- Headphones: sound, volume, and back to the speaker when they leave.
- `off`: no `bluetoothd`, no `wireplumber-bluetooth`, memory back to before.
- Game launch time with Bluetooth on and off.

## No adapter on C

C has no `hci0`, although `hci_uart`, `btrtl` and the firmware are present and
the H5 driver is bound to the UART. The cause is not known yet. This is from
source (Linux 7.0.11 and the pinned ROCKNIX tree), not from the device.

The driver raises the chip's enable pin, waits half a second and then sends an
8-byte sync ten times a second, without end. It registers `hci0` only once the
chip answers, and logs nothing until then. So C's radio has not answered, or
its answer does not arrive.

Ruled out:

- **The `aldo3` regulator** going off at 30 s. No node uses it. The driver also
  starts asking at about 3 s in C's log, 27 s earlier.
- **A missing supply, clock or pin in the device tree.** The board has the
  upstream RG35XX Plus nodes: `cldo4` (3.3 V) and `aldo4` (1.8 V) feed the
  combined chip, and Wi-Fi, which works, holds both and the 32 kHz clock on.
- **birdOS's kernel options.** The Bluetooth and UART options match ROCKNIX's.
- **The [fixed UART type](../kernel/rocknix/transform-dw-uart-fixed-type.py).**
  It sets the type, FIFO size and capabilities that probing chose on C.

Still possible: the enable pin (PG19) is wired differently on this board or
the chip stays off; something stopped the driver from sending; bytes arrive
damaged; or the Wi-Fi driver's start, which overlaps the first half second,
upsets the chip.

Checks, smallest first. All are read-only:

1. `ls /sys/class/bluetooth` on A and B, which run the same build. If one has
   `hci0`, C's radio is at fault, not birdOS.
2. `ssh UNIT python3 - <tools/system/check-bt-radio.py`. It takes 5 s and tells
   the four cases apart by the UART's own counters and CTS line, then compares
   the pins, the 32 kHz output, parity and supplies with what Linux should set.
   Its answers were only tried on made-up counters so far.

If the chip is silent and every line says `ok`, try one boot that loads
`hci_uart` a few seconds after `wlan0` appears. That separates the Wi-Fi
overlap from wiring. **Do not unbind the driver or unload `hci_uart` while there
is no `hci0`.** The kernel frees the adapter's memory before it stops the timer
and work that still use it (`hci_uart_unregister_device`), so it can crash.
