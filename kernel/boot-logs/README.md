# Boot logs

- `dmesg-C.txt`: the first 3 s of C's boot on 2026-12-22, installed build 13 (v0.1.0-alpha.1-ie59d38d), kernel 7.0.11. MAC addresses and the storage volume's UUID redacted. Its numbers are [below](#build-13-on-c-stage-by-stage).
- `initcall-report-20261212-prescan.md`: the newest `bird-initcall-profile.py` report (2026-12-12, release v6.23-20261212-140518, an older kernel build and loader than C has now, with `initcall_debug`).
- `idle-C.txt`: C idle at the menu (up 57 min, no game), 2026-12-21: meminfo, slabinfo, vmallocinfo, modules, then Pss per process.
- What bird-init starts and when, for builds 13 and 15, is a table in [BOOT_STAGES](../../docs/BOOT_STAGES.md#what-build-15-brought).

## Build 13 on C, stage by stage

Measured on 2026-12-22 on the installed build: v0.1.0-alpha.1-ie59d38d, loader
`fe50103b`, plain restarts over USB, battery 70% on external power. Command:
`bird-bench.py boot --clock`, six restarts in one run and six more that also
saved the kernel log. Values are the median and the full range in ms.

### Loader (n = 12)

| Stage | Median | Range | What it covers |
| --- | ---: | ---: | --- |
| counter_to_init_f | 451.0 | 425.3–475.2 | Everything before U-Boot proper: boot ROM, first stage, memory training, BL31, loading U-Boot |
| init_f | 23.7 | 23.6–23.7 | U-Boot's first setup |
| relocation | 9.4 | 9.4–9.4 | |
| init_r | 14.9 | 14.9–14.9 | U-Boot's drivers |
| selector | 18.0 | 18.0–18.0 | Reaching and reading extlinux.conf |
| kernel | 338.9 | 338.9–338.9 | Read, unpacked while it streams in |
| initramfs | 34.4 | 34.4–34.4 | |
| dtb | 3.0 | 3.0–3.0 | |
| dispatch | 0.0 | 0.0–0.0 | |
| booti_decode | 0.0 | 0.0–0.0 | Already unpacked during the read |
| kernel placed | 0.7 | 0.7–0.7 | |
| device tree fix-ups | 4.4 | 4.4–4.4 | |
| tail to Linux's clock | 26.7 | 26.2–28.4 | Last U-Boot mark to Linux time 0 |
| **Counter to Linux time 0** | **925.3** | 899.5–951.1 | |

Nearly all of the variation is in the first row. Where the counter starts
relative to power-on or reset is not verified, so any time before it is missing.

### Linux, from its own time 0

| Mark | Median | Range | n |
| --- | ---: | ---: | ---: |
| Early archive starts unpacking | 60.0 | 59.9–60.4 | 6 |
| Early archive memory freed | 89.5 | 88.9–90.1 | 6 |
| Card controller ready | 97.4 | 97.0–100.2 | 6 |
| `/init` starts | 135.6 | 133.4–138.6 | 6 |
| Launcher starts | 138.0 | 136.0–142.0 | 12 |
| Input ready | 138.5 | 137.0–143.0 | 12 |
| **Usable menu** | **140.0** | 139.0–144.0 | 12 |
| `mmc0` detected | 154.9 | 147.4–157.5 | 6 |
| Partitions known | 157.4 | 150.7–160.1 | 6 |
| FAT check starts | 160.6 | 160.1–163.2 | 6 |
| FAT check ends | 282.7 | 282.0–285.2 | 6 |
| Release check starts | 287.0 | 286.2–289.4 | 6 |
| Release file sizes start | 330.4 | 328.8–332.7 | 6 |
| Release hashes start | 339.2 | 337.4–341.6 | 6 |
| Release hashes end | 421.6 | 419.8–424.1 | 6 |
| Release check ends | 426.4 | 424.4–428.7 | 6 |
| SYSTEM mount starts | 427.7 | 425.8–430.0 | 6 |
| Storage volume mount starts | 447.3 | 445.4–449.8 | 6 |
| **Storage ready** | **549.5** | 544.0–557.0 | 12 |
| Early steps done | 557.1 | 555.8–563.4 | 6 |
| **Applications ready** | **1535** | 1510–1560 | 12 |

From the counter's start: usable menu 1066.8 (1040.5–1091.1), storage ready
1476.3 (1449.5–1498.5), applications ready 2473.3 (2409.5–2491.5).

The menu is usable before the card is even detected. The FAT check (122 ms) and
the release check (139 ms) delay storage and applications, not the menu.

### Sizes on BIRD

| File | Bytes |
| --- | ---: |
| Kernel, LZ4 as stored | 8,091,329 |
| Kernel Image, uncompressed | 15,368,200 |
| Early archive, as stored | 815,510 |
| Early archive, unpacked: two gzip parts of 693,248 and 999,424 | 1,692,672 |
| Device tree | 49,524 |
| extlinux.conf | 388 |
