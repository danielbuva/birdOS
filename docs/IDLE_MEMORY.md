# Idle memory

What the one main build holds at the menu, what was cut and what comes next.
Metric M1 in [DEV_PLAN](../DEV_PLAN.md#metrics). Latency comes first: a change
here must not cost any.

States: the audio and kernel changes below are **source, checked in QEMU
guests**. Nothing on this page is installed. No device numbers yet.

## Where it goes

C, 2 GiB, bird-init, 90 s after boot ([one sample](SUPERVISOR.md#installed-test-build-on-c)):
41.5 MB PSS in processes (including SSH and the collector), 22.2 MB slab.
WirePlumber is the largest process at about 7.4 MB.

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

## Tried and left out

- **Pulse server inside PipeWire.** Works in the guest and saves about another
  0.6 MB, but one crash would then take all sound down. Not worth it.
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

WirePlumber is a general session manager: a Lua runtime and dozens of scripts
for one speaker, one jack, HDMI, USB and Bluetooth. A small birdOS session
manager on PipeWire's API could free most of its 7.4 MB and 0.4 s of CPU at
boot. It must keep routing, volume memory, jack and hotplug behaviour, so it
is a project of its own.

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
5. **Bluetooth audio.** Pair a headset under bird-init and check that a sink
   appears.
