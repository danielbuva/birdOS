# Idle memory

What the one main build holds at the menu, what was cut and what comes next.
Metric M1 in [DEV_PLAN](../DEV_PLAN.md#metrics). Latency comes first: a change
here must not cost any.

States: the changes under [Changed in source](#changed-in-source) are **installed
since build 12**. The numbers here are from QEMU guests. On C all processes at
the menu hold 33.2 MB instead of 40.0 (baseline, n=1 each). The
table below is from before the cuts.

## AA6 / AC4: distinguish capacity, process memory and storage

**Guest experiment, 2027-01-01.** The existing V4 ordinary first-picture
fixtures use a pinned Linux 6.12 ARM64 guest with 512 MiB, not birdOS's full
system or hardware. The separate
[capacity observation](../kernel/rocknix/tests/test-guest-memory-capacity.py)
builds one original Calculator fixture and its observation build, then
runs the same binaries at 1024 and 2048 MiB. It uses the same verified
compiler/kernel/BusyBox/QEMU inputs and checks the existing exact picture
hash, with three observed runs per RAM size. No device, live user state,
SD card, production image, pressure or swap experiment. The optional
extra proc reads affect the observation build; the original V4 ceiling
and 512 MiB gate remain separate and unchanged. Reproduce with the signed
[guest toolkit](../tools/cloud/rootless-toolkit/README.md#independent-arm64-guest-memory-lane):

```sh
python3 -B tools/cloud/run-arm64-budgets.py /path/to/fresh/root --capacity --logs /path/to/logs
```

| KiB | 1024 MiB guest | 2048 MiB guest |
| --- | ---: | ---: |
| MemTotal reported | 997316 | 2024880 |
| MemAvailable before / after ordinary exit and fixture-output cleanup | 932068 / 931332 | 1958688 / 1957948 |
| First-picture RSS (three samples) | 1996–2000 | 1996–2000 |
| First-picture PSS | 1990–1994 | 1990–1994 |
| PSS anonymous | 1408–1412 | 1408–1412 |
| PSS file / shmem | 2 / 580 | 2 / 580 |
| Private clean+dirty (USS) | 1984–1988 | 1984–1988 |
| Cached / Shmem before | 4268 / 4268 | 4268 / 4268 |
| Cached / Shmem after | 4276 / 4276 | 4292 / 4292 |
| SReclaimable before / after | 564 / 608 | 572 / 608 |

This is a **RAM-backed initramfs** test; the footprint of this one app does
not grow with guest capacity. It does not establish the full system's
requirements or prove that executable pages on RAM-backed storage are free.
Cached and Shmem overlap here; they must never be added as independent
costs. One app's RSS includes shared pages, PSS apportions them, USS is
private, and kernel / system totals are a separate scope. A before/after
difference is not necessarily memory held by an exited app.

**Guest experiment: storage backing.** The image construction tools and
matching kernel modules are now available from the authenticated Debian
snapshot. The [opt-in storage probe](../kernel/rocknix/tests/test-guest-storage-backing.py)
uses the same original 720×480 Calculator executable (804,768 bytes)
on fresh 1/2 GiB guests, each with both virtual disks attached read-only.
Only the selected backing is mounted; all other fixture files and picture
output stay in RAM. Each arm produced three exact baseline pictures.
The separate 512 MiB gate and its ceilings are unchanged.

| Backing (both RAM sizes) | Process peak RSS KiB, cold / warm | Picture PSS KiB | File / shmem PSS KiB | Cache / shmem after exit KiB |
| --- | ---: | ---: | ---: | ---: |
| RAM initramfs | 1604 / 1604 | 1638–1642 | 2 / 576 | 3772–3804 / 3772–3804 |
| ext4 read-only | 1520 / 1484 | 1626–1630 | 566 / 0 | 3712–3740 / 2984 |
| SquashFS XZ | 1488 / 1488 | 1630–1634 | 570 / 0 | 3772–3784 / 2984–3016 |

Anonymous PSS was 1060–1064 KiB in all arms; swap was zero. The measured
ext4 image's raw capacity was 16,777,216 B, used blocks 6,225,920 B
(includes filesystem overhead); the SquashFS image was 299,008 B.
Neither is a production SYSTEM or a claim about physical allocation.
Guest block counters (subtract the pre-mount probe, 1 read / 8 sectors):

| Backing | Mount requests / sectors | First run requests / sectors | Two warm runs |
| --- | ---: | ---: | ---: |
| RAM | 0 / 0 | 0 / 0 | 0 / 0 |
| ext4 | 37 / 290 | 8 / 1456 | 0 / 0 |
| SquashFS | 9 / 18 | 6 / 580 | 0 / 0 |

The virtual block device uses 512-byte sectors. SquashFS thus requested
296,960 B in the first run vs ext4's 745,472 B, before accounting for
mount metadata; these are guest block requests, not SD transactions.
RAM backing has about 0.8 MiB more shmem after exit. Disk-backed
executable pages instead appear as reclaimable file cache, not an
equivalent amount of free RAM. The process snapshot excludes unmapped
cache and does not measure transient decompression workspace or host
cache. No elapsed-time or handheld battery inference. This is a method
for comparing actual source-system images later, not a reason to move
working files or change the storage format. See the
[reproduction](../tools/cloud/rootless-toolkit/README.md#storage-backing-observation).

## Where it goes

C, 2 GiB, installed bird-init build before these cuts, idle at the menu,
[one capture](../kernel/boot-logs/idle-C.txt):

| Holder | KiB | Note |
| --- | ---: | --- |
| Records for RAM pages | 32768 | 64 bytes for each 4 KiB page. Fixed by Linux |
| Slab | 23324 | 5244 of it reclaimable. Largest: sysfs nodes 2248, 8 KiB blocks 1728 |
| Sound: WirePlumber, PipeWire, Pulse server | 15304 | [One audio process](AUDIO_SESSION.md) replaced WirePlumber in build 11 |
| SSH, only while connected | 9729 | Development only, with its shell and the USB address server |
| Kernel hash tables | 4500 | 3712 follow the RAM size, not the use |
| Page tables of the kernel's RAM map | 4096 | [Large pages](#large-pages-for-the-ram-map) remove it |
| Loaded modules | 2208 | Wi-Fi and Bluetooth are 1.8 MB of it |
| Compiled packet filters | 2048 | One small filter in a 2 MB block |
| Menu supervisor (Bash) | 1343 | [Next](#next-largest) |
| Launcher, bird-init, bird-dev, seatd, controls, power | 2751 | 908 is the launcher's wallpaper, dropped below |

The 32 MB CMA area is not lost: ordinary pages use it and `MemAvailable`
counts it (29.7 MB was free). The crash log keeps 128 KiB.

The kernel also holds memory back. With transparent huge pages built in, it
raises `vm.min_free_kbytes` from about 5.6 MB to 22.5 MB to keep whole 2 MB
blocks free, and starts background reclaim at 28.2 MB free. Guest with the
tier-one 7.0.11 configuration and 2048 MiB:

| `min_free_kbytes` / `watermark_scale_factor` | min | low | high | MemAvailable |
| --- | ---: | ---: | ---: | ---: |
| 22528 / 10 (today) | 22.5 MB | 28.2 MB | 33.8 MB | 1970828 KiB |
| 5632 / 28 ([rejected](#proposed-for-bird-init)) | 5.6 MB | 11.3 MB | 17.0 MB | 1983220 KiB |
| 5632 / 10 | 5.6 MB | 7.7 MB | 9.7 MB | 1990580 KiB |

`MemAvailable` leaves out the high mark, and the low mark once more from the page cache. With more than
about 56 MB of cache today's setting therefore hides 62 MB, and the rejected one 28 MB.

Users see it under Settings > System > About, `RAM RESERVE: 61 MB`, with `KEEPS HEAVY
GAMES SMOOTH` under the list when selected. The menu reads the figure from
`/proc/zoneinfo` (every zone's low and high marks, in MiB) once, after that page is
on screen. An arm64 7.0.0 guest with 2048 MiB read 61, with the same 22528
`min_free_kbytes`. The slot
theme's settings screen has no such row. Not seen on a handheld yet.

## Changed in source

**Sound servers** ([audio.sh](../tools/system/audio.sh)). PipeWire no longer
loads five modules nothing uses (portal, JACK detection, X11 bell, profiler,
device factory). PipeWire, pipewire-pulse and the main WirePlumber no longer
look for a bus that is not there at boot. Three modules and `libspa-dbus` are
no longer read from the card at boot.

QEMU guest, base kernel, Ubuntu's PipeWire 1.2.7 and WirePlumber 0.5.8 (the
SYSTEM had 1.2.8 and 0.5.5), a dummy sound card whose mixer did not open, so
sound went to the fallback sink. PSS in KiB, n=2 per arm, both runs within 20:

| | Before | After |
| --- | ---: | ---: |
| Three processes, idle | 22594 | 21801 |
| Three processes, after playing a sound | 23998 | 23238 |

Files live in RAM in that guest, so its totals are not C's. Playback, volume
and the real-time priorities (88 and 83) are the same in both.

**Menu wallpaper** ([launcher](../launcher/README.md#active-visual-and-asset-architecture)).
The early launcher kept its 833 KiB wallpaper file open. The file is deleted
at `switch_root`, but an open file in the initramfs stays in RAM, so it was
held from boot to the first game. Now the launcher copies 51 KB and closes it.
ARM guest, deleting the file with the menu running: page cache fell by 0 KiB
before and 800 after. Launcher PSS 2348 KiB before and 1504 after, with 64 KiB
more private memory. Net saving about 0.75 MB. PSS on a unit that has played a
game was already low, because the later launcher dropped those pages.

**Kernel accounting** ([kernel.sh](../tools/system/kernel.sh)). Memory, block,
PID, perf, CPU and hugetlb cgroup controllers, PSI, task statistics, KSM,
hugetlbfs, memory hotplug, memory-failure handling, block integrity and page
pool statistics are off. bird-init and the game scopes only need cgroup2
itself. `bird-emergency-recover` records `/proc/pressure` and will find none.
Nor is there `/proc/PID/io` or `/proc/PID/schedstat`. A computer has both, so a test
there passes with a program that needs them and the handheld shows the fault.

| Guest, 7.0.11, Ubuntu GCC 13.3, no vendor patches | Before | After |
| --- | ---: | ---: |
| Page fault, ns | 8860 | 6885 |
| Pipe round trip, µs | 20.1 | 17.8 |
| 64 KiB file write to RAM, µs | 139.6 | 118.7 |
| 64 KiB file read, µs | 55.1 | 54.8 |
| Fork and exit, µs | 322 | 299 |
| Image, bytes | 15,796,232 | 15,310,856 |
| Image.lz4, bytes | 8,409,635 | 8,174,235 |
| MemTotal, KiB | 2038536 | 2038988 |
| Slab with nothing running, KiB, n=2 | 6400–6584 | 5372–5792 |

The times are QEMU instruction counts at a fixed 2 ns each (median of three
loops), not A53 time. They show less work per operation, not device latency.
MemFree varied by 13 MB between identical runs, so it is not used here. The
PID 1 guest check passes on both kernels, including `cgroup.kill`, and every
module builds. The vendor patches could not be fetched there, so the real
recipe still needs its canonical build.

**Kernel tables and consoles** ([small-tables.patch](../tools/system/small-tables.patch),
[kernel.sh](../tools/system/kernel.sh)). Linux sizes some hash tables by RAM,
for servers. C held 2880 names in a table of 262144 slots. The fixed sizes
below still leave more than ten slots for each name C had cached, and
`dhash_entries=`, `ihash_entries=` and `thash_entries=` still override them.

| Table | Slots before | Slots now | Saved, KiB |
| --- | ---: | ---: | ---: |
| Directory entries | 262144 | 65536 | 1536 |
| Inodes | 131072 | 32768 | 768 |
| TCP connections and ports | 16384 | 4096 | 480 |

Linux registers 63 text consoles and only the first is shown. Now there are
ten, tty1 to tty10 (the boot test checks tty9), so 53 devices are never
created. `BPF_JIT` is off: the first packet filter of a boot, most likely
libudev's, made it set aside, fill and protect 2 MB. The interpreter runs these
short filters instead. Security-sized tables (IP identifiers, port
perturbation) are unchanged.

| Guest, 2048 MiB, n=2 per arm, same counting method as above | Before | After |
| --- | ---: | ---: |
| MemTotal, KiB | 2039320 | 2041752 |
| Slab with nothing running, KiB | 4300–4352 | 4044–4164 |
| Held by the first packet filter, KiB | 2048 | 0 |
| Kernel start to init, ms | 392.8–392.9 | 387.1–387.3 |
| Attaching the first packet filter, µs | 4173–4180 | 61–62 |
| A message through a 19-step filter, µs | 6.87 | 9.11 |
| Look up one of 20000 files, µs | 5.88 | 5.89–5.90 |
| Look up a missing file, µs | 7.73 | 7.70–7.74 |
| Fork and exit, µs | 284–285 | 287–289 |
| Image.lz4, bytes | 8,133,344 | 8,090,537 |

The guest counts instructions and does not model caches, so a smaller table's
better cache fit does not show, and neither would a miss. Filters slow only
the sockets that have one: udev events, DHCP, and SSH's system calls. The
PID 1 guest check passes, all modules build, ten consoles and Unix 98
terminals work, and a TCP connection over loopback works. The vendor patches
were again missing, so the canonical build still has to confirm the patch
applies there.

## Large pages for the RAM map

The owner chose this on 2026-12-21. [rodata-blocks.patch](../tools/system/rodata-blocks.patch)
changes one kernel default. Linux on this CPU maps all RAM in 4 KiB pages so
that read-only kernel memory is also read-only through that second map. That
costs 4 MB of page tables and more address-translation misses. The kernel now
uses 2 MB blocks, as if booted with `rodata=noalias`:

- Guest, same image, n=3 each: MemTotal 2041752 KiB with `rodata=on` and
  2045824 without. The extra 4072 KiB sat in Linux's per-CPU list of free
  pages, which `MemFree` and `MemAvailable` leave out. That list also explains
  the 13 MB of noise noted above. Compare MemTotal here.
- Time to init is equal in the guest (176.5 to 176.8 ms), which counts
  instructions and not translation misses. It also starts with 1 GiB, the
  PID 1 check passes and the Wi-Fi and Bluetooth stacks load and unload.
- B, measured earlier with the boot argument: [12 ms faster to the menu](../kernel/uboot-fast/jump/README.md#zstd-through-fat-and-a-faster-cpu-clock)
  (742.6 to 730.8 ms, n=4 each).
- Cost: a kernel bug that already allows writing to any address could also
  change read-only kernel data and module code. The first map stays protected.
  Games and applications here already run as root.

[Three-level page tables](KERNEL_SPECIALIZATION.md#three-level-page-tables), a trial,
would save 8 KiB more for each process.

`rodata=on` on the kernel command line restores the 4 KiB map for a test.
Play time was not measured with it.

## Full memory

Swap on the SD card is out. **Undecided:** no swap, zram, or zram only on 1 GB
handhelds. zram stays off until the trial below has numbers. Everything here is
read from source and host tested; none of it is installed.

**Memory settings today.** birdOS writes no `vm.*` setting. The kernel runs on
its defaults (swappiness 60, which does nothing without swap), except that
transparent huge pages raise `min_free_kbytes`
([above](#where-it-goes)). ROCKNIX's `swap.conf` (zram and swap file sizes 0,
three VM values and KSM off) was still copied to storage at every boot for a
memory manager that nothing starts. That copy is gone. ROCKNIX's
`sysctl.d/rocknix.conf` (swappiness 1, laptop mode, a 15 s writeback timer) is
not in the source-built SYSTEM, and bird-init applies only its own table.

**Out of memory.** With no swap the kernel first drops file pages, the
emulator's own code among them, and reads them back from the card. How long it
stalls there before giving up is not measured. Then it kills the process with
the highest score. Memory cgroups are off and there is no panic setting.

| Process | Score adjustment | Effect |
| --- | --- | --- |
| Game, with its helpers (`bird-scope run`) | +500 | Goes first, whatever its size. The menu returns |
| bird-init (PID 1) | none needed | The kernel never kills it |
| Menu, controls, compositor, sound | 0 | Outlive the game |
| Writer of saves behind the menu | -900 | Goes last. It holds a state not yet on the card |

Launches that fall back to `run-content.sh` have no adjustment; the game is
still the largest process there.

**What a killed game loses.** RetroArch writes changed battery saves every 10 s
(the seeded `autosave_interval`; a card's own setting wins), atomically. Cores
that write their own files, PPSSPP and DraStic save when the game does. Lost:
play since the last in-game save, and since that last write. A kill writes no
quick-resume state, so the previous one stays; a later launch
[keeps the newer battery save](DATA_V1.md) over an older state. No kill
priority can save unsaved play. Only headroom can.

### The trial

[memory-trial.py](../tools/system/memory-trial.py) runs on the handheld and
records one game session: peak and lowest free memory, major page faults, swap
traffic, memory kills, pictures a second and late pictures (over 25 ms, polled
from the display planes every 4 ms) for the first 20 s and after. `--1gb` locks
a 2 GB handheld down to a 1 GB one's memory.

With `--game` nobody is needed: it stops the menu, starts the game as the menu
would, plays `--do` (waits, button taps written to the gamepad's event node,
RetroArch's load-state command), leaves as the exit chord does and starts the
menu again.

**If the script dies.** A guard process holds the reservation. It frees it,
ends the game, restores the settings and restarts the menu when the script is
gone, even by SIGKILL, or at its time limit. A host run locked the full 1 GB
and saw it freed after SIGKILL; that has not run on a handheld. The
reservation is idle memory and uses no CPU once filled. So that a thrashing
game cannot stall SSH and the USB link, the guard is locked in RAM and ends the
game when under 30 MB stays free for 10 s (counted as a kill). Start it
detached, so a dropped link does not end the run.

Use B, on external power, at the menu. About 20 minutes, unattended.

1. `bird-usb.sh ssh 'cat >/tmp/memory-trial.py' <tools/system/memory-trial.py`
2. Start with the two heaviest games, Dreamcast and PSP
   ([baselines](GAMING_STACK.md#first-baselines-on-b): 187 MB each; N64 is
   189 MB, and no large port was on the card). For each game, `none` then
   `none --1gb`:
   `bird-usb.sh ssh 'setsid nohup python3 -B /tmp/memory-trial.py run none --1gb --game /storage/roms/FOLDER/GAME --do wait:30,state >/tmp/memory-trial.log 2>&1 &'`
3. Each run takes about 4 minutes. Its result is the last line of
   `/tmp/memory-trial.log`.
4. `bird-usb.sh ssh 'python3 -B /tmp/memory-trial.py report'`, and keep
   `/storage/memory-trial.jsonl`.

`state` loads the game's current RetroArch save state, so save one in a heavy
scene first. PSP has no such command: use `press:` taps to reach a race. Without
either, the run measures the intro, which is not enough to clear 1 GB. The
menu stays up if a game does not start; `/tmp/memory-trial-game.log` says why.
A test unit only: leaving may write the game's automatic state.

**Deciding.** If both games at 1 GB have no kill, never come near the floor
(lowest free above about 150 MB), and show no more major faults or late
pictures than at 2 GB, 1 GB does not run short: no swap, and the trial is over.
Otherwise run `zram` and `zram --1gb` for every game that did, plus N64 and DS,
twice each in opposite order. Then a first picture or late pictures worse with
zram means it costs latency, and kills that zram removes are the case for it.
`zram_ms` is what setup would cost at boot, or after the menu if done in the
background.

The first picture may be the compositor's, not the game's, and the 1 GB arm
still has 2 GB of RAM bandwidth and a 2 GB kernel's reserves, so confirm a
close result on a real 1 GB handheld. A 1 GB-only zram would read MemTotal at
boot; nobody is asked.

### Matched ordinary guest exit (task 86, analysis)

At `706ae05`, the existing [guard test](../kernel/rocknix/tests/test-memory-trial.py)
checks restoration of settings and the menu in a scratch stand-in, not
persisted game progress. [check-handover.py](../tools/system/check-handover.py)
already checks the synchronous fallback from the real frontend with a
substituted low-memory reading and coherent battery/state readback.
The [RAW save guest](CLOUD_SAVE_BOUNDARIES.md) checks ordinary publication
and readback at 512 MiB, but not the actual frontend or background writer.
The normal integrated system guest runs at 1024 MiB and the distinct
handoff guest at 2048 MiB (`check-system.py:1129`); they are not a matched
memory comparison. The separate 512/1024/2048 MiB boot check is early boot.

**Missing guest check:** use the same native SYSTEM, kernel, normal
guest route and original Gambatte cartridge at 1024 and 2048 MiB, one
disposable guest at a time. Reuse the normal play/exit sequence in
[check-behind-menu.py](../tools/system/check-behind-menu.py) and the
authored progress/coherence checks in [check-saves.py](../tools/system/check-saves.py)
and [check-pairs.py](../tools/system/check-pairs.py), with identical
private fixture profiles on disposable virtual storage. Play, leave
normally, drain the existing `bird-scope save` owner, confirm return
and no pending claim, then relaunch/resume, leave and drain again.
After clean unmount and guest restart, check complete committed
battery/state correspondence, progress and unchanged unrelated save
and settings hashes; use a read-only filesystem check. Observe guest
memory availability and allocation/fault counters and own-process
memory; if headroom falls below a declared safe margin, stop normally
and report incomplete. Do not reserve host memory, induce OOM, freeze
the card, change swap/defaults or introduce a second save framework.

The matched integrated test needs the actual source-built SYSTEM,
frontend, core and native guest prerequisites, not the smaller
metadata/core-probe fixture. These inputs are not yet available for
this cloud check. No new guest run is claimed; ordinary success
would establish preservation under those loads, not the synchronous
low-memory fallback, OOM ordering, display timing or a zram decision.

## Tried and left out

- **Stopping seatd until a compositor needs it.** It holds 275 KiB, and the
  [baselines](../REGRESSION_BASELINES.md) record that starting it on demand
  costs launch time.
- **Replacing the waiting supervisor with a tiny process that starts it
  again.** It would free 1.3 MB but add a Bash start to every game launch.

- **Pulse server inside PipeWire alone.** About 0.6 MB. The
  [audio session](AUDIO_SESSION.md) does it together with replacing
  WirePlumber, which halves the total.
- **`MALLOC_ARENA_MAX=1`.** No change. Smaller malloc trim and mmap thresholds
  saved about 0.2 MB.
- **A smaller PipeWire quantum limit.** No change at idle.
- **Removing transparent huge pages.** It would drop the reserve too, but an
  emulator may ask for them. Two settings
  that only shrink the reserve were tried and [rejected](#proposed-for-bird-init).

## Proposed for bird-init

Owned by the supervisor work. Not changed here.

1. **Return the huge-page reserve: rejected on C.** 5632 / 28 instead of
   22528 / 10 for `min_free_kbytes` and `watermark_scale_factor` gives about
   28 MB more MemAvailable, but programs then stop to free memory more often.
   Crazy Taxi with the page cache full, 8 s of play, n=4 each, alternated:

   | Setting | Launch, s | Exit to menu, s | Stalls per run |
   | --- | ---: | ---: | ---: |
   | 22528 / 10 (kept) | 1.93–1.99 | 0.34 | 0, 0, 2, 4 |
   | 5632 / 28 | 1.94–1.97 | 0.33–0.36 | 7, 12, 24, 27 |

   The guest had suggested fewer stalls (18 and 26 against 56 and 49). Frame
   times were not measured. Latency comes before memory, so nothing changes.

   B agreed on v6.23-ic1f945a, five launches each of Crazy Taxi and Burnout
   Legends per setting. Launch times and frame rates matched, the longest
   gaps did too, and the trial made programs free memory themselves more
   often (median 2 against 0 in the movable zone). PSI is not available, and
   Burnout's scene was light.
2. **Bluetooth audio**: done in bird-init's table. [Bluetooth](BLUETOOTH.md)
   covers the rest, including the 36 MB Python agent that is gone.

## Next largest

1. **Sound**, 15.3 MB on C. Owned by [AUDIO_SESSION](AUDIO_SESSION.md).
2. **The menu supervisor.** [supervisor.sh](../kernel/rocknix/stock-root/supervisor.sh)
   is 833 lines of Bash that stay resident, 1343 KiB, to wait for one process
   and start the next. Proposed: a small static program, or part of
   bird-init, that owns the wait, launch, power and settings requests. It
   would keep about 0.1 MB and also save shell work on each launch and
   return. It touches launch latency and shutdown, so it belongs to the
   supervisor work and needs its own before and after timings on C.
3. **Slab.** Sysfs nodes follow the number of devices and modules. Ten
   consoles instead of 63 is the first step. The next is dropping drivers
   the board lacks, in [KERNEL_SPECIALIZATION](KERNEL_SPECIALIZATION.md).

## Needs C

One at a time, before and after, `bird-bench.py mem` 90 s after boot.

1. **Huge-page reserve: done, rejected** on C and B
   ([result](#proposed-for-bird-init)). At idle it gave 33 MB: `MemAvailable`
   1918332 to 1951860 KiB on C.
2. **Sound servers.** Next SYSTEM build. PSS of the three processes, time to
   the application contract and boot volume, speaker and headphone switching,
   volume keys, a game, then a USB sound device.
3. **Kernel accounting.** Next kernel build, with its matching modules. Full
   `bird-bench.py boot` and `mem`, a game launch and exit, standby (freezer),
   USB, Wi-Fi and Bluetooth.
4. **Menu wallpaper.** Next early archive. `Cached` or `Unevictable` in
   `/proc/meminfo` and the early launcher's PSS after a cold boot, before any
   game. Then open a list, go back, queue a game before storage is ready and
   check the footer backdrop.
5. **Small tables, ten consoles, no filter compiler.** Same kernel build as
   item 3. Expect MemTotal about 2.4 MB higher and no 2 MB `bpf_jit` row in
   `/proc/vmallocinfo`. Check USB and controller hotplug, SSH, Wi-Fi and a
   text console, and the time to the menu. The same build maps RAM in 2 MB
   blocks: expect another 4 MB, and compare one demanding game with
   `rodata=on` in the boot arguments.
6. **Bluetooth audio.** Pair a headset under bird-init and check that a sink
   appears.
