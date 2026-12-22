# Crash log across restarts

State: **the RAM log is installed since build 4 and does not work on C.** RAM
loses more than half of its stored ones in every restart
([measurements](#why-ram-cannot-carry-it)). The
[note on the card](#the-note-on-the-card) replaces it for telling a crash from a
normal restart. It is guest-tested and on no unit yet. The RAM window is
[proposed for removal](#proposal-remove-the-ram-window).

C restarted once during standby trials and left nothing behind
([reset evidence](SOURCE_SYSTEM_HANDOFF.md#reset-evidence)). After the next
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
| `kernel-oops` | A dmesg record without a panic line, or `kernel-oops.txt` on the card | All records |
| `clean-restart` | The console ring ends with `reboot: Restarting system` or `reboot: Power down`, or the card note says `clean` | Summary only |
| `sysrq-reset` | The console ring ends with `sysrq: Resetting` (bird-reset-origin, emergency resets) | All records |
| `reset-without-notice` | A console ring with no ending notice: watchdog, hang, reset line or supply glitch that kept RAM | All records |
| `ended-without-shutdown` | No RAM records and the card note still says `running`: a crash, a freeze, a held power key or lost power | Summary |
| `no-record` | No records and no note, as on a card's first start | Summary only |

Every boot rewrites `Bird/log/last-restart.txt` with the running build, the kind, boot ID,
the note the previous boot left (`before`, with its build), pstore backend, the PMIC line and the record names. Unexpected endings
also get `Bird/log/crash/<boot id>-<kind>/` with each record and the
summary, fsynced. The newest eight directories stay. RAM records are freed
only after the card copy succeeds. `bird-usb.sh logs` already copies
`Bird/log/`.

Read the PMIC line with the [AXP717 datasheet](https://server7.whycan.com/files/members/3946/AXP717_Datasheet_V1.2_en.pdf).
21H survives everything but a total loss of PMIC power. Bit 3 is VSYS
undervoltage, 5 and 6 DCDC under and over voltage, 7 die over-temperature,
1 software power-off, 0 the power key. A watchdog or SoC reset leaves 20H
and 21H unchanged, so they describe the last real power cycle, not
necessarily the last restart. Pair them with the kind.

Nothing else empties pstore first. The collector mounts pstore itself when
bird-init has not.

## The note on the card

`Bird/log/session.txt` is one 128-byte line: state, boot ID, build. RAM records
win over it when they survive.

| When | Who | What |
| --- | --- | --- |
| After the collector has saved the previous ending | bird-crashlog, nice 19, after the menu | Overwrites the line with `running` for this boot and fsyncs it |
| In a shutdown, forced ones included, once every process is gone and the first `sync` has put saves on the card | bird-init | Changes `running` to `clean` in place. The `sync` already at the end writes it |
| When a shutdown starts and the kernel has had an oops | bird-init | Saves the last 64 KiB of kernel messages to `kernel-oops.txt`, before anything can get stuck. The next start moves them to the crash directory as `kernel-messages` |

- Nothing runs before the menu or at a game launch. Each start costs one small
  write, and each shutdown changes one sector inside a `sync` it already does.
  Without an oops the shutdown adds a handful of system calls. Device timing
  is not measured.
- The file is overwritten in place, so after the first start no space is
  allocated and no directory entry replaced.
- bird-init changes only a note with its own boot ID. A shutdown before the
  collector ran leaves the earlier note for the next start to report.
- The note cannot say what went wrong. It also misses an ending before the
  collector runs, and reads `clean` when the system hangs in the last step,
  while unmounting.
- After an oops that ends in a freeze or a held power key the messages are
  lost. A reader that saved them at once would need another process or a wakeup
  of bird-init for every kernel message, so there is none.

## Why this placement

| Range or rule | Owner | Why the window avoids it |
| --- | --- | --- |
| 40000000–50000000 | BL31, kernel, decode scratch, U-Boot image, DTB, initrd | [handoff map](BOOT_CONTRACT.md#memory-map-at-handoff-verified-2-gib-unit-smaller-units-not-yet-measured) |
| 0x40000000 + 2^n | DRAM sizing writes alias test words (0x48000000, 0x50000000, 0x60000000) | 0x58000000 is not one |
| top 96 MiB | U-Boot relocation; starts at 0x5a000000 on a 512 MiB unit | 32 MiB below that |

The address is valid on 512 MiB, 1 GiB and 2 GiB units. No loader, layout
or boot record changes. The DTB digest moves from `f3a42739…` to
`e6708e52…`. The [DRAM supply range](LPDDR3.md) then makes it `3a459d66…`
and the [UART1 pull-ups](BLUETOOTH.md#no-adapter) `31359745…`, which kernel.sh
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
- [RAM does not survive a restart on C](#why-ram-cannot-carry-it), so the kinds
  that need RAM records are proven only in a guest. ECC turns a corrupted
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
kernel has no lkdtm.

```sh
python3 tools/system/check-session-note-qemu.py IMAGE [exfat.ko]
```

The ramoops QEMU check needs a kernel.sh build plus `SERIAL_AMBA_PL011` and its
console. It applies crashlog.dtso to virt's DTB at the same address, then
runs one QEMU process through power-on, orderly restart, panic, sysrq
reset and a monitor reset after a hang, and finally a new process for a
power loss.

## Why RAM cannot carry it

Measured on C on 2026-12-22 with v6.23-iabd7fa4 and loader `fe50103b`, at about
44 C, read about 12 s after start. [check-ram-retention.py](../tools/system/check-ram-retention.py)
wrote 8,832 known words into the window, read them back with no error, and
read them again after `reboot`:

| Round | Words intact | Words moved | Bits wrong |
| --- | --- | --- | --- |
| 1 | 0 | 0 | 26.90% |
| 2 | 0 | 0 | 27.63% |
| 3 | 0 | 0 | 28.02% |

- An earlier test with another pattern had 20% wrong, spread evenly.
- In the four words printed each round, every error is a one that became zero
  (73 of 126 ones), and nearly the same cells fail each time. Half the pattern is ones,
  so about 55% of them are lost if the other words behave alike.
- This is charge leaking out, not another program writing there. The data also
  did not move. Another address would not help, and the parity repairs a few
  bytes per block, not a quarter of all bits.
- Two plain restarts in a row gave four `uncorrectable error in header` lines
  and `no-record` each time, so it is not a first-start effect.

Not measured: whether the reset cuts RAM power or only its refresh, and whether
A and B behave the same. Either way only a loader change could help, and none
is planned.

**The PMIC line.** `pmic unavailable` was a collector bug: sysfs gives every
attribute a size of 4096 bytes, and the collector read from what it took for the
end. It now reads from the start. The registers themselves read all zeros on C
and `on 0x04 off 0x02` on A. Why C has no stored cause is open. Step 3 of the
trial shows whether an ordinary power-off leaves one there.

## Proposal: remove the RAM window

It reserves 128 KiB, loads two modules (about 55 KB on disk) and copies each kernel
message into a log that no restart keeps. First run one retention round on A or
B, since only C was measured. If it also fails, remove in one build:

- `crashlog.dtso`, its overlay step and the pinned DTB digests in kernel.sh
- `PSTORE_RAM` and `PSTORE_CONSOLE`, and `PSTORE` itself if nothing else selects it
- the pstore half of bird-crashlog and its tests, `check-crashlog-qemu.py` and
  `check-ram-retention.py`

Keep the note, the oops copy and the PMIC line. What goes is the record of a
panic, which RAM would lose before the next start could save it.

## Device trial

Check which thread has the unit first. One unit,
disposable data, CPU mask fixed, 20% minimum on stable power.

1. Install the build. Compare `bird-bench.py boot` and the time from `poweroff`
   to off before and after. Expect no change a person would notice.
2. `reboot` twice: the second start must say `clean-restart`, `before clean`
   with the earlier boot's ID, and a `pmic` line that is not `unavailable`.
3. Power off from the menu, then on: expect `clean-restart`. Note the PMIC line.
4. Hold the power key until it goes off, then on: expect
   `ended-without-shutdown`.
5. `echo b > /proc/sysrq-trigger`, and in another start `echo c` (panic=5): expect
   `ended-without-shutdown`, or `sysrq-reset` and `kernel-panic` if RAM did survive.
