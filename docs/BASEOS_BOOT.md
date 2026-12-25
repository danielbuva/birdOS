# BaseOS's start beside ours

Study, 2026-12-24. [BaseOS](https://github.com/pvaibhav/BaseOS) by Prashant Vaibhav is a small system for H700 handhelds,
the RG34XX-SP among them. Read at [`9ec61bc`](https://github.com/pvaibhav/BaseOS/tree/9ec61bc) (v1.7.2): its loader, first program, kernel
changes, image order, late drivers and boot documents. It is MIT, its first-stage code GPL-2.0-or-later and its kernel
modules GPL-2.0-only. No code was copied.

**M** measured on a handheld, **G** seen in our emulator, **S** read from source, **E** estimate. "Theirs" is their own number.

## In short

1. **Nothing in it makes our start measurably faster.** What it removed is gone from ours, never existed in ours, or breaks one of our rules.
2. **Its start is longer.** 1.7 s from power-on until it starts the menu program (theirs, README; no picture yet at that moment). Ours is at about
   0.5 s from the counter's start to a usable menu on A (369 ms to Linux, M, n=8, plus 131 ms, M, n=1; a power-on takes about 18 ms more).
   The two were never measured with one method. [The film](CFW_BENCHMARK.md) would do that.
3. **One small fault of ours came out of it:** after a flat clock battery, a port with its own SDL may find no buttons. [Fix written, off](#the-patch).
4. **Two facts about the boot ROM** are worth keeping for [loader writes](#for-the-loader).

## Stage by stage

| Stage | BaseOS | birdOS |
| --- | --- | --- |
| Boot ROM | Reads a 128 KiB file at sector 16. The maker's `boot0` stays at sector 512 as the way back | Reads our 40 KB first stage |
| First stage | U-Boot SPL at 1512 MHz. RAM timing found once and kept on the card. Turns the panel's power on at entry | 1008 MHz. RAM trained at every start, a fixed rule |
| Loader | Own 32-bit program in RAM: LZ4 kernel, CRC32 by instruction, logo drawn from memory | [`bird-boot`](../kernel/bird-boot/README.md): zstd unpacked beside the read, panel woken meanwhile. On trial on A |
| Before Linux | About 1.46 s with 1.5.2 on an RG28XX (theirs), newer versions less | 369 ms on A (M) |
| Kernel | The maker's 4.9.170, patched in place, 100 ticks a second | 7.0.11 from source, 300 ticks a second |
| First program | One C program in the root partition, no early archive | An early archive, so the menu comes before the card |
| Menu | Started after `/dev`, SYSTEM libraries and the card | Before the card, 110 to 131 ms after Linux's clock starts |
| Late work | USB hosts, second card, Wi-Fi, Bluetooth, sound after the menu program | The same, by [bird-init](SUPERVISOR.md) |

## Each idea

| Idea in BaseOS | On ours | Gain |
| --- | --- | --- |
| Don't sleep a tick for each new kernel thread ([`e0bfa7e`](https://github.com/pvaibhav/BaseOS/commit/e0bfa7e)) | Gone upstream: 7.0's `kthread()` reports itself ready with preemption off (S). **Counted: 0 such sleeps** in three starts, 0 with one core (G) | 0 |
| No fixed 100 ms wait for the root device (same commit) | That code runs only without an early archive (S) | 0 |
| Leave quick RCU waits on after start-up ([`d6c1df3`](https://github.com/pvaibhav/BaseOS/commit/d6c1df3)) | On since `/init`, nobody turns them off (S). It matters: closing a button device takes 0.3 to 0.7 ms with them and 18 to 30 without (G) | 0, keep it |
| Skip a loop-device call that freezes the queue ([`f188f5d`](https://github.com/pvaibhav/BaseOS/commit/f188f5d)) | BusyBox uses the one call `LOOP_CONFIGURE`. No queue freeze in three starts (G) | 0 |
| Read the exFAT map in large pieces ([`af06259`](https://github.com/pvaibhav/BaseOS/commit/af06259)) | 7.0's driver does it (S) | 0 |
| No 10 ms wait for each always-on rail | Our device tree has no such delay (S, the built file) | 0 |
| Libraries sorted at the front of the image, read ahead when idle | [Boot order](SD_CARD.md) and [read-ahead](APPS_READY_PATH.md) | 0 |
| Second card, USB hosts and other drivers late | In ours | 0 |
| No file check at a healthy start | The [seal](BASELINE.md) | 0 |
| Short press to switch on, quiet serial line, no early console, no I/O scheduler | [128 ms](POWER_KEY.md), quiet. We keep `mq-deadline`: choosing it waits 0.3 to 5 ms, but while the card is found, beside the display work (G) | 0 |
| First stage at 1512 MHz | [Dropped](LOADER_STUDY.md#questioned-and-left) | under 0.1 ms (E) |
| Panel power on at first-stage entry, its waits filled with card reads | `bird-boot` wakes it during the kernel's read. Earlier helps only when the panel is what the menu waits for, after the [kernel split](KERNEL_SPLIT.md) | 0 today. Later perhaps 50 ms (E: the first stage's own length) |
| RAM timing kept on the card | Against the rule: live training at every start | not taken |
| LZ4 kernel | Bytes from the card are our wait, so zstd's smaller file wins ([study](LOADER_STUDY.md)) | negative |
| 32-bit loader, CRC32 | `bird-boot` already runs with caches on and checks beside the read | 0 |

A warning from theirs: marking HDMI as a late driver broke HDMI there.

## Every wait in our kernel's start

To test the first idea our kernel (main at `e114cdf8`, all its default patches) was built with a recorder for every sleep above 0.1 ms and
started three times in the emulator. Its times are not A's, its list of waits is. What Linux itself waits for before `/init`:

- **The display**: the kernel waits for all late drivers to finish, the panel's among them. Known, [LINUX_BEFORE_MENU](LINUX_BEFORE_MENU.md).
- **The power chip**: `power_chip_first` is [on for the build after 20](LINUX_BEFORE_MENU.md#four-cuts-that-wait-for-a).
- **Page records**: `records_beside` is on for the build after 20.
- **The card**: eight or nine waits of 1 ms while it is identified, beside the display. The card is there before `/init`, so cutting them gives nothing today.
- The rest is a few tenths of a ms each, for new threads and `/dev` entries.

Nothing in the list is new.

## The patch

`input_scan_time=1` in [`console.sh`](../tools/system/console.sh), **off, on no handheld**. SDL without libudev looks for controllers only when the
change time of `/dev/input` is not 0, in whole seconds. Our buttons appear in the first second, so a clock that starts at 1970 leaves it at 0:
seen with our kernel (G). SDL 2.30 on a host then never opens the folder, and does with any other time (host, system calls recorded).

- **Who it hits:** a port that brings its own SDL without libudev, only after the clock lost its time and until a controller is plugged in.
  SYSTEM's SDL and RetroArch use libudev. No such port has been seen failing.
- **What it does:** bird-init sets that time to second 1. One system call, no speed gained.
- **Proof so far:** `test-input-scan-time.py` (host). Owed on A: the time of `/dev/input` after a start with the clock at 1970, before and after,
  and buttons in one such port.

The idea is BaseOS's (`rootfs/src/baseos-init.c`), the code is ours.

## For the loader

Both from their [boot-speed log](https://github.com/pvaibhav/BaseOS/blob/9ec61bc/experiments/h700-boot-speed/HANDOFF.md), tried by them on real handhelds, by us on none:

- **The ROM tries sector 512 when the checksum at sector 16 is wrong.** They saw it on an RG34XX-SP. With a good first stage there, and the header at
  sector 16 written last, most power cuts during a loader write would still start. Not all: they found that a header torn in the middle can stop
  the ROM before it tries the second place. Our loader file covers sector 512 today, so this is a new layout and
  dani's decision. It is about safety, not speed.
- **The ROM takes a first stage of up to 128 KiB**, not 40. Ours gains nothing from more: every byte is read without our card speed.
