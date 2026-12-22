# Crash log across restarts

State: **installed since build 4, not yet useful.** The kernel, device tree and
collector pass host and QEMU guest checks. On C, after an ordinary `reboot`
(2026-12-21, v6.23-iabd7fa4), all four RAM headers were unreadable
(`ramoops: uncorrectable error in header`) and the summary said `no-record`
where `clean-restart` was expected. C logged the same header errors with the
loader before `fe50103b`. 
**RAM does not survive a restart on this unit.** A known pattern in the window's
unused record area (24 KiB through `/dev/mem`, 0 wrong before) came back after one
`reboot` with 6137 of 6144 words and 39,391 of 196,608 bits (20%) wrong. The
errors are spread evenly and the right data is still recognisable, so it decayed
and nothing overwrote it. Moving the window would not help, and ramoops'
error correction cannot repair a fifth of all bits. Open: whether the reset cuts
the DRAM supply or only its refresh, and whether that can be avoided. Otherwise
the record has to live elsewhere: a cause code in the 32 bytes of RTC registers,
and the [note on the card](#the-note-on-the-card), which is written and
guest-tested but on no unit yet. The PMIC line read all zeros on that boot
and `unavailable` on the one before.

C restarted once during standby trials and left nothing behind
([reset evidence](SOURCE_SYSTEM_HANDOFF.md#reset-evidence)). After the next
unexpected restart this log names how the previous boot ended and keeps the
kernel's last words.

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
- RAM retention through the H700 SPL and DRAM init after a watchdog or
  software reset is unproven. ECC turns a corrupted window into
  `no-record`, never a false record.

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

## Why it may be empty

Source review on 2026-12-22. Nothing below has been tried on a device.

**What the error says.** An empty window would not give it: all zeros pass the
error correction and fail one step later without that message. The 28 header
and parity bytes of all four records came back with too many wrong bytes to
repair, so the window held unrelated or strongly changed data.

**Unlikely from the source**

| Suspect | Why not |
| --- | --- |
| Loader files or decode buffers | Every address our loader patches name lies below `0x50000000`, and U-Boot moves itself to the top 96 MiB |
| DRAM sizing | It changes 64 bytes at the start of RAM and puts them back. Which row those reach differs between its trial layouts, but it cannot hit four headers 32 KiB apart |
| Write training | `TPR10` leaves it off |
| A slow fade without refresh | The first stage needs well under a second. That flips a few bits, which the parity repairs |

**Still possible, most likely first**

1. **The restart cuts power to RAM.** The restart is a watchdog reset of the
   chip. If the board ties that reset to the power chip, the power chip may
   restart its rails too. The loader's restart counter sits in the clock block
   and survives either way, so it does not show this.
2. **RAM initialization loses the contents.** The first stage resets the LPDDR4
   chip up to seven times while it looks for ranks and size. LPDDR4 does not
   promise to keep data through a reset.
3. **The contents move**, because the layout or data lines end up different.
4. **It was the first start with this build.** The start before it had no
   records to leave. Two restarts in a row settle this.

**What C should check**, on the installed build, CPU mask fixed. Save
`Bird/log/crash` first.

1. `dmesg | grep -i ramoops` and `last-restart.txt` after each of two restarts
   in a row. If the second is clean, stop: it was cause 4.
2. `check-ram-retention.py write`, then `sync` and `reboot`, then
   `check-ram-retention.py read`
   ([tool](../tools/system/check-ram-retention.py)). Do it three times. It
   touches only the reserved window and prints one verdict and the power
   chip's reason:

   | Verdict | Next |
   | --- | --- |
   | kept | The fault is in ramoops or the headers, not RAM |
   | moved | Compare the loader's layout with the previous start |
   | decayed | More parity, or a shorter gap |
   | overwritten | Find the writer, or move the window |
   | lost | Cause 1 or 2. RAM cannot carry the log with this loader |

3. If it says lost, compare the `pmic` line before and after the restart. A
   changed line points to cause 1. An unchanged one does not rule it out.

RAM did not carry the log on C, so the [note on the card](#the-note-on-the-card)
does the part testers need.

## Device trial

Check which thread has the unit first. One unit,
disposable data, CPU mask fixed, 20% minimum on stable power.

1. Install the integrated kernel and DTB. `bird-bench.py boot` and `mem`
   before and after. Expect no menu change and 128 KiB less MemTotal.
2. `echo b > /proc/sysrq-trigger`: expect `sysrq-reset`. This is the
   retention proof through SPL and DRAM init on a warm reset.
3. `echo c > /proc/sysrq-trigger` (panic=5): expect `kernel-panic`.
4. `reboot`: expect `clean-restart`.
5. Power off from the menu, then on: expect `clean-restart`. Then hold the power
   key until it goes off: expect `ended-without-shutdown`.
   Where RAM is lost, steps 2 and 3 give `ended-without-shutdown` too.
6. Repeat 2 ten times. Any `ended-without-shutdown` means the window does not survive
   and must move or the loader must preserve it.
