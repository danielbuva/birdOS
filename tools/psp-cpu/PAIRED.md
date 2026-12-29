# Paired measurements without source probes

The [27-switch build at `f40c4cd67`](CURRENT.md) used fewer ARM64
instructions on all 16 GLES inputs than its matched control.
For pictures 2–16, mean host CPU time fell on eight inputs
and the worst sample fell on eight. The largest later GLES
CPU sample increased. These computer measurements cannot
establish a Cortex-A53 speedup.

## How to read the comparisons

Use the [window procedure](WINDOWS.md#reproduction) with
`--repeat 4` and [external audits](WINDOWS.md#checking-the-timing-builds).
Use `--egl --layout --vertices` on both timing builds. Omit the
source probes, byte capture and diagnostic options. Select the
indicated performance patches only on the candidate.

* Unless otherwise indicated, arrows show **off → on**. A pair
  is one input ELF on one renderer with two builds. All use the
  same settings, including `SkipGPUReadbackMode=1`. A separate
  counting pass for each build gives the instruction mean and
  highest single-picture count.
* Time A and B in the order **A B B A A B B A** for the first
  set. No lab builds or other benchmark runs were active at
  the same time. CPU and wall columns show **mean / slowest in ms**.
  Parentheses give the picture number. For each build the first row for an input
  has four clock samples. The later row has 60. None are dropped
  as outliers. Translation can also occur after the first picture.
* CPU covers the thread making the display calls. Wall time
  includes waits. Softpipe's render thread is outside the CPU
  and instruction counts. Its waits can dominate wall time.
  With the software renderer, tile work can move between the
  emulation thread and workers.
* Each pair has ten CSVs. Check the saved hashes against
  `window.json`, both executable and plugin hashes, the ELF and
  config, and the two independent audit records. Recheck the 16
  boundary intervals in every file with `window.py report`.
  Counting and clock runs use separate processes. QEMU translates
  ARM64 for the host and the host is shared. The workloads have
  different purposes and no weights based on handheld usage.

## Repeating the control

Use the same executable for A and B. Direct, draws and sprites
use GLES. The two call layouts use software rendering. On
pictures 2–16 all five mean CPU times fell but four worst
samples increased. On Direct the mean instruction count
differed by just **two**. The maximum CPU sample went from
95.77 to 73.45 ms. Wide varied by over 400,000 instructions
per later picture with the same software-rendering executable.

<details>
<summary>The five unchanged pairs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| Direct | 1 | 5,445,180 → 5,445,149 | 118.78 / 184.32 → 95.86 / 107.09 | 124.38 / 193.61 → 98.92 / 110.90 |
| wide | 1 | 48,970,300 → 49,134,741 | 376.14 / 420.37 → 366.91 / 383.46 | 381.80 / 425.19 → 372.99 / 392.01 |
| spread | 1 | 99,087,868 → 99,005,559 | 562.08 / 605.93 → 551.88 / 580.25 | 569.37 / 617.05 → 557.40 / 586.37 |
| draws | 1 | 5,666,899 → 5,666,899 | 63.77 / 71.23 → 68.21 / 81.74 | 66.88 / 76.09 → 71.26 / 86.27 |
| sprites | 1 | 5,814,784 → 5,814,759 | 72.07 / 83.12 → 74.08 / 79.40 | 76.19 / 88.22 → 76.97 / 83.00 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Direct | 2–16 | 2,040,700 → 2,040,702 | 3,036,082 (#2) → 3,036,021 (#2) | 32.05 / 95.77 (#2) → 30.96 / 73.45 (#6) | 1,183.55 / 1,913.43 (#13) → 1,112.28 / 1,687.01 (#13) |
| wide | 2–16 | 971,376 → 1,376,457 | 1,042,125 (#7) → 1,658,589 (#7) | 3.95 / 9.98 (#2) → 3.70 / 11.62 (#2) | 4.63 / 12.82 (#2) → 3.90 / 13.18 (#2) |
| spread | 2–16 | 20,579,145 → 20,140,378 | 97,611,374 (#4) → 97,752,035 (#4) | 167.09 / 656.81 (#4) → 159.47 / 656.84 (#2) | 168.83 / 658.99 (#4) → 160.92 / 662.24 (#3) |
| draws | 2–16 | 3,389,146 → 3,389,150 | 6,142,232 (#12) → 6,142,371 (#12) | 8.44 / 23.74 (#5) → 8.41 / 24.88 (#10) | 679.78 / 3,567.91 (#2) → 692.93 / 3,581.98 (#2) |
| sprites | 2–16 | 3,304,623 → 3,304,598 | 5,975,807 (#12) → 5,976,009 (#12) | 9.62 / 30.20 (#2) → 9.59 / 38.57 (#2) | 3,333.19 / 7,211.19 (#13) → 3,264.76 / 5,567.60 (#13) |

</details>

## All 27 switches

The two builds use the [current provider](CURRENT.md#reproduce-the-builds).
These 36 pairs and the five controls above cover 1,312 counted
and 5,248 timed picture intervals. Each pair of counts shows
the number of inputs with a lower mean and the number with a
lower peak. The last column gives the highest single sample
among all the inputs in each row.

### Slowest host CPU samples

| Renderer | Pictures | Inputs | Lower instructions mean / peak | Lower CPU mean / peak | Slowest CPU ms |
|---|---|---:|---:|---:|---|
| GLES | 1 | 16 | 16 / 16 | 8 / 7 | Textures #1 (212.35) → Calls #1 (219.48) |
| GLES | 2–16 | 16 | 16 / 16 | 8 / 8 | Queued #15 (208.47) → Packed #12 (381.27) |
| Software | 1 | 20 | 14 / 14 | 7 / 9 | Late #1 (847.15) → Spread #1 (807.88) |
| Software | 2–16 | 20 | 12 / 12 | 6 / 9 | Late #2 (925.70) → Spread #3 (893.04) |

On Direct, the later GLES mean fell from 2,040,702 to 1,746,275
instructions, about 14.4%. Host CPU rose from 33.92 to 38.58 ms
on average and from 65.94 to 102.79 ms at the peak. On Packed,
instructions fell from 3,859,004 to 3,580,706 on average. Its
worst CPU sample rose from 149.35 to 381.27 ms on picture 12.
Keep driver waits and stores to mapped memory separate when
checking this on hardware.

<details>
<summary>GLES, all 16 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,951,740 → 3,859,447 | 95.65 / 117.10 → 69.63 / 74.98 | 101.03 / 129.29 → 73.92 / 83.24 |
| vector | 1 | 6,441,085 → 6,354,181 | 104.52 / 163.18 → 84.15 / 104.32 | 106.18 / 163.91 → 87.14 / 108.17 |
| SDK skin | 1 | 6,466,071 → 6,351,121 | 123.55 / 139.60 → 100.87 / 110.83 | 125.31 / 143.13 → 102.78 / 113.18 |
| draws | 1 | 5,666,899 → 5,530,413 | 70.54 / 90.72 → 69.65 / 86.39 | 73.57 / 92.82 → 76.04 / 100.87 |
| textures | 1 | 14,214,388 → 13,950,073 | 136.66 / 212.35 → 94.40 / 110.42 | 144.84 / 230.38 → 97.51 / 115.43 |
| sas | 1 | 4,614,122 → 4,555,775 | 69.78 / 82.74 → 75.40 / 90.76 | 72.33 / 87.63 → 78.65 / 95.70 |
| calls | 1 | 14,381,350 → 14,276,265 | 169.22 / 210.24 → 168.67 / 219.48 | 173.06 / 215.88 → 171.58 / 222.14 |
| geometry | 1 | 4,937,320 → 4,710,588 | 108.26 / 159.66 → 84.79 / 90.72 | 111.31 / 161.47 → 87.93 / 94.28 |
| vag | 1 | 4,878,621 → 4,820,266 | 66.91 / 71.14 → 72.34 / 91.23 | 69.03 / 71.97 → 75.47 / 94.60 |
| atrac | 1 | 3,451,366 → 3,391,555 | 81.61 / 114.67 → 84.72 / 119.87 | 87.94 / 132.18 → 91.38 / 135.18 |
| Direct | 1 | 5,445,136 → 5,111,852 | 99.34 / 121.24 → 155.46 / 219.23 | 103.02 / 124.24 → 156.59 / 219.78 |
| Queued | 1 | 5,598,011 → 5,281,296 | 105.03 / 134.52 → 125.11 / 168.50 | 108.88 / 142.18 → 127.94 / 171.17 |
| Packed | 1 | 7,823,016 → 7,511,839 | 150.25 / 171.77 → 152.92 / 211.39 | 155.45 / 177.55 → 155.42 / 211.79 |
| Transfer | 1 | 10,839,656 → 10,763,102 | 81.60 / 92.10 → 71.92 / 77.41 | 85.81 / 93.97 → 77.45 / 82.82 |
| sprites | 1 | 5,814,784 → 5,325,022 | 79.04 / 90.10 → 84.74 / 108.01 | 87.77 / 113.89 → 90.07 / 115.85 |
| limits | 1 | 3,227,964 → 3,169,878 | 78.87 / 97.32 → 92.18 / 120.65 | 82.82 / 101.33 → 94.71 / 125.20 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 1,394,439 → 1,353,051 | 2,472,746 (#2) → 2,376,506 (#2) | 3.84 / 31.43 (#3) → 4.30 / 36.19 (#3) | 679.71 / 5,048.24 (#2) → 623.27 / 4,555.15 (#2) |
| vector | 2–16 | 3,558,958 → 3,525,748 | 6,378,530 (#12) → 6,326,241 (#12) | 9.11 / 23.24 (#2) → 9.66 / 25.66 (#12) | 639.27 / 4,733.51 (#2) → 668.76 / 5,390.26 (#3) |
| SDK skin | 2–16 | 1,667,606 → 1,604,463 | 2,716,442 (#2) → 2,596,106 (#2) | 19.36 / 50.93 (#2) → 21.09 / 47.97 (#12) | 764.90 / 1,874.21 (#2) → 749.80 / 1,244.99 (#2) |
| draws | 2–16 | 3,389,128 → 3,301,820 | 6,142,371 (#12) → 5,987,210 (#12) | 13.13 / 38.25 (#12) → 9.29 / 28.47 (#2) | 793.74 / 4,067.56 (#2) → 739.22 / 3,888.83 (#2) |
| textures | 2–16 | 12,534,194 → 11,760,086 | 13,342,261 (#16) → 12,285,361 (#2) | 30.79 / 67.02 (#2) → 30.36 / 91.42 (#2) | 803.67 / 1,395.40 (#16) → 774.57 / 1,850.98 (#2) |
| sas | 2–16 | 2,147,053 → 2,141,312 | 3,252,191 (#2) → 3,189,315 (#2) | 4.09 / 20.90 (#2) → 3.78 / 15.59 (#2) | 539.97 / 3,661.77 (#3) → 543.19 / 3,439.37 (#2) |
| calls | 2–16 | 663,789 → 638,432 | 1,795,957 (#2) → 1,713,348 (#2) | 3.96 / 17.06 (#2) → 4.28 / 17.98 (#2) | 567.80 / 4,130.45 (#2) → 560.65 / 3,783.76 (#3) |
| geometry | 2–16 | 1,229,695 → 1,054,568 | 2,299,496 (#2) → 2,067,019 (#2) | 14.21 / 40.72 (#2) → 10.39 / 28.62 (#2) | 280.84 / 827.72 (#2) → 277.40 / 724.82 (#2) |
| vag | 2–16 | 2,440,328 → 2,434,575 | 3,526,593 (#2) → 3,463,677 (#2) | 4.41 / 15.60 (#2) → 4.47 / 32.81 (#11) | 545.49 / 3,966.62 (#2) → 533.57 / 4,215.02 (#3) |
| atrac | 2–16 | 671,734 → 664,763 | 1,782,094 (#2) → 1,718,861 (#2) | 4.55 / 32.28 (#2) → 4.22 / 24.49 (#2) | 540.77 / 3,824.65 (#2) → 551.77 / 3,640.05 (#3) |
| Direct | 2–16 | 2,040,702 → 1,746,275 | 3,036,021 (#2) → 2,695,704 (#2) | 33.92 / 65.94 (#2) → 38.58 / 102.79 (#8) | 1,268.71 / 2,645.71 (#13) → 1,226.12 / 2,015.64 (#13) |
| Queued | 2–16 | 2,034,317 → 1,756,391 | 3,030,463 (#2) → 2,706,405 (#2) | 46.17 / 208.47 (#15) → 32.68 / 82.27 (#12) | 1,323.58 / 2,151.72 (#8) → 1,157.07 / 2,318.23 (#13) |
| Packed | 2–16 | 3,859,004 → 3,580,706 | 5,737,195 (#12) → 5,327,712 (#12) | 71.30 / 149.35 (#12) → 71.69 / 381.27 (#12) | 1,246.28 / 1,910.76 (#2) → 1,119.30 / 2,012.94 (#14) |
| Transfer | 2–16 | 304,130 → 279,924 | 1,601,478 (#2) → 1,520,361 (#2) | 4.01 / 25.28 (#3) → 3.16 / 18.99 (#2) | 525.52 / 3,950.80 (#2) → 530.20 / 3,627.76 (#2) |
| sprites | 2–16 | 3,304,642 → 2,842,238 | 5,976,079 (#12) → 5,119,227 (#12) | 9.21 / 23.27 (#12) → 9.57 / 34.29 (#2) | 3,269.42 / 5,947.00 (#13) → 3,116.79 / 6,072.83 (#13) |
| limits | 2–16 | 1,560,331 → 1,330,861 | 5,289,392 (#4) → 4,451,553 (#4) | 9.76 / 58.50 (#4) → 8.35 / 56.97 (#4) | 447.03 / 2,159.93 (#2) → 455.65 / 2,395.07 (#2) |

</details>

<details>
<summary>Software renderer, all 20 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,076,017 → 3,014,355 | 31.78 / 35.61 → 34.41 / 44.95 | 36.78 / 41.01 → 42.05 / 53.79 |
| vector | 1 | 5,436,662 → 5,281,682 | 46.17 / 55.33 → 51.84 / 61.25 | 57.58 / 77.08 → 71.80 / 121.76 |
| SDK skin | 1 | 39,103,963 → 39,096,704 | 171.22 / 184.39 → 177.56 / 209.82 | 184.37 / 195.40 → 189.03 / 216.99 |
| draws | 1 | 3,868,433 → 3,853,157 | 32.48 / 38.19 → 33.49 / 44.22 | 40.15 / 43.84 → 39.32 / 46.51 |
| textures | 1 | 5,581,288 → 7,016,516 | 58.22 / 66.57 → 78.38 / 139.85 | 73.96 / 79.26 → 92.63 / 155.79 |
| sas | 1 | 3,640,191 → 3,340,570 | 34.44 / 36.16 → 37.27 / 41.46 | 38.54 / 39.59 → 41.01 / 43.91 |
| calls | 1 | 13,345,418 → 13,458,443 | 123.83 / 147.99 → 116.99 / 127.22 | 128.21 / 150.99 → 122.50 / 134.40 |
| geometry | 1 | 10,227,739 → 10,231,949 | 82.49 / 90.56 → 77.30 / 81.70 | 92.81 / 101.00 → 87.34 / 91.07 |
| vag | 1 | 3,996,659 → 3,694,517 | 34.72 / 43.56 → 32.86 / 36.39 | 39.86 / 52.36 → 35.65 / 38.26 |
| atrac | 1 | 2,582,639 → 2,515,288 | 32.01 / 42.18 → 31.74 / 34.13 | 36.07 / 46.33 → 36.39 / 38.48 |
| Direct | 1 | 108,676,494 → 108,603,074 | 377.47 / 494.33 → 497.91 / 589.44 | 380.96 / 504.21 → 501.76 / 589.51 |
| Queued | 1 | 108,893,852 → 108,796,406 | 428.45 / 570.87 → 371.00 / 395.61 | 430.65 / 574.55 → 379.96 / 410.92 |
| Packed | 1 | 146,690,188 → 146,581,944 | 489.03 / 552.03 → 544.84 / 599.89 | 496.66 / 559.21 → 552.79 / 610.22 |
| Transfer | 1 | 9,162,264 → 8,569,974 | 40.97 / 48.59 → 42.55 / 46.08 | 45.42 / 54.38 → 47.38 / 51.23 |
| sprites | 1 | 38,902,539 → 22,019,835 | 88.08 / 99.92 → 77.24 / 88.53 | 103.56 / 112.84 → 101.45 / 103.75 |
| limits | 1 | 2,041,178 → 2,043,922 | 37.41 / 40.40 → 40.47 / 42.24 | 44.35 / 46.71 → 47.70 / 49.07 |
| wide | 1 | 49,030,298 → 48,720,257 | 449.47 / 585.97 → 454.49 / 570.79 | 457.33 / 603.46 → 471.11 / 577.05 |
| recompile | 1 | 48,982,437 → 49,048,177 | 380.61 / 384.76 → 401.70 / 502.81 | 388.16 / 401.88 → 407.46 / 510.75 |
| spread | 1 | 98,709,018 → 98,812,553 | 666.42 / 803.70 → 729.41 / 807.88 | 676.18 / 819.42 → 735.24 / 811.52 |
| late | 1 | 98,611,874 → 98,594,822 | 729.18 / 847.15 → 583.16 / 585.47 | 736.66 / 850.27 → 588.89 / 594.10 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 2,141,572 → 1,544,226 | 3,085,065 (#12) → 2,566,760 (#12) | 2.12 / 6.40 (#2) → 3.44 / 15.61 (#5) | 2.61 / 10.88 (#7) → 4.05 / 19.53 (#5) |
| vector | 2–16 | 3,820,905 → 4,304,185 | 6,778,468 (#12) → 6,990,874 (#12) | 5.80 / 12.58 (#2) → 6.28 / 16.26 (#12) | 6.09 / 14.58 (#2) → 6.80 / 22.63 (#12) |
| SDK skin | 2–16 | 35,735,462 → 35,664,886 | 36,236,994 (#5) → 36,899,832 (#3) | 101.59 / 211.97 (#4) → 114.51 / 224.97 (#16) | 102.61 / 214.28 (#4) → 115.83 / 225.09 (#16) |
| draws | 2–16 | 3,070,040 → 3,168,848 | 5,854,643 (#12) → 5,230,604 (#12) | 7.12 / 17.54 (#12) → 6.60 / 15.17 (#12) | 7.49 / 17.57 (#12) → 6.76 / 15.19 (#12) |
| textures | 2–16 | 6,113,870 → 3,999,612 | 10,513,040 (#13) → 8,686,379 (#15) | 25.38 / 96.71 (#8) → 27.57 / 47.15 (#9) | 33.65 / 116.08 (#8) → 31.30 / 53.84 (#15) |
| sas | 2–16 | 2,492,500 → 2,435,674 | 2,966,670 (#11) → 2,832,247 (#10) | 2.55 / 7.52 (#2) → 2.55 / 8.63 (#2) | 2.78 / 8.78 (#2) → 2.70 / 9.58 (#2) |
| calls | 2–16 | 949,108 → 1,337,032 | 1,186,489 (#10) → 1,631,603 (#3) | 3.05 / 13.43 (#2) → 2.84 / 8.58 (#2) | 3.41 / 15.07 (#2) → 3.07 / 9.45 (#2) |
| geometry | 2–16 | 7,763,659 → 7,765,413 | 7,944,364 (#6) → 7,971,538 (#4) | 26.97 / 46.66 (#9) → 24.34 / 45.63 (#13) | 27.31 / 47.10 (#9) → 24.59 / 48.32 (#13) |
| vag | 2–16 | 2,725,384 → 2,583,344 | 2,879,764 (#5) → 2,847,454 (#6) | 2.71 / 7.92 (#2) → 2.51 / 5.77 (#2) | 2.89 / 9.23 (#2) → 2.74 / 7.04 (#2) |
| atrac | 2–16 | 1,069,569 → 1,700,769 | 1,420,045 (#16) → 2,080,722 (#7) | 2.95 / 8.54 (#2) → 2.99 / 10.25 (#7) | 3.18 / 9.42 (#2) → 3.74 / 31.80 (#7) |
| Direct | 2–16 | 109,431,076 → 109,407,210 | 169,708,260 (#12) → 169,632,071 (#12) | 313.57 / 539.85 (#3) → 349.50 / 680.05 (#12) | 315.08 / 546.35 (#3) → 350.45 / 680.04 (#12) |
| Queued | 2–16 | 110,783,482 → 109,458,578 | 169,824,858 (#12) → 169,815,641 (#12) | 374.16 / 747.56 (#12) → 412.25 / 814.72 (#4) | 375.67 / 750.44 (#12) → 414.16 / 815.00 (#4) |
| Packed | 2–16 | 148,776,557 → 148,793,797 | 216,995,157 (#12) → 216,758,438 (#12) | 426.51 / 620.76 (#12) → 427.23 / 678.11 (#12) | 427.97 / 651.54 (#12) → 428.10 / 684.98 (#12) |
| Transfer | 2–16 | 607,216 → 1,003,835 | 836,377 (#2) → 1,346,155 (#2) | 1.57 / 7.90 (#2) → 1.74 / 8.88 (#2) | 1.83 / 9.19 (#2) → 2.13 / 10.27 (#2) |
| sprites | 2–16 | 50,128,629 → 24,698,532 | 95,117,864 (#12) → 49,830,729 (#12) | 61.95 / 171.94 (#3) → 63.63 / 160.21 (#12) | 75.50 / 214.70 (#3) → 78.28 / 199.53 (#6) |
| limits | 2–16 | 3,901,836 → 3,821,873 | 13,081,145 (#4) → 13,077,645 (#4) | 13.10 / 144.79 (#11) → 12.64 / 56.96 (#4) | 13.30 / 144.79 (#11) → 12.84 / 56.96 (#4) |
| wide | 2–16 | 1,155,046 → 1,063,241 | 1,261,922 (#8) → 1,603,104 (#14) | 4.88 / 34.96 (#3) → 4.99 / 20.23 (#11) | 5.50 / 36.16 (#3) → 5.63 / 21.26 (#11) |
| recompile | 2–16 | 1,210,691 → 1,185,804 | 4,694,781 (#9) → 4,071,861 (#9) | 7.33 / 56.45 (#9) → 7.66 / 70.91 (#9) | 7.78 / 59.82 (#9) → 8.03 / 74.93 (#9) |
| spread | 2–16 | 20,181,105 → 20,594,672 | 97,896,638 (#2) → 98,350,552 (#4) | 186.08 / 813.51 (#4) → 188.49 / 893.04 (#3) | 187.38 / 817.72 (#4) → 189.69 / 896.87 (#3) |
| late | 2–16 | 20,475,343 → 20,220,172 | 98,119,009 (#4) → 97,992,902 (#4) | 202.55 / 925.70 (#2) → 180.45 / 843.18 (#2) | 203.84 / 935.53 (#2) → 181.44 / 850.15 (#2) |

</details>

## Comparing the individual changes and combinations

All tables use the [same provider revision](CURRENT.md).
There are 83 pairs including five unchanged controls, with
2,656 counted and 10,624 timed picture intervals. Each build has
its own control. The [byte checks](CURRENT.md#coverage-of-the-paired-runs)
also cover configurations without a timing table here.

## Projection after clipping

Use the GLES `geometry` input on the [merged builds](CURRENT.md#coverage-of-the-paired-runs).
Project compares off with `--project`. Add mapping compares
`--project` with `--project --mapped`. Project and map compares
off with both switches.

On pictures 2–16, projection alone reduced the mean by about
2,700 instructions (0.22%). The highest CPU sample rose from
36.01 to 41.14 ms. Adding mapping to projection changed the
mean by only 34 instructions. Mean CPU time rose in all three
comparisons. The [copy trace](CURRENT.md#what-disappeared-from-flush)
counts the 336 small copies eliminated with both switches.
The [call placement control](BLOCKS.md#when-a-different-link-changes-translated-calls)
explains why changes on unrelated inputs can be misleading.

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| project | 1 | 4,937,232 → 4,934,571 | 94.92 / 112.83 → 96.88 / 115.51 | 98.30 / 117.50 → 100.25 / 116.06 |
| add mapping | 1 | 4,934,558 → 4,934,466 | 94.48 / 126.41 → 94.84 / 106.88 | 98.56 / 129.33 → 96.66 / 108.61 |
| project and map | 1 | 4,937,337 → 4,934,466 | 102.93 / 122.75 → 95.07 / 108.53 | 105.26 / 126.67 → 97.89 / 111.50 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| project | 2–16 | 1,229,593 → 1,226,892 | 2,299,576 (#2) → 2,296,810 (#2) | 13.93 / 36.01 (#2) → 14.00 / 41.14 (#2) | 258.81 / 776.20 (#2) → 280.28 / 808.06 (#2) |
| add mapping | 2–16 | 1,226,892 → 1,226,858 | 2,296,890 (#2) → 2,296,802 (#2) | 13.40 / 83.49 (#11) → 13.50 / 25.90 (#2) | 281.23 / 776.89 (#2) → 249.04 / 825.79 (#2) |
| project and map | 2–16 | 1,229,675 → 1,226,849 | 2,299,571 (#2) → 2,296,802 (#2) | 14.73 / 45.62 (#2) → 16.59 / 45.06 (#2) | 260.13 / 981.99 (#2) → 289.62 / 887.24 (#2) |

## Generated vertex loop

Step compares off with [`--vertexstep`](STRIDES.md). Step after
both adds `--vertexstep` to `--mapped --decode`. These eight
pairs use GLES on the [merged builds](CURRENT.md#coverage-of-the-paired-runs).

On pictures 2–16, folding the two pointer updates into the loop
removed about 88,800 instructions per picture on Direct and
Queued, and 84,600 on Packed. The reductions were similar with
both upload switches enabled. The SDK skin control kept the
original addressing mode. Its later means differed by fewer
than 100 instructions per picture in each direction.

The worst CPU sample increased in five of the six comparisons
that used the new loop. On Packed after both upload changes,
the mean fell from 95.97 to 85.89 ms while the peak rose from
221.97 to 298.30 ms. The SDK control with Step alone had a
large change in peak CPU time too. The [guarded decoder
checks](CURRENT.md#what-disappeared-from-flush) examine the
generated code in isolation.

<details>
<summary>Four weighted inputs on GLES, with and without the upload changes</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| Direct step | 1 | 5,445,136 → 5,360,316 | 124.83 / 217.42 → 109.04 / 129.86 | 129.30 / 222.44 → 115.00 / 139.55 |
| Direct step after both | 1 | 5,253,029 → 5,168,231 | 111.68 / 159.97 → 113.92 / 170.17 | 115.78 / 160.70 → 121.60 / 182.90 |
| Queued step | 1 | 5,598,011 → 5,513,191 | 114.11 / 142.05 → 112.17 / 123.95 | 116.57 / 144.19 → 117.42 / 136.26 |
| Queued step after both | 1 | 5,421,958 → 5,337,291 | 112.02 / 130.95 → 117.19 / 135.24 | 115.65 / 133.29 → 120.07 / 139.37 |
| Packed step | 1 | 7,823,029 → 7,749,740 | 149.38 / 175.09 → 155.71 / 171.64 | 153.61 / 181.43 → 159.26 / 177.93 |
| Packed step after both | 1 | 7,662,383 → 7,589,203 | 212.93 / 284.53 → 187.25 / 204.36 | 216.84 / 289.34 → 191.84 / 212.66 |
| SDK skin step | 1 | 6,466,071 → 6,466,233 | 96.63 / 121.43 → 102.64 / 116.92 | 99.43 / 122.31 → 104.64 / 121.52 |
| SDK skin step after both | 1 | 6,424,459 → 6,424,761 | 123.88 / 157.21 → 112.32 / 119.49 | 126.96 / 162.49 → 115.85 / 122.56 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Direct step | 2–16 | 2,040,690 → 1,951,867 | 3,036,021 (#2) → 2,950,563 (#2) | 37.17 / 125.79 (#5) → 37.32 / 104.31 (#14) | 1,180.98 / 3,199.14 (#2) → 1,282.76 / 2,242.10 (#13) |
| Direct step after both | 2–16 | 1,840,889 → 1,752,164 | 2,843,897 (#2) → 2,758,574 (#2) | 32.91 / 120.84 (#7) → 41.62 / 142.54 (#12) | 1,168.53 / 1,897.94 (#13) → 1,392.61 / 2,889.50 (#13) |
| Queued step | 2–16 | 2,034,316 → 1,945,452 | 3,030,463 (#2) → 2,945,044 (#2) | 37.32 / 70.68 (#2) → 33.59 / 79.15 (#16) | 1,207.54 / 2,013.59 (#2) → 1,153.44 / 1,866.84 (#13) |
| Queued step after both | 2–16 | 1,850,874 → 1,762,107 | 2,854,406 (#2) → 2,769,039 (#2) | 35.28 / 98.41 (#3) → 42.18 / 148.40 (#11) | 1,208.29 / 1,848.01 (#2) → 1,207.88 / 1,989.04 (#13) |
| Packed step | 2–16 | 3,859,024 → 3,774,448 | 5,737,203 (#12) → 5,613,099 (#12) | 63.75 / 125.80 (#12) → 72.24 / 194.20 (#13) | 1,107.09 / 1,748.82 (#2) → 1,277.87 / 2,581.77 (#15) |
| Packed step after both | 2–16 | 3,692,328 → 3,607,752 | 5,484,771 (#12) → 5,360,867 (#12) | 95.97 / 221.97 (#12) → 85.89 / 298.30 (#2) | 1,285.12 / 1,932.30 (#13) → 1,254.78 / 2,053.83 (#11) |
| SDK skin step | 2–16 | 1,667,592 → 1,667,521 | 2,716,362 (#2) → 2,716,394 (#2) | 20.76 / 111.32 (#7) → 18.62 / 38.94 (#11) | 772.18 / 1,856.04 (#2) → 768.25 / 1,514.10 (#2) |
| SDK skin step after both | 2–16 | 1,625,982 → 1,626,077 | 2,674,790 (#2) → 2,674,789 (#2) | 24.17 / 48.02 (#12) → 21.12 / 45.85 (#9) | 749.40 / 1,259.27 (#2) → 677.71 / 1,392.99 (#2) |

</details>

## Expanding rectangles

Expand compares off with [`--rects`](RECTANGLES.md). Add mapping
compares `--rects` with `--rects --mapped`. Expand and map compares
off with both. Two software controls use `--rects` alone. All
other rows use GLES. Geometry is the triangle control.

* On GLES `sprites`, expansion alone cut the later mean by 14.0%.
  Peak instructions fell from 5,975,807 to 5,107,794 on picture 12.
  The highest host CPU sample rose from 35.40 to 46.60 ms. With
  mapping too, the mean count fell by a similar amount and peak
  CPU fell from 47.69 to 30.16 ms.
* Adding mapping to expansion changed the `sprites` mean by only
  74 instructions. The [20,316,160 bytes sent through mappings](CURRENT.md#what-disappeared-from-flush)
  bypassed the local upload. This clock excludes the drawing thread.
* The smaller batches on `textures` gave a different result.
  Expansion and mapping together increased the later mean by
  about 2,500 instructions and peak CPU rose from 54.33 to
  101.57 ms. The largest CPU sample in the software control
  on `sprites` also rose, from 122.44 to 178.81 ms.

<details>
<summary>Five GLES inputs in three configurations and two software controls</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| draws expand | 1 | 5,666,912 → 5,648,429 | 67.22 / 73.46 → 60.78 / 71.29 | 70.67 / 76.29 → 65.05 / 75.44 |
| draws add mapping | 1 | 5,648,429 → 5,649,048 | 65.91 / 86.36 → 71.56 / 74.54 | 71.47 / 92.07 → 76.56 / 81.39 |
| draws expand and map | 1 | 5,666,899 → 5,648,306 | 73.32 / 80.19 → 85.41 / 98.97 | 76.48 / 85.94 → 87.42 / 100.00 |
| textures expand | 1 | 14,214,388 → 14,205,906 | 91.67 / 101.00 → 108.34 / 178.98 | 95.55 / 106.47 → 111.24 / 181.37 |
| textures add mapping | 1 | 14,205,901 → 14,205,770 | 102.61 / 155.96 → 84.49 / 95.62 | 108.32 / 166.50 → 87.64 / 97.34 |
| textures expand and map | 1 | 14,214,388 → 14,205,770 | 91.71 / 107.68 → 83.77 / 95.48 | 94.59 / 109.56 → 86.79 / 100.61 |
| geometry expand | 1 | 4,937,280 → 4,937,481 | 95.39 / 126.96 → 99.03 / 124.02 | 98.08 / 128.66 → 103.42 / 128.06 |
| geometry add mapping | 1 | 4,937,477 → 4,937,358 | 97.80 / 123.63 → 90.96 / 96.91 | 99.50 / 124.36 → 93.58 / 97.91 |
| geometry expand and map | 1 | 4,937,280 → 4,938,951 | 91.33 / 99.87 → 93.32 / 105.31 | 94.91 / 104.58 → 95.00 / 107.62 |
| sprites expand | 1 | 5,814,771 → 5,380,758 | 85.74 / 97.72 → 71.87 / 77.17 | 90.35 / 105.11 → 76.36 / 84.70 |
| sprites add mapping | 1 | 5,380,745 → 5,380,609 | 84.61 / 99.58 → 80.18 / 96.87 | 88.86 / 102.55 → 86.15 / 103.23 |
| sprites expand and map | 1 | 5,814,771 → 5,380,609 | 94.81 / 112.57 → 95.49 / 111.69 | 100.30 / 121.41 → 99.81 / 115.16 |
| limits expand | 1 | 3,227,964 → 3,227,219 | 76.94 / 91.19 → 82.92 / 92.38 | 78.48 / 91.98 → 88.63 / 103.70 |
| limits add mapping | 1 | 3,227,219 → 3,227,096 | 82.66 / 102.19 → 93.15 / 116.05 | 84.73 / 105.22 → 97.19 / 120.16 |
| limits expand and map | 1 | 3,227,964 → 3,227,083 | 71.61 / 77.36 → 76.34 / 98.70 | 74.63 / 83.46 → 80.07 / 107.92 |
| sprites software | 1 | 28,753,651 → 34,087,745 | 83.84 / 98.89 → 78.34 / 102.33 | 107.45 / 115.30 → 114.66 / 136.86 |
| limits software | 1 | 2,041,667 → 2,138,506 | 36.06 / 40.62 → 40.33 / 46.80 | 41.71 / 44.53 → 47.58 / 58.99 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| draws expand | 2–16 | 3,389,098 → 3,369,443 | 6,142,303 (#12) → 6,105,415 (#12) | 12.15 / 67.03 (#12) → 9.58 / 68.06 (#7) | 706.17 / 3,780.12 (#2) → 732.89 / 3,734.88 (#2) |
| draws add mapping | 2–16 | 3,369,455 → 3,369,246 | 6,105,634 (#12) → 6,105,335 (#12) | 14.36 / 118.08 (#12) → 10.02 / 33.41 (#3) | 751.99 / 4,072.38 (#2) → 723.15 / 4,292.99 (#2) |
| draws expand and map | 2–16 | 3,389,121 → 3,369,323 | 6,142,393 (#12) → 6,105,279 (#12) | 12.20 / 47.62 (#12) → 9.09 / 29.78 (#2) | 737.68 / 4,112.86 (#2) → 775.94 / 3,966.38 (#2) |
| textures expand | 2–16 | 12,536,130 → 12,528,331 | 13,350,094 (#16) → 13,325,947 (#16) | 30.37 / 74.82 (#9) → 32.26 / 102.23 (#9) | 697.42 / 1,219.02 (#2) → 779.43 / 1,829.72 (#3) |
| textures add mapping | 2–16 | 12,529,051 → 12,529,271 | 13,343,758 (#16) → 13,337,291 (#16) | 28.10 / 67.87 (#2) → 24.31 / 62.12 (#9) | 721.98 / 1,318.42 (#2) → 747.84 / 1,343.50 (#3) |
| textures expand and map | 2–16 | 12,535,222 → 12,537,765 | 13,346,315 (#16) → 13,336,044 (#16) | 26.41 / 54.33 (#5) → 29.38 / 101.57 (#12) | 678.53 / 1,355.76 (#2) → 648.39 / 1,489.55 (#2) |
| geometry expand | 2–16 | 1,229,594 → 1,229,959 | 2,299,576 (#2) → 2,299,732 (#2) | 15.43 / 89.51 (#9) → 13.93 / 43.11 (#2) | 258.19 / 758.97 (#2) → 266.35 / 979.50 (#2) |
| geometry add mapping | 2–16 | 1,229,872 → 1,229,710 | 2,299,747 (#2) → 2,299,637 (#2) | 15.54 / 46.52 (#2) → 13.00 / 33.08 (#2) | 261.80 / 848.95 (#2) → 251.12 / 748.98 (#2) |
| geometry expand and map | 2–16 | 1,229,663 → 1,229,667 | 2,299,576 (#2) → 2,299,630 (#2) | 14.77 / 39.73 (#2) → 12.09 / 32.56 (#2) | 273.14 / 802.56 (#2) → 276.36 / 725.46 (#2) |
| sprites expand | 2–16 | 3,304,633 → 2,841,704 | 5,975,807 (#12) → 5,107,794 (#12) | 9.23 / 35.40 (#2) → 9.88 / 46.60 (#12) | 3,235.45 / 6,058.35 (#13) → 3,106.72 / 5,690.55 (#13) |
| sprites add mapping | 2–16 | 2,841,646 → 2,841,572 | 5,107,833 (#12) → 5,107,673 (#12) | 10.53 / 28.65 (#9) → 10.75 / 66.55 (#12) | 3,286.45 / 7,040.81 (#13) → 3,296.72 / 6,381.45 (#13) |
| sprites expand and map | 2–16 | 3,304,662 → 2,841,496 | 5,975,807 (#12) → 5,107,772 (#12) | 11.52 / 47.69 (#2) → 9.43 / 30.16 (#12) | 3,371.43 / 10,394.62 (#13) → 3,233.19 / 5,932.68 (#13) |
| limits expand | 2–16 | 1,560,276 → 1,332,442 | 5,289,392 (#4) → 4,437,100 (#4) | 8.89 / 48.14 (#4) → 8.67 / 32.17 (#4) | 459.47 / 2,587.41 (#2) → 475.10 / 2,447.92 (#2) |
| limits add mapping | 2–16 | 1,332,430 → 1,332,323 | 4,437,100 (#4) → 4,436,608 (#4) | 9.34 / 54.37 (#4) → 10.25 / 47.67 (#4) | 464.28 / 2,461.54 (#2) → 482.71 / 2,569.01 (#3) |
| limits expand and map | 2–16 | 1,560,287 → 1,332,274 | 5,289,392 (#4) → 4,436,608 (#4) | 8.54 / 53.52 (#4) → 8.13 / 54.97 (#4) | 487.92 / 2,372.11 (#2) → 464.35 / 2,398.37 (#2) |
| sprites software | 2–16 | 34,810,979 → 32,164,031 | 55,520,181 (#12) → 62,270,647 (#12) | 61.77 / 122.44 (#12) → 58.07 / 178.81 (#12) | 75.64 / 147.33 (#12) → 83.05 / 221.86 (#12) |
| limits software | 2–16 | 3,854,598 → 4,212,564 | 13,266,613 (#8) → 13,030,795 (#4) | 9.99 / 39.68 (#4) → 10.25 / 38.90 (#8) | 10.53 / 39.69 (#4) → 11.08 / 41.95 (#8) |

</details>

## Straight GE copies

Compare off with [`--transfer`](COPIES.md#straight-ge-transfers)
on the transfer ELF using [merged builds](CURRENT.md#coverage-of-the-paired-runs).
The same bytes reach the destination.

The later mean fell by about 17,900 instructions on GLES.
Picture 1 cost **1,681,995 more**. It also had a higher CPU peak
on both renderers. The later peak fell on both. These counts
include everything on the emulation thread. A [separate
trace](COPIES.md#why-picture-1-varies-on-the-transfer-input)
on the earlier build showed that the amount of pending work
in memory tracking can change on picture 1. Worker scheduling
also affects the software renderer.

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| GLES | 1 | 9,713,019 → 11,395,014 | 69.43 / 78.43 → 76.13 / 90.51 | 73.67 / 79.84 → 80.43 / 92.50 |
| Software | 1 | 9,146,907 → 8,744,485 | 45.94 / 58.34 → 61.10 / 74.70 | 49.70 / 62.75 → 68.04 / 81.24 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| GLES | 2–16 | 304,233 → 286,354 | 1,601,483 (#2) → 1,583,696 (#2) | 3.35 / 21.99 (#2) → 3.57 / 21.21 (#2) | 557.68 / 3,857.03 (#2) → 524.49 / 3,538.04 (#3) |
| Software | 2–16 | 697,220 → 565,176 | 986,928 (#13) → 770,160 (#2) | 2.22 / 14.80 (#2) → 1.87 / 8.74 (#2) | 2.44 / 18.48 (#2) → 2.89 / 16.49 (#2) |

## Weighted vertex uploads

These [merged builds](CURRENT.md#coverage-of-the-paired-runs)
start from the same GLES control with all performance patches
off. Map enables [`--mapped`](STREAMS.md#write-to-a-mapped-vertex-buffer).
Decode enables `--decode`. Both enables the two together.
Leave `--vertexstep` off throughout this comparison.

* On pictures 2–16, all 12 comparisons showed fewer instructions
  on the emulation thread. Three had lower mean host CPU time
  and five had a lower peak. Mapping alone changed the mean by
  at most 280 instructions. The drawing thread handles the GL
  upload and is outside these measurements.
* On Direct, decoding alone saved 199,662 instructions per
  later picture. Mean CPU rose from 31.15 to 42.56 ms and the
  slowest sample went from 83.98 to 159.60 ms. Both switches
  together saved 199,735 instructions. The mean rose from
  34.84 to 38.37 ms but the peak fell from 99.79 to 93.58 ms.
* Packed with both switches showed the opposite timing pattern.
  The mean fell from 86.20 to 82.40 ms while the peak rose from
  259.47 to 328.35 ms. These timings cannot establish the cost of
  the [additional stores to mapped memory](CURRENT.md#writing-vertices-into-gl-memory).

<details>
<summary>Map, Decode and Both on four weighted inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| Direct map | 1 | 5,445,088 → 5,444,952 | 97.59 / 106.33 → 103.85 / 118.00 | 101.08 / 111.38 → 109.11 / 123.31 |
| Queued map | 1 | 5,599,532 → 5,597,888 | 141.75 / 185.98 → 107.75 / 120.12 | 144.56 / 189.61 → 111.74 / 127.01 |
| Packed map | 1 | 7,823,016 → 7,822,828 | 144.12 / 171.73 → 144.39 / 156.57 | 147.47 / 179.80 → 146.89 / 157.18 |
| SDK skin map | 1 | 6,466,061 → 6,465,900 | 110.83 / 124.30 → 119.53 / 173.02 | 113.71 / 125.94 → 122.21 / 177.44 |
| Direct decode | 1 | 5,445,075 → 5,253,165 | 90.85 / 100.16 → 110.27 / 128.79 | 92.27 / 102.62 → 116.14 / 138.13 |
| Queued decode | 1 | 5,598,011 → 5,422,046 | 116.14 / 152.05 → 118.52 / 158.95 | 122.77 / 162.91 → 121.03 / 159.13 |
| Packed decode | 1 | 7,823,016 → 7,662,519 | 220.57 / 397.83 → 155.72 / 210.42 | 226.11 / 402.73 → 159.17 / 216.30 |
| SDK skin decode | 1 | 6,466,087 → 6,424,595 | 109.80 / 118.59 → 126.72 / 152.21 | 112.15 / 120.85 → 133.49 / 156.01 |
| Direct both | 1 | 5,445,136 → 5,253,016 | 96.36 / 101.53 → 144.10 / 254.98 | 98.38 / 103.86 → 149.27 / 261.30 |
| Queued both | 1 | 5,598,011 → 5,421,958 | 99.82 / 118.19 → 116.45 / 132.69 | 103.71 / 121.90 → 119.95 / 140.31 |
| Packed both | 1 | 7,823,060 → 7,662,383 | 188.57 / 305.57 → 179.09 / 270.02 | 192.55 / 307.73 → 185.26 / 275.03 |
| SDK skin both | 1 | 6,466,126 → 6,424,459 | 109.42 / 141.48 → 119.67 / 176.10 | 112.06 / 145.45 → 123.77 / 182.48 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Direct map | 2–16 | 2,040,692 → 2,040,510 | 3,036,000 (#2) → 3,035,837 (#2) | 41.81 / 140.48 (#8) → 38.72 / 81.22 (#12) | 1,208.89 / 1,923.05 (#13) → 1,137.43 / 1,827.99 (#2) |
| Queued map | 2–16 | 2,034,326 → 2,034,133 | 3,030,575 (#2) → 3,030,258 (#2) | 42.76 / 97.89 (#12) → 40.28 / 97.08 (#12) | 1,228.01 / 2,061.07 (#2) → 1,172.31 / 1,690.37 (#2) |
| Packed map | 2–16 | 3,859,011 → 3,858,847 | 5,737,582 (#12) → 5,737,303 (#12) | 62.16 / 138.94 (#2) → 81.18 / 143.52 (#2) | 1,115.84 / 1,654.07 (#13) → 1,051.61 / 1,953.13 (#13) |
| SDK skin map | 2–16 | 1,667,683 → 1,667,403 | 2,716,442 (#2) → 2,716,258 (#2) | 17.63 / 36.17 (#2) → 25.33 / 55.49 (#15) | 688.91 / 1,415.00 (#2) → 767.81 / 1,457.79 (#2) |
| Direct decode | 2–16 | 2,040,690 → 1,841,028 | 3,036,021 (#2) → 2,844,072 (#2) | 31.15 / 83.98 (#4) → 42.56 / 159.60 (#12) | 1,265.41 / 2,352.66 (#2) → 1,201.03 / 2,232.34 (#2) |
| Queued decode | 2–16 | 2,034,289 → 1,851,008 | 3,030,463 (#2) → 2,854,581 (#2) | 41.03 / 100.43 (#12) → 42.85 / 183.80 (#12) | 1,137.11 / 1,838.99 (#2) → 1,141.58 / 2,118.37 (#2) |
| Packed decode | 2–16 | 3,858,996 → 3,692,445 | 5,737,203 (#12) → 5,486,013 (#12) | 63.57 / 221.76 (#2) → 66.66 / 134.99 (#16) | 1,193.07 / 2,673.55 (#12) → 1,119.71 / 1,611.31 (#2) |
| SDK skin decode | 2–16 | 1,667,620 → 1,626,102 | 2,716,442 (#2) → 2,674,962 (#2) | 19.79 / 49.28 (#2) → 22.04 / 81.44 (#4) | 722.83 / 1,384.87 (#2) → 762.01 / 1,517.70 (#2) |
| Direct both | 2–16 | 2,040,692 → 1,840,957 | 3,036,021 (#2) → 2,843,897 (#2) | 34.84 / 99.79 (#12) → 38.37 / 93.58 (#2) | 1,220.09 / 2,353.08 (#2) → 1,485.01 / 2,590.72 (#3) |
| Queued both | 2–16 | 2,034,295 → 1,850,882 | 3,030,502 (#2) → 2,854,445 (#2) | 36.27 / 89.24 (#12) → 37.31 / 81.45 (#15) | 1,183.64 / 2,015.31 (#2) → 1,369.40 / 3,372.64 (#13) |
| Packed both | 2–16 | 3,859,039 → 3,692,231 | 5,737,211 (#12) → 5,485,159 (#12) | 86.20 / 259.47 (#5) → 82.40 / 328.35 (#12) | 1,192.46 / 3,773.31 (#2) → 1,285.24 / 2,953.79 (#13) |
| SDK skin both | 2–16 | 1,667,677 → 1,625,959 | 2,716,437 (#2) → 2,674,826 (#2) | 22.73 / 58.02 (#9) → 26.56 / 72.24 (#12) | 753.54 / 1,612.70 (#2) → 763.98 / 1,747.17 (#3) |

</details>

### Check the order of the four rounds

For pictures 2–16 the median includes all 60 CPU samples.
**Rounds lower** counts rounds where the candidate had a lower
mean. **Pictures lower** compares matching picture numbers in
the two processes for each round. The last column shows the
candidate mean minus the control mean, in the order AB, BA,
AB, BA. The process runs for each build contribute 15 samples
apiece, so the 60 comparisons are correlated.

| Input | Switches | Median CPU ms | Rounds lower | Pictures lower | Four changes in mean CPU ms |
|---|---|---:|---:|---:|---|
| Direct | Map | 37.72 → 37.25 | 2/4 | 27/60 | -15.92 / -3.70 / +5.02 / +2.25 |
| Queued | Map | 41.84 → 38.58 | 2/4 | 31/60 | +16.34 / +5.54 / -16.43 / -15.39 |
| Packed | Map | 53.03 → 80.07 | 0/4 | 14/60 | +1.47 / +29.60 / +11.61 / +33.40 |
| SDK skin | Map | 16.12 → 21.21 | 1/4 | 21/60 | +7.85 / +22.01 / -0.11 / +1.05 |
| Direct | Decode | 26.71 → 40.39 | 0/4 | 16/60 | +10.21 / +1.66 / +16.14 / +17.64 |
| Queued | Decode | 36.79 → 38.06 | 2/4 | 30/60 | +3.11 / +10.00 / -3.31 / -2.51 |
| Packed | Decode | 51.80 → 54.22 | 2/4 | 23/60 | -0.56 / -5.26 / +1.49 / +16.66 |
| SDK skin | Decode | 16.85 → 15.66 | 2/4 | 33/60 | -4.86 / -3.76 / +15.52 / +2.13 |
| Direct | Both | 28.98 → 33.87 | 2/4 | 28/60 | +2.41 / -1.78 / -1.19 / +14.69 |
| Queued | Both | 33.46 → 33.87 | 1/4 | 25/60 | +10.13 / +6.47 / +9.94 / -22.37 |
| Packed | Both | 56.56 → 64.16 | 2/4 | 25/60 | +41.53 / -4.29 / +4.25 / -56.71 |
| SDK skin | Both | 21.10 → 18.47 | 2/4 | 32/60 | +23.07 / -5.31 / +4.06 / -6.49 |

Packed with mapping alone and Direct with decoding alone
had higher means in all four rounds. For Direct with both
switches the fourth round alone accounts for the increase
in the overall mean. Retain these cases for a hardware test.

## Translated calls and exits

Use the [merged 27-switch results](#all-27-switches) for the
four larger call layouts on the software renderer. The
[earlier comparisons](https://github.com/danielbuva/birdOS/blob/3df4cc33a/tools/psp-cpu/PAIRED.md#translated-calls-and-exits)
of individual exits, partial sets and reversed upload order
used an [older provider header](README.md#which-build-was-measured).

On 1,024 targets, [dispatch alone](BLOCKS.md#fall-through-after-a-system-call)
removed 31,361 fixed instructions across pictures 2–16. The
earlier whole-thread mean fell by 416,117 instructions per
picture but rose by 295,392 on the recompilation input.
Software tile work can move between threads. Use the branch
and instruction counts inside the dispatcher to assess that
change in isolation.
