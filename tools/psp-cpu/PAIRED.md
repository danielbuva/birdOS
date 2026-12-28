# Paired measurements without source probes

The [27-switch build](INTEGRATION.md#with-projection-after-clipping)
had lower mean ARM64 instruction counts on all 16 GLES inputs
than the control. On pictures 2–16, ten of the sixteen mean
host CPU times and eight of the sixteen worst CPU samples fell.
The slowest later GLES CPU sample increased, on packed vertices.
The table below also shows the spread between two runs of the
**same executable**. These measurements cannot establish a
Cortex-A53 speedup.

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
* Time A and B in the order **A B B A A B B A**. No lab builds
  or other benchmark runs were active at the same time. CPU and
  wall columns show **mean / slowest in ms**. Parentheses give
  the picture number. For each build the first row for an input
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

Each row compares the same executable with itself. The two
call layouts use the software renderer. The small draws and
large rectangles use GLES. For `sprites` the mean count on
2–16 changed by only 15 instructions while the slowest CPU
sample went from 25.70 to 61.11 ms. Do not assign that kind of
clock difference to a patch on one trial.

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| wide | 1 | 48,887,400 → 49,044,258 | 537.98 / 673.49 → 599.84 / 763.71 | 547.63 / 682.46 → 615.25 / 778.12 |
| spread | 1 | 98,746,562 → 99,371,146 | 692.73 / 865.25 → 713.23 / 765.92 | 702.97 / 868.17 → 718.95 / 774.70 |
| draws | 1 | 5,667,074 → 5,667,061 | 77.84 / 99.65 → 66.40 / 75.87 | 82.34 / 101.71 → 69.06 / 77.78 |
| sprites | 1 | 5,815,015 → 5,815,015 | 77.19 / 101.12 → 134.58 / 205.90 | 79.60 / 103.77 → 138.34 / 209.97 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| wide | 2–16 | 1,274,176 → 1,253,560 | 2,006,378 (#6) → 2,081,818 (#2) | 5.58 / 20.20 (#2) → 5.37 / 13.40 (#2) | 6.30 / 23.00 (#2) → 6.01 / 16.59 (#2) |
| spread | 2–16 | 20,545,515 → 20,473,532 | 98,898,055 (#4) → 97,959,036 (#4) | 182.36 / 693.67 (#4) → 199.15 / 943.54 (#2) | 183.93 / 694.23 (#4) → 201.44 / 950.68 (#2) |
| draws | 2–16 | 3,388,861 → 3,389,188 | 6,141,445 (#12) → 6,142,341 (#12) | 14.21 / 48.76 (#12) → 10.25 / 27.09 (#2) | 808.11 / 5,842.33 (#3) → 781.70 / 4,819.16 (#2) |
| sprites | 2–16 | 3,304,750 → 3,304,765 | 5,976,167 (#12) → 5,976,175 (#12) | 10.92 / 25.70 (#2) → 14.06 / 61.11 (#2) | 3,521.24 / 6,106.85 (#13) → 3,540.05 / 6,427.82 (#13) |

## All 27 switches

The entries below are numbers of inputs with **lower** values
than their matching controls. Each column is independent.
Software includes the four larger call layouts. A lower peak
means the maximum fell even if the worst picture moved.

| Renderer | Pictures | Inputs | Mean instructions | Peak instructions | Mean memory instructions | Mean CPU | Worst CPU | Mean wall | Worst wall |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GLES | 1 | 16 | 16 | 16 | 16 | 7 | 7 | 8 | 8 |
| GLES | 2–16 | 16 | 16 | 16 | 16 | 10 | 8 | 11 | 8 |
| Software | 1 | 20 | 11 | 11 | 10 | 12 | 9 | 12 | 9 |
| Software | 2–16 | 20 | 9 | 8 | 9 | 8 | 10 | 7 | 9 |

### Slowest host CPU samples

| Renderer | Pictures | Off, input and picture | Off ms | All 27, input and picture | All 27 ms |
|---|---|---|---:|---|---:|
| GLES | 1 | Direct #1 | 383.08 | Sprites #1 | 412.60 |
| GLES | 2–16 | Packed #13 | 235.38 | Packed #7 | 364.35 |
| Software | 1 | Packed #1 | 1,056.83 | Spread #1 | 922.45 |
| Software | 2–16 | Spread #2 | 937.10 | Direct #4 | 927.99 |

On the direct strips, mean GLES instructions on 2–16 fell
from 2,040,785 to 1,746,421 and peak CPU went from 126.07
to 103.01 ms. On packed strips the count fell from 3,859,101 to
3,580,756 but peak CPU rose by 128.97 ms. Both results matter
for a hardware comparison. The [producer access counts](STREAMS.md#stores-to-driver-memory)
show why stores to mapped memory need measuring separately.

The [capture build](INTEGRATION.md#with-projection-after-clipping)
also showed a first-picture increase on transfer. In this pass
the count fell by 76,550 instead. A single cold run is sensitive
to [work in the memory tracker](COPIES.md#why-picture-1-varies-on-the-transfer-input).
The individual transfer comparison isolates the copy more
closely.

<details>
<summary>GLES, all 16 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,951,354 → 3,859,150 | 59.79 / 65.58 → 67.72 / 71.57 | 64.22 / 71.73 → 71.82 / 76.26 |
| vector | 1 | 6,440,251 → 6,353,439 | 143.38 / 303.46 → 75.09 / 80.60 | 147.79 / 311.17 → 79.23 / 83.37 |
| SDK skin | 1 | 6,466,074 → 6,353,873 | 112.38 / 128.20 → 117.01 / 149.93 | 115.78 / 135.96 → 120.22 / 150.62 |
| draws | 1 | 5,667,013 → 5,530,671 | 98.34 / 147.79 → 80.64 / 124.01 | 103.83 / 150.97 → 84.49 / 127.09 |
| textures | 1 | 14,215,597 → 13,952,053 | 139.69 / 181.48 → 117.87 / 139.42 | 141.00 / 181.76 → 122.81 / 145.27 |
| sas | 1 | 4,613,028 → 4,554,770 | 66.32 / 74.51 → 76.64 / 95.41 | 69.30 / 77.18 → 79.97 / 99.99 |
| calls | 1 | 14,381,085 → 14,276,004 | 196.79 / 290.82 → 166.61 / 178.07 | 201.64 / 293.55 → 170.33 / 182.78 |
| geometry | 1 | 4,937,840 → 4,711,148 | 97.13 / 122.56 → 120.28 / 149.19 | 99.13 / 123.20 → 122.49 / 150.41 |
| vag | 1 | 4,877,510 → 4,819,397 | 74.25 / 100.82 → 77.35 / 104.69 | 79.97 / 107.90 → 79.59 / 106.68 |
| atrac | 1 | 3,451,461 → 3,391,698 | 73.91 / 97.81 → 89.12 / 161.21 | 77.30 / 100.35 → 98.14 / 182.48 |
| Direct | 1 | 5,445,161 → 5,111,868 | 221.16 / 383.08 → 147.72 / 183.26 | 227.40 / 386.54 → 151.26 / 183.26 |
| Queued | 1 | 5,597,602 → 5,280,983 | 120.56 / 180.63 → 122.97 / 176.65 | 125.27 / 183.42 → 125.65 / 180.66 |
| Packed | 1 | 7,822,412 → 7,511,283 | 162.81 / 203.21 → 161.95 / 200.05 | 166.93 / 212.59 → 165.93 / 200.81 |
| Transfer | 1 | 9,719,292 → 9,642,742 | 121.30 / 149.75 → 111.13 / 151.02 | 126.06 / 155.29 → 116.93 / 165.17 |
| sprites | 1 | 5,815,015 → 5,325,358 | 93.18 / 110.36 → 206.95 / 412.60 | 96.76 / 116.57 → 218.65 / 452.95 |
| limits | 1 | 3,226,700 → 3,168,662 | 81.15 / 98.82 → 82.83 / 129.30 | 85.24 / 103.81 → 85.42 / 133.06 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 1,394,351 → 1,353,012 | 2,472,719 (#2) → 2,376,522 (#2) | 2.62 / 14.09 (#2) → 3.44 / 26.47 (#13) | 560.76 / 4,060.86 (#2) → 538.17 / 3,577.78 (#2) |
| vector | 2–16 | 3,559,553 → 3,525,888 | 6,378,699 (#12) → 6,326,131 (#12) | 8.71 / 41.30 (#2) → 8.05 / 31.87 (#2) | 569.22 / 4,045.59 (#2) → 568.87 / 3,990.12 (#3) |
| SDK skin | 2–16 | 1,667,581 → 1,604,322 | 2,715,610 (#2) → 2,595,475 (#2) | 21.93 / 58.32 (#16) → 21.05 / 78.51 (#13) | 763.09 / 1,558.45 (#2) → 824.87 / 1,501.22 (#2) |
| draws | 2–16 | 3,389,128 → 3,301,846 | 6,142,325 (#12) → 5,987,320 (#12) | 9.86 / 20.53 (#2) → 12.60 / 90.00 (#7) | 852.56 / 4,891.12 (#2) → 821.96 / 4,593.83 (#3) |
| textures | 2–16 | 12,537,000 → 11,759,917 | 13,343,478 (#16) → 12,285,455 (#2) | 31.75 / 107.14 (#3) → 30.00 / 83.49 (#2) | 785.18 / 1,789.26 (#2) → 717.20 / 1,371.11 (#2) |
| sas | 2–16 | 2,147,203 → 2,141,448 | 3,252,214 (#2) → 3,189,308 (#2) | 5.43 / 27.03 (#2) → 3.89 / 15.16 (#2) | 590.80 / 4,253.41 (#2) → 577.04 / 4,278.54 (#2) |
| calls | 2–16 | 663,758 → 638,411 | 1,795,752 (#2) → 1,713,157 (#2) | 5.28 / 26.76 (#2) → 5.45 / 49.28 (#2) | 581.28 / 4,112.22 (#2) → 570.37 / 4,146.88 (#2) |
| geometry | 2–16 | 1,229,662 → 1,054,609 | 2,299,596 (#2) → 2,067,131 (#2) | 17.67 / 52.28 (#2) → 15.58 / 60.64 (#2) | 274.65 / 724.98 (#2) → 310.40 / 800.94 (#2) |
| vag | 2–16 | 2,440,483 → 2,434,734 | 3,526,613 (#2) → 3,463,685 (#2) | 5.40 / 42.14 (#3) → 4.63 / 41.92 (#10) | 564.80 / 3,919.47 (#2) → 580.65 / 4,280.40 (#2) |
| atrac | 2–16 | 671,622 → 664,724 | 1,782,045 (#2) → 1,718,853 (#2) | 4.83 / 19.00 (#2) → 5.79 / 77.95 (#2) | 659.31 / 5,582.17 (#3) → 627.52 / 4,916.88 (#2) |
| Direct | 2–16 | 2,040,785 → 1,746,421 | 3,035,471 (#2) → 2,695,246 (#2) | 49.35 / 126.07 (#4) → 44.72 / 103.01 (#13) | 1,451.78 / 2,641.07 (#2) → 1,500.66 / 3,015.15 (#13) |
| Queued | 2–16 | 2,034,359 → 1,756,446 | 3,030,538 (#2) → 2,706,401 (#2) | 43.13 / 178.91 (#5) → 35.24 / 68.50 (#2) | 1,397.46 / 2,593.01 (#13) → 1,261.99 / 2,031.67 (#2) |
| Packed | 2–16 | 3,859,101 → 3,580,756 | 5,737,236 (#12) → 5,328,096 (#12) | 93.42 / 235.38 (#13) → 95.10 / 364.35 (#7) | 1,328.47 / 3,159.59 (#13) → 1,214.45 / 2,243.12 (#7) |
| Transfer | 2–16 | 304,202 → 280,015 | 1,601,457 (#2) → 1,520,500 (#2) | 3.97 / 22.07 (#2) → 3.42 / 17.30 (#2) | 712.35 / 4,718.31 (#2) → 702.42 / 5,173.72 (#2) |
| sprites | 2–16 | 3,304,760 → 2,842,431 | 5,976,162 (#12) → 5,119,391 (#12) | 16.67 / 49.74 (#12) → 17.52 / 55.43 (#2) | 4,091.06 / 8,772.04 (#13) → 4,422.09 / 9,970.22 (#13) |
| limits | 2–16 | 1,560,344 → 1,331,141 | 5,289,587 (#4) → 4,451,716 (#4) | 11.92 / 68.79 (#4) → 7.74 / 40.78 (#4) | 516.03 / 2,914.80 (#2) → 508.91 / 3,034.63 (#2) |

</details>

<details>
<summary>Software renderer, all 20 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,699,683 → 3,096,217 | 42.06 / 48.64 → 56.19 / 83.70 | 48.62 / 52.93 → 63.35 / 90.77 |
| vector | 1 | 5,259,845 → 5,233,640 | 56.41 / 67.05 → 75.59 / 92.24 | 60.91 / 73.42 → 90.08 / 132.85 |
| SDK skin | 1 | 39,031,603 → 42,422,127 | 290.81 / 398.12 → 199.49 / 238.35 | 306.78 / 402.56 → 215.57 / 254.73 |
| draws | 1 | 4,860,951 → 3,987,083 | 34.57 / 45.74 → 45.27 / 55.18 | 46.12 / 55.86 → 55.37 / 64.05 |
| textures | 1 | 16,554,754 → 17,864,911 | 89.67 / 138.38 → 92.72 / 146.95 | 111.31 / 172.53 → 123.02 / 185.82 |
| sas | 1 | 3,488,988 → 3,748,484 | 39.10 / 56.45 → 41.44 / 52.57 | 44.58 / 63.84 → 48.67 / 56.81 |
| calls | 1 | 13,193,658 → 13,839,815 | 153.99 / 192.91 → 136.89 / 148.00 | 162.46 / 209.89 → 142.11 / 156.84 |
| geometry | 1 | 10,228,850 → 10,194,660 | 112.91 / 142.13 → 100.50 / 119.71 | 129.86 / 160.57 → 116.38 / 132.39 |
| vag | 1 | 3,895,637 → 3,542,527 | 60.72 / 76.98 → 50.69 / 78.69 | 69.89 / 82.53 → 60.13 / 97.61 |
| atrac | 1 | 2,630,262 → 2,606,699 | 39.50 / 44.86 → 74.79 / 182.64 | 44.46 / 51.50 → 80.88 / 186.81 |
| Direct | 1 | 108,661,585 → 108,655,639 | 619.95 / 775.55 → 642.56 / 821.84 | 623.48 / 782.05 → 643.91 / 824.58 |
| Queued | 1 | 108,770,922 → 108,825,362 | 489.59 / 553.75 → 413.66 / 531.99 | 490.78 / 553.84 → 416.33 / 533.26 |
| Packed | 1 | 146,601,940 → 146,604,449 | 703.65 / 1,056.83 → 512.99 / 541.19 | 713.51 / 1,069.79 → 521.55 / 551.14 |
| Transfer | 1 | 10,541,530 → 10,605,362 | 50.03 / 63.74 → 45.89 / 48.37 | 55.99 / 66.31 → 49.95 / 53.99 |
| sprites | 1 | 40,849,888 → 10,560,946 | 100.88 / 124.69 → 86.90 / 95.40 | 117.03 / 140.21 → 111.76 / 128.25 |
| limits | 1 | 2,041,374 → 2,283,755 | 53.96 / 68.89 → 53.14 / 102.70 | 61.87 / 81.13 → 61.36 / 110.42 |
| wide | 1 | 48,906,053 → 49,862,451 | 544.31 / 693.99 → 469.28 / 534.69 | 552.57 / 703.05 → 476.88 / 544.93 |
| recompile | 1 | 49,166,884 → 49,002,475 | 495.21 / 539.52 → 442.03 / 556.29 | 507.02 / 561.56 → 449.27 / 564.66 |
| spread | 1 | 98,708,569 → 98,661,355 | 677.86 / 843.24 → 737.55 / 922.45 | 684.42 / 851.64 → 748.19 / 935.55 |
| late | 1 | 99,836,220 → 98,405,734 | 648.06 / 678.08 → 645.24 / 684.76 | 653.30 / 685.91 → 652.84 / 689.24 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 1,756,472 → 2,526,030 | 2,653,326 (#15) → 3,087,738 (#12) | 3.42 / 10.13 (#4) → 3.88 / 17.72 (#14) | 4.68 / 15.12 (#4) → 4.92 / 21.47 (#2) |
| vector | 2–16 | 3,975,866 → 3,842,521 | 7,455,621 (#12) → 6,858,088 (#12) | 9.07 / 40.36 (#2) → 9.24 / 22.79 (#12) | 9.62 / 43.63 (#2) → 10.67 / 27.81 (#16) |
| SDK skin | 2–16 | 36,018,658 → 37,250,169 | 37,131,630 (#6) → 39,026,300 (#13) | 151.03 / 368.14 (#11) → 122.90 / 296.12 (#8) | 154.72 / 371.93 (#11) → 125.78 / 312.64 (#8) |
| draws | 2–16 | 3,205,284 → 2,899,959 | 5,452,929 (#12) → 5,005,008 (#12) | 11.31 / 43.90 (#12) → 17.18 / 64.48 (#12) | 12.31 / 43.99 (#12) → 18.20 / 66.77 (#12) |
| textures | 2–16 | 12,424,292 → 16,837,020 | 14,363,933 (#13) → 20,045,987 (#15) | 33.17 / 68.88 (#2) → 47.42 / 87.11 (#13) | 41.67 / 81.18 (#10) → 55.32 / 88.84 (#13) |
| sas | 2–16 | 2,320,721 → 2,526,159 | 2,543,581 (#13) → 3,218,980 (#5) | 2.88 / 7.09 (#2) → 3.07 / 10.76 (#2) | 3.23 / 8.86 (#2) → 3.61 / 14.12 (#2) |
| calls | 2–16 | 1,226,422 → 1,248,633 | 2,003,554 (#12) → 1,721,323 (#14) | 2.95 / 8.73 (#2) → 2.88 / 11.32 (#2) | 3.40 / 9.94 (#2) → 3.71 / 19.71 (#3) |
| geometry | 2–16 | 7,750,565 → 7,751,121 | 7,882,572 (#8) → 7,823,360 (#2) | 30.05 / 53.83 (#7) → 30.76 / 58.27 (#8) | 30.51 / 54.01 (#7) → 31.36 / 58.48 (#8) |
| vag | 2–16 | 2,670,898 → 2,650,688 | 3,619,283 (#5) → 2,967,606 (#6) | 3.86 / 11.73 (#2) → 3.67 / 9.65 (#2) | 5.38 / 74.21 (#7) → 4.20 / 15.54 (#2) |
| atrac | 2–16 | 1,108,548 → 1,087,963 | 1,306,213 (#8) → 1,342,708 (#2) | 3.94 / 8.51 (#2) → 4.65 / 25.33 (#2) | 4.68 / 14.23 (#13) → 5.20 / 27.88 (#2) |
| Direct | 2–16 | 110,668,113 → 109,455,643 | 169,698,752 (#12) → 169,712,063 (#12) | 406.30 / 758.60 (#12) → 437.01 / 927.99 (#4) | 407.19 / 758.62 (#12) → 438.38 / 929.09 (#4) |
| Queued | 2–16 | 109,426,943 → 109,484,840 | 169,721,792 (#12) → 169,741,687 (#12) | 401.30 / 722.16 (#12) → 314.13 / 498.37 (#12) | 402.56 / 722.19 (#12) → 315.78 / 498.36 (#12) |
| Packed | 2–16 | 148,718,288 → 148,815,402 | 216,740,745 (#12) → 217,174,492 (#12) | 553.35 / 865.44 (#12) → 490.48 / 896.46 (#16) | 554.97 / 865.77 (#12) → 491.92 / 896.55 (#16) |
| Transfer | 2–16 | 880,464 → 819,227 | 1,137,664 (#10) → 1,615,632 (#4) | 1.93 / 9.67 (#2) → 1.99 / 9.05 (#2) | 2.24 / 11.90 (#2) → 2.51 / 10.67 (#2) |
| sprites | 2–16 | 44,888,168 → 15,499,860 | 85,445,677 (#12) → 25,659,990 (#12) | 70.09 / 140.73 (#11) → 64.43 / 134.58 (#12) | 88.96 / 171.20 (#11) → 85.68 / 172.76 (#12) |
| limits | 2–16 | 3,818,452 → 3,896,117 | 13,086,214 (#4) → 13,052,334 (#4) | 12.90 / 61.93 (#4) → 11.48 / 59.01 (#4) | 13.58 / 64.16 (#8) → 12.13 / 60.62 (#8) |
| wide | 2–16 | 1,088,940 → 1,018,633 | 1,715,042 (#4) → 1,985,293 (#6) | 4.55 / 15.34 (#2) → 5.76 / 51.96 (#3) | 5.15 / 16.83 (#2) → 6.75 / 66.89 (#3) |
| recompile | 2–16 | 1,466,915 → 1,592,137 | 4,089,723 (#9) → 4,482,457 (#9) | 8.93 / 81.18 (#9) → 8.30 / 69.25 (#9) | 9.54 / 81.23 (#9) → 8.64 / 69.36 (#9) |
| spread | 2–16 | 20,374,226 → 20,419,587 | 98,076,065 (#4) → 98,710,019 (#4) | 189.89 / 937.10 (#2) → 191.98 / 805.07 (#4) | 191.23 / 954.90 (#2) → 192.91 / 806.66 (#4) |
| late | 2–16 | 20,543,657 → 20,082,166 | 98,390,785 (#4) → 97,705,129 (#4) | 176.62 / 689.44 (#4) → 181.09 / 659.59 (#4) | 177.80 / 689.51 (#4) → 182.61 / 662.84 (#4) |

</details>

## Projection after clipping

The three pairs use the GLES `geometry` input. Project compares
off with `--project`. Add mapping compares `--project` with
`--project --mapped`. Project and map compares off with both.
These are separate runs. On its own projection reduced the later
mean by 2,657 instructions, while the slowest host CPU sample
rose from 30.87 to 47.16 ms. The [copy trace](PROJECTION.md)
and [call placement control](BLOCKS.md#when-a-different-link-changes-translated-calls)
separate the work saved at submission from a link effect on
other inputs.

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| project | 1 | 4,937,796 → 4,935,131 | 126.22 / 140.13 → 108.40 / 118.88 | 137.15 / 159.78 → 114.28 / 126.00 |
| add mapping | 1 | 4,935,118 → 4,934,995 | 105.11 / 156.60 → 119.89 / 180.44 | 106.47 / 157.43 → 121.63 / 184.09 |
| project and map | 1 | 4,937,809 → 4,935,039 | 136.51 / 175.04 → 113.21 / 137.23 | 153.16 / 218.66 → 114.73 / 138.41 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| project | 2–16 | 1,229,652 → 1,226,995 | 2,299,551 (#2) → 2,296,883 (#2) | 17.06 / 30.87 (#2) → 18.09 / 47.16 (#8) | 358.30 / 1,050.95 (#11) → 318.67 / 1,258.01 (#2) |
| add mapping | 2–16 | 1,227,098 → 1,226,919 | 2,297,007 (#2) → 2,296,806 (#2) | 15.04 / 29.65 (#2) → 14.18 / 33.20 (#2) | 276.96 / 862.49 (#2) → 290.89 / 1,533.39 (#2) |
| project and map | 2–16 | 1,229,730 → 1,226,841 | 2,299,601 (#2) → 2,296,822 (#2) | 16.04 / 50.33 (#8) → 17.07 / 47.12 (#2) | 290.17 / 751.87 (#2) → 262.51 / 685.26 (#2) |

## Generated vertex loop

Step compares off with [`--vertexstep`](STRIDES.md). Step after
both adds `--vertexstep` to `--mapped --decode`. All eight pairs
use GLES. The two timing builds in each pair have identical
settings and ELF input.

On pictures 2–16, step alone removed about 88,800 instructions
per picture on the direct and queued strips and 84,500 on
packed strips. The same pattern remained after enabling the
two upload switches. SDK skin is a control. Its decoder did
not use the new addressing mode. Differences of 117 and 175
instructions per picture there are too small to attribute
to the generated loop.

On direct strips the later peak CPU sample increased from
100.87 to 134.43 ms for step alone. When both upload switches
were enabled it fell from 154.62 to 106.97 ms. Both packed
comparisons had lower CPU means and peaks. Compare these with
the [separate counts for the decoder](STRIDES.md#measured-on-gles)
before drawing conclusions about the rest of the picture.

<details>
<summary>Direct, queued, packed and SDK skin, with and without the two upload switches</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| Direct step | 1 | 5,446,504 → 5,360,345 | 149.87 / 221.30 → 99.15 / 122.39 | 155.95 / 236.94 → 102.35 / 123.42 |
| Direct step after both | 1 | 5,253,045 → 5,168,273 | 117.46 / 128.82 → 178.21 / 241.08 | 121.97 / 133.61 → 179.93 / 243.50 |
| Queued step | 1 | 5,597,602 → 5,512,782 | 98.82 / 111.53 → 132.85 / 184.79 | 103.21 / 115.62 → 136.58 / 192.14 |
| Queued step after both | 1 | 5,421,597 → 5,336,692 | 116.27 / 131.78 → 103.20 / 119.18 | 118.09 / 133.45 → 105.77 / 124.60 |
| Packed step | 1 | 7,822,412 → 7,749,197 | 148.81 / 172.74 → 182.58 / 248.22 | 156.01 / 174.91 → 186.90 / 253.92 |
| Packed step after both | 1 | 7,661,871 → 7,588,551 | 168.50 / 270.21 → 167.22 / 231.46 | 172.59 / 271.15 → 171.13 / 236.91 |
| SDK skin step | 1 | 6,466,074 → 6,466,284 | 130.95 / 143.87 → 119.30 / 139.36 | 135.13 / 148.56 → 121.73 / 143.20 |
| SDK skin step after both | 1 | 6,424,510 → 6,424,624 | 156.31 / 228.18 → 135.73 / 152.34 | 162.91 / 230.80 → 141.96 / 157.79 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Direct step | 2–16 | 2,040,780 → 1,951,961 | 3,035,549 (#2) → 2,950,066 (#2) | 34.84 / 100.87 (#2) → 46.26 / 134.43 (#9) | 1,214.68 / 2,338.55 (#13) → 1,332.36 / 2,715.35 (#13) |
| Direct step after both | 2–16 | 1,841,040 → 1,752,203 | 2,843,400 (#2) → 2,757,990 (#2) | 44.20 / 154.62 (#12) → 47.66 / 106.97 (#12) | 1,271.17 / 2,231.59 (#13) → 1,380.97 / 3,456.43 (#2) |
| Queued step | 2–16 | 2,034,390 → 1,945,551 | 3,030,538 (#2) → 2,945,084 (#2) | 33.90 / 77.46 (#12) → 42.25 / 99.17 (#12) | 1,142.91 / 1,703.22 (#2) → 1,182.79 / 2,132.45 (#2) |
| Queued step after both | 2–16 | 1,850,947 → 1,762,119 | 2,854,485 (#2) → 2,769,075 (#2) | 42.55 / 91.28 (#12) → 38.83 / 102.25 (#14) | 1,177.50 / 2,156.84 (#13) → 1,172.26 / 1,975.00 (#2) |
| Packed step | 2–16 | 3,859,061 → 3,774,585 | 5,737,216 (#12) → 5,614,133 (#12) | 69.21 / 147.24 (#3) → 63.85 / 120.48 (#3) | 1,159.23 / 1,956.77 (#2) → 1,118.42 / 1,777.68 (#13) |
| Packed step after both | 2–16 | 3,692,403 → 3,607,660 | 5,484,867 (#12) → 5,361,077 (#12) | 69.47 / 259.03 (#2) → 64.06 / 164.30 (#11) | 1,164.02 / 1,846.08 (#13) → 1,133.62 / 1,761.32 (#16) |
| SDK skin step | 2–16 | 1,667,579 → 1,667,462 | 2,715,610 (#2) → 2,715,610 (#2) | 24.11 / 57.11 (#2) → 22.00 / 85.43 (#2) | 905.43 / 1,753.60 (#2) → 872.94 / 1,594.69 (#2) |
| SDK skin step after both | 2–16 | 1,626,025 → 1,625,850 | 2,674,065 (#2) → 2,673,994 (#2) | 30.88 / 94.93 (#2) → 22.30 / 62.01 (#2) | 865.48 / 1,770.00 (#2) → 840.95 / 1,927.37 (#2) |

</details>
