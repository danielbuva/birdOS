# "Couldn't bind all pipelines components" on A (scratch, not for main)

Snapshot while the K/R starts were still running. Times are ms of Linux uptime. `all-starts.tsv`: every start of A
with a full dmesg on the Mac (side = driver_async_probe on the command line, or the K/R kernels, which have it built in).
`dmesg-K-2.txt` and `dmesg-opt12-3.txt` have the line; K-1, R-1 and opt12-1 are ordinary starts of the same arms.
MAC addresses and file system UUIDs are replaced.

| starts | with the line | fb0 median (range) | menu usable median (range) | fb0 or menu over 15 ms late |
|---|---:|---|---|---:|
| side by side, 71 | 2 | 80 (78-93) | 92 (89-102) | 0 |
| one by one, all kernels and builds, 480 | 0 | 117 (85-146) | 128 (95-137) | not comparable across builds |
| one by one, build 19 itself, 83 | 0 | 89 (85-91) | 100 (95-104) | 0 |

In both starts with the line: line at 76.5 and 77.1 ms, first mixer bound at 86.2 and 90.1, fb0 at 88.5 and 92.7,
menu at 98 and 102. No start with a full dmesg lacks fb0. No hdmi line appears in any start.
