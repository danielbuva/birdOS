# Crash log across restarts

When the handheld restarts by itself, this is how birdOS finds out afterward what happened.

State: **the RAM log is installed since build 4. It works on A and B and not on C.**
Whether RAM survives a restart [depends on the console](#ram-across-a-restart).
The [note on the card](#the-note-on-the-card) tells a crash from a normal restart
on every console. It is installed on A, B and C since v0.1.0-alpha.1-i4e5879b and
[named every ending tried so far](#device-trial).

C restarted once during standby trials and left nothing behind.
After the next
unexpected restart this log should name how the previous boot ended. The
kernel's last words need RAM that survives.

## How it works

| Part | What it does | Source |
| --- | --- | --- |
| RAM window | 128 KiB at `0x58000000`, reserved `no-map` in the final DTB: three 32 KiB panic or oops records and a 32 KiB console ring, Reed-Solomon per block | [crashlog.dtso](../tools/system/crashlog.dtso) applied by [kernel.sh](../tools/system/kernel.sh) |
| ramoops | `CONFIG_PSTORE_RAM=m`, `CONFIG_PSTORE_CONSOLE=y`. udev loads the module from the window's `of:` alias during the [second device replay](../tools/system/coldplug.sh), after the menu and any queued game | kernel.sh |
| PMIC cause | `power_reason` on the AXP717 (`/sys/bus/i2c/devices/*-0034/`) reads REG 20H (power-on source), 21H (power-off source) and 08H (faults) when read, never at probe | [axp717-reason.patch](../tools/system/axp717-reason.patch) |
| Collector | `bird-crashlog`, one oneshot after the second replay, at nice 19. Saves records, writes the summary, then frees the RAM records | [bird-crashlog.c](../tools/system/bird-crashlog.c), started by [bird-init](../tools/system/bird-init.h) |

The collector names one kind per boot:

| Kind | Evidence | Kept |
| --- | --- | --- |
| `kernel-panic` | A dmesg record whose tail has `Kernel panic - not syncing` | All records |
| `hang` | The same, with `bird-hang` behind it: a core hung in a game ([HANG_GUARD](HANG_GUARD.md), off) | All records |
| `kernel-oops` | A dmesg record without a panic line, or `kernel-oops.txt` on the card | All records |
| `clean-restart` | The console ring ends with `reboot: Restarting system` or `reboot: Power down`, or the card note says `clean` | Summary only |
| `sysrq-reset` | The console ring ends with `sysrq: Resetting` (bird-reset-origin, emergency resets) | All records |
| `reset-without-notice` | A readable console ring with no ending notice and no `clean` note: watchdog, hang, reset line or supply glitch that kept RAM | All records |
| `ended-without-shutdown` | No readable RAM records and the card note still says `running`: a crash, a freeze, a held power key or lost power | Summary |
| `unknown` | Only unreadable RAM records and no note | Summary only |
| `no-record` | No records and no note, as on a card's first start | Summary only |

**An unreadable RAM record is no evidence.** RAM that lost part of its charge can
still come back as a record. One is unreadable when it is empty, can't be
unpacked, has blocks the parity can't repair or isn't text, unless it still holds
a known last line such as `Kernel panic - not syncing`. The summary names it with
`(unreadable)` and it isn't copied to the card. Only a readable panic, oops or
`sysrq: Resetting` outranks a `clean` note. B once named a normal shutdown
`reset-without-notice` for this reason. Fixed in source, host-tested only.

Every boot rewrites `Bird/log/last-restart.txt` with the running build, the kind, boot ID,
the note the previous boot left (`before`, with its build), pstore backend, the PMIC line and the record names. Unexpected endings
also get `Bird/log/crash/<boot id>-<kind>/` with each record and the
summary, fsynced. The newest eight directories stay. RAM records are freed
only after the card copy succeeds. `bird-usb.sh logs` already copies
`Bird/log/`.

A trial that ends by the watchdog timer writes a record each time, and only eight are kept: copy `Bird/log/crash`
off the card first.

### Totals

`last-restart.txt` also carries two lines from start to start, so nothing more is written than before:

```
starts 214 unfinished 3 row 1
menu-ms 470 610 101280 211
```

- **`starts`:** all starts of this card, how many of them did not finish, and the most of those in a row. The loader counts in the clock chip.
  Whoever clears that count ([bird-unfinished.h](../tools/system/bird-unfinished.h)) leaves a number above one in `/run/bird/unfinished` first.
  Holding the power button in the first second counts as well, and so one now and then is normal. A loader before the one that is to be locked doesn't count these.
- **`menu-ms`:** fastest, slowest, sum and number of the usable menus that were timed, from the chip's start.
  A start straight into a game has no menu to time.
- A lost file begins again at nothing: after a power cut in the first seconds the card may still hold the older one.

Read the PMIC line with the [AXP717 datasheet](https://server7.whycan.com/files/members/3946/AXP717_Datasheet_V1.2_en.pdf).
21H survives everything but a total loss of PMIC power. Bit 3 is VSYS
undervoltage, 5 and 6 DCDC under and over voltage, 7 die over-temperature,
1 software power-off, 0 the power key. A watchdog or SoC reset leaves 20H
and 21H unchanged, so they describe the last real power cycle, not
necessarily the last restart. Pair them with the kind.

Nothing else empties pstore first. The collector mounts pstore itself when
bird-init has not.

## Names for the addresses

A kernel built with [`nameless=1`](KERNEL_SPECIALIZATION.md#names-and-unused-exports) (on for build 23) writes addresses where others write function names. Put them back on a computer:

```sh
tools/system/kernel-names.py OUT/names-bNUMBER CRASH-FOLDER
```

```
pc : 0xffff80008006af18 [param_attr_store+0x98]
lr : 0xffff800078ae001c [hid+0x1c hid_input_report+0x1c]
```

The folder has to be the one of the build that crashed. **`before` in `last-restart.txt` and in the crash folder's `summary` names that build.** The line
`birdOS` is the build that started after it, and the kernel's "Linux version" is the same for every build. The tool refuses a log that names another build.
release.sh writes the folder beside each signed build. Keep it as long as anybody runs that build: without it a crash can't be read.

## The note on the card

`Bird/log/session.txt` is one 128-byte line: state, boot ID, build. Readable crash records
in RAM win over it. It is read back from the card itself: one that gives back something else has
stopped storing, and the menu says so ([SD_CARD](SD_CARD.md#a-card-that-refuses-writes)).

| When | Who | What |
| --- | --- | --- |
| After the collector has saved the previous ending | bird-crashlog, nice 19, after the menu | Overwrites the line with `running` for this boot and fsyncs it |
| In a shutdown, forced ones included, once every process is gone and the first `sync` has put saves on the card | bird-init | Changes `running` to `clean` in place. The `sync` already at the end writes it |
| When a shutdown starts and the kernel has had an oops | bird-init | Saves the last 64 KiB of kernel messages to `kernel-oops.txt`, before anything can get stuck. The next start moves them to the crash directory as `kernel-messages` |

- Nothing runs before the menu or at a game launch. Each start costs one small
  write, and each shutdown changes one sector inside a `sync` it already does.
  Without an oops the shutdown adds a handful of system calls. On C that is
  [at most about 0.03 s](#device-trial).
- The file is overwritten in place, so after the first start no space is
  allocated and no directory entry replaced.
- bird-init changes only a note with its own boot ID. A shutdown before the
  collector ran leaves the earlier note for the next start to report.
- The note cannot say what went wrong. It also misses an ending before the
  collector runs, and reads `clean` when the system hangs in the last step,
  while unmounting, even if the console ring survived without an ending.
- After an oops that ends in a freeze or a held power key the messages are
  lost. A reader that saved them at once would need another process or a wakeup
  of bird-init for every kernel message, so there is none.

## Problem report

**Settings > System > Report a problem** saves one text file a tester can post in public:
`Bird/reports/report-NN.txt` on BIRD-DATA. State: **host-tested only, not on a
unit.**

| Step | Who | What |
| --- | --- | --- |
| Press | [launcher](../launcher/bird-launcher.c) | The only row of that page, action 20. The menu's frame stays on screen |
| Write | `bird-crashlog report` ([bird-crashlog.c](../tools/system/bird-crashlog.c)), started by [supervisor.sh](../kernel/rocknix/stock-root/supervisor.sh) | Builds the file as `report.tmp`, fsyncs it, renames it to the next free number without replacing anything (`RENAME_NOREPLACE`), fsyncs the folder, prints the name |
| Show | `bird-input-tester --notice` or, when it failed, `--problem-report` ([bird-input-tester.c](../launcher/bird-input-tester.c)) | "REPORT SAVED", the file's name, the lines it begins with and what else is in it, on one page; or "REPORT NOT SAVED". A or B returns to its row |

A photo of that page is enough for us to count a card as tried:

```
Version v0.1.0-alpha.1-iabd7fa4
Loader 1c9d2aa6, started by bird-boot
Card SanDisk SN128, 128 GB
Memory 1984 MB, first screen
Starts 214, not finished 3, in a row 1
Menu after 0.48 s, fastest 0.47, slowest 0.61
Last ending clean-restart
```

- **Loader:** the checksum of its bytes on the card, read only when a report is made, against the updater's list
  ([bird-loaders.h](../tools/system/bird-loaders.h)). "unknown" is one that the updater doesn't know. Then who started this Linux: bird-boot,
  U-Boot, or either of them with the older version.
- **Screen:** which of the two the display tree names.
- **Starts and times:** the card's [totals](#totals).

What the file holds, in this order:

- **Those lines**, exactly as the screen shows them.
- **The console:** build name (`bird_release`), kernel, model, memory, each
  card's size, maker and product name, free space on BIRD-DATA, battery,
  CPU temperature and uptime.
- **Settings:** birdOS's own, read the way their owners read them: charge
  limit and USB passthrough, menu dimming, power mode, save folders, the
  Bluetooth switch and the packs this card has.
- **Logs:** `last-restart.txt`; the summary of each crash directory, newest
  first; the newest one's records (24 KiB each at most); the last 32 KiB of
  this start's kernel messages; the last 16 KiB of the menu's log
  (`Bird/log/stock-root-supervisor.log`).

Nothing private, because testers post it in public. Settings and console lines
are built from known fields, so they can't carry a name. Every log line passes
[bird-report.h](../tools/system/bird-report.h) first:

| Removed | Example |
| --- | --- |
| Everything after the first folder of the user's own things (ROMS, MEDIA, Saves, States, screenshots, ports, remappings, home and the rest in the header). The ROMS system folder and the file extension stay | `/storage/roms/gba/My Game (USA).gba` becomes `/storage/roms/gba/<private>.gba` |
| The value after SSID, PSK, password, passphrase, secret, token, host, user or nick name, to the end of the line | `SSID "<private>` |
| Serial numbers and UUIDs, one word. A boot ID stays: it names no device | `SerialNumber: <private>`, `root=PARTUUID=<private>` |
| The name of a Bluetooth device | `input: <private> as /devices/virtual/...`, `pairing <private>` |
| Wi-Fi and Bluetooth addresses, BlueZ `dev_` paths, IPv4 and IPv6 addresses | `XX:XX:XX:XX:XX:XX`, `<ip>` |
| A line over 2 KiB, whole, so no path is split where its second half no longer looks like a path | `<long line left out>` |

Never read: the card's serial number or CID, system.cfg apart from the
Bluetooth switch, favorites, recents, the library, the network and Bluetooth
stores, and the other files in `Bird/log`. Names have spaces and quotes
("Link's Awakening"), so only the quote that opened a private path, a tab or a
following `key=` ends it; the rest of that line goes with it. A Bluetooth
device's own name goes too, because people name them after themselves. A USB
device's product name can still appear in a kernel line.

Costs: nothing at start or in the menu, and nothing runs until the row is
pressed. Launcher text grows 16 bytes (final 62,364 -> 62,380, early 58,868
-> 58,884), the input tester's 1,240 (14,772 -> 16,012; aarch64, clang 18,
the pinned command contract). `bird-crashlog` grows by about
13 KiB of text on an x86-64 host build. Its boot run, after applications are ready, adds [two lines](#totals) to a file that it writes anyway. A report is about 160 KiB at most; old reports stay until the
tester deletes them.

Not a configurator choice: it has no dependency and no background cost, and
it is how testers report problems ([feature policy](../DEV_PLAN.md#feature-policy)).
The slot theme's launcher has no row yet, like Update and Bluetooth.

```sh
./run-host-tests.sh crashlog-report   # redaction cases, a planted-secrets report, numbering, failures
```

Needs a unit (B): open Settings > System > Report a problem twice with BIRD-DATA mounted.
Expect the saved screen with report-01 and then report-02, a known loader and plausible totals on it, both files on the
card, A back to its row, `bird problem report saved=` in the menu log,
and no change to `bird-bench.py` menu numbers. Then read a report on a computer:
no game, Wi-Fi or Bluetooth name, address or serial number, and the kernel
section filled (klogctl works under bird-init). Fill BIRD-DATA or remove it
and expect the not-saved screen and the menu back.

## Why this placement

| Range or rule | Owner | Why the window avoids it |
| --- | --- | --- |
| 40000000–50000000 | BL31, kernel, decode scratch, U-Boot image, DTB, initrd | [handoff map](BOOT_CONTRACT.md#memory-map-at-handoff-verified-2-gib-unit-smaller-units-not-yet-measured) |
| 0x40000000 + 2^n | DRAM sizing writes alias test words (0x48000000, 0x50000000, 0x60000000) | 0x58000000 is not one |
| top 96 MiB | U-Boot relocation; starts at 0x5a000000 on a 512 MiB unit | 32 MiB below that |

The address is valid on 512 MiB, 1 GiB and 2 GiB units. No loader, layout
or boot record changes. The DTB digest moves from `f3a42739…` to
`e6708e52…`. The [DRAM supply range](LPDDR3.md) then makes it `3a459d66…`
the [UART1 pull-ups](BLUETOOTH.md#no-adapter) `31359745…` and the
[CPU cooling maps](GAMING_THERMAL_PROPOSAL.md) `cd9d2648…`, which kernel.sh
checks.

Alternatives considered: building ramoops in (a postcore initcall on the
boot path for the same coverage after the menu), a block backend (the
sunxi MMC driver has no panic-safe write), PMIC data registers (the AXP717
has none that survive power-off), and the H616 RTC general-purpose
registers (survive power-off but only 32 bytes, and others already use
them; for example [h700-suspend-stub](https://github.com/MagnominusGit/h700-suspend-stub/issues/1)
keeps its stage in RTC + 0x10c).

## Costs

- Boot path: no new initcall work. The module loads in the deferred replay
  (about 8 ms in the QEMU guest, console replay included). The PMIC
  attribute adds one sysfs file at probe. The Image keeps its size
  (15,796,232 bytes) and its lz4 -9 frame grows by 766 bytes. Device timing
  still needs `bird-bench.py boot` before and after.
- Memory: 128 KiB reserved. After the replay, ramoops.ko (40,768 bytes on
  disk) and reed_solomon.ko (14,000) plus copies of old records until the
  collector frees them.
- Runtime: after ramoops loads, each kernel message also goes to the console
  ring. The system logs little after boot. Nothing polls or wakes.
- Storage: one small file per boot, at most eight crash directories of
  about 100 KiB each.

## Limits

- A hang that never panics only shows as `reset-without-notice` with the
  console tail. The soft and hard lockup detectors and a watchdog
  pretimeout stay off; each adds a periodic wakeup.
- Crashes before the second device replay leave no record.
- A power loss or PMIC shutdown loses RAM. Then only the note and the PMIC line help.
- [RAM does not survive a restart on C](#ram-across-a-restart). On A a
  `clean-restart` came with its console record. A real panic is proven only in a guest. ECC turns a corrupted
  window into no record, never a false one.

## Checks

Results on 2026-12-20, Linux host, Ubuntu aarch64 GCC instead of the
Buildroot toolchain: kernel.sh's own steps reproduced the pinned DTB
before the overlay, the board and H616 clock order checks passed, and the
QEMU check passed all six endings.

```sh
./run-host-tests.sh crashlog     # classification, pruning, card failure keeps RAM records
python3 tools/system/check-crashlog-qemu.py IMAGE lib/modules/7.0.11
```

The note has its own guest check, run on 2026-12-22 with Ubuntu's 6.8 ARM64
kernel instead of ours: the real bird-init and collector over one exFAT disk
through eight starts, ended by a restart, forced restart, power-off, power cut,
sysrq reset, a restart before the note was written and a kernel fault. Each
start named the ending before it, and exFAT was clean after every orderly one.
The fault was a kernel taint flag set by hand, not a real oops, because that
kernel has no lkdtm. It passed again that day with our 7.0.11 kernel plus the
guest's disk and serial drivers, with the root image on the exFAT volume and
the volume's dirty flag checked after each ending.

```sh
python3 tools/system/check-session-note-qemu.py IMAGE [exfat.ko]
```

The ramoops QEMU check needs a kernel.sh build plus `SERIAL_AMBA_PL011` and its
console. It applies crashlog.dtso to virt's DTB at the same address, then
runs one QEMU process through power-on, orderly restart, panic, sysrq
reset and a monitor reset after a hang, and finally a new process for a
power loss.

## RAM across a restart

Measured on 2026-12-22 with loader `fe50103b`. C ran v6.23-iabd7fa4 at about
44 C, read about 12 s after start. [check-ram-retention.py](../tools/system/check-ram-retention.py)
wrote 8,832 known words into the window, read them back with no error, and
read them again after `reboot`:

| Unit, round | Words intact | Words moved | Bits wrong |
| --- | --- | --- | --- |
| A, 1 | 8,832 | 0 | 0.00% |
| B, 1 | 8,832 | 0 | 0.00% |
| C, 1 | 0 | 0 | 26.90% |
| C, 2 | 0 | 0 | 27.63% |
| C, 3 | 0 | 0 | 28.02% |

On A, `last-restart.txt` also said `clean-restart` with a console record. So the
RAM window stays: it is the only record of a panic's last words, on the consoles
that keep it. On C:

- An earlier test with another pattern had 20% wrong, spread evenly.
- In the four words printed each round, every error is a one that became zero
  (73 of 126 ones), and nearly the same cells fail each time. Half the pattern is ones,
  so about 55% of them are lost if the other words behave alike.
- This is charge leaking out, not another program writing there. The data also
  did not move. Another address would not help, and the parity repairs a few
  bytes per block, not a quarter of all bits.
- Two plain restarts in a row gave four `uncorrectable error in header` lines
  and `no-record` each time, so it is not a first-start effect.

Not known: why A and C differ, and whether C's reset cuts RAM power or only its
refresh. Only a loader change could help C, and none is planned.

**The PMIC line.** `pmic unavailable` was a collector bug: sysfs gives every
attribute a size of 4096 bytes, and the collector read from what it took for the
end. It now reads from the start. The registers themselves read all zeros on C
and `on 0x04 off 0x02` on A. After a menu power-off and the power button C reads
`on 0x01 off 0x02`, so it does store a cause. After the next `reboot` it reads
zeros again, while A and B keep theirs. C also loses its RAM in a restart, so
C's restart probably cuts power to more than the processor. Not measured.

## The brightness lock

Found on 2026-12-25, in every build so far (20 and 21 included). Repaired in source by
[h700-pwm-lock.patch](../tools/system/h700-pwm-lock.patch), in build 22 and later.

The backlight's driver (from ROCKNIX's patches) held a spinlock while it asked for a clock's rate. That question waits
when another processor is changing a clock, which every step of the CPU's speed does. The kernel then says `BUG: scheduling
while atomic`, and the program that set the brightness goes on with a preemption count of -1 until it next sleeps. For the
kernel that looks like being inside an interrupt, so a fault or an interrupt in that moment can end the start.

| Seen | Result |
| --- | --- |
| C, build 21 from memory, menu left alone for 60 s until it dims | The message in 1 of 6 starts, nothing worse |
| A, 2026-12-23, build `i607a8df`, brightness set by the controls program | The message once, nothing worse |
| C, build 20, brightness written as fast as possible | Restarted within seconds, `ended-without-shutdown`, no kernel text kept |

So dimming, waking the screen or the brightness buttons could restart a handheld, rarely. It may explain an older
restart without a cause, but nothing ties the two together. The lock guarded nothing: the PWM core's own mutex is around
every call. [check-pwm-lock.sh](../tools/device/check-pwm-lock.sh) repeats the last row.

## Device trial

Build v0.1.0-alpha.1-i4e5879b, 2026-12-22, installed:

| Unit, ending | Kind | Also |
| --- | --- | --- |
| C, `reboot` | `clean-restart` | `before clean` with the earlier boot's ID, PMIC `0x00` |
| C, `sysrq` b | `ended-without-shutdown` | Right boot ID, a folder in `Bird/log/crash`, card fine |
| C, `sysrq` c | `ended-without-shutdown` | Same |
| C, power-off from the menu | `clean-restart` | PMIC `on 0x01 off 0x02`: power key on, software off |
| A and B, `reboot` | `clean-restart` | The RAM record too |
| A, `sysrq` c (build 7, before the note) | `kernel-panic` | RAM kept the whole trace, 23,907 bytes, no ECC errors |

From the restart command to the next kernel start C took 2.33 s with the note
(n=8, 2.29 to 2.36), against 2.31 and 2.30 s without it (two runs of 8, 2.21 to
2.34). That is 0.02 to 0.03 s at most and hard to tell from noise. Start-up did
not change: menu 141 ms and storage ready 547 ms after kernel start.

Still to do, on one unit with disposable data, the CPU mask fixed and 20%
minimum on stable power:

1. Hold the power key on C until it goes off, then on: expect
   `ended-without-shutdown`. A did so on 2026-12-23 (build 15, n=1, PMIC
   `on 0x01 off 0x01`).

Tried and dropped: starting to write the note during unmounting (build 10) gave no
gain, 2.32 s [2.28 to 2.34], n=8, against 2.33.
