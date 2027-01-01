# Bluetooth

BlueZ keeps the radio, bonds and reconnection. [bird-bluetooth](../tools/system/bird-bluetooth.c)
replaces ROCKNIX's shell command and its permanent Python pairing agent. It
runs for one command and exits, so no birdOS process stays resident.

State: installed on A, B and C as v6.23-i3fca818. On A, after a start with
Bluetooth off, three rounds of `on`, a scan and `off` (n=3): `hci0` came in 0.7
to 0.9 s and the scan heard 9 or 10 devices. After every `off` there was no
adapter, `hci_uart` was unloaded and PG19 was low. B passed one round.
The timing table under Results is from an emulated guest.

## Commands

| Command | Does |
| --- | --- |
| `bird-bluetooth on`, `off` | Loads the radio's driver and starts the daemon, or stops both, and saves `controllers.bluetooth.enabled` |
| `start` | Restores the saved switch. At boot `bird-bluetooth-start start` runs the same code |
| `pair` | Pairs the first controller or keyboard in pairing mode. `pair ADDRESS` and `pair audio` choose another |
| `scan [SECONDS]` | Prints devices as they are found |
| `list` | Prints paired devices |
| `connect`, `disconnect`, `remove` `ADDRESS` | One paired device |

Output is one device a line: address, kind, state and name, separated by tabs.
Names come over the air, so control characters become spaces. `screen` is
[Settings > Network > Bluetooth](#the-screen).

## The screen

Settings > Network > Bluetooth opens [a page of the menu](MENU.md#pages-with-a-program-behind-them) that `bird-bluetooth page` fills
(2026-12-28, host-tested, on no unit; [bird-bluetooth-page.h](../tools/system/bird-bluetooth-page.h)). It has the rows below and does the same on A and X. A code to
type or compare for a keyboard is a line of the page. `bird-bluetooth screen` draws them itself for any other menu (launcher action 18,
`run_bluetooth` in the supervisor), installed since build 12. Select + Start leaves both. **No pad
has been paired from either on a unit.**

Beside "Bluetooth" on Settings > Network the menu says On (an adapter is there) or Off. The page is in the Wi-Fi
page's order:

| Rows | A | X |
| --- | --- | --- |
| The switch, "< On >" or "< Off >" (left and right change it too) | `on` or `off` | |
| Connected devices | Disconnect | Forget, on a second press |
| "Known devices": the other paired ones (no section when there are none) | Connect | Forget, on a second press |
| "Other devices": controllers, keyboards and headphones heard now | Pair that one | |

Off shows the switch and the known devices, read from the bonds on the card (`/storage/.cache/bluetooth`): X forgets
one by removing its folder, without starting anything, and A turns Bluetooth on and connects it, "Connecting..."
beside its name. While the page is open and Bluetooth is on, the program searches, so a device in pairing
mode appears by itself; it stops the search before it connects or forgets, and BlueZ ends it when the program leaves.
A device with no name yet, or of a kind birdOS can't use, is not listed. B leaves, or cancels the step that is
running. Headphones can be paired here too now; neither that nor the search has been tried on a unit.

Why it is the same program as the command, not part of the menu or a tool
beside it:

- **Live state with no polling.** A pad that switches on or off shows at once,
  from BlueZ's own signals on the connection the screen already holds. A
  separate screen would rerun the command and reconnect to the bus for every
  refresh. Idle, the screen sleeps in `poll()` until a press or a signal.
- **The launcher stays free of networking**, as its contract asks. The menu
  only draws the rows it is given and says which was pressed.
- **Nothing new is resident.** The process lives while the screen is open,
  with an agent only while it pairs, then BlueZ again refuses everyone. With
  Bluetooth off it opens no bus and starts nothing.
- The first frame needs only the saved switch, before the bus is opened.
- A card without `bird-bluetooth` returns straight to the menu.

`test-bird-bluetooth.py` compiles the program, checks the text, drawing,
device order and scrolling, and on Linux drives the screen with Bluetooth off
on a file for a panel and a FIFO for the pad. Pairing from it is untested
anywhere; the guest's `check` still covers the commands it calls.

## What was wrong

1. **No controller could connect** (source, then confirmed in the guest). BlueZ
   5.79 hands controllers to `/dev/uhid`, and the kernel is built without
   `CONFIG_UHID`. Pairing worked, then the input profile failed with
   `bt_uhid_new_default: failed` and no gamepad appeared.
   [console.sh](../tools/system/console.sh) now sets `UserspaceHID=false`. The
   kernel's own `hidp` driver then carries each report from the radio to the
   game, without waking `bluetoothd`.
   That covers classic controllers only. Low Energy ones always go through
   `bluetoothd` and `/dev/uhid`, so an 8BitDo Ultimate 2 Wireless paired
   on A and gave no gamepad. The kernel now builds `uhid` as a module, which
   `on` and `start` load. Installed on A and C as v6.23-iabd7fa4. On A, three
   rounds: loaded with `on`, gone after `off`. No controller has used it there
   yet.
2. **Bluetooth did not return after a restart**, even when left on. Nothing in
   the image called the enable command. bird-init now [runs it at start](#start-up).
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
  times a second for as long as it was on (power not measured). Nothing then
  drives the chip's enable (PG19): the SoC resets it undriven with no pull, and
  no source shows a pull on the board. So `start`, finding Bluetooth off, drives
  it low. That is one request from the background one-shot, off the boot path.
- `on`, `off` and `start` wait for each other (a lock in `/run/bird`). Before, an `off` during the start-up's `start`
  could leave Bluetooth running while the switch said off. After a power cut in a Bluetooth game both run at every start.
  Repaired 2026-12-26, tested on a computer.
- `off` also unloads `hci_uart`. Stopping `bluetoothd` leaves `hci0` listed and
  the chip enabled; unloading removes the adapter, and the driver's close takes
  the enable (PG19) low, which disables the chip's Bluetooth half. Wi-Fi has its
  own reset and is not touched. It is skipped when there is no adapter, where
  unloading can crash (below). The power saved is not measured.
- A paired device is marked trusted. It then reconnects by itself, without an
  agent, because the adapter keeps listening for devices it knows.
- `wireplumber-bluetooth` starts only for headphones: when they pair or
  connect, or with the daemon when a saved bond offers an audio sink.
  Controllers do not need it, so it stays inactive with none paired.
- A device that lost its half of the bond is paired afresh when `pair` hears
  it, after one try with the old bond.
- `remove` succeeds once BlueZ says the device is gone. BlueZ can answer while
  the link still closes and then keep the bond, so the request repeats.
- BlueZ's safe defaults stay: only bonded devices may open the input channels,
  and a changed bond is not accepted silently. ROCKNIX's image relaxed both.

## Twenty first pairings

As [the logins](WIFI.md#twenty-first-logins), a restart before each, with an empty folder over the pairings:

```sh
tools/system/unit-logins.py pad                  # a person holds the controller's button, 20 times
tools/system/unit-logins.py pad --to ADDRESS     # nobody: a second handheld is there to be paired
```

For the second way select the other handheld, run `tools/system/unit-logins.py partner` and leave it running. It prints
its address. A handheld has no buttons to offer, so a few pairings with a real controller belong to it: `pad 3`.
Not run on handhelds yet. In the emulator (2026-12-28, the controller and the adapter are BlueZ's own) 20 of 20 worked with
each kernel, buttons included, and the pairing that was there before stayed as it was. Median 0.91 s without `on_demand` and
0.92 s with it, after 2.0 s for Bluetooth to come on. With `hidp` taken away, the test says so. The `partner` was never tried
over a real radio.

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

## Low Energy controllers

An 8BitDo Ultimate 2 Wireless on A, December 21, 2026, `uhid` loaded by
hand, stock BlueZ unless noted:

- It reached the kernel as a joystick with udev's joystick properties. 17
  buttons, the D-pad and both sticks (0 to 255) arrived. RetroArch and SDL
  already have a map for it. No game was played.
- Switched off and on, it came back by itself as a gamepad (n=1). After A
  restarted, the link came back within 12 s; the gamepad was not shown there,
  because the driver was not installed.
- It takes a new address each time it enters pairing mode, one higher than
  before. The old bond is then dead and stays in `list`.

**Open: the gamepad appears late after a new pairing.** Two pairings with
`uhid` and stock BlueZ: one had no gamepad 15 s later; one failed first, and
its automatic second try had it in 5 s. Tried, not shipped: starting the input
service only once the bond exists (`LEAutoSecurity=false`, and offering the
services again in `device_bonding_complete`). It did what it should and paired
first time in 3 s, 3 of 3, yet no gamepad came within 11 to 12 s. In the round
read in detail, the first read was answered, then the link was silent until it
timed out. The controller reconnected by itself and the gamepad came then. In
round 3 A's side closed the link and none came. So the order of pairing and
input service is not the whole cause. Next: record the radio traffic with
`btmon` during a pairing. SYSTEM leaves `btmon` out (nothing on the handheld
runs it, CVE-2026-105460), so copy it over from the build tree for that trace,
with BlueZ patched for that fault first if the other end is not our own pad.

## Start-up

After `bird-coldplug`, PID 1 runs `/usr/bin/bird-bluetooth-start start`.
This is a second build of `bird-bluetooth` with only `start` available. It
uses the same lock and reads the saved switch before deciding what to do.
With Bluetooth off it holds PG19 low and exits. With Bluetooth on it
requests the drivers and starts the daemon. Neither path loads the screen
or the D-Bus client library in the helper. The ordinary command
`bird-bluetooth start` still works.

## Proposals

- `HID_NINTENDO`, `HID_SONY` and `HID_MICROSOFT` are off. Such pads get the
  generic driver at best, and Switch pads may send nothing. `HID_PLAYSTATION`
  is a module.
- `bluetoothd` has car-kit, phone and network plugins compiled in. Leaving them
  out of the build should save some of its 5 MB.

## Needs C

- Joining a network with PG19 low. Wi-Fi was checked on A (v6.23-ic1f945a,
  fresh boot, Bluetooth off, the pin driven low by hand and read back before and
  after): `wlan0` came up and a scan found 76 networks, and after reloading
  `rtw88_8821cs` with the pin still low its firmware (24.11.0) loaded and a scan
  found 69, with no firmware errors (n=1 each). ReduxOS saw that load fail with
  the pin low, with its U-Boot cycling the supply.
- A full power-off with Bluetooth left on.
- Pair a real controller from Settings > Network > Bluetooth, play, switch it off and on
  again, close and open the lid. On the screen: the pad's row turns connected
  and back without a press, B cancels a search, X twice forgets, and the menu
  returns to its row afterward.
- The pad gets its input properties and mapping when it connects after the
  idle `udevd` stop.
- Headphones: sound, volume, and back to the speaker when they leave.
- Memory and power, off against on. Game launch time with Bluetooth on and off.

## No adapter

No unit had `hci0` before v6.23-ic1f945a. **Cause:** the driver's port stayed at
the 9600 baud it opens with (9517 measured on A), so the chip never understood
it. `h5_btrtl_open()` asks for 115200; this DesignWare UART ignores a divisor
write while busy, and the kernel kept the old rate without a word. Why it was
busy is not shown. The likely reason is our RX floating, since the disabled chip
lets go of its TX and birdOS set no pull-up there, unlike Anbernic's firmware.

The fix:

- [uart1-pull.dtso](../tools/system/uart1-pull.dtso): pull-ups on PG6-PG9.
- [h700-uart.patch](../tools/system/h700-uart.patch): `8250_dw` reads the divisor
  back, retries, and logs `busy, 115200 baud not set` if it never takes.

On A with both: the pull-ups read set (`0x0300b0f4 = 0x00055555`), `on` gives
`hci0` with `RTL: fw version 0x75b8f098` and no `baud not set`, a scan finds
nearby devices, and after a restart with it left on `hci0` returns by itself
(firmware loaded 3.9 s after kernel start). One unit, not yet after a full
power-off, and no controller paired.

If `hci0` goes missing again, run
[check-bt-radio.py](../tools/system/check-bt-radio.py) with the driver loaded:
its `line:` row is the real baud rate. Ruled out while looking: enable order and
pulse length, the wake line, powering Wi-Fi first, receive DMA, pins, supplies
and the 32 kHz source.

Seen by [ReduxOS](https://github.com/wilcox101-maker/ReduxOS-Allwinner-H700/blob/6bd8b7e/docs/hardware/rtl8821cs.md)
on this model and not checked here: with Wi-Fi up, a connected Bluetooth device
can flood the log with `failed to send h2c` (their fix is
`rtw88_core disable_lps_deep=y`), and the kernel's serial Bluetooth setup has a
rare start-up race (their patch 0020).

**Do not unbind the driver or unload `hci_uart` while there is no `hci0`.** The
kernel frees the adapter's memory before it stops the timer and work that still
use it (`hci_uart_unregister_device`), so it can crash.
