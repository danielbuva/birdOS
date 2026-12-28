# Paired measurements without source probes

These pairs used the [earlier provider headers](README.md#which-build-was-measured).
Use each candidate with its own control.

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
* Time A and B in the order **A B B A A B B A** for 167 pairs.
  Another [16 pairs](#reversing-the-upload-order) start with B.
  Together these cover 5,856 counted and 23,424 timed picture
  intervals. No lab builds or other benchmark runs were active
  at the same time. CPU and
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
call layouts use the software renderer. Direct strips, small
draws and large rectangles use GLES. For `sprites` the mean count on
2–16 changed by only 15 instructions while the slowest CPU
sample went from 25.70 to 61.11 ms. Do not assign that kind of
clock difference to a patch on one trial.

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| Direct | 1 | 5,445,069 → 5,445,117 | 115.49 / 122.27 → 131.83 / 203.68 | 117.17 / 124.41 → 133.97 / 205.10 |
| wide | 1 | 48,887,400 → 49,044,258 | 537.98 / 673.49 → 599.84 / 763.71 | 547.63 / 682.46 → 615.25 / 778.12 |
| spread | 1 | 98,746,562 → 99,371,146 | 692.73 / 865.25 → 713.23 / 765.92 | 702.97 / 868.17 → 718.95 / 774.70 |
| draws | 1 | 5,667,074 → 5,667,061 | 77.84 / 99.65 → 66.40 / 75.87 | 82.34 / 101.71 → 69.06 / 77.78 |
| sprites | 1 | 5,815,015 → 5,815,015 | 77.19 / 101.12 → 134.58 / 205.90 | 79.60 / 103.77 → 138.34 / 209.97 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Direct | 2–16 | 2,040,809 → 2,040,777 | 3,035,476 (#2) → 3,035,515 (#2) | 43.26 / 91.59 (#4) → 37.36 / 74.88 (#11) | 1,218.13 / 1,927.73 (#2) → 1,226.31 / 2,172.40 (#13) |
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

## Expanding rectangles

Expand compares off with [`--rects`](RECTANGLES.md). Add mapping
compares `--rects` with `--rects --mapped`. Expand and map compares
off with both. The two software rows use `--rects` alone. All
other rows use GLES. Geometry is the triangle control.

* On `sprites`, expansion alone cut the later mean instruction
  count by 462,936 (14.0%). The peak on picture 12 fell from
  5,976,167 to 5,107,904. Peak host CPU rose from 36.42 to
  54.19 ms. With both changes the mean count fell by 463,090,
  and peak CPU was 28.61 → 28.70 ms.
* In the separate comparison of mapping after expansion,
  the later mean changed by only 203 instructions on `sprites`.
  The [20,316,160 bytes sent through mappings](RECTANGLES.md#where-the-bytes-went)
  bypassed the local subdata upload. This CPU measurement ends at
  the swap on the emulation thread.
* Texture draw counts fell only 7,644 instructions per picture
  with expansion alone. The CPU mean and peak rose in all
  three texture comparisons. A device test needs both small
  batches and large ones. Include the drawing thread, stalls
  at map or unmap and the fallback when a buffer grows.

<details>
<summary>Five GLES inputs in three configurations and two software-renderer controls</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| draws expand | 1 | 5,667,061 → 5,648,639 | 114.38 / 146.42 → 84.13 / 111.76 | 118.61 / 152.29 → 86.79 / 112.63 |
| draws add mapping | 1 | 5,648,696 → 5,648,547 | 113.66 / 217.95 → 79.55 / 121.42 | 121.99 / 240.84 → 83.78 / 121.42 |
| draws expand and map | 1 | 5,667,061 → 5,648,455 | 72.24 / 83.90 → 64.27 / 73.04 | 75.85 / 87.40 → 68.25 / 78.80 |
| textures expand | 1 | 14,215,800 → 14,207,366 | 115.15 / 134.33 → 108.63 / 130.71 | 119.77 / 141.87 → 113.50 / 139.48 |
| textures add mapping | 1 | 14,207,366 → 14,207,230 | 103.37 / 125.42 → 106.45 / 124.44 | 105.20 / 128.44 → 110.88 / 132.38 |
| textures expand and map | 1 | 14,215,800 → 14,207,035 | 105.64 / 131.27 → 85.28 / 92.50 | 108.62 / 132.35 → 88.58 / 93.51 |
| geometry expand | 1 | 4,937,809 → 4,938,037 | 121.82 / 173.51 → 94.88 / 102.98 | 125.04 / 174.91 → 97.68 / 104.58 |
| geometry add mapping | 1 | 4,938,098 → 4,937,905 | 95.46 / 106.66 → 95.78 / 127.93 | 99.76 / 113.94 → 97.50 / 127.98 |
| geometry expand and map | 1 | 4,937,809 → 4,937,918 | 102.33 / 119.27 → 118.04 / 194.51 | 104.41 / 120.86 → 125.75 / 216.67 |
| sprites expand | 1 | 5,815,015 → 5,381,037 | 114.24 / 181.20 → 121.24 / 231.35 | 117.67 / 181.34 → 127.84 / 248.87 |
| sprites add mapping | 1 | 5,381,037 → 5,380,901 | 105.84 / 125.57 → 89.34 / 103.72 | 110.06 / 127.99 → 91.62 / 108.87 |
| sprites expand and map | 1 | 5,815,059 → 5,380,901 | 106.57 / 120.60 → 106.19 / 127.13 | 110.85 / 121.95 → 110.05 / 131.91 |
| limits expand | 1 | 3,226,656 → 3,225,959 | 92.29 / 136.81 → 96.41 / 113.68 | 97.31 / 141.68 → 102.61 / 120.50 |
| limits add mapping | 1 | 3,225,959 → 3,225,823 | 87.16 / 94.36 → 111.64 / 175.03 | 93.67 / 100.71 → 119.02 / 192.32 |
| limits expand and map | 1 | 3,226,656 → 3,225,823 | 78.13 / 95.11 → 97.04 / 133.65 | 81.63 / 95.30 → 103.10 / 134.09 |
| sprites software | 1 | 21,897,617 → 18,161,685 | 91.62 / 106.63 → 111.50 / 138.27 | 112.37 / 121.01 → 128.32 / 159.98 |
| limits software | 1 | 2,051,015 → 2,041,002 | 45.59 / 53.17 → 44.22 / 55.38 | 53.88 / 60.30 → 52.39 / 63.79 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| draws expand | 2–16 | 3,389,151 → 3,369,424 | 6,142,325 (#12) → 6,105,103 (#12) | 15.27 / 59.98 (#12) → 15.82 / 90.76 (#12) | 858.28 / 4,469.41 (#3) → 862.10 / 4,847.83 (#2) |
| draws add mapping | 2–16 | 3,369,432 → 3,369,347 | 6,105,612 (#12) → 6,105,308 (#12) | 13.53 / 56.33 (#12) → 11.87 / 35.28 (#12) | 991.22 / 5,897.03 (#2) → 920.40 / 5,462.34 (#2) |
| draws expand and map | 2–16 | 3,389,099 → 3,369,265 | 6,142,565 (#12) → 6,105,294 (#12) | 12.06 / 46.91 (#12) → 10.18 / 26.79 (#2) | 801.43 / 4,191.65 (#2) → 789.39 / 3,992.10 (#2) |
| textures expand | 2–16 | 12,538,196 → 12,530,552 | 13,339,979 (#16) → 13,337,816 (#16) | 25.39 / 47.17 (#2) → 29.68 / 102.26 (#8) | 668.54 / 1,093.94 (#2) → 672.04 / 1,219.03 (#2) |
| textures add mapping | 2–16 | 12,531,586 → 12,532,470 | 13,334,249 (#16) → 13,336,416 (#16) | 30.81 / 71.31 (#16) → 36.47 / 119.71 (#15) | 686.96 / 1,535.90 (#3) → 698.83 / 1,309.22 (#15) |
| textures expand and map | 2–16 | 12,537,608 → 12,532,035 | 13,343,901 (#16) → 13,340,560 (#16) | 26.75 / 53.43 (#2) → 28.92 / 91.01 (#12) | 689.03 / 1,171.41 (#2) → 680.51 / 1,239.64 (#2) |
| geometry expand | 2–16 | 1,229,642 → 1,229,974 | 2,299,601 (#2) → 2,299,841 (#2) | 16.52 / 85.70 (#2) → 14.71 / 38.69 (#2) | 277.28 / 870.04 (#2) → 306.67 / 772.90 (#2) |
| geometry add mapping | 2–16 | 1,229,849 → 1,229,810 | 2,299,841 (#2) → 2,299,710 (#2) | 13.41 / 38.70 (#3) → 14.30 / 26.76 (#2) | 293.41 / 877.65 (#2) → 276.75 / 842.30 (#2) |
| geometry expand and map | 2–16 | 1,229,598 → 1,229,756 | 2,299,601 (#2) → 2,299,710 (#2) | 16.47 / 30.48 (#6) → 18.79 / 72.22 (#2) | 283.19 / 868.15 (#2) → 311.63 / 1,356.79 (#2) |
| sprites expand | 2–16 | 3,304,751 → 2,841,815 | 5,976,167 (#12) → 5,107,904 (#12) | 12.08 / 36.42 (#2) → 14.11 / 54.19 (#12) | 3,876.36 / 8,651.44 (#13) → 3,681.60 / 10,782.33 (#13) |
| sprites add mapping | 2–16 | 2,841,856 → 2,841,653 | 5,108,024 (#12) → 5,107,827 (#12) | 11.26 / 43.89 (#7) → 10.32 / 29.13 (#3) | 3,426.54 / 7,230.47 (#13) → 3,346.99 / 5,881.76 (#13) |
| sprites expand and map | 2–16 | 3,304,766 → 2,841,676 | 5,975,877 (#12) → 5,107,895 (#12) | 11.95 / 28.61 (#4) → 10.88 / 28.70 (#2) | 3,414.30 / 6,594.99 (#13) → 3,472.41 / 6,528.92 (#13) |
| limits expand | 2–16 | 1,560,323 → 1,332,532 | 5,289,587 (#4) → 4,437,343 (#4) | 12.34 / 75.38 (#4) → 10.51 / 48.73 (#4) | 492.70 / 2,553.52 (#2) → 507.85 / 3,019.86 (#3) |
| limits add mapping | 2–16 | 1,332,523 → 1,332,421 | 4,437,343 (#4) → 4,436,801 (#4) | 9.22 / 53.37 (#4) → 9.60 / 75.94 (#2) | 491.44 / 2,890.92 (#2) → 472.35 / 2,603.02 (#2) |
| limits expand and map | 2–16 | 1,560,298 → 1,332,404 | 5,289,587 (#4) → 4,436,801 (#4) | 10.12 / 49.23 (#4) → 8.91 / 49.84 (#4) | 513.00 / 2,978.13 (#2) → 516.28 / 2,557.44 (#3) |
| sprites software | 2–16 | 19,588,471 → 22,534,151 | 35,266,374 (#12) → 51,151,470 (#12) | 73.26 / 185.53 (#12) → 71.06 / 137.38 (#12) | 89.47 / 242.51 (#12) → 88.54 / 200.73 (#12) |
| limits software | 2–16 | 4,049,590 → 4,169,894 | 13,051,205 (#4) → 13,046,311 (#4) | 12.06 / 49.59 (#4) → 15.15 / 63.00 (#4) | 12.49 / 49.59 (#4) → 15.49 / 63.00 (#4) |

</details>

## Straight GE copies

Compare off with [`--transfer`](COPIES.md#straight-ge-transfers)
on the transfer ELF. The [inclusive trace](COPIES.md#four-repeats-per-build)
put the reduction outside memory tracking at 17,840 instructions
on each picture. That trace is specific to GE commands. The
measurement here covers the whole emulation thread, including
work before and after the transfers.

On GLES the later mean fell by 17,830 instructions and the CPU
peak fell from 18.71 to 14.22 ms. On software rendering the
later CPU peak rose from 9.83 to 10.65 ms. Picture 1 used
347,706 more instructions with software rendering. Neither
renderer improved its worst later wall time. All transferred
bytes still need to be written.

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| GLES | 1 | 9,713,583 → 9,701,408 | 87.33 / 91.86 → 90.08 / 133.22 | 92.55 / 97.12 → 91.78 / 136.78 |
| Software | 1 | 8,622,241 → 8,969,947 | 58.21 / 79.03 → 48.25 / 53.36 | 67.89 / 107.18 → 55.59 / 62.08 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| GLES | 2–16 | 304,200 → 286,370 | 1,601,478 (#2) → 1,583,643 (#2) | 3.49 / 18.71 (#3) → 3.06 / 14.22 (#2) | 577.73 / 3,765.31 (#2) → 564.33 / 4,043.16 (#2) |
| Software | 2–16 | 923,927 → 851,512 | 1,864,108 (#2) → 1,610,695 (#15) | 1.82 / 9.83 (#2) → 2.11 / 10.65 (#2) | 2.20 / 11.16 (#2) → 2.42 / 12.03 (#2) |

## Weighted vertex uploads

Each pair starts with both switches off. Map enables
[`--mapped`](STREAMS.md#write-to-a-mapped-vertex-buffer).
Decode enables `--decode`. Both enables the two together.
Leave `--vertexstep` off for all these comparisons. Each uses
the GLES renderer.

* Mapping alone changed the later means by at most 207
  emulation-thread instructions per picture. Mapping affects the
  upload on the drawing thread. Profile both threads on hardware.
* On the direct strips, decoding alone removed 199,627
  instructions per later picture. Both switches together
  removed 199,765. This agrees with the
  [large copy trace](STREAMS.md#both-switches-together).
  In all eight comparisons with direct decoding, across the
  four inputs, the later mean and peak CPU samples **increased**
  on the host. In a [second pass](#reversing-the-upload-order)
  this held for decoding alone. With mapping as well, only
  Direct repeated both increases.
* Packed strips with both switches went from 3,858,999 to
  3,692,330 instructions per later picture. CPU rose from
  64.68 to 98.17 ms on average and from 200.35 to 340.44 ms
  at the peak. The extra [stores to mapped
  memory](STREAMS.md#stores-to-driver-memory) deserve a device
  check. These runs do not establish the cause of a clock change.

<details>
<summary>The three upload comparisons for four weighted inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| Direct map | 1 | 5,445,117 → 5,444,981 | 100.53 / 113.86 → 143.65 / 209.46 | 103.13 / 115.15 → 147.38 / 214.34 |
| Queued map | 1 | 5,597,646 → 5,597,466 | 130.73 / 171.22 → 130.09 / 166.10 | 134.01 / 172.38 → 133.09 / 167.23 |
| Packed map | 1 | 7,822,412 → 7,822,276 | 189.15 / 300.49 → 152.43 / 182.46 | 191.07 / 301.42 → 157.51 / 188.41 |
| SDK skin map | 1 | 6,465,993 → 6,465,846 | 205.74 / 276.74 → 130.96 / 167.08 | 212.28 / 285.31 → 133.92 / 173.84 |
| Direct decode | 1 | 5,445,117 → 5,253,146 | 114.69 / 172.25 → 109.66 / 140.80 | 119.11 / 177.86 → 113.67 / 146.08 |
| Queued decode | 1 | 5,597,646 → 5,421,742 | 115.98 / 119.25 → 184.72 / 309.50 | 122.23 / 125.40 → 192.55 / 315.93 |
| Packed decode | 1 | 7,822,412 → 7,662,031 | 154.07 / 167.03 → 179.27 / 212.87 | 157.10 / 171.42 → 181.26 / 216.68 |
| SDK skin decode | 1 | 6,465,934 → 6,424,523 | 110.91 / 144.53 → 126.25 / 191.47 | 113.11 / 147.33 → 130.83 / 203.65 |
| Direct both | 1 | 5,445,069 → 5,253,045 | 115.96 / 162.29 → 98.57 / 105.41 | 118.41 / 162.94 → 102.75 / 112.37 |
| Queued both | 1 | 5,597,646 → 5,421,597 | 110.39 / 135.25 → 117.19 / 132.47 | 115.08 / 144.89 → 122.36 / 133.48 |
| Packed both | 1 | 7,822,467 → 7,661,827 | 154.42 / 182.48 → 202.84 / 364.04 | 156.57 / 185.13 → 208.46 / 372.87 |
| SDK skin both | 1 | 6,465,951 → 6,424,374 | 165.40 / 307.31 → 128.05 / 197.30 | 168.62 / 314.46 → 130.61 / 198.08 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Direct map | 2–16 | 2,040,858 → 2,040,651 | 3,035,476 (#2) → 3,035,340 (#2) | 37.45 / 91.93 (#8) → 30.65 / 78.16 (#2) | 1,220.75 / 1,879.93 (#3) → 1,241.51 / 2,518.99 (#2) |
| Queued map | 2–16 | 2,034,389 → 2,034,235 | 3,030,489 (#2) → 3,030,358 (#2) | 66.27 / 752.31 (#15) → 48.26 / 169.38 (#12) | 1,248.34 / 2,177.22 (#2) → 1,461.38 / 4,064.66 (#13) |
| Packed map | 2–16 | 3,859,003 → 3,858,921 | 5,737,477 (#12) → 5,737,072 (#12) | 70.93 / 141.47 (#12) → 77.79 / 285.31 (#6) | 1,165.54 / 1,771.30 (#2) → 1,194.56 / 2,246.83 (#2) |
| SDK skin map | 2–16 | 1,667,461 → 1,667,505 | 2,715,605 (#2) → 2,715,469 (#2) | 37.82 / 113.70 (#11) → 24.54 / 82.02 (#5) | 846.26 / 2,686.10 (#2) → 837.03 / 1,563.77 (#2) |
| Direct decode | 2–16 | 2,040,777 → 1,841,150 | 3,035,476 (#2) → 2,843,536 (#2) | 37.89 / 79.79 (#12) → 47.47 / 160.32 (#16) | 1,248.82 / 1,856.97 (#2) → 1,223.52 / 1,894.72 (#13) |
| Queued decode | 2–16 | 2,034,387 → 1,851,119 | 3,030,489 (#2) → 2,854,616 (#2) | 40.16 / 115.37 (#5) → 47.60 / 147.64 (#2) | 1,989.18 / 4,612.87 (#13) → 1,950.32 / 5,076.81 (#13) |
| Packed decode | 2–16 | 3,859,072 → 3,692,393 | 5,737,216 (#12) → 5,485,341 (#12) | 75.13 / 183.44 (#13) → 78.35 / 257.25 (#16) | 1,286.77 / 2,640.61 (#13) → 1,281.63 / 2,903.84 (#14) |
| SDK skin decode | 2–16 | 1,667,667 → 1,626,069 | 2,715,799 (#2) → 2,674,222 (#2) | 21.81 / 41.62 (#11) → 22.77 / 47.94 (#10) | 737.56 / 1,295.25 (#2) → 759.59 / 1,908.29 (#3) |
| Direct both | 2–16 | 2,040,794 → 1,841,029 | 3,035,494 (#2) → 2,843,400 (#2) | 38.33 / 97.86 (#2) → 39.45 / 139.15 (#8) | 1,282.58 / 2,159.54 (#3) → 1,295.16 / 2,261.29 (#13) |
| Queued both | 2–16 | 2,034,378 → 1,850,957 | 3,030,528 (#2) → 2,854,485 (#2) | 32.74 / 74.32 (#9) → 35.73 / 91.89 (#11) | 1,203.24 / 2,017.47 (#2) → 1,181.97 / 2,020.10 (#2) |
| Packed both | 2–16 | 3,858,999 → 3,692,330 | 5,737,477 (#12) → 5,484,944 (#12) | 64.68 / 200.35 (#3) → 98.17 / 340.44 (#12) | 1,296.87 / 2,623.73 (#13) → 1,189.04 / 2,145.21 (#2) |
| SDK skin both | 2–16 | 1,667,584 → 1,625,852 | 2,715,610 (#2) → 2,674,081 (#2) | 18.63 / 57.28 (#2) → 20.43 / 65.37 (#6) | 790.91 / 2,456.58 (#2) → 753.94 / 1,445.22 (#2) |

</details>

### Check the order of the four rounds

One slow picture can change a mean. The queued map control, for
example, reached 752.31 ms on picture 15. This table keeps every
sample and shows the median too. Each column uses pictures 2–16.

* **Rounds lower** counts the rounds whose mean CPU time was
  lower with the experiment. **Pictures lower** compares each
  picture with the same number in the other build in that round.
  The 60 pairs share four process runs per build.
* The last column gives the change in mean ms within each round,
  candidate minus control. The order is AB, BA, AB, BA. Positive
  means higher CPU time with the experiment. This is a check
  on variation across runs. It gives no statistical guarantee.

| Input | Switches | Median CPU ms | Rounds lower | Pictures lower | Four changes in mean CPU ms |
|---|---|---:|---:|---:|---|
| Direct | Map | 32.89 → 27.26 | 3/4 | 37/60 | -5.06 / -15.07 / -9.78 / +2.73 |
| Queued | Map | 44.05 → 35.40 | 2/4 | 38/60 | -6.97 / +0.07 / +39.47 / -104.61 |
| Packed | Map | 65.07 → 59.45 | 2/4 | 23/60 | +26.77 / -22.72 / -6.66 / +30.04 |
| SDK skin | Map | 33.86 → 22.48 | 3/4 | 46/60 | -9.20 / -39.95 / +9.71 / -13.67 |
| Direct | Decode | 35.04 → 43.32 | 0/4 | 21/60 | +8.39 / +8.18 / +18.39 / +3.37 |
| Queued | Decode | 34.46 → 39.31 | 0/4 | 22/60 | +9.03 / +19.18 / +0.66 / +0.91 |
| Packed | Decode | 63.16 → 74.08 | 2/4 | 26/60 | -0.24 / -20.10 / +9.55 / +23.68 |
| SDK skin | Decode | 21.72 → 21.04 | 1/4 | 28/60 | +3.98 / -7.65 / +0.91 / +6.62 |
| Direct | Both | 33.15 → 32.07 | 2/4 | 32/60 | -2.00 / -2.68 / +2.67 / +6.50 |
| Queued | Both | 27.48 → 30.71 | 1/4 | 22/60 | +1.87 / -6.03 / +12.32 / +3.79 |
| Packed | Both | 54.26 → 88.82 | 0/4 | 15/60 | +37.71 / +93.79 / +2.01 / +0.45 |
| SDK skin | Both | 16.24 → 16.68 | 1/4 | 27/60 | +0.99 / +10.79 / +1.90 / -6.49 |

Direct and queued strips with decoding alone and packed strips
with both switches had higher means in **all four rounds**.
Keep those cases in a hardware test even if a combined build
has a lower instruction count.

## Translated calls and exits

These are the four larger [call layouts](BLOCKS.md#reach-of-the-indirect-lookup)
on the software renderer. Wide uses 1,024 targets, recompile adds
invalidation, and spread and late visit 8,192 targets. Late
introduces a second call loop after the first 6,144 targets.

Each row starts with the unmodified control. Timeout and
dispatch are the isolated [indirect exit](BLOCKS.md#indirect-exits-with-time-left)
and [system call](BLOCKS.md#fall-through-after-a-system-call)
changes. The rows marked 22 and 23 enable the first 22 switches
and those same switches plus `--timeout` respectively.
[All 27](#all-27-switches) includes `--dispatch` too.

On wide, dispatch alone removed 31,361 fixed instructions
**in total** over pictures 2–16, about 2,091 per picture,
with identical block counts. The whole-thread mean in this
run fell by 416,117 instructions per picture. Most of that
difference is outside the change measured in the dispatcher.
Software tile work can move between threads. On recompile
the whole-thread mean actually increased by 295,392 with
dispatch alone.

The first picture of wide took 570.68 → 670.28 ms at the CPU
peak with dispatch alone. The later peak fell from 25.60 to
22.06 ms. The late layout instead had a higher later peak,
1,002.52 → 1,103.94 ms. Check the [isolated instruction and
branch counts](BLOCKS.md#fall-through-after-a-system-call)
before interpreting these clock differences.

<details>
<summary>The four call layouts, first and later pictures</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| wide timeout | 1 | 49,378,193 → 49,053,453 | 659.58 / 1,008.93 → 636.95 / 804.93 | 676.98 / 1,017.19 → 644.47 / 811.33 |
| recompile timeout | 1 | 49,451,509 → 49,453,500 | 567.16 / 696.85 → 552.47 / 714.04 | 575.74 / 706.76 → 560.67 / 728.21 |
| spread timeout | 1 | 98,643,349 → 99,031,803 | 988.76 / 1,599.59 → 705.29 / 777.72 | 995.44 / 1,606.48 → 721.61 / 793.37 |
| late timeout | 1 | 99,274,011 → 98,967,465 | 692.54 / 910.06 → 784.24 / 858.08 | 703.81 / 914.55 → 790.16 / 862.94 |
| wide dispatch | 1 | 49,197,000 → 49,054,675 | 524.14 / 570.68 → 554.40 / 670.28 | 532.00 / 578.33 → 558.84 / 673.50 |
| recompile dispatch | 1 | 49,011,942 → 49,435,558 | 617.28 / 843.56 → 471.79 / 516.01 | 626.23 / 864.53 → 482.15 / 536.81 |
| spread dispatch | 1 | 99,261,117 → 98,761,348 | 802.27 / 958.09 → 775.76 / 853.05 | 814.40 / 984.66 → 786.71 / 869.82 |
| late dispatch | 1 | 98,602,180 → 99,053,716 | 820.20 / 939.83 → 702.56 / 888.79 | 829.18 / 961.09 → 709.27 / 893.30 |
| wide 22 | 1 | 49,358,681 → 48,713,808 | 465.81 / 557.69 → 460.67 / 510.75 | 473.04 / 563.85 → 473.11 / 538.63 |
| recompile 22 | 1 | 49,018,358 → 48,886,337 | 623.63 / 826.19 → 604.05 / 770.07 | 628.25 / 832.82 → 609.43 / 771.87 |
| spread 22 | 1 | 98,556,582 → 98,399,517 | 839.64 / 1,056.57 → 763.75 / 861.92 | 845.88 / 1,058.05 → 771.93 / 868.14 |
| late 22 | 1 | 98,583,356 → 98,274,509 | 657.38 / 708.84 → 662.80 / 686.40 | 664.98 / 718.80 → 666.75 / 691.86 |
| wide 23 | 1 | 48,867,999 → 48,879,952 | 442.98 / 493.89 → 438.67 / 490.33 | 451.65 / 500.30 → 442.98 / 493.11 |
| recompile 23 | 1 | 49,167,282 → 49,276,591 | 533.24 / 655.66 → 698.00 / 1,088.32 | 541.67 / 665.41 → 708.99 / 1,089.80 |
| spread 23 | 1 | 98,961,948 → 98,753,351 | 674.78 / 735.57 → 907.94 / 1,107.57 | 680.27 / 740.88 → 920.73 / 1,118.10 |
| late 23 | 1 | 98,726,063 → 98,636,221 | 874.72 / 1,077.96 → 808.83 / 1,098.52 | 883.20 / 1,087.25 → 818.96 / 1,111.00 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| wide timeout | 2–16 | 960,425 → 1,132,173 | 1,248,060 (#11) → 2,010,842 (#9) | 5.44 / 18.63 (#2) → 4.89 / 22.19 (#2) | 6.00 / 19.93 (#2) → 5.59 / 24.49 (#2) |
| recompile timeout | 2–16 | 1,722,738 → 1,381,320 | 4,346,888 (#9) → 4,584,957 (#9) | 14.26 / 173.85 (#9) → 9.62 / 113.25 (#9) | 15.11 / 173.92 (#9) → 10.14 / 113.33 (#9) |
| spread timeout | 2–16 | 20,624,081 → 20,226,567 | 98,069,891 (#4) → 97,756,095 (#4) | 178.96 / 802.82 (#2) → 199.67 / 920.93 (#4) | 180.29 / 804.02 (#2) → 201.18 / 928.33 (#4) |
| late timeout | 2–16 | 20,288,127 → 20,349,706 | 97,833,901 (#4) → 97,735,346 (#4) | 218.63 / 1,050.05 (#4) → 226.89 / 1,171.17 (#3) | 220.05 / 1,050.41 (#4) → 229.12 / 1,171.91 (#3) |
| wide dispatch | 2–16 | 1,532,345 → 1,116,228 | 1,687,100 (#4) → 2,010,955 (#7) | 5.92 / 25.60 (#4) → 5.80 / 22.06 (#14) | 6.74 / 37.96 (#4) → 6.35 / 26.73 (#14) |
| recompile dispatch | 2–16 | 1,169,043 → 1,464,435 | 3,736,255 (#9) → 4,212,780 (#9) | 10.69 / 111.30 (#9) → 8.58 / 72.11 (#9) | 11.03 / 111.84 (#9) → 9.08 / 75.39 (#9) |
| spread dispatch | 2–16 | 20,503,547 → 20,651,407 | 97,910,615 (#4) → 98,048,542 (#2) | 206.21 / 1,439.77 (#2) → 224.13 / 927.29 (#4) | 211.73 / 1,642.34 (#2) → 226.16 / 928.30 (#4) |
| late dispatch | 2–16 | 20,311,021 → 20,284,711 | 97,833,791 (#4) → 97,882,335 (#4) | 196.28 / 1,002.52 (#2) → 213.64 / 1,103.94 (#4) | 197.86 / 1,003.04 (#2) → 215.25 / 1,107.16 (#4) |
| wide 22 | 2–16 | 1,342,195 → 1,184,916 | 2,007,183 (#16) → 1,991,520 (#4) | 5.26 / 28.18 (#2) → 4.80 / 23.94 (#2) | 6.06 / 39.27 (#2) → 5.26 / 25.72 (#2) |
| recompile 22 | 2–16 | 1,399,039 → 1,448,900 | 4,112,251 (#9) → 3,676,570 (#9) | 12.12 / 128.11 (#9) → 12.04 / 113.58 (#9) | 12.60 / 128.51 (#9) → 12.46 / 113.58 (#9) |
| spread 22 | 2–16 | 20,477,087 → 20,353,148 | 98,188,260 (#4) → 98,236,444 (#4) | 193.20 / 744.91 (#2) → 185.73 / 697.33 (#2) | 195.05 / 751.50 (#4) → 187.19 / 713.88 (#3) |
| late 22 | 2–16 | 20,374,011 → 20,395,036 | 98,039,915 (#4) → 98,002,611 (#4) | 181.07 / 692.68 (#2) → 182.15 / 682.44 (#2) | 182.92 / 699.90 (#2) → 184.05 / 690.84 (#2) |
| wide 23 | 2–16 | 976,928 → 1,443,538 | 1,152,195 (#9) → 1,784,919 (#7) | 4.89 / 18.21 (#2) → 5.06 / 26.88 (#2) | 5.49 / 19.34 (#2) → 5.47 / 28.20 (#2) |
| recompile 23 | 2–16 | 1,673,586 → 1,505,189 | 4,282,270 (#9) → 3,475,454 (#9) | 9.21 / 105.64 (#9) → 12.78 / 191.10 (#9) | 10.07 / 106.01 (#9) → 13.80 / 191.10 (#9) |
| spread 23 | 2–16 | 20,167,992 → 20,440,846 | 97,677,495 (#4) → 97,438,837 (#4) | 222.65 / 1,253.61 (#4) → 187.64 / 704.87 (#4) | 224.61 / 1,256.74 (#4) → 189.52 / 719.67 (#4) |
| late 23 | 2–16 | 20,243,114 → 20,506,359 | 98,075,337 (#4) → 98,708,306 (#4) | 213.58 / 1,208.52 (#3) → 200.66 / 841.12 (#2) | 214.92 / 1,210.02 (#3) → 203.71 / 850.17 (#2) |

</details>

## First 24 switches

The [build through dispatch](INTEGRATION.md#with-the-dispatcher-change)
includes mapping and direct decoding. It precedes the generated
vertex step, rectangle expansion and projection changes. Compare
each build to its own off run. Subtracting the clocks of different
experiments would include changes in host load.

Each pair of counts below shows how many inputs had a lower mean
and how many had a lower peak. The last column gives the largest
single CPU sample in each build across the inputs in that row.

| Renderer | Pictures | Inputs | Lower instructions mean / peak | Lower CPU mean / peak | Slowest CPU ms |
|---|---|---:|---:|---:|---|
| GLES | 1 | 14 | 14 / 14 | 8 / 8 | Calls #1 (321.23) → Packed #1 (286.09) |
| GLES | 2–16 | 14 | 14 / 14 | 8 / 7 | Packed #12 (185.86) → Packed #12 (202.79) |
| Software | 1 | 18 | 9 / 9 | 12 / 9 | Late #1 (1,242.88) → Late #1 (1,257.59) |
| Software | 2–16 | 18 | 13 / 10 | 9 / 8 | Late #2 (1,597.04) → Late #3 (2,067.00) |

For example, on Direct, mean GLES instructions on pictures 2–16
fell from 2,040,775 to 1,835,245, but mean CPU rose from 39.51 to
43.70 ms. On software the slowest later sample was on Late in
both builds. The highest instruction count on Late fell from
98,101,310 to 97,683,790 on picture 4. The slowest CPU samples
came on pictures 2 and 3.

<details>
<summary>GLES with the first 24 switches, 14 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,951,398 → 3,859,406 | 85.39 / 115.13 → 116.85 / 146.25 | 89.79 / 120.46 → 120.77 / 152.49 |
| vector | 1 | 6,440,308 → 6,353,743 | 97.37 / 108.08 → 90.30 / 96.54 | 99.52 / 109.07 → 93.05 / 100.30 |
| SDK skin | 1 | 6,466,074 → 6,351,153 | 113.08 / 122.24 → 112.12 / 128.53 | 115.41 / 124.07 → 115.12 / 129.52 |
| draws | 1 | 5,667,061 → 5,545,633 | 80.70 / 92.81 → 87.92 / 96.34 | 85.05 / 97.17 → 90.08 / 99.63 |
| textures | 1 | 14,215,800 → 13,958,783 | 95.04 / 113.65 → 93.43 / 102.80 | 98.00 / 115.63 → 96.92 / 107.79 |
| sas | 1 | 4,613,028 → 4,555,023 | 82.24 / 108.71 → 84.53 / 94.26 | 96.25 / 152.94 → 86.68 / 97.21 |
| calls | 1 | 14,381,048 → 14,277,334 | 223.40 / 321.23 → 195.89 / 257.92 | 226.87 / 326.86 → 199.52 / 261.08 |
| geometry | 1 | 4,937,796 → 4,713,896 | 107.47 / 117.85 → 95.28 / 112.71 | 111.28 / 121.10 → 98.98 / 122.68 |
| vag | 1 | 4,877,730 → 4,819,659 | 73.06 / 77.87 → 81.98 / 83.72 | 77.24 / 80.84 → 87.92 / 95.39 |
| atrac | 1 | 3,451,461 → 3,391,949 | 69.68 / 76.80 → 66.67 / 77.77 | 72.53 / 81.22 → 70.86 / 79.95 |
| Direct | 1 | 5,445,117 → 5,196,771 | 139.29 / 209.92 → 112.56 / 117.20 | 145.27 / 223.54 → 115.09 / 118.65 |
| Queued | 1 | 5,597,598 → 5,365,938 | 144.10 / 205.41 → 133.44 / 153.39 | 147.93 / 205.56 → 141.52 / 177.30 |
| Packed | 1 | 7,822,412 → 7,584,709 | 206.43 / 295.10 → 235.28 / 286.09 | 211.11 / 305.64 → 238.27 / 286.84 |
| Transfer | 1 | 9,719,248 → 9,637,361 | 109.79 / 145.66 → 116.34 / 172.02 | 116.86 / 156.29 → 122.13 / 173.10 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 1,394,351 → 1,353,229 | 2,472,714 (#2) → 2,376,750 (#2) | 3.32 / 16.38 (#2) → 4.02 / 28.66 (#2) | 643.52 / 4,722.46 (#2) → 705.94 / 6,425.08 (#2) |
| vector | 2–16 | 3,558,976 → 3,525,544 | 6,378,100 (#12) → 6,325,820 (#12) | 8.50 / 31.45 (#2) → 11.50 / 98.13 (#2) | 604.47 / 4,026.50 (#2) → 598.69 / 4,204.32 (#2) |
| SDK skin | 2–16 | 1,667,481 → 1,604,449 | 2,715,610 (#2) → 2,595,394 (#2) | 25.68 / 127.04 (#6) → 21.14 / 92.88 (#16) | 832.21 / 1,661.96 (#13) → 764.57 / 1,520.76 (#2) |
| draws | 2–16 | 3,389,169 → 3,317,662 | 6,142,558 (#12) → 6,017,059 (#12) | 11.39 / 41.32 (#2) → 11.95 / 31.22 (#12) | 803.73 / 4,274.35 (#2) → 803.04 / 4,465.08 (#3) |
| textures | 2–16 | 12,536,799 → 11,766,281 | 13,344,997 (#16) → 12,292,407 (#2) | 30.03 / 77.72 (#2) → 29.45 / 83.85 (#10) | 673.41 / 1,198.76 (#2) → 723.38 / 1,223.13 (#2) |
| sas | 2–16 | 2,147,219 → 2,141,684 | 3,252,558 (#2) → 3,189,552 (#2) | 5.21 / 22.49 (#3) → 5.09 / 19.09 (#2) | 588.54 / 3,936.54 (#3) → 542.67 / 3,648.23 (#2) |
| calls | 2–16 | 663,755 → 638,676 | 1,795,713 (#2) → 1,713,419 (#2) | 5.60 / 35.51 (#2) → 4.68 / 17.57 (#6) | 601.63 / 4,962.97 (#2) → 588.95 / 4,154.74 (#2) |
| geometry | 2–16 | 1,229,613 → 1,057,244 | 2,299,521 (#2) → 2,069,709 (#2) | 17.93 / 44.64 (#2) → 11.75 / 45.48 (#2) | 302.08 / 905.99 (#2) → 280.11 / 922.29 (#2) |
| vag | 2–16 | 2,440,480 → 2,434,948 | 3,526,574 (#2) → 3,463,908 (#2) | 5.25 / 28.56 (#5) → 5.41 / 15.58 (#2) | 563.15 / 3,611.16 (#3) → 604.79 / 4,256.54 (#2) |
| atrac | 2–16 | 671,607 → 664,895 | 1,782,024 (#2) → 1,718,185 (#2) | 4.79 / 17.13 (#2) → 4.52 / 20.36 (#2) | 590.92 / 4,467.53 (#2) → 575.49 / 4,605.87 (#2) |
| Direct | 2–16 | 2,040,775 → 1,835,245 | 3,035,476 (#2) → 2,780,622 (#2) | 39.51 / 98.25 (#6) → 43.70 / 121.72 (#12) | 1,439.86 / 2,518.47 (#15) → 1,331.52 / 1,972.17 (#13) |
| Queued | 2–16 | 2,034,374 → 1,845,275 | 3,030,528 (#2) → 2,791,803 (#2) | 45.97 / 112.33 (#12) → 46.51 / 99.87 (#12) | 1,462.00 / 2,382.45 (#2) → 1,434.20 / 2,212.01 (#2) |
| Packed | 2–16 | 3,859,115 → 3,665,288 | 5,737,094 (#12) → 5,451,779 (#12) | 83.51 / 185.86 (#12) → 81.96 / 202.79 (#12) | 1,411.37 / 2,295.14 (#2) → 1,363.88 / 2,258.63 (#13) |
| Transfer | 2–16 | 304,219 → 280,222 | 1,601,527 (#2) → 1,520,685 (#2) | 3.73 / 39.34 (#2) → 3.61 / 24.54 (#2) | 629.84 / 4,459.07 (#2) → 624.13 / 4,391.27 (#2) |

</details>

<details>
<summary>Software with the first 24 switches, 18 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,068,272 → 3,247,627 | 56.94 / 106.72 → 40.67 / 57.84 | 64.05 / 113.66 → 46.12 / 63.85 |
| vector | 1 | 5,359,938 → 5,748,523 | 49.98 / 59.59 → 61.46 / 69.58 | 55.37 / 65.42 → 68.66 / 80.81 |
| SDK skin | 1 | 41,435,672 → 39,030,897 | 216.82 / 239.54 → 197.31 / 226.97 | 227.34 / 255.30 → 207.74 / 243.87 |
| draws | 1 | 6,401,749 → 4,345,780 | 30.33 / 36.34 → 31.81 / 37.16 | 38.14 / 46.14 → 37.45 / 40.65 |
| textures | 1 | 18,409,940 → 15,852,870 | 58.80 / 62.75 → 58.21 / 65.15 | 76.12 / 82.43 → 73.12 / 80.92 |
| sas | 1 | 4,528,072 → 3,277,585 | 42.22 / 51.37 → 35.93 / 40.55 | 48.28 / 57.09 → 43.01 / 51.22 |
| calls | 1 | 13,389,559 → 13,270,177 | 148.03 / 178.93 → 140.95 / 149.54 | 157.46 / 194.37 → 145.94 / 155.04 |
| geometry | 1 | 10,229,593 → 10,230,712 | 85.58 / 90.43 → 106.07 / 122.31 | 97.99 / 100.30 → 117.08 / 136.39 |
| vag | 1 | 3,538,989 → 3,975,820 | 40.15 / 47.51 → 40.47 / 55.60 | 47.87 / 55.14 → 44.88 / 59.28 |
| atrac | 1 | 2,557,139 → 2,487,238 | 44.31 / 64.55 → 36.52 / 46.04 | 50.48 / 77.80 → 42.83 / 50.74 |
| Direct | 1 | 108,544,070 → 108,527,829 | 596.96 / 668.36 → 558.14 / 816.92 | 601.15 / 672.02 → 562.33 / 818.97 |
| Queued | 1 | 108,802,099 → 108,817,178 | 654.54 / 858.13 → 517.28 / 688.35 | 663.30 / 866.30 → 519.19 / 692.15 |
| Packed | 1 | 146,587,364 → 146,720,909 | 755.02 / 1,071.78 → 607.87 / 674.00 | 763.68 / 1,085.01 → 617.40 / 685.58 |
| Transfer | 1 | 8,746,006 → 9,860,072 | 50.95 / 61.34 → 56.20 / 61.99 | 55.69 / 66.29 → 62.09 / 70.28 |
| wide | 1 | 48,897,170 → 49,274,850 | 535.30 / 752.92 → 515.47 / 622.56 | 543.30 / 757.00 → 521.26 / 626.93 |
| recompile | 1 | 49,310,521 → 49,043,537 | 550.80 / 658.12 → 615.88 / 1,014.34 | 561.68 / 679.61 → 626.48 / 1,023.31 |
| spread | 1 | 98,609,735 → 98,965,768 | 756.97 / 1,015.11 → 696.29 / 780.10 | 762.52 / 1,019.83 → 701.41 / 783.81 |
| late | 1 | 98,709,782 → 98,325,680 | 940.21 / 1,242.88 → 906.98 / 1,257.59 | 957.12 / 1,269.46 → 915.29 / 1,268.54 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 1,728,156 → 1,877,846 | 2,841,117 (#12) → 3,100,981 (#12) | 2.29 / 6.72 (#2) → 2.16 / 9.53 (#2) | 3.09 / 34.31 (#2) → 2.62 / 10.82 (#2) |
| vector | 2–16 | 4,004,497 → 3,815,032 | 6,987,039 (#12) → 6,560,563 (#12) | 6.52 / 12.73 (#4) → 7.08 / 15.35 (#2) | 7.07 / 16.66 (#2) → 7.52 / 20.33 (#2) |
| SDK skin | 2–16 | 37,013,691 → 35,667,757 | 38,778,575 (#7) → 36,410,985 (#3) | 124.55 / 236.65 (#12) → 124.83 / 194.62 (#7) | 126.64 / 236.63 (#12) → 126.06 / 196.24 (#7) |
| draws | 2–16 | 2,997,986 → 2,873,145 | 5,077,438 (#12) → 5,042,620 (#12) | 8.31 / 15.59 (#12) → 8.15 / 16.41 (#12) | 8.97 / 16.48 (#15) → 9.02 / 16.73 (#12) |
| textures | 2–16 | 16,857,314 → 15,290,586 | 19,870,362 (#8) → 25,036,735 (#13) | 24.99 / 41.94 (#11) → 28.11 / 43.09 (#2) | 34.87 / 56.52 (#7) → 33.52 / 55.23 (#5) |
| sas | 2–16 | 2,685,501 → 2,416,946 | 3,070,361 (#16) → 2,743,860 (#10) | 2.72 / 8.45 (#2) → 3.15 / 9.09 (#2) | 3.11 / 8.98 (#2) → 3.48 / 11.25 (#2) |
| calls | 2–16 | 1,197,216 → 969,603 | 2,007,873 (#5) → 1,127,628 (#14) | 3.14 / 8.83 (#2) → 3.16 / 10.47 (#2) | 3.72 / 10.10 (#2) → 3.67 / 12.54 (#2) |
| geometry | 2–16 | 7,740,913 → 7,739,676 | 7,816,100 (#2) → 7,874,705 (#12) | 30.41 / 76.42 (#12) → 26.01 / 41.60 (#2) | 30.83 / 76.53 (#12) → 26.85 / 47.20 (#6) |
| vag | 2–16 | 2,551,164 → 2,571,680 | 2,808,712 (#10) → 2,763,340 (#12) | 2.82 / 9.94 (#2) → 4.13 / 12.51 (#2) | 3.27 / 11.37 (#2) → 5.39 / 24.28 (#11) |
| atrac | 2–16 | 1,293,504 → 1,120,849 | 2,081,656 (#4) → 1,386,283 (#10) | 3.38 / 9.60 (#2) → 3.01 / 10.48 (#2) | 3.92 / 12.63 (#12) → 3.47 / 12.14 (#2) |
| Direct | 2–16 | 109,339,001 → 109,364,482 | 169,577,108 (#12) → 169,643,035 (#12) | 500.20 / 1,241.54 (#6) → 484.15 / 1,104.50 (#2) | 502.16 / 1,241.56 (#6) → 486.77 / 1,107.44 (#2) |
| Queued | 2–16 | 109,439,481 → 109,427,764 | 169,706,822 (#12) → 169,702,939 (#12) | 465.14 / 1,144.98 (#5) → 455.79 / 983.61 (#12) | 466.70 / 1,144.99 (#5) → 456.77 / 983.68 (#12) |
| Packed | 2–16 | 148,732,787 → 148,810,732 | 216,745,878 (#12) → 216,961,663 (#12) | 605.53 / 987.41 (#12) → 550.14 / 899.34 (#12) | 607.79 / 994.64 (#12) → 552.38 / 938.89 (#12) |
| Transfer | 2–16 | 904,751 → 649,884 | 1,241,255 (#13) → 829,130 (#5) | 2.28 / 12.68 (#2) → 2.39 / 10.31 (#2) | 2.63 / 13.54 (#2) → 2.79 / 12.27 (#2) |
| wide | 2–16 | 985,092 → 1,363,471 | 1,571,851 (#4) → 1,678,811 (#5) | 7.67 / 34.85 (#2) → 4.79 / 18.67 (#2) | 8.48 / 36.61 (#2) → 5.28 / 20.72 (#2) |
| recompile | 2–16 | 1,550,289 → 1,452,896 | 3,701,806 (#9) → 3,919,168 (#9) | 10.68 / 114.15 (#9) → 12.80 / 165.38 (#9) | 11.30 / 115.39 (#9) → 13.50 / 166.74 (#9) |
| spread | 2–16 | 20,462,328 → 20,236,707 | 97,657,950 (#4) → 97,881,203 (#4) | 219.48 / 1,148.65 (#4) → 205.86 / 1,078.23 (#4) | 221.33 / 1,155.55 (#4) → 207.82 / 1,092.79 (#4) |
| late | 2–16 | 20,427,427 → 20,400,739 | 98,101,310 (#4) → 97,683,790 (#4) | 236.96 / 1,597.04 (#2) → 262.12 / 2,067.00 (#3) | 238.93 / 1,602.48 (#2) → 263.56 / 2,077.74 (#3) |

</details>

## First 26 switches

The [build through rectangle expansion](INTEGRATION.md#with-direct-rectangle-expansion)
includes the generated vertex step. Projection after clipping is
off. This set adds sprites and limits on both renderers to the
inputs used for the first 24 switches. The counts show how many
inputs improved against this build’s own off run.

| Renderer | Pictures | Inputs | Lower instructions mean / peak | Lower CPU mean / peak | Slowest CPU ms |
|---|---|---:|---:|---:|---|
| GLES | 1 | 16 | 16 / 16 | 10 / 10 | Calls #1 (282.49) → Packed #1 (217.46) |
| GLES | 2–16 | 16 | 16 / 16 | 8 / 12 | Packed #12 (144.89) → Packed #12 (266.71) |
| Software | 1 | 20 | 13 / 13 | 10 / 10 | Packed #1 (1,194.15) → Queued #1 (1,604.74) |
| Software | 2–16 | 20 | 12 / 11 | 14 / 12 | Packed #12 (1,955.26) → Direct #12 (1,329.73) |

On sprites, the later mean GLES count went from 3,304,732 to
2,833,581 and peak CPU fell from 59.38 to 28.14 ms. Its wall time
still averaged over four seconds per picture on softpipe. On
Packed, the later mean also fell by 278,265 instructions, yet
the peak CPU sample rose by 121.82 ms. Both peaks were on
picture 12. See the [rectangle-only pairs](#expanding-rectangles)
to isolate that change.

<details>
<summary>GLES with the first 26 switches, 16 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,951,354 → 3,859,049 | 99.84 / 157.36 → 85.99 / 110.38 | 103.54 / 159.91 → 87.13 / 111.13 |
| vector | 1 | 6,440,251 → 6,353,382 | 96.59 / 135.82 → 98.43 / 109.45 | 101.67 / 142.96 → 100.28 / 111.21 |
| SDK skin | 1 | 6,466,074 → 6,351,171 | 120.49 / 132.52 → 112.49 / 120.61 | 124.57 / 136.93 → 114.77 / 121.46 |
| draws | 1 | 5,667,074 → 5,527,111 | 101.78 / 159.06 → 70.31 / 75.13 | 106.74 / 162.39 → 76.11 / 84.50 |
| textures | 1 | 14,215,844 → 13,950,265 | 118.97 / 196.88 → 97.50 / 107.48 | 126.60 / 213.71 → 100.49 / 112.29 |
| sas | 1 | 4,613,028 → 4,554,713 | 96.69 / 114.09 → 75.11 / 84.29 | 99.79 / 117.02 → 78.61 / 87.12 |
| calls | 1 | 14,381,054 → 14,275,991 | 211.03 / 282.49 → 172.28 / 176.50 | 215.30 / 284.95 → 175.64 / 182.13 |
| geometry | 1 | 4,937,796 → 4,714,066 | 124.19 / 176.05 → 103.58 / 115.96 | 129.12 / 184.88 → 105.71 / 118.93 |
| vag | 1 | 4,877,730 → 4,819,475 | 87.59 / 121.53 → 81.30 / 94.83 | 92.69 / 130.67 → 84.23 / 99.97 |
| atrac | 1 | 3,451,456 → 3,391,586 | 82.95 / 111.37 → 94.48 / 129.97 | 88.11 / 113.14 → 99.21 / 132.39 |
| Direct | 1 | 5,444,979 → 5,111,866 | 112.76 / 126.67 → 149.63 / 195.26 | 116.82 / 128.99 → 151.76 / 196.95 |
| Queued | 1 | 5,597,602 → 5,280,998 | 127.55 / 158.40 → 128.30 / 167.80 | 131.96 / 160.07 → 131.74 / 177.40 |
| Packed | 1 | 7,822,456 → 7,511,338 | 168.16 / 192.61 → 167.16 / 217.46 | 171.91 / 196.32 → 170.83 / 221.67 |
| Transfer | 1 | 10,288,066 → 9,642,685 | 102.45 / 136.93 → 115.31 / 151.30 | 107.44 / 144.05 → 121.35 / 154.93 |
| sprites | 1 | 5,815,028 → 5,317,117 | 89.28 / 115.78 → 126.34 / 208.47 | 92.21 / 118.85 → 130.00 / 211.55 |
| limits | 1 | 3,226,656 → 3,168,570 | 97.04 / 153.38 → 95.92 / 125.05 | 103.91 / 162.67 → 100.21 / 128.96 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 1,394,944 → 1,352,952 | 2,477,981 (#2) → 2,376,431 (#2) | 4.69 / 54.78 (#2) → 3.05 / 17.67 (#2) | 640.57 / 4,878.75 (#2) → 605.85 / 4,264.01 (#2) |
| vector | 2–16 | 3,558,997 → 3,525,247 | 6,378,149 (#12) → 6,325,457 (#12) | 10.10 / 46.88 (#3) → 10.38 / 40.14 (#9) | 627.54 / 4,496.39 (#2) → 603.94 / 3,947.95 (#2) |
| SDK skin | 2–16 | 1,667,604 → 1,604,493 | 2,715,610 (#2) → 2,595,401 (#2) | 21.84 / 40.74 (#6) → 20.16 / 32.72 (#2) | 835.09 / 1,399.96 (#2) → 757.43 / 1,470.51 (#2) |
| draws | 2–16 | 3,389,160 → 3,298,034 | 6,142,529 (#12) → 5,980,052 (#12) | 11.63 / 121.95 (#4) → 10.76 / 34.89 (#10) | 814.21 / 4,382.53 (#2) → 825.04 / 5,040.39 (#2) |
| textures | 2–16 | 12,539,305 → 11,755,412 | 13,344,583 (#16) → 12,283,726 (#2) | 32.43 / 104.20 (#6) → 33.63 / 100.62 (#4) | 757.88 / 1,519.21 (#2) → 783.55 / 1,542.41 (#2) |
| sas | 2–16 | 2,147,202 → 2,141,401 | 3,252,214 (#2) → 3,189,272 (#2) | 6.92 / 73.21 (#14) → 6.09 / 23.19 (#2) | 640.47 / 4,306.64 (#3) → 642.40 / 4,222.12 (#2) |
| calls | 2–16 | 663,757 → 638,409 | 1,795,718 (#2) → 1,713,095 (#2) | 6.80 / 91.72 (#5) → 5.10 / 22.83 (#2) | 596.11 / 4,527.80 (#2) → 613.95 / 4,218.32 (#3) |
| geometry | 2–16 | 1,229,619 → 1,057,493 | 2,299,645 (#2) → 2,070,050 (#2) | 15.27 / 42.63 (#2) → 13.05 / 32.10 (#2) | 301.01 / 825.57 (#2) → 295.10 / 896.81 (#2) |
| vag | 2–16 | 2,440,481 → 2,434,678 | 3,526,574 (#2) → 3,463,628 (#2) | 5.50 / 37.42 (#2) → 5.64 / 16.78 (#4) | 627.56 / 4,403.51 (#3) → 620.84 / 5,016.89 (#3) |
| atrac | 2–16 | 671,615 → 664,606 | 1,781,996 (#2) → 1,717,905 (#2) | 4.76 / 22.70 (#2) → 5.42 / 30.82 (#2) | 601.19 / 4,162.20 (#2) → 603.00 / 4,237.27 (#2) |
| Direct | 2–16 | 2,040,788 → 1,746,451 | 3,035,471 (#2) → 2,695,244 (#2) | 42.04 / 136.68 (#14) → 43.81 / 111.16 (#9) | 1,366.85 / 2,092.49 (#13) → 1,527.50 / 2,902.39 (#13) |
| Queued | 2–16 | 2,034,384 → 1,756,419 | 3,030,577 (#2) → 2,706,447 (#2) | 47.97 / 100.82 (#12) → 48.85 / 146.56 (#12) | 1,433.44 / 2,650.83 (#13) → 1,490.61 / 2,927.24 (#2) |
| Packed | 2–16 | 3,859,060 → 3,580,795 | 5,737,216 (#12) → 5,327,773 (#12) | 79.34 / 144.89 (#12) → 80.21 / 266.71 (#12) | 1,187.72 / 2,657.77 (#13) → 1,167.66 / 1,775.97 (#2) |
| Transfer | 2–16 | 304,253 → 279,846 | 1,601,478 (#2) → 1,520,396 (#2) | 3.67 / 20.65 (#2) → 4.01 / 43.35 (#3) | 689.66 / 6,543.24 (#2) → 609.92 / 4,659.13 (#3) |
| sprites | 2–16 | 3,304,732 → 2,833,581 | 5,976,175 (#12) → 5,103,007 (#12) | 14.16 / 59.38 (#13) → 12.61 / 28.14 (#2) | 4,029.14 / 10,882.74 (#13) → 4,155.29 / 10,499.05 (#13) |
| limits | 2–16 | 1,560,347 → 1,326,658 | 5,289,587 (#4) → 4,435,322 (#4) | 12.03 / 84.56 (#4) → 9.18 / 66.30 (#4) | 556.62 / 2,985.72 (#2) → 572.02 / 3,084.04 (#2) |

</details>

<details>
<summary>Software with the first 26 switches, 20 inputs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| integer | 1 | 3,263,897 → 3,037,728 | 33.35 / 35.96 → 34.96 / 42.54 | 38.23 / 38.97 → 42.06 / 47.36 |
| vector | 1 | 5,541,100 → 5,384,837 | 83.80 / 132.50 → 57.97 / 63.14 | 89.06 / 137.02 → 63.75 / 70.23 |
| SDK skin | 1 | 39,090,243 → 39,060,419 | 200.18 / 226.30 → 187.98 / 199.86 | 214.91 / 239.21 → 197.68 / 218.70 |
| draws | 1 | 3,870,338 → 3,842,442 | 42.07 / 57.58 → 39.92 / 46.23 | 48.64 / 68.12 → 45.12 / 50.87 |
| textures | 1 | 9,970,402 → 7,750,086 | 75.01 / 87.95 → 108.91 / 197.25 | 94.57 / 109.31 → 121.50 / 209.17 |
| sas | 1 | 3,381,884 → 3,277,953 | 43.17 / 53.38 → 37.71 / 42.42 | 48.41 / 58.65 → 41.85 / 45.12 |
| calls | 1 | 13,560,314 → 13,221,353 | 219.21 / 392.03 → 163.18 / 195.00 | 226.58 / 399.81 → 171.52 / 206.04 |
| geometry | 1 | 10,228,916 → 10,315,897 | 92.19 / 106.15 → 109.41 / 127.49 | 104.22 / 119.43 → 125.44 / 144.12 |
| vag | 1 | 3,784,790 → 3,680,392 | 59.83 / 116.78 → 44.41 / 49.20 | 68.72 / 135.87 → 51.43 / 54.42 |
| atrac | 1 | 2,487,249 → 2,593,072 | 44.87 / 52.22 → 49.48 / 66.79 | 48.40 / 55.19 → 54.99 / 70.60 |
| Direct | 1 | 108,623,342 → 108,657,558 | 558.61 / 654.04 → 775.11 / 919.14 | 561.69 / 654.93 → 782.20 / 923.69 |
| Queued | 1 | 108,808,560 → 108,768,754 | 901.62 / 1,056.52 → 961.78 / 1,604.74 | 910.99 / 1,066.10 → 973.56 / 1,623.18 |
| Packed | 1 | 146,622,370 → 146,604,004 | 1,005.17 / 1,194.15 → 829.80 / 1,047.61 | 1,025.73 / 1,215.99 → 849.17 / 1,073.51 |
| Transfer | 1 | 8,654,453 → 8,852,810 | 112.05 / 167.78 → 92.77 / 98.47 | 125.35 / 199.52 → 104.23 / 114.14 |
| sprites | 1 | 26,121,603 → 8,466,343 | 116.92 / 148.25 → 151.79 / 219.90 | 149.87 / 177.28 → 188.60 / 266.66 |
| limits | 1 | 2,037,897 → 2,147,849 | 39.55 / 43.35 → 44.99 / 52.19 | 46.75 / 53.25 → 57.09 / 69.32 |
| wide | 1 | 48,925,188 → 49,348,661 | 515.15 / 538.74 → 454.42 / 469.21 | 524.06 / 546.36 → 461.99 / 474.00 |
| recompile | 1 | 49,634,471 → 49,701,353 | 474.12 / 518.96 → 526.82 / 590.16 | 480.83 / 524.97 → 533.31 / 598.41 |
| spread | 1 | 98,846,834 → 98,262,715 | 763.81 / 903.39 → 880.26 / 1,103.09 | 773.18 / 911.98 → 889.39 / 1,119.68 |
| late | 1 | 98,611,471 → 98,376,969 | 727.34 / 847.33 → 715.47 / 817.40 | 741.49 / 877.93 → 721.24 / 825.55 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| integer | 2–16 | 1,853,673 → 2,101,854 | 2,859,474 (#12) → 3,260,023 (#12) | 1.98 / 7.42 (#2) → 1.85 / 7.23 (#2) | 2.25 / 8.16 (#2) → 2.26 / 9.22 (#2) |
| vector | 2–16 | 4,187,238 → 3,957,051 | 6,660,924 (#12) → 7,363,252 (#12) | 8.47 / 54.27 (#2) → 8.13 / 18.67 (#2) | 9.04 / 59.53 (#2) → 8.65 / 20.81 (#2) |
| SDK skin | 2–16 | 36,849,577 → 35,725,862 | 38,841,389 (#9) → 37,288,839 (#2) | 122.07 / 256.08 (#4) → 119.90 / 198.88 (#2) | 123.68 / 256.67 (#4) → 121.27 / 199.01 (#2) |
| draws | 2–16 | 3,078,256 → 2,881,085 | 5,123,476 (#12) → 5,051,376 (#12) | 9.53 / 19.05 (#12) → 10.56 / 25.39 (#2) | 10.67 / 23.58 (#12) → 11.42 / 27.15 (#2) |
| textures | 2–16 | 9,294,144 → 8,590,349 | 11,968,691 (#11) → 14,943,558 (#6) | 37.62 / 63.33 (#15) → 35.02 / 56.02 (#7) | 45.38 / 106.63 (#10) → 41.04 / 69.40 (#7) |
| sas | 2–16 | 2,545,678 → 2,300,884 | 2,901,999 (#12) → 2,568,187 (#5) | 2.98 / 12.21 (#2) → 2.80 / 8.89 (#2) | 3.31 / 12.65 (#2) → 3.04 / 10.41 (#2) |
| calls | 2–16 | 1,079,567 → 995,357 | 1,248,461 (#5) → 1,295,321 (#3) | 3.77 / 17.02 (#2) → 4.26 / 18.78 (#2) | 4.47 / 21.80 (#2) → 4.64 / 19.51 (#2) |
| geometry | 2–16 | 7,746,622 → 7,789,676 | 7,819,936 (#4) → 7,877,642 (#7) | 34.30 / 110.25 (#14) → 30.03 / 50.84 (#16) | 35.00 / 109.21 (#14) → 31.31 / 81.80 (#9) |
| vag | 2–16 | 2,754,120 → 2,607,933 | 3,636,841 (#9) → 2,710,582 (#7) | 3.96 / 23.30 (#2) → 3.22 / 7.59 (#2) | 4.60 / 25.15 (#2) → 4.17 / 16.95 (#9) |
| atrac | 2–16 | 1,275,801 → 1,495,557 | 2,082,995 (#5) → 1,767,648 (#14) | 3.66 / 12.07 (#2) → 3.47 / 11.75 (#2) | 4.19 / 13.56 (#2) → 3.79 / 13.02 (#2) |
| Direct | 2–16 | 109,684,093 → 109,430,881 | 169,868,083 (#12) → 169,647,097 (#12) | 586.23 / 1,266.24 (#10) → 561.27 / 1,329.73 (#12) | 588.42 / 1,274.93 (#10) → 562.92 / 1,332.16 (#12) |
| Queued | 2–16 | 109,549,148 → 109,438,044 | 169,630,168 (#12) → 169,581,661 (#12) | 774.24 / 1,593.39 (#10) → 577.82 / 1,202.42 (#2) | 777.61 / 1,595.80 (#10) → 580.22 / 1,210.01 (#2) |
| Packed | 2–16 | 148,780,026 → 148,831,518 | 216,975,691 (#12) → 216,904,313 (#12) | 970.45 / 1,955.26 (#12) → 809.12 / 1,294.08 (#16) | 972.80 / 1,962.01 (#12) → 811.10 / 1,297.34 (#16) |
| Transfer | 2–16 | 966,752 → 998,379 | 1,262,981 (#13) → 1,520,132 (#13) | 4.07 / 29.83 (#2) → 6.65 / 69.33 (#2) | 5.17 / 30.97 (#2) → 8.93 / 98.30 (#2) |
| sprites | 2–16 | 32,270,131 → 14,040,960 | 47,303,093 (#12) → 36,401,378 (#12) | 89.76 / 200.73 (#5) → 86.66 / 172.95 (#2) | 110.24 / 251.66 (#5) → 116.16 / 232.96 (#2) |
| limits | 2–16 | 3,817,671 → 3,835,133 | 13,077,594 (#4) → 13,078,178 (#4) | 13.93 / 71.18 (#8) → 13.90 / 85.72 (#12) | 14.36 / 71.18 (#8) → 14.56 / 85.94 (#12) |
| wide | 2–16 | 996,836 → 1,389,619 | 1,434,170 (#3) → 1,575,045 (#16) | 5.37 / 16.46 (#2) → 5.06 / 14.29 (#2) | 5.94 / 17.44 (#2) → 5.41 / 15.32 (#2) |
| recompile | 2–16 | 1,237,018 → 1,092,014 | 3,803,057 (#9) → 3,709,347 (#9) | 9.67 / 69.55 (#9) → 11.59 / 154.37 (#9) | 10.11 / 72.06 (#9) → 12.00 / 154.48 (#9) |
| spread | 2–16 | 20,306,414 → 20,602,279 | 97,947,446 (#4) → 97,847,174 (#4) | 206.29 / 850.00 (#4) → 206.69 / 870.44 (#2) | 208.13 / 859.32 (#4) → 207.85 / 882.35 (#2) |
| late | 2–16 | 20,346,977 → 20,168,583 | 97,712,770 (#4) → 98,035,739 (#4) | 205.56 / 936.63 (#2) → 230.83 / 1,275.13 (#3) | 207.19 / 938.98 (#2) → 232.51 / 1,276.36 (#3) |

</details>

## Reversing the upload order

Repeat the [12 weighted pairs](#weighted-vertex-uploads) in
**B A A B B A A B** order. A is the control. Add an unchanged
A/A pair for each input. Use the [same executables and
audits](WINDOWS.md#reverse-the-first-timing-round) and exchange
both slots, including the corresponding captures. All arrows
below still point from control to candidate. Repeat means both
slots use the same control.

Run SDK skin, Packed, Queued and Direct in that order. For
SDK skin run Both, Decode, Map, Repeat. Rotate that list one
place to the left at each new input. This puts each treatment
first once. All 16 pairs passed the file checks, including the
unchanged controls. The 12 pairs and Direct A/A also matched
the earlier run’s identities in reverse order.

On pictures 2–16 **direct decoding alone** saved instructions
but raised mean and peak host CPU on all four inputs in **both**
orders. For Direct, the second comparison saved 199,690
instructions per later picture. Its worst CPU sample went
from 154.96 to 208.45 ms on picture 12.

With **both** switches, Direct and Packed still had higher
mean CPU in the second comparison. Queued and SDK skin went
the other way. Only Direct had a higher peak again. Mapping
alone changed the direction of the mean on three of four
inputs. It affects work on the GL thread outside this clock.

The table counts rounds with **higher** mean CPU on pictures
2–16 across the two sequences. Each input contributes four
AB rounds and four BA rounds. This splits the rounds by which
build ran first, independent of the sequence that contained them.
Each entry uses the unrounded CPU times. The counts describe
these repeated runs, with no weighting by scene frequency.

| Switches | Control ran first | Candidate ran first | Total |
|---|---:|---:|---:|
| Map | 7/16 | 7/16 | 14/32 |
| Decode | 13/16 | 12/16 | 25/32 |
| Both | 10/16 | 9/16 | 19/32 |

Even with identical binaries the mean, median and worst later
CPU samples were lower for the slot labelled candidate in all
four new A/A pairs. On Packed the mean instruction count changed
by six while the maximum CPU time went from 262.91 to 189.79 ms.
Keep these controls alongside the measurements. Neither the
clock changes nor the [producer access counts](STREAMS.md#stores-to-driver-memory)
establish how fast the A53 writes a driver mapping.

<details>
<summary>GLES with the candidate first, 12 comparisons and four unchanged pairs</summary>

| Input | Pictures | Instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|
| Direct map | 1 | 5,445,161 → 5,445,025 | 159.39 / 223.46 → 127.47 / 151.07 | 165.57 / 225.44 → 133.09 / 156.44 |
| Queued map | 1 | 5,597,646 → 5,597,466 | 127.60 / 164.52 → 135.97 / 170.64 | 130.41 / 165.23 → 138.31 / 171.20 |
| Packed map | 1 | 7,822,469 → 7,822,276 | 224.24 / 298.86 → 211.15 / 281.34 | 228.26 / 308.66 → 216.92 / 291.64 |
| SDK skin map | 1 | 6,465,951 → 6,465,846 | 178.01 / 274.30 → 151.73 / 191.11 | 180.99 / 280.67 → 155.03 / 196.11 |
| Direct decode | 1 | 5,445,117 → 5,253,251 | 163.26 / 213.82 → 127.62 / 162.12 | 166.06 / 216.60 → 130.22 / 163.39 |
| Queued decode | 1 | 5,597,602 → 5,421,742 | 147.75 / 217.22 → 144.31 / 165.25 | 152.17 / 227.25 → 146.36 / 168.37 |
| Packed decode | 1 | 7,822,412 → 7,662,033 | 168.91 / 202.88 → 190.67 / 262.51 | 174.46 / 206.82 → 193.58 / 266.43 |
| SDK skin decode | 1 | 6,465,982 → 6,424,523 | 132.73 / 146.79 → 132.77 / 154.17 | 134.77 / 150.12 → 137.07 / 159.87 |
| Direct both | 1 | 5,445,130 → 5,253,089 | 124.62 / 137.37 → 118.02 / 150.97 | 126.52 / 139.00 → 123.08 / 151.50 |
| Queued both | 1 | 5,597,615 → 5,421,610 | 126.68 / 155.70 → 133.28 / 181.68 | 131.21 / 159.43 → 135.25 / 185.70 |
| Packed both | 1 | 7,822,412 → 7,661,882 | 225.18 / 354.87 → 171.25 / 187.94 | 227.82 / 357.04 → 173.48 / 190.68 |
| SDK skin both | 1 | 6,465,938 → 6,424,418 | 122.51 / 144.57 → 127.08 / 151.61 | 124.66 / 145.42 → 129.52 / 153.26 |
| Direct repeat | 1 | 5,445,130 → 5,445,130 | 116.72 / 150.51 → 111.23 / 129.29 | 118.04 / 152.16 → 114.53 / 134.51 |
| Queued repeat | 1 | 5,597,602 → 5,599,135 | 143.01 / 174.34 → 143.69 / 180.61 | 146.58 / 178.81 → 145.27 / 184.01 |
| Packed repeat | 1 | 7,822,456 → 7,822,423 | 175.48 / 269.68 → 219.68 / 268.47 | 179.01 / 274.75 → 224.52 / 278.87 |
| SDK skin repeat | 1 | 6,465,982 → 6,465,982 | 145.77 / 207.51 → 108.21 / 127.65 | 150.03 / 208.42 → 112.71 / 129.22 |

| Input | Pictures | Mean instructions | Peak instructions | CPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Direct map | 2–16 | 2,040,795 → 2,040,653 | 3,035,370 (#2) → 3,035,314 (#2) | 42.00 / 115.57 (#2) → 52.29 / 119.04 (#2) | 1,338.28 / 2,159.76 (#13) → 1,296.21 / 2,371.88 (#2) |
| Queued map | 2–16 | 2,034,384 → 2,034,240 | 3,030,528 (#2) → 3,030,402 (#2) | 49.86 / 135.19 (#5) → 52.50 / 161.63 (#12) | 1,459.71 / 2,371.18 (#13) → 1,534.61 / 2,594.94 (#2) |
| Packed map | 2–16 | 3,859,022 → 3,858,937 | 5,737,477 (#12) → 5,737,080 (#12) | 99.56 / 303.16 (#12) → 95.51 / 204.67 (#2) | 1,245.90 / 2,034.25 (#13) → 1,442.54 / 2,609.04 (#2) |
| SDK skin map | 2–16 | 1,667,573 → 1,667,467 | 2,715,610 (#2) → 2,715,469 (#2) | 25.20 / 104.14 (#2) → 24.53 / 57.18 (#6) | 910.11 / 1,791.89 (#2) → 913.91 / 2,057.23 (#2) |
| Direct decode | 2–16 | 2,040,868 → 1,841,178 | 3,035,559 (#2) → 2,843,531 (#2) | 46.98 / 154.96 (#12) → 57.59 / 208.45 (#12) | 1,559.53 / 3,013.07 (#2) → 1,657.12 / 3,460.88 (#2) |
| Queued decode | 2–16 | 2,034,397 → 1,851,174 | 3,030,866 (#2) → 2,854,616 (#2) | 41.16 / 87.74 (#2) → 43.92 / 113.02 (#12) | 1,405.41 / 2,268.62 (#13) → 1,475.54 / 2,763.76 (#8) |
| Packed decode | 2–16 | 3,859,048 → 3,692,393 | 5,737,208 (#12) → 5,485,341 (#12) | 68.83 / 161.92 (#2) → 84.09 / 244.58 (#12) | 1,250.30 / 2,639.21 (#13) → 1,254.63 / 2,541.59 (#13) |
| SDK skin decode | 2–16 | 1,667,496 → 1,626,160 | 2,715,605 (#2) → 2,674,222 (#2) | 23.80 / 63.89 (#2) → 27.32 / 101.61 (#14) | 811.21 / 1,439.25 (#2) → 845.49 / 1,620.93 (#2) |
| Direct both | 2–16 | 2,040,763 → 1,841,185 | 3,035,476 (#2) → 2,843,395 (#2) | 46.10 / 116.29 (#15) → 47.31 / 139.79 (#12) | 1,363.00 / 2,133.56 (#2) → 1,490.71 / 2,531.83 (#2) |
| Queued both | 2–16 | 2,034,390 → 1,850,946 | 3,030,538 (#2) → 2,854,485 (#2) | 55.83 / 146.82 (#11) → 47.62 / 116.39 (#12) | 1,384.54 / 2,940.48 (#4) → 1,459.65 / 3,471.99 (#13) |
| Packed both | 2–16 | 3,859,064 → 3,692,325 | 5,737,216 (#12) → 5,484,944 (#12) | 92.96 / 234.76 (#15) → 95.56 / 232.34 (#10) | 1,380.49 / 2,272.03 (#3) → 1,319.23 / 2,225.96 (#2) |
| SDK skin both | 2–16 | 1,667,571 → 1,625,938 | 2,715,509 (#2) → 2,674,016 (#2) | 22.49 / 44.85 (#2) → 19.38 / 40.84 (#2) | 795.10 / 1,421.23 (#2) → 854.90 / 1,532.23 (#2) |
| Direct repeat | 2–16 | 2,040,777 → 2,040,791 | 3,035,515 (#2) → 3,035,515 (#2) | 48.97 / 128.83 (#3) → 38.04 / 91.12 (#4) | 1,468.47 / 2,695.82 (#13) → 1,337.10 / 3,070.06 (#3) |
| Queued repeat | 2–16 | 2,034,494 → 2,034,489 | 3,030,538 (#2) → 3,030,611 (#2) | 44.84 / 90.15 (#16) → 42.42 / 90.11 (#3) | 1,376.25 / 2,167.66 (#13) → 1,423.50 / 2,312.55 (#13) |
| Packed repeat | 2–16 | 3,859,058 → 3,859,064 | 5,737,216 (#12) → 5,737,216 (#12) | 103.27 / 262.91 (#12) → 93.88 / 189.79 (#2) | 1,528.33 / 2,524.82 (#2) → 1,475.25 / 3,280.97 (#13) |
| SDK skin repeat | 2–16 | 1,667,470 → 1,667,645 | 2,715,525 (#2) → 2,715,605 (#2) | 25.40 / 88.27 (#13) → 22.53 / 85.83 (#3) | 761.97 / 1,469.13 (#2) → 825.03 / 1,767.67 (#2) |

</details>

<details>
<summary>Median CPU time and matched changes on pictures 2–16, candidate first</summary>

Here **lower** means less CPU with the candidate. The signed
changes follow the order BA, AB, BA, AB. Each compares the
same 15 picture numbers within a round.

| Input | Switches | Median CPU ms | Rounds lower | Pictures lower | Four changes in mean CPU ms |
|---|---|---:|---:|---:|---|
| Direct | Map | 34.89 → 47.62 | 1/4 | 12/60 | -3.64 / +7.83 / +21.17 / +15.77 |
| Queued | Map | 44.27 → 47.53 | 1/4 | 20/60 | -21.23 / +17.41 / +11.51 / +2.90 |
| Packed | Map | 83.53 → 86.88 | 3/4 | 34/60 | +6.93 / -3.63 / -8.41 / -11.11 |
| SDK skin | Map | 24.01 → 20.04 | 3/4 | 34/60 | -3.08 / -6.09 / +14.13 / -7.62 |
| Direct | Decode | 43.08 → 50.09 | 1/4 | 24/60 | +39.64 / -12.19 / +13.09 / +1.87 |
| Queued | Decode | 37.43 → 40.79 | 1/4 | 25/60 | +0.85 / +11.97 / +13.35 / -15.14 |
| Packed | Decode | 59.99 → 84.24 | 1/4 | 20/60 | -12.94 / +34.58 / +37.86 / +1.53 |
| SDK skin | Decode | 22.88 → 25.64 | 1/4 | 22/60 | +1.53 / +8.42 / -1.14 / +5.27 |
| Direct | Both | 41.95 → 44.08 | 1/4 | 26/60 | -17.91 / +10.65 / +9.20 / +2.93 |
| Queued | Both | 49.21 → 45.91 | 3/4 | 36/60 | -3.88 / -16.67 / +3.58 / -15.86 |
| Packed | Both | 79.44 → 90.93 | 2/4 | 35/60 | -23.69 / +29.23 / +12.53 / -7.68 |
| SDK skin | Both | 21.62 → 17.39 | 3/4 | 38/60 | -3.88 / -8.11 / +1.10 / -1.53 |
| Direct | Repeat | 44.61 → 33.89 | 2/4 | 36/60 | -23.46 / +0.35 / +0.34 / -20.95 |
| Queued | Repeat | 39.57 → 39.34 | 2/4 | 37/60 | -2.98 / +1.98 / -10.11 / +1.44 |
| Packed | Repeat | 99.74 → 87.38 | 2/4 | 31/60 | -39.41 / +15.87 / +6.22 / -20.24 |
| SDK skin | Repeat | 20.69 → 18.62 | 1/4 | 36/60 | +0.99 / -21.76 / +4.73 / +4.57 |

</details>
