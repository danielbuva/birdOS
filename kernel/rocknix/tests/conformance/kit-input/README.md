# CN: ordinary kit input event contract

**Host only.** An original fixture delivers valid Linux input-event
records in memory through an adapter for today's queue, and reads the
public `kit_wait` event and `kit_held` state. The expected results are
literal mappings, not a copy of the implementation's layout table or
the keyboard's contiguous scan-code string. File open/read/write,
device ioctl, access checks and polling abort if reached. No panel,
file-backed controls, input device, virtual device, game or real keyboard
is opened. No app launch, save or hardware trial is performed.

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-kit-input.py
```

- The [button layout contract](../../../../../docs/BUTTONS.md) names four
  ordinary independent Types. For each Type and the retained legacy
  GameCube mapping, test every combination of nine appearance choices
  and three colors: all four face-button jobs and twelve unchanged
  direction/shoulder/start/select jobs yield the correct press then
  release and held state. No appearances or styles are rendered.
- The [app kit contract](../../../../../apps/kit/README.md) provides
  typed characters with `KIT_KEYBOARD`. A fictional US keyboard emits
  all 26 letters, digit-row and punctuation symbols with and without
  shift, Caps Lock with shift inversion, control-letter values, and
  15 ordinary space/navigation/editing keys. One ordinary kernel repeat
  notification is followed by a different key and must not insert a
  duplicate fresh character. No wall-clock repeat guarantee.
- Menu is checked as an ordinary mapped button only; its timed tap and
  volume behavior is not exercised.

The native GCC run passed for the default and RG35XX SP contracts:
135 layout selections, 4,320 controller press/release events and 193
keyboard character events per contract; 8,640 and 386 total respectively.
No claim about detection, USB/Bluetooth transport, hotplug, mouse,
alternative keyboard layouts, physical hardware or individual app
navigation. The fixture is a positive input-translation prerequisite to
those checks, not complete CN coverage.
