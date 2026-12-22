# Late Bluetooth LE gamepad after pairing

**Analysis / experimental guest.** No installed image or Bluetooth default
changes. The [handheld observation](BLUETOOTH.md#low-energy-controllers) is
owner evidence: the 8BitDo Ultimate 2 Wireless can be bonded while there is
still no gamepad, later reconnects can work, and deferring HID until after
bonding did not fix it on A (0 of 3 at the stated observation window).

## What to distinguish

Sources: BlueZ 5.79 is the SHA-verified archive used by
[`bluetooth_guest.py`](../tools/cloud/bluetooth_guest.py); Linux 7.0.11 is
the SHA-verified [`boot.sources`](../tools/system/boot.sources) lock.

| Candidate | Disposition and discriminant |
| --- | --- |
| Bonding or encryption never finished | **Needs device trace.** `src/device.c:6515` sets Paired and proceeds with GATT discovery, rather than waiting for an evdev node. `profiles/input/hog.c:173–204` can request medium security on an unbonded device; with LE auto-security off it instead refuses the unbonded profile. Look for completed SMP/key exchange plus HCI Encryption Change, not the UI's pairing timer. The A trial rules out changing order alone as a sufficient fix. |
| The HID Report Map never comes back | **Supported as a mechanism, not identified on A.** `profiles/input/hog-lib.c:989–1078` publishes UHID only after a usable report map. A completed bond and visible GATT service are not proof that this request succeeded. Scope the first unanswered ATT request and handle in `btmon`; if the radio link is still up, BlueZ's 30 s ATT timer calls `io_shutdown` (`src/shared/att.c:32,474–506`). A shorter delay on A is not alone evidence of that timer. |
| The controller stops answering at the link layer | **Needs device trace.** Remote termination, link supervision timeout, and local termination have distinct disconnect reasons (`net/bluetooth/hci_event.c:3380–3460`). VHCI does not model RF loss, UART flow control or controller firmware. Use the initial HCI Disconnect command (if any), its sender and the Disconnection Complete reason, not the word “timeout” alone. |
| Local policy requests disconnect | **Needs device trace.** `src/device.c:2097–2111` explicitly disables auto-connect for a D-Bus Disconnect. ATT closing its own L2CAP socket is a different path (`net/bluetooth/l2cap_sock.c:1343`; ACL can be dropped when unreferenced in `hci_conn.c:559`). Correlate BlueZ debug and HCI commands before changing policy. |
| No retry although still bonded | **Needs device trace.** BlueZ `src/device.c:5518–5550` skips this ATT reconnect path when browsing, when auto-connect is disabled, or when the socket error is not one of ETIMEDOUT/ECONNRESET/ECONNABORTED. `src/shared/att.c:655` reads SO_ERROR; an ATT timer is not itself an HCI link-supervision error. Linux can independently re-enable eligible passive scanning (`hci_event.c:3440`): link-loss-only reconnect requires HCI timeout. Inspect advertising and accept-list state before calling absence of a retry a BlueZ bug. |
| The newly advertised address is not the bonded identity | **Needs device trace.** The address/type in the trace and whether the old identity resolves are material. BlueZ moves an auto-connect entry when it resolves a new address for an existing object (`src/device.c:4592`); that is not the same as a pad using a different identity after re-entering pairing. Do not delete old bonds or guess from the printed address alone. |

## Guest fixture

```sh
python3 -B tools/cloud/bluetooth_guest.py le
```

The test uses an emulated gamepad advertising a HID service, stock BlueZ,
the real UHID node in the guest, the existing `bird-bluetooth` command,
and three clean guest boots: normal report map, 4 s map delay, and no map
reply. It records Paired separately from the input node and reports whether
a persistent key section was seen. It checks real
button events in the live cases, and decodes a guest-only `btmon` capture.
It does not change real addresses, pairing keys, radio settings or device
state. Do not publish an unredacted real-device pairing capture.

### First cloud replay (guest / QEMU)

Debian AArch64 GCC 14.2.0, QEMU 10.0.13, the Ubuntu Plucky
`6.14.0-15-generic` guest kernel and BlueZ 5.79. This is not the
7.0.11 kernel or production SYSTEM. Linux 7.0.11 findings above are
source analysis.

- Initial emulated legacy pairing reached encryption and GATT discovery,
  then reported Authentication Failure on a second encryption start. The
  host issued HCI Disconnect with reason 0x05; completion reported 0x16
  (local host). The BlueZ emulated pad's legacy key handling is not a
  reliable control: `emulator/smp.c:570` does not retain the received
  Encryption Information and `smp_get_ltk` returns the connection's key.
  Secure Connections is enabled on the **emulated peer only**.
- With that peer, one normal-map run reached encryption, received the HID
  Report Map and registered a UHID device. Four alternating button events
  reached evdev. The independent persistent-key check did not pass.
- Two other normal-map runs reported D-Bus Paired=true and the CLI reported
  connected with exit 0, but no HID Report Map request or gamepad was
  observed before the approximately 80 s test window ended. The on-wire
  trace reached descriptor discovery; BlueZ logged input-hog connected
  before the read callbacks completed. The traces did not show successful
  encryption change in those runs. Do not count the disconnect at guest
  teardown as the initial failure or equate this with the 8BitDo event on A.
- The initial control is not yet stable enough to assign a deterministic
  before/after to the intentional delay or silent-request arms. The
  runner gates the matrix on the normal-map case. It also does not model
  the controller's changing identity or link supervision.

**Needs owner review / device trace:** for one fresh pairing that stalls and
one reconnect that works, record the first unmatched GATT request, encryption
completion and the first disconnect command/reason relative to it. Include
whether the peer repeats advertising and whether the address resolves to
the saved identity. This separates radio/firmware silence, BlueZ's ATT
timer, security setup and a user-space disconnect without a policy change.
