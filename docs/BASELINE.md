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
