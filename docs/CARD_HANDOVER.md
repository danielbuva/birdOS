# Can Linux keep bird-boot's SD session?

**No-go. Expect about 5–8 ms earlier storage at best in a typical A start,
0 ms to the usable menu. Stop below 10 ms.** Linux could in principle keep
the card selected across the jump and rebuild its own controller state.
Even getting partitions tens of milliseconds earlier would mostly give
the card more time to sit idle. The first consumer is still getting ready.
There is no measured speedup.

RG34XX-SP, H700, TF1 only, Linux 7.0.11, source at `f6ef51b`. Study of
existing logs and source, 2026-12-23. No build, emulator run or device
change. The [bird-boot trials](BOOT_STAGES.md#next-boot-work) ran from
RAM. All the logs below include ordinary Linux discovery. No installed
loader or development kernel implements this handover.

## What the first read actually waits for

The [applications timeline](APPS_READY_PATH.md#the-line-today) starts the
card at about 97 ms and lists its partitions at 147. The menu comes up
independently at about 130. Only the **end** of discovery holds up the
[early shell](../kernel/rocknix/build-stock-root-early-initramfs.sh#L395-L412).
At `step=check_disks` it looks for the TF1 partition, runs
[bird-wait-tf1](../kernel/rocknix/stock-root/bird-wait-tf1.c) if absent,
checks the node again and reads the FAT label. Only then does it log
`Checking disk(s)`. It must still do that label check.

**Measured** on A, ms from Linux or between log lines, median [min–max].
Each difference is taken within one start before finding the median.
The first column covers the eight reference starts (build 15 archive,
post-16 kernel and startup). The second is the bird-boot half of the
alternating loader comparison. Both used a High Speed SDHC card.

| Marker or interval | Reference, n=8 | bird-boot, n=10 |
|---|---:|---:|
| MMC0 host initialized | 96.45 [95.76–98.57] | 96.96 [95.89–98.37] |
| Host → new card | 47.40 [46.03–50.59] | 47.28 [44.16–49.46] |
| New card → disk capacity printed | 0.70 [0.65–0.85] | 0.68 [0.65–0.81] |
| Capacity → partitions printed | 1.72 [1.55–1.77] | 1.70 [1.68–1.96] |
| Host → partitions | 49.76 [48.61–53.05] | 49.68 [46.93–51.83] |
| Partitions printed | 147.20 [145.11–149.45] | 146.39 [145.14–148.89] |
| **Disk check entered → partitions printed** | **5.00 [2.78–9.63]** | **7.27 [2.44–9.02]** |
| Partitions printed → target chosen | 3.23 [3.14–3.36] | 3.29 [3.21–3.42] |
| Entire target selection | 8.28 [5.92–12.84] | 10.59 [5.65–12.40] |

Reproduce with [bird-bench.py](../bird-bench.py#L414) `sd_milestones`,
`sd_disk_stamp` and `disk_check` on the saved `A-three/?-TN/trial.txt` and
`A-bird-boot/ab/*-bird/dmesg.txt` logs. Subtract the timestamp of
`bird-init step=check_disks` from the partition stamp. All 18 chose
`/dev/mmcblk0p1`. The [partition print](https://github.com/gregkh/linux/blob/v7.0.11/block/partitions/core.c#L142-L156)
precedes node creation. The last 3.2–3.3 ms mixes that delay, wakeup and
real work. The split is unknown. Even removing the entire selection would
save only 8.28 ms in the reference median. The 5–8 ms estimate uses the
exposed wait as a proxy, assumes unchanged scheduling and gives the loader
zero extra cost. It is neither a hard ceiling nor a promise for every card.

Two cross-checks show why the distinction matters. A's separate panel
trial (`A-next-b/step4`, five wake and five control starts) exposed
8.05 [3.37–11.79] ms.
[Build 13 on C](../kernel/boot-logs/dmesg-C.txt#L237-L243) took 59.85 ms
from host to partitions but exposed only 7.10 ms (one saved log).
[Five older slow starts on B](../kernel/uboot-fast/jump/README.md#partition-discovery-after-a-slow-read)
lost about 33 ms **after** card discovery. Session reuse still pays for that
read. Keep the existing wait and recovery paths.

## Inside the 50 ms

[Sunxi probe](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/host/sunxi-mmc.c#L1225-L1479)
already resets the controller, enables clocks, allocates its DMA list and
IRQ and resets the host again before printing `initialized`. That line
is near the **end** of probe. [Deferred power](../kernel/rocknix/transform-sunxi-mmc-deferred-wifi.py)
lets `mmc_start_host` arm the detect IRQ and queue a worker before the
print. Its start can overlap the print. Controller reset time is unmeasured
and outside the quoted interval. TF1 has neither a power sequencer nor
`MMC_CAP_HW_RESET`, so the host's 10 + 300 µs card reset hook is skipped.

**Counted** from [rescan and power](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/core.c#L2097-L2148),
[SD attach](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/sd.c#L1419-L1598),
[SD operations](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/sd_ops.c),
[SDIO probes](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/sdio_ops.c)
and [GO_IDLE](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/mmc_ops.c#L147-L189).
Model a memory-only card, normal timeouts on SDIO, first operating request
ready, no errors or optional extensions. The [SD-only tree](../kernel/rocknix/trim/README.md#sd-only-boot-slot-experiment)
is an experiment. The ordinary trees still allow SDIO probes.

**Estimated** wire times below use requested clocks. A command takes 48
clocks, a reply 48 or 136, a one-line data block adds 18 to its bit count
([SD framing](https://users.ece.utexas.edu/~valvano/EE345M/SD_Physical_Layer_Spec.pdf#page=19)).
These exclude turnaround, timeouts, interrupt handling and scheduling.
No command timestamps survive in these logs.

| In order | Counted work | ms, estimated wire or requested sleep |
|---|---|---:|
| Power up | Claim the shared [3.3 V supply](SD_CARD.md#the-bus-is-at-its-limit), clock off, one line, legacy timing | 1–1.25 sleep |
| Clock on | Request 400 kHz, wait for stabilization and ≥74 clocks | 1–1.25 sleep |
| CMD52 read, CMD52 write | SDIO abort register, no answer expected | 0.12 each + timeout |
| CMD0, CMD8 | Idle, test voltage and echo | 0.12 + 0.24, plus three 1–1.25 sleeps |
| CMD5 | Probe SDIO, one attempt plus three retries on timeout | 4 × (0.12 + timeout) |
| CMD55, ACMD41 with zero argument | Query voltage range once | 0.24 + 0.24 |
| CMD0, CMD8 | Return to idle before changing OCR, test again | 0.12 + 0.24, plus three 1–1.25 sleeps |
| CMD55, ACMD41 with operating argument | Ask for readiness and addressing, repeat while busy | 0.24 + 0.24 per pair, waits below |
| CMD2, CMD3 | Broadcast CID, obtain relative card address (RCA) | 0.46 + 0.24 |
| CMD9, CMD7 | Read CSD, select | 0.46 + 0.24 |
| CMD55, ACMD51 | SCR, 8 bytes | 0.24 + 0.445 |
| CMD55, ACMD13 | SD Status, 64 bytes | 0.24 + 1.565 |
| CMD6 check, CMD6 set | High Speed support, then switch, 64 bytes each | 1.565 each |
| Clock, CMD55, ACMD6 | Set SD High Speed timing and 50 MHz, request four lines, then widen host | 0.00192 each command with reply |
| Conditional CMD48, CMD49 | Extension reads and cache enable if advertised | Unknown on A |
| Disk scan | Ordinary MBR, likely CMD18 with automatic CMD12 stop | About 0.17 payload within the measured 1.72 |

[boot-order.patch](../tools/system/boot-order.patch) already reduced TF1's
two power waits from 10 ms each to 1. Each CMD0 also sets the sunxi
initial-clock flag. Clock gating, divider changes and those extra clocks
are outside the frame sum. [The partition guest](../kernel/uboot-fast/jump/README.md#io-after-the-fallback)
counted one eight-sector read through the page cache (18 starts), hence
4,096 bytes at 23.8 MB/s. Physical request count and read latency are open.
Disk registration and parsing share the measured interval.

**The card's own answer time is unresolved.** The 24 command frames
with replies and data at 400 kHz total 3,768 clocks or 9.42 ms. Add eight requested
sleeps (8–10 ms). About 28–30 ms of the 47.40 remain for unanswered
probes, clock updates, extra clocks, card responses, the worker and IRQs.
[ACMD41](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/sd_ops.c#L142-L197)
can explain a large part. One busy reply adds a
[10–20 ms sleep](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/mmc_ops.c#L510-L550)
and 0.48 ms of frames. A second adds 20–40 ms and another pair.
Two would already require at least 48.38 ms in this model. One is
plausible. Neither the poll count nor the instant the card became ready
can be inferred from the balance. SPL's shorter waits and its fourteen
commands belong to a [different identification](FIRST_STAGE_RESULTS.md#continuing-the-rom-card-session).

## What a handover would have to prove

[bird-boot](../kernel/bird-boot/card.c) inherits a working session from SPL.
It sends sector reads, not identification commands. The controller's last
response now belongs to a read. Neither RCA nor CID can be reconstructed
from it. [SPL can negotiate slower modes](BOOT_CONTRACT.md#firmware-reads-before-u-boot-proper-guest) and the
[RAM trial's stand-in](../kernel/bird-boot/check/first-stage.c#L91-L128)
keeps the RCA only locally and can finish at 25 MHz. Never assume a
particular RCA or derive the bus mode from a successful kernel read.

The smallest candidate in words, **only if the timing gate changes**:

1. SPL exports its final successful negotiation once, after any retry.
   bird-boot passes a versioned, length-checked, checksummed record in
   `/chosen` only on a proven fresh direct boot. Include TF1 controller
   identity, nonzero RCA, negotiated OCR and ready response (voltage window,
   CCS, addressing), 512-byte sectors, selected state, width, timing,
   actual clock, supply and signal voltage, raw CID, CSD and SCR in a
   specified byte order. Restrict the first case to four-line SDHC/SDXC,
   High Speed, 50 MHz, 3.3 V. CSD and SCR are useful comparisons and
   could be omitted if read fresh. No pointers, partitions, saved profile,
   DMA descriptors or Linux structures. A checksum cannot establish origin
   or freshness. Strip any pre-existing property and require an independent
   current-boot indication from the direct path. No such contract exists.
2. Keep sunxi probe, host reset, regulator accounting, card detect and
   [normal power-up](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/core.c#L1337-L1369).
   At the first claimed TF1 rescan only, in `mmc_rescan_try_freq` after power-up and
   before `sdio_reset`, consume the hint once. Match the OCR against the
   host supply and reject unsupported addressing. Start with commands
   alone at 400 kHz. Require DAT0 free and CMD13 at that RCA reporting ready,
   unlocked, transfer state and no errors. This proves liveness only.
   [Deselect with CMD7(0)](https://users.ece.utexas.edu/~valvano/EE345M/SD_Physical_Layer_Spec.pdf#page=28),
   read [addressed CMD10 and CMD9 in standby](https://users.ece.utexas.edu/~valvano/EE345M/SD_Physical_Layer_Spec.pdf#page=60),
   compare full CID and CSD, decode capacity and addressing, then reselect.
   Native [`mmc_send_cid`](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/mmc_ops.c#L361-L378)
   sends CMD2, so CMD10 needs its own addressed helper.
3. Join the fresh-card path in `sd.c`. Set host width to match before
   data. Apply normal quirks, read SCR and SD Status with CRC, check
   actual width and retain write-protect, erase, CMD6 check/set and
   clock/width setup.
   Require successful status reads even where ordinary setup tolerates a
   missing answer. Reject any mismatch before enabling extensions or cache.
   Retain their normal setup once validated. Recheck presence,
   detect events and CMD13 before publishing one card. Let Linux reread the
   partition table and validate BIRD, the release and storage as usual.
   No speculative block writes or early mount.

Thus the candidate could omit the SDIO probes, both CMD0/CMD8 rounds,
OCR query and readiness loop, CMD2 and CMD3. It substitutes live identity
checks. The skipped frames alone are 1,240 clocks (3.10 ms) at 400 kHz,
plus six sleeps, timeouts and any busy polls. The first CMD13, deselection and
CMD10 cost at least 328 clocks (0.82 ms) at that rate. For scale, with
one busy reply the frames and requested sleeps alone give about **19–30 ms**
back to discovery (2.28 ms of frames, 6–7.5 ms of sleeps and 10.48–20.48
ms for the extra poll). With none, about
**8–10 ms**. These scenarios omit timeouts saved, any difference in data
transfer time and extra validation work. Neither predicts card behavior.
The two power waits are worth keeping. Even eliminating the whole 47 ms
cannot advance the first consumer by that much. The smaller [SD-only tree experiment](../kernel/rocknix/trim/README.md#sd-only-boot-slot-experiment)
would avoid just the SDIO probes on a successful SD start without carrying
state across the jump.

### Why resume and fixed media do not supply this path

[SD suspend and resume](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/sd.c#L1713-L1835)
power down and later call `mmc_sd_init_card` with Linux's own old card
when runtime resume restores it. That repeats idle, interface check,
operating conditions and CID comparison, obtains RCA again and negotiates
the bus. It can reuse decoded CSD, SCR and SD Status because Linux already
owns the object. A loader record cannot stand in for it.
[Non-removable](https://github.com/gregkh/linux/blob/v7.0.11/drivers/mmc/core/core.c#L2251-L2355)
suppresses later rescans. The first still runs. TF1 needs its detect GPIO
and hot removal. Wi-Fi's SDIO power policy does not apply.

I found no verified shipping example of firmware handing a selected
removable SD card to Linux this way. The ordinary scan still sends CMD0 in
[Raspberry Pi 6.12](https://github.com/raspberrypi/linux/blob/rpi-6.12.y/drivers/mmc/core/core.c#L2077)
and [Rockchip 6.1](https://github.com/rockchip-linux/kernel/blob/develop-6.1/drivers/mmc/core/core.c#L2054).
[Allwinner's fast boot guide](https://docs.allwinnertech.com/docs/soc/v861-tina-linux/en/fastboot/fastboot-config/)
describes MMC boot and partition arguments, and [NXP's Falcon Mode](https://www.nxp.com/docs/en/application-note/AN13709.pdf#page=12)
speeds SPL reads. Neither documents this Linux takeover. This search
cannot rule out private implementations.

## One owner and one way back

The [late archive](../tools/system/late-archive.patch) is separate, off in
[kernel.sh](../tools/system/kernel.sh). A jump may leave CMD18 and DMA
running. The record can describe the session but cannot declare the
transfer complete. Keep `bird_archive_wait()` before MMC0 resource setup,
including on a missing or rejected card hint. No clock change, reset,
status command or descriptor reuse while the loader owns it.
`bird_archive_finish()` checks command and auto-stop, controller and card
errors, invalidates cache lines and checks every descriptor and end marker
before releasing the waiters. Preserve the [probe ordering](../tools/system/boot-order.patch)
that keeps unused clocks from going away too soon. Then let sunxi reset
the host and install its own list. A failed or unprovable late transfer
must stop before unpack or mount and restart through U-Boot with the
unfinished count intact. Full discovery on that next start cannot rescue
an incomplete archive in place. Never add the archive's estimated 35 ms
to the gain here.

Keep the two records independent. Today a missing or unreadable
`bird,late-archive` means no pending read to the patch. It cannot detect
a lost marker on its own. If a late read is possible, its evidence must
survive independently of the optional card hint or the loader must wait.
A bad card hint alone never authorizes skipping that barrier.

| Event | Required outcome |
|---|---|
| Missing, corrupt, stale or unsupported record, U-Boot including rescue, warm restart, watchdog or unknown reset cause | No attempt. Clear eligibility across reset even if RAM survives. Use ordinary rescan from power-up. If fresh power-on cannot be distinguished, always take this path. |
| Swap, removal edge, absent card, reused RCA, wrong identity, mode disagreement, timeout or CRC error | Invalidate before retry. Discard private state, quiesce DMA, unwind bus and power references, restore initial I/O and enter ordinary discovery once when present. No node from a failed attempt. If absent, retain normal insertion handling. |
| Sleep, later rescan, driver rebind or error recovery | Hint already spent. Use today's suspend/resume, reset with full SD reinitialization or fresh detection as appropriate. A replacement must never inherit a mounted card's requests. Never replay writes to a new card. |
| Uncertain DMA ownership or failed full setup | No forced access. Restart to U-Boot for an unfinished archive, otherwise keep today's failure and repair behavior. Never switch to TF2 as a substitute. |

A sampled detect level cannot exclude a swap during the gap before IRQ
registration. Even CID can be duplicated. Without convincing continuity
evidence, reject the shortcut. A clean full scan identifies what is
present. It does not waive any label, repair, update or release check.

## Tests if the decision changes

Proposed only. Extend [check-bird-boot.py](../tools/cloud/check-bird-boot.py)
and the [H700 model](../tools/cloud/h700-qemu.patch) with a command log,
a controllable detect line and card replacement. [QEMU 8.2.2](https://github.com/qemu/qemu/blob/v8.2.2/hw/sd/sd.c#L1218-L1261)
already checks standby and RCA for native CMD9/10.

- Compare valid and ordinary starts on identical media. Assert command
  order, one disk, identical capacity, read-only state, partitions and
  first/last sector data, no writes before validation and unchanged TF2,
  Wi-Fi, L2+R2 and damaged-release behavior.
- Inject each failure above, including same RCA with changed CID, bad
  CSD/SCR, retained RAM and a fault at every validation command. Assert
  ordinary CMD0 through ACMD41 and identification before publication,
  or no disk. Exercise suspend and recovery after a successful takeover.
- Repeat with synchronous, fragmented and delayed archives. Stall DMA,
  lose a piece and corrupt its completion. Assert no premature host access,
  no unpack on failure and full setup through U-Boot.

Reopen only if a changed startup order or representative cards expose
at least 10 ms at the consumer. Measure request start/done, actual clock,
ACMD41 replies, detect events, partition node creation and the waiter's
return alongside `bird-bench.py` storage and application marks. Separating
card readiness from Linux's polling interval needs a bus trace or tighter
observations. An emulator cannot prove rail continuity, reset effects,
cache coherence, real swap timing or a latency gain.
