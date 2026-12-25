# Baseline: build 12

What later phases are compared with. Build 12 is v0.1.0-alpha.1-if50566a,
installed on A, B and C on 2026-12-22 with identical bytes. Unless a row says
otherwise the numbers are from **C**, 2 GB, on external power at 70%, menu idle
and volume 0. Repeat a row under the same conditions before calling a
difference real.

**Later builds are faster.** Build 15: [its times](BOOT_STAGES.md#what-build-15-brought). Build 18, started
from memory on A on 2026-12-24 against build 17, medians of ten starts, Linux time (measured): usable menu
128 ms against 130, storage ready 353 against 427, applications ready 490 against 620. These are trial
starts. Installed on A, one ordinary start: 131, 343 and 470 ms (n=1).

**Build 20, installed on all three** (2026-12-25, warm restarts, medians, Linux time, measured):

| Unit | Usable menu | Storage ready | Applications ready | Build before |
| --- | ---: | ---: | ---: | --- |
| A, n=5 | 93 ms | 303 | 360 | 18: 131, 343, 470, n=1 |
| B, n=5 | 93 ms | 314 | 370 | 18: 130, 307, 410, n=2 |
| C, n=5 | 93 ms | 294 | 390 | 17: 139, 442, 815, n=2 (applications 620 and 1010) |

With all themes and apps, n=3: 91, 304, 370 on A, 93, 315, 370 on B and 92, 295, 380 on C.

| Area | What | Build 12 | Before |
| --- | --- | ---: | ---: |
| Start | ARM counter to usable menu, warm restarts | 1056 ms (1024–1081), n=6 | 1071 (1036–1087), build 10 |
| | Kernel time to usable menu | 141 ms (140–144), n=8 | 140 |
| | Kernel time to storage ready | 555 ms (551–559), n=8 | about 555 |
| | Applications ready, counter time | 2478 ms (2423–2843), n=6 | |
| | Applications ready, kernel time (derived: counter offset removed) | about 1564 ms | 1750 build 11, 1560 build 10 |
| | Saved volume set, kernel time | 1540 ms (1530–1960), n=6 | |
| Restart | Restart command to the next kernel start: shutdown, reset, loader | 2.31 s (2.21–2.32), n=8 | 2.32 build 10 |
| Menu | Press to the changed row in screen memory | 3.3 ms (2.2–3.6), n=23 | 3.2 build 10 |
| Game start | Menu hand-over to running sound, Game Boy, warm | 0.10 s (0.10–0.11), n=5 | 0.10–0.11 build 10 |
| | Same, a game chosen as soon as applications are ready after a restart | 1.4 to 1.8 s, n=3 | not measured |
| Return | Exit helper to menu, Game Boy | 111 ms (max 137), n=6 | 123 (max 136), n=6, build 10 |
| Memory | All processes at the menu, PSS, including the SSH probe itself | 33.2 MB, n=1 | 40.0 MB, n=1, build 10 |
| | The one sound process | 8.5 MB | 15.6 MB for the three in build 10 |
| | MemAvailable of 2,045,660 KiB | 1,925,260 KiB, n=1 | 1,910,688, n=1, build 10 |
| Storage | Card read, 128 MB in 1 MB blocks | 23.8 MB/s, n=3 | 23.8 |
| | SYSTEM | 302.6 MB | 302.6 |
| Update | Tools > Update, A pressed to running the new build | 62 s, n=1 | 61 |

The memory rows are single readings. Build 12's was taken soon after a restart
and build 10's after several games, so part of that difference is the moment.

Applications ready on the other units: 1.61 s on B and 1.65 s on A (kernel time,
n=1 each, their first start on this build).

Power modes on C: saver holds 1008 MHz and performance holds the GPU, both
seen 5 s into a game and not yet at 1 s. Game start is 0.09 s in 7 of 8
launches in performance and in 5 of 8 in balanced, which also had one of 0.29 s.

How: `bird-bench.py boot -n 6 --clock`, `bird-nav-latency.py`,
`bird-return-latency.py --auto-exit 7`, `bird-bench.py mem`, and for the start of
a game the first RUNNING state of the speaker's PCM, sampled every 5 to 10 ms.

Still missing: G1 to G7 in play ([table](GAMING_STACK.md)), a cold start from the
power key, shutdown to off, and battery use. HDMI needs a TV and Wi-Fi a
network.

## Build 19, from memory on A (not installed)

2026-12-24. Build 19's test files (unsigned, `acc80a67` + `4bf8c897`) beside build 18 on A, started from memory
with the loader's watchdog, 18 selected throughout. Battery 70 % on external power, 40 to 44 °C, menu idle, Wi-Fi not
joined. Eight counted starts an arm after one dropped, every one jumped to from 18 at rest. Times are Linux uptime:
the loader is not in them. "18" is build 18 started the same way.

| Arm | Menu usable | Storage ready | Applications ready |
|---|---:|---:|---:|
| 18 | 130 (127 to 131) | 355 (350 to 358) | 490 (480 to 500) |
| 19, pack | 99.5 (97 to 104) | 311 (307 to 344) | 420 (410 to 450) |
| 19, two lines (`TWO_LINES=1`) | 100 (97 to 101) | 312 (307 to 317) | 420 (410 to 430) |
| 19, folder lists (`early_tables=1`) | 100 (98 to 101) | 317.5 (314 to 384) | 420 (410 to 500) |
| 19, both | 100 (98 to 102) | 319 (316 to 327) | 420 (420 to 430) |
| 19, pack, `driver_async_probe=` a list of twelve | 92.5 (91 to 97) | 306 (304 to 312) | 410 (410 to 420) |
| 19, pack, `swiotlb=512` | 99.5 (95 to 102) | 314 (307 to 339) | 420 (410 to 440) |
| 19, pack, both words | 92 (91 to 102) | 307.5 (304 to 311) | 410 (400 to 420) |
| 19, pack, `early_warm=2` | 98 (97 to 102) | 316 | 380 (370 to 390) |
| 19, pack, the list and `early_warm=2`, as in build 20 | 92 (90 to 94) | 312 (307 to 338) | 375 (370 to 400) |

With three card reads fewer in the kernel, for the build after 20: 92 / 240 / **300** ([both arms](SD_CARD.md#all-three-together-on-a)).

- The list: `sun50i-h616-pinctrl,sun6i-dma,armv8-pmu,sunxi-wdt,sun8i-ce,axp20x-adc,sun8i-thermal,sunxi-mmc,panel-mipi,spi_gpio,sun50i-de2-bus,sunxi-de2-clks`.
  Devices, nodes and dmesg errors and warnings were those of a start without it. `sunxi-wdt` could not be tried: the
  trial's device tree turns that driver off. Leave it out of a build's list.
- Two lines save nothing at the hand-over: the data partition is done at about the same time either way, and the
  release line's wait for the images grows from 23 to 94 ms. That both lines read the card at once is the likely
  cause, not traced.
- The two gains do not add up: with `early_warm=2` the list helps the menu, not applications. The menu's shell takes
  over at 550 ms with both, 560 with `early_warm=2` alone, 595 in plain 19 (medians of 8).
- Build 19 with the sound repair `def5078e` as its only kernel change: sound streams that stopped and started again,
  five minutes a game, went from 4, 3 and 3 to none (Majora's Mask, Paper Mario, Banjo-Kazooie).
- One ordinary restart out of 19 was clean.

Median start of each step, ms of uptime:

| Step (starts at, ms) | 18 | pack | two | lists | both |
|---|---:|---:|---:|---:|---:|
| menu drawn and taking input | 130 | 100 | 100 | 100 | 100 |
| check_disks | 140 | 110 | 111 | 111 | 111 |
| mount_flash | 182 | 156 | 156 | 156 | 156 |
| release_loader | 185 | 159 | 159 | 159 | 159 |
| inventory | 195 | 170 | 171 | 170 | 171 |
| wait_images | 283 | 221 | 216 | 219 | 221 |
| storage_image | 301 | 258 | 256 | 258 | 256 |
| bind | 284 | 244 | 310 | 253 | 318 |
| release_loader_done | 288 | 247 | 312 | 256 | 320 |
| mount_sysroot | 290 | 247 | 312 | 256 | 320 |
| mount_storage | 300 | 257 | 312 | 258 | 320 |
| storage_namespace | 329 | 286 | 284 | 292 | 290 |
| storage_done | 354 | 311 | 309 | 318 | 317 |
| storage ready in menu | 355 | 311 | 312 | 318 | 319 |
| prepare_sysroot | 355 | 312 | 313 | 319 | 321 |
| switch-root | 400 | 339 | 342 | 336 | 337 |
| bird-mounts start | 404 | 345 | 347 | 342 | 342 |
| bird-warm start | 405 | 345 | 347 | 342 | 342 |
| bird-mounts exit | 468 | 403 | 407 | 401 | 401 |
| bird-warm exit | 481 | 419 | 415 | 417 | 422 |
| applications ready | 490 | 420 | 420 | 420 | 420 |
| menu adopted by the supervisor | 690 | 595 | 590 | 590 | 585 |
| bird-readahead start | 1513 | 533 | 539 | 531 | 529 |
| bird-coldplug start | 626 | 1790 | 1803 | 1784 | 1783 |
| Wi-Fi firmware loaded | 1353 | 2114 | 2118 | 2116 | 2089 |
| bird-coldplug exit | 1513 | 2238 | 2234 | 2214 | 2217 |
| bird-readahead exit | 2020 | 1789 | 1802 | 1783 | 1782 |

Services, start to exit, medians of eight:

| Service or line | 18 (control) | 19 pack |
|---|---:|---:|
| bird-mounts | 404 to 468 | 345 to 403 |
| bird-warm | 405 to 481 | 345 to 419 |
| bird-dev | 405 to 419 | 345 to 360 |
| PID 1 main entry | 406 | 346 |
| seatd | 405 | 346 |
| rocknix-automount | 406 to 422 | 346 to 362 |
| input | 420 | 361 |
| powerstate | 422 | 363 |
| essway | 423 | 363 |
| rocknix-autostart | 469 to 620 | 363 to 533 |
| supervisor.sh: first log line | 640 | 520 |
| bird-readahead | 1513 to 2020 | 533 to 1789 |
| supervisor.sh: accepted first frame | 680 | 585 |
| supervisor.sh: adopted menu | 690 | 595 |
| bird-last-game | - | 1790 to 2754 |
| bird-coldplug | 626 to 1513 | 1790 to 2238 |

`bird-ready start` (363 to 420 ms in the pack arm) is nearly all reading and checking files: its own steps end at
372.5 (storage), 418 (files), 419 (GPU, speed, controls, volume), n=4. `supervisor.sh` starts at 363 and writes its
first line at 520; nothing in the logs says what it does between.

**Unpacking a kernel beside the card** ([unpack-race](../tools/a53/unpack-race.c), build 18 running at the menu,
8 runs a line, two repeats, 23.8 MB/s): zstd on one core ends 5.6 to 5.9 ms after the last byte, two Brotli halves
on two cores 12.4 to 12.7, and Brotli, with less to read, ends 11.8 ms sooner in all (227.7 against 239.5). In
memory: zstd 222, Brotli on one core 368, on two 207. A fixed 1416 MHz changed nothing.

**AXP717 on A** (`tools/bench/pmic-read.c`, reads only): `20`=04, `21`=02, `22`=16, `24`=06 (PWROK checked for
128 ms), `25`=80, `26`=14 (128 ms to start, 6 s to cut power), `27`=04, `2B` to `2E`=00 (every DCDC, ALDO, BLDO and
CLDO in turn 0), `2F`=00 (no fast switch-on or wake).

## Program starts

The "before" for the [first cuts](COMPONENTS.md#first-cuts), taken with
[start-cost](../tools/a53/README.md#start-cost-isolated-lab-only) on C on
2026-12-22: build 12, menu idle, governor `ondemand`, 41-43 °C, all four cores
online. Three lines each, 30 starts a line (RetroArch 10). Medians of the line
medians, and the range from the fastest start to the slowest line's 90th
percentile.

| Command | Files mapped | Request to exit | Core time | Page faults |
| --- | ---: | ---: | ---: | ---: |
| `true` | 6 | 8.8 ms (7.5-10.4) | 8.5 ms | 212 |
| `bash -c :` | 6 | 7.0 ms (6.2-8.5) | 6.7 ms | 117 |
| `kmod --version` | 7 | 8.7 ms (7.2-9.7) | 8.3 ms | 205 |
| `retroarch --version` | 35 | 24.6 ms (23.9-27.2) | 24.1 ms | 506 |

The first RetroArch start, read from the card, took 244 ms with 56 major faults
(n=1). `sha256sum` of a 64 MiB file of zeros in `/tmp` took 187 ms in runs 2 to
4 (184 in the first). C holds no pack, so use the same made-up file afterwards.

RetroArch maps 35 files on the unit, itself and the loader included, and the
loader's own list agrees. The 66 libraries in the first-cuts table were counted
on a host against Ubuntu's libraries. Compare the cut build with 35.

## Panels

All three units report MIPI Display ID 305201 (NV3052C) in the kernel log. Pin
PE6, which may tell the revised panel apart, is switched off (function 7) on
A and C. Its data bit reads 0 there, which says nothing for a disabled pin, and
reading it properly needs a register write.

## Fixed hardware that start-up still checks

dani's rule of 2026-12-22: hardware that is the same on every RG34XX-SP is
hardcoded and never checked at start. What varies (panel revision, RAM size and
type) is found once at setup and stored on the card. RAM training stays live in
the loader. Things a person plugs in stay event-driven.

Costs are from C on build 12. The autostart steps are timed with a 10 ms clock,
range of 3 restarts. None of them delays the menu: they delay the moment a game
can start.

| Where | What it does | Cost | Proposal |
| --- | --- | ---: | --- |
| `bird-autostart` fixed-platform | Writes known profile files, then compares them | 40–50 ms | Put the files in SYSTEM |
| ui-selection, controller, logging | Fixed service name, pad profile, a log link | 40–60 ms together | Same |
| setup | Checks system.cfg, its order and two links | 119–129 ms | Not hardware, but the largest step. Check only when the file changed |
| gpu-overclock | Reads one setting, tests for the GPU nodes, writes one limit | 40–60 ms | One native write, no test |
| perfmode, cpu-governor | Tests and writes CPU policy nodes | 70–80 ms together | Same |
| rumble, turbo-mode | One setting and one write each | 50–60 ms together | Same |
| fixed-sway, application-ready | Compare files that only these scripts write | about 80 ms together | Same as fixed-platform |
| `bird-early.sh` joypad | Tested for the built-in pad driver, else loaded a module | Inside the 3.3 ms from PID 1 to the launcher | Done in source: no test, no module |
| `bird-early.sh` backlight | Polled up to 500 times for the backlight node | Same 3.3 ms | Done in source: two writes. The driver is built in and bound before `/init` |
| `bird-dev restore` | Compares 21 built-in device records with sysfs, then writes them | 8 ms, of which the compare is 0.5–0.7 ms (n=5) and the writing 1.6–1.9 ms | Keep: device numbers follow driver order, which a kernel build can change |
| `bird-coldplug` | Replays about 630 devices, subsystems and drivers through udev, after applications are ready | 675 ms in the background | Done in source: only the eleven kinds that load a module or have a reader, 101 devices. On an idle C with build 13, repeated: 460–490 ms for everything became 147–157 ms (n=6 pairs), with the same modules loaded |
| Codec power-up | The chip needs it | 270 ms, beside everything else | Keep |
| Wait for the card | The card is removable | 3–12 ms | Keep |
| File check of BIRD | Not hardware: a full FAT check at every start | 123 ms before storage | Look at separately |
| Release check | Not hardware: hashes of the boot files | 83 ms before storage | Keep, it is the verification |

The autostart rows add up to about 0.5 s of the 1.56 s. Most of that was
starting shells and reading small files, not hardware access. One program,
[bird-ready](../tools/system/bird-ready.c), now replaces the group. It compares
what the scripts would write, sets the fixed controls without looking for them
and publishes the same two contracts. At the first difference it runs the
scripts from the start, so repairs and rare settings behave as before.

Isolated on C (build 12, idle menu, private `/run/bird`, USB step left out,
n=6 alternating pairs): scripts 172-177 ms prepare and 327-330 ms finish,
bird-ready 11-12 ms and 12-13 ms. It is in source, not in build 13 and not
installed. How much sooner a game can start after power-on still has to be
measured on an installed build, where other start-up work runs beside it.
