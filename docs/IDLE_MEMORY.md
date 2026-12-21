# Idle memory

What the one main build holds at the menu, what was cut and what comes next.
Metric M1 in [DEV_PLAN](../DEV_PLAN.md#metrics). Latency comes first: a change
here must not cost any.

States: the audio and kernel changes below are **source, checked in QEMU
guests**. Nothing on this page is installed. No device numbers yet.

## Where it goes

C, 2 GiB, installed bird-init build before these cuts, idle at the menu,
[one capture](../kernel/boot-logs/idle-C.txt):

| Holder | KiB | Note |
| --- | ---: | --- |
| Records for RAM pages | 32768 | 64 bytes for each 4 KiB page. Fixed by Linux |
| Slab | 23324 | 5244 of it reclaimable. Largest: sysfs nodes 2248, 8 KiB blocks 1728 |
| Sound: WirePlumber, PipeWire, Pulse server | 15304 | [One audio process](AUDIO_SESSION.md) takes this over |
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
| 5632 / 28 (proposed) | 5.6 MB | 11.3 MB | 17.0 MB | 1983220 KiB |
| 5632 / 10 | 5.6 MB | 7.7 MB | 9.7 MB | 1990580 KiB |

## Changed in source

**Sound servers** ([audio.sh](../tools/system/audio.sh)). PipeWire no longer
loads five modules nothing uses (portal, JACK detection, X11 bell, profiler,
device factory). PipeWire, pipewire-pulse and the main WirePlumber no longer
look for a bus that is not there at boot. Three modules and `libspa-dbus` are
no longer read from the card at boot.

QEMU guest, base kernel, Ubuntu's PipeWire 1.2.7 and WirePlumber 0.5.8 (the
SYSTEM has 1.2.8 and 0.5.5), a dummy sound card whose mixer did not open, so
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

dani chose this on 2026-12-21. [rodata-blocks.patch](../tools/system/rodata-blocks.patch)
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

`rodata=on` on the kernel command line restores the 4 KiB map for a test.
Play time was not measured with it.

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
  emulator may ask for them. The two settings below do it without that risk.

## Proposed for bird-init

Owned by the supervisor work. Not changed here.

1. **Return the huge-page reserve.** Add two rows to `sysctls[]` in
   [bird-init.h](../tools/system/bird-init.h):

   ```c
   { "/proc/sys/vm/watermark_scale_factor", "28" },
   { "/proc/sys/vm/min_free_kbytes", "5632" },
   ```

   About 12 MB more MemAvailable. The gap between waking background reclaim
   and stalling a program stays 5.6 MB, so a burst of allocations keeps the
   same head start. In a guest with a full page cache, 120 bursts of 4 and
   16 MB beside steady file reads stalled for reclaim this often:

   | Setting | Stalls per run | 4 MB burst, median ms | 16 MB burst, median ms |
   | --- | ---: | ---: | ---: |
   | 22528 / 10 (today) | 56, 49 | 6.4, 6.8 | 24.8, 24.4 |
   | 5632 / 28 (proposed) | 18, 26 | 6.1, 6.5 | 24.3, 24.7 |
   | 5632 / 10 | 64 | 6.2 | 24.7 |

   A factor of 10 frees 7 MB more but stalls the most, so it is not proposed.
2. **Bluetooth audio looks broken under bird-init** (from source, not tried).
   [audio.sh](../tools/system/audio.sh) turns Bluetooth off in the main
   WirePlumber instance and gives it a second one, `wireplumber@bluetooth`.
   systemd started that one with `bluetoothd`. bird-init's table has no such
   service; `bird-audio-bus` restarts the main instance, which ignores BlueZ.
   Replace `bird-audio-bus` with an on-demand service after `bluetooth` that
   runs `/usr/bin/wireplumber -p bluetooth`, stopped with it. The main
   instance then keeps playing when Bluetooth is switched on.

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

1. **Huge-page reserve.** No build needed. Record `/proc/zoneinfo` and
   `MemAvailable`, write the two values above, record again. Then play a
   large PSP or Dreamcast game from a full page cache with each setting and
   compare `allocstall_*`, `pgscan_direct` and `pgsteal_kswapd` in
   `/proc/vmstat` and frame drops. Keep it only if direct reclaim does not
   rise.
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
