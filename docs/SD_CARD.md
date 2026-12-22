# SD card latency

How reads reach the card, what was changed to make them faster, and what C
still has to confirm. **Installed on A, B and C since 2026-12-21.** Times come
from an emulated guest unless they say C.

SYSTEM is a zstd squashfs file on the exFAT data partition, mounted through
a loop device. A program start goes page fault, squashfs, loop, exFAT, card.

## What changed

| Change | Why |
| --- | --- |
| `SQUASHFS_FILE_DIRECT` instead of `FILE_CACHE` | With `FILE_CACHE` and one decompressor, every page fault on SYSTEM goes through one shared 128 KiB buffer, held during the card read. Programs starting together wait for each other. bird-init turned loop read-ahead off, so page faults take exactly this path. |
| `DECOMP_MULTI`, limited to two | One process can unpack while another reads or unpacks. Each decompressor keeps about 0.6 MB once used. The upstream limit of eight kept 1.2 MB more in the guest and was no faster. |
| Kyber and BFQ left out | Nothing selects them. The card keeps mq-deadline, which puts reads ahead of writes. |
| SYSTEM at zstd 19 instead of 15 | 188 KB (0.9%) fewer bytes for the boot and first game files, about 8 ms of bus time. Level 22 gives the same size. Costs build time only. |

The kernel options are in [kernel.sh](../tools/system/kernel.sh), the
compression level in [image.sh](../tools/system/image.sh).

## Guest results

Linux 7.0.11 with a minimal config, four emulated A53 cores, 21 December 2026.
The card is an NBD server that handles one command at a time: 23.8 MB/s, plus
0.15 ms for a sequential and 0.5 ms for any other command. The two command
costs are assumptions. Card read-ahead is 128 KiB. The image holds the
official 20260701 SYSTEM's files in our
[boot order](../tools/system/system-boot-order.txt). Two or four processes
fault in parts of the 181 boot files in a shuffled order (20 MB with the
game files once compressed), then one process does the same for the
first-game files. Milliseconds, median [range], n=8 orders, interleaved:

| | Boot files, two processes | Boot files, four | First-game files |
| --- | ---: | ---: | ---: |
| Before | 1316 [1126–1364] | 1274 [1223–1375] | 713 [681–749] |
| Direct, two decompressors | 1053 [958–1179] | 975 [941–1071] | 692 [622–741] |

The first game reads with one process, so it gains little.
Emulated CPU time is not A53 time, so expect the direction on C, not the
size. All 211 files read back with the right contents through `mmap` and
`read`, with four concurrent readers and 128 MB of RAM.

Tried on top of the new kernel with two processes, n=6. Rows were run in
separate groups, where the control read 1073 to 1133 and 690 to 702:

| Variant | Boot | First game | Decision |
| --- | ---: | ---: | --- |
| Read the first 20 MB of SYSTEM in order from the start | 1076 | 324 | Trial on C |
| Card read-ahead 256 KiB (control 1073, 702) | 1058 | 611 | Trial on C |
| Card read-ahead 16 KiB | 1044 | 728 | No: ranges overlap, and large files need read-ahead |
| Loop with direct I/O | 1174 | 781 | No. Saves about 19 MB of page cache, which is reclaimable |
| 64 KiB, 256 KiB blocks, or LZ4 (control 1088, 698) | 1062, 1140, 1153 | 672, 691, 713 | No: within the spread. LZ4 also makes SYSTEM 26% larger |

A 32 MiB file read in 4 or 64 KiB steps, as many cores load a game, took
about 1660 ms with 128 KiB read-ahead, 1540 with 256 and 1515 with 512 (n=2).
Reads of 1 MiB do not change.

## The bus is at its limit

The card runs in High Speed: 50 MHz, four bits, 25 MB/s in theory, 23.8 MB/s
[measured in the loader](../kernel/uboot-fast/README.md). Faster modes need
1.8 V signalling. The board tree has no switchable supply for it: `vcc-pf`
(the card's pins) is `cldo3`, the same 3.3 V rail that powers the card and
pin banks H and I. No driver or device tree option changes that. What is
left is reading fewer bytes, in longer runs, while something else happens.

## Needs C

1. **The new kernel.** `bird-bench.py boot` and a cold first game launch,
   before and after, n=5 alternated. Check idle PSS, `VmallocUsed` in
   `/proc/meminfo` (expect up to about 0.6 MB more) and that
   `/sys/block/mmcblk0/queue/scheduler` reads `[mq-deadline]`.
2. **Sequential prefetch: adopted, for the next build.** bird-init's
   `bird-readahead` reads the first 20 MB of SYSTEM at nice 19 and idle card
   priority after `bird-coldplug`. Only page cache, dropped when memory is short. C, Game Boy,
   request to sound in seconds, alternated after real restarts:

   | | Without | Idle priority | Normal priority |
   | --- | ---: | ---: | ---: |
   | Launch 9 s after start, n=3, n=5 for normal | 1.28 | 1.00 [0.99–1.01] | 1.05 [1.01–1.05] |
   | Launch as the read starts, n=5 | 1.16 [1.13–1.17] | 1.17 [1.13–1.19] | 1.13 [1.10–1.14] |
   | All caches dropped first, n=4, n=3 for normal | 1.34 [1.33–1.35] | | 0.99 [0.97–0.99] |

   Idle priority matters to everything else: 4 KiB random reads made while it
   runs take 0.59 ms median, p95 0.83, against 0.58 and 0.84 alone, and 11.8
   and 23.0 at normal priority (n=360 each). The read takes 0.67 s after a
   restart, 0.39 s at normal priority. Not measured in the boot itself, or
   before a large game.
3. **Card read-ahead: keep 128.** 256 in `/sys/block/mmcblk0/queue/read_ahead_kb`
   gave 1.33 s against 1.34 (n=4, caches dropped). Large ROMs not tried.
4. **Write-back limit: adopted, for the next build.** bird-init sets
   `vm.dirty_background_bytes=16777216` and `vm.dirty_bytes=67108864`. The
   kernel default let 180 to 280 MB wait. C, Game Boy launched right after
   400 MB was written to the card with `dd`, n=3 each, alternated:

   | | No copy | Default | Limit |
   | --- | ---: | ---: | ---: |
   | Request to sound, s | 1.31, 1.35, 1.38 | 1.36, 1.86, 8.10 | 1.31, 1.32, 1.36 |
   | `sync` after the game, s | 0.1 | 10.4, 11.0, 17.0 | 0.5, 0.7, 1.3 |
   | The write itself, s | | 4.7, 6.2, 15.7 | 21.3, 21.7, 24.4 |

   The copy waits for the card instead of finishing early, and a shutdown no
   longer waits behind it. Not measured with a copy over USB. Saves use
   `fsync` and do not depend on this.
5. **Host sleep: keep 50.** A 4 KiB read after a 250 ms pause takes 1.083 ms
   with `power/autosuspend_delay_ms` at 50 and 1.037 at -1 (n=40, alternated).
