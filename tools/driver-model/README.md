# Do all drivers come up in the same places, whatever the order?

Linux starts most of this board's drivers on several cores at once ([`drivers_beside`](../../docs/BOOT_TECHNIQUES.md#drivers-side-by-side)).
One that misses its supplier goes on a list and is tried again. So their order changes from start to start. Some things must not:

- The power button, headphone jack, volume keys, lid switch and gamepad are `input0` to `input4`.
- The console is `ttyS0` and Bluetooth's port `ttyS1`.
- Everything is there when `/init` runs, the screen above all.

[start.blood](start.blood) is Linux's driver core (`drivers/base/dd.c`) with our patches to it: the list, the core that works it off, and
the places where the start waits. [board.blood](board.blood) has the 25 drivers that take part, in the order of their first turn, with what each
one needs. [Blood](https://github.com/anomalyco/blood) then walks every order, also the ones no handheld has shown yet.
**A side check: no build or test depends on it, and nothing in Blood ships.**

## Result, 2026-12-26 (host, on no handheld)

| Start | Result |
| --- | --- |
| Build 23, serial ports, sound, buttons and USB | Right in every order (131,815 states) |
| Build 23, the screen | Right in every order (13,438,683 states) |
| Without [uart-number.patch](../system/uart-number.patch) | **The two serial ports swap** after 22 steps: the pins come up between them. The same fault was found by reading |
| The buttons started before the wait | **They get other numbers** |
| [boot-order.patch](../system/boot-order.patch) with one wait instead of its two | USB is still right. **`/init` can run before the screen's controller is there** |
| A wait for the list alone, as Linux does it without that patch | **Buttons get other numbers** |
| Linux not trying again when a supplier came up meanwhile, with one wait | **Buttons get other numbers.** The second wait hides this one too |
| [retry-early.patch](../system/retry-early.patch) (on for build 25): ports, sound, buttons and USB, panel, display bus | Right in every order. The whole screen at once is over 30 million states, so it is in parts |

So the second wait is needed, and none of the pieces can go.

## Is the model right?

Each start log with `initcall_debug` says when a driver was tried and how that ended. [check.py](check.py) compares all of it with board.blood:
a driver put off must have missed something the table names, one that came up must have had all of it, and the first turns come in the table's order.

```sh
python3 -B check.py LOG...        # "initcall_debug loglevel=8 log_buf_len=2M" on the kernel's line
```

Emulated starts, 2026-12-26: thirteen ordinary ones and 46 with random delays (1,579 tries put off), all fit. No log of a handheld has been compared yet.
[random-delays.patch](random-delays.patch) makes those out of one kernel: with `dd.jitter=SEED,40,8` each driver's first try waits up to 40 ms and
one in eight is put off once. It is for a test kernel only.

It also lists what the logs never showed as the only reason. Those needs come from the device tree and the driver's source.

Read beside Linux 7.0.11's `dd.c`, `async.c` and `workqueue.c` by a second reader on 2026-12-26: the two waits (`flush_work`, `async_synchronize_full`)
are right. When a new request falls on a run of the list that hasn't begun, the model has one empty run more than Linux, which loses no order.

## Left out

- Drivers that nobody waits for and that hand out no number of this list: the graphics chip, the card, thermal sensors, LEDs. The card's own order has
  [another check](../cloud/check-boot-order.py). `hwmonN`, `regulator.N` and `wakeupN` do change from start to start, so nothing may go by them.
- A driver that fails for good, and time. A wait that never ends would be found, a long one isn't.
- Modules, which load after `/init`.

## Run it

With Blood 0.0.30, in a copy of this folder, about a minute and 10 GB of memory:

```sh
blood pkg fetch && blood test --show-output --timeout=580
```

[tools/model-marks.py](../model-marks.py) says when the code described here has changed.
