# Work per thread at birdOS revision `f40c4cd67`

Use the [capture builds](CURRENT.md#reproduce-the-builds) for
these counts. Each pair compares **control → all 27 switches**.
The counting plugin measures instructions executed on each
thread in a separate run. The totals exclude the entire softpipe
render thread, including its work outside GL functions. Each side
used the same input, renderer and settings, including
`SkipGPUReadbackMode=1`. No device timings enter these tables.

## What changed

* On the Direct strips, vertex work on pictures 2–16 fell from
  20,674,242 to 19,341,846 instructions. Draw and state work
  fell from 8,311,424 to 5,254,167. See the [individual vertex
  changes](STREAMS.md) for how these two stages interact.
* On geometry, software transform fell from 9,242,124 to
  6,202,524 instructions over those 15 pictures. Draw work
  **rose** by 287,528. Each row includes interactions between
  the switches.
* On wide, the translator executed 47,983,308 instructions
  on picture 1 in the control and 76,465 in the following
  15 pictures combined. On 2–16, translated blocks cost
  122,659 more instructions while dispatch saved 438,963.
  Together they went from 4,745,557 to 4,429,253.
* Mixed SAS used 29,579,772 audio instructions on both sides
  for 2–16. The VAG load changed from 33,980,920 to 33,980,980.
  No mixer or voice code was changed.

## Emulation thread

The tables give **mean ARM64 instructions per picture**,
rounded to the nearest instruction. One number means the
rounded values agree, a dash means both are zero. Wide,
Recompile, spread and late use software rendering. The
other 16 use GLES. Each table comes from the same counting
runs. Do not add software measurements to GLES.

* Blocks includes translated blocks and their vector operations.
  Dispatch includes the fixed code and helpers. Compiler counts
  the instructions executed while generating code.
  HLE covers system call dispatch. Audio covers mixing, SAS,
  voice processing and VAG. The ATRAC3 decoder is outside that
  column. The [separate decoder measurement](COUNTS.md) uses
  its own call site.
* Vertex includes decode and skinning. Transform includes software
  transform, projection and clipping. Draw includes state, flush
  and submission. Texture includes palette work and hashing.
  [report.py](report.py) assigns each instruction to one group.
  Depth and remaining unclassified work are outside these columns.
  Use its `--threads` option for a full breakdown.

<details>
<summary>Picture 1, including translation</summary>

| Input | Blocks | Dispatch | Compiler | HLE | Audio |
|---|---:|---:|---:|---:|---:|
| integer | 1,139,169 → 1,105,867 | 3,643 → 3,018 | 1,344,963 → 1,349,281 | 19,001 → 19,012 | 12,844 |
| vector | 853,291 → 827,185 | 190,083 → 189,402 | 1,809,324 → 1,811,948 | 19,141 → 19,022 | 13,843 |
| SDK skin | 200,654 → 192,616 | 28,483 → 27,894 | 3,492,429 → 3,498,492 | 11,927 → 11,938 | 8,912 |
| draws | 301,759 → 301,237 | 64,856 → 50,100 | 1,216,075 → 1,219,242 | 614,402 → 614,413 | 13,843 |
| textures | 147,221 → 146,929 | 34,001 → 26,416 | 1,596,486 → 1,599,253 | 311,732 → 334,565 | 13,843 |
| sas | 6,159 → 6,364 | 3,676 → 2,970 | 1,268,851 → 1,273,709 | 20,956 | 1,879,648 |
| calls | 230,815 → 239,815 | 72,559 → 42,723 | 12,396,876 → 12,375,324 | 197,141 → 197,152 | 13,843 |
| geometry | 60,563 → 58,940 | 6,519 → 5,379 | 2,434,255 → 2,441,192 | 38,460 → 38,471 | 13,633 |
| vag | 6,178 → 6,391 | 3,667 → 2,947 | 1,269,097 → 1,273,905 | 20,956 | 2,143,915 → 2,143,919 |
| atrac | 50,360 → 49,361 | 3,696 → 3,002 | 1,487,011 → 1,491,535 | 460,147 → 460,158 | 13,843 |
| Direct | 34,919 → 34,074 | 4,710 → 3,888 | 2,231,290 → 2,238,126 | 24,199 → 24,210 | 11,861 |
| Queued | 35,079 → 34,094 | 3,729 → 3,151 | 2,390,071 → 2,397,374 | 11,455 → 11,466 | 11,861 |
| Packed | 41,636 → 40,432 | 3,803 → 3,223 | 2,497,490 → 2,505,659 | 11,629 → 11,640 | 11,861 |
| transfer | 26,843 → 26,318 | 4,069 → 3,350 | 1,796,730 → 1,801,866 | 19,779 → 19,790 | 11,861 |
| sprites | 23,041 → 22,515 | 3,187 → 2,605 | 1,456,687 → 1,460,102 | 14,584 → 14,595 | 13,843 |
| limits | 22,618 → 22,069 | 3,231 → 2,698 | 1,754,727 → 1,760,671 | 12,017 → 12,028 | 13,843 |
| wide | 241,574 → 248,744 | 137,945 → 106,573 | 47,983,308 → 47,859,038 | 202,321 → 202,774 | 13,891 |
| Recompile | 243,657 → 250,827 | 137,909 → 106,538 | 47,980,491 → 47,853,677 | 202,321 → 202,334 | 13,843 |
| spread | 242,655 → 248,860 | 200,415 → 166,994 | 97,544,822 → 97,277,686 | 202,321 → 202,774 | 13,843 |
| late | 244,702 → 250,906 | 200,386 → 166,966 | 97,569,113 → 97,301,799 | 202,334 → 202,321 | 13,891 |

| Input | Vertex | Bounds | Transform | Draw | Texture |
|---|---:|---:|---:|---:|---:|
| integer | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 1,398,081 → 1,336,105 | 1 |
| vector | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 1,397,022 → 1,335,176 | 1 |
| SDK skin | 562,684 → 553,468 | 134 → 132 | 203 → 195 | 1,940,717 → 1,838,170 | 1 |
| draws | 30,780 | 68,742 → 67,716 | 205,515 → 186,051 | 2,985,700 → 2,876,222 | 1 |
| textures | 24,380 | 34,438 → 33,924 | 100,811 → 91,075 | 1,926,827 → 1,854,733 | 9,936,035 → 9,728,432 |
| sas | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 1,399,496 → 1,337,520 | 1 |
| calls | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 1,398,467 → 1,336,491 | 1 |
| geometry | 92,044 | 164,977 → 160,503 | 623,708 → 419,100 | 1,527,534 → 1,490,139 | 1 |
| vag | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 1,399,040 → 1,337,064 | 1 |
| atrac | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 1,399,690 → 1,337,714 | 1 |
| Direct | 1,325,283 → 1,239,873 | 134 → 132 | 203 → 195 | 1,782,936 → 1,530,334 | 1 |
| Queued | 1,325,283 → 1,239,873 | 134 → 132 | 203 → 195 | 1,793,688 → 1,557,149 | 1 |
| Packed | 2,712,350 → 2,610,186 | 134 → 132 | 203 → 195 | 2,517,129 → 2,302,234 | 1 |
| transfer | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 8,394,060 → 8,314,335 | 1 |
| sprites | 492,396 | 549,474 → 549,456 | 1,497,075 → 1,243,051 | 1,643,894 → 1,418,220 | 36,483 → 32,623 |
| limits | 745 | 1,848 → 1,812 | 11,325 → 10,625 | 1,380,434 → 1,318,649 | 1 |
| wide | 12,388 | – | – | 9,918 → 9,929 | – |
| Recompile | 12,408 | – | – | 9,918 → 9,929 | – |
| spread | 12,388 | – | – | 9,918 → 9,929 | – |
| late | 12,388 | – | – | 9,918 → 9,929 | – |

</details>

<details>
<summary>Pictures 2–16, mean per picture</summary>

| Input | Blocks | Dispatch | Compiler | HLE | Audio |
|---|---:|---:|---:|---:|---:|
| integer | 1,213,428 → 1,177,931 | 2,038 → 1,457 | 6,926 → 6,936 | 18,517 → 18,528 | 13,789 |
| vector | 906,972 → 879,206 | 200,774 → 200,155 | 13,554 → 13,542 | 18,637 → 18,648 | 13,843 |
| SDK skin | 192,700 → 184,992 | 23,261 → 22,808 | 3,060 → 3,057 | 11,916 → 11,863 | 13,843 |
| draws | 320,494 → 319,955 | 67,665 → 52,004 | 4,142 → 4,145 | 654,567 → 654,608 | 13,763 |
| textures | 147,216 → 146,917 | 32,216 → 24,679 | 4,297 → 4,300 | 312,063 → 312,120 | 13,843 |
| sas | 6,151 → 6,349 | 2,059 → 1,395 | 4,402 → 4,405 | 20,917 → 20,915 | 1,971,985 |
| calls | 231,056 → 240,296 | 55,256 → 25,991 | 5,093 → 5,088 | 196,808 → 196,836 | 13,843 |
| geometry | 60,515 → 58,853 | 3,903 → 2,848 | 4,418 → 4,422 | 38,576 → 38,537 | 13,843 |
| vag | 6,148 → 6,343 | 2,046 → 1,388 | 4,423 → 4,426 | 20,903 | 2,265,395 → 2,265,399 |
| atrac | 50,331 → 49,323 | 2,033 → 1,382 | 3,602 → 3,607 | 459,456 → 459,503 | 13,843 |
| Direct | 35,292 → 34,410 | 2,514 → 1,755 | 4,347 → 4,367 | 24,478 → 24,517 | 13,789 |
| Queued | 35,440 → 34,416 | 1,190 → 694 | 4,334 → 4,357 | 11,541 → 11,528 | 13,789 |
| Packed | 42,138 → 40,887 | 1,183 → 688 | 3,187 → 3,193 | 11,543 → 11,554 | 13,763 |
| transfer | 27,169 → 26,622 | 2,001 → 1,351 | 15,549 → 15,571 | 19,599 → 19,611 | 13,843 |
| sprites | 23,190 → 22,648 | 1,517 → 986 | 3,052 → 3,058 | 14,715 → 14,699 | 13,763 |
| limits | 22,585 → 22,022 | 1,323 → 848 | 6,076 → 6,121 | 12,202 → 12,185 | 13,831 |
| wide | 242,583 → 250,760 | 73,787 → 44,523 | 5,098 → 5,091 | 202,527 → 202,753 | 13,891 |
| Recompile | 244,665 → 252,840 | 74,009 → 44,737 | 161,275 → 160,885 | 202,794 → 202,691 | 13,843 |
| spread | 244,348 → 252,221 | 98,778 → 68,694 | 19,149,460 → 19,112,831 | 202,708 → 202,683 | 13,843 |
| late | 244,205 → 252,213 | 98,792 → 68,708 | 19,157,373 → 19,120,943 | 202,709 → 202,688 | 13,891 |

| Input | Vertex | Bounds | Transform | Draw | Texture |
|---|---:|---:|---:|---:|---:|
| integer | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 108,636 → 103,735 | 1 |
| vector | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 109,026 → 104,125 | 1 |
| SDK skin | 562,684 → 553,468 | 134 → 132 | 206 → 198 | 650,421 → 604,795 | 1 |
| draws | 32,828 | 73,316 → 72,222 | 219,202 → 198,441 | 1,831,977 → 1,776,306 | 1 |
| textures | 24,380 | 34,438 → 33,924 | 100,811 → 91,075 | 687,311 → 672,734 | 11,089,297 → 10,333,022 |
| sas | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 109,005 → 104,098 | 1 |
| calls | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 109,090 → 104,172 | 1 |
| geometry | 91,191 | 165,127 → 160,657 | 616,142 → 413,502 | 260,671 → 279,839 | 1 |
| vag | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 108,902 → 103,978 | 1 |
| atrac | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 108,559 → 103,657 | 1 |
| Direct | 1,378,283 → 1,289,456 | 134 → 132 | 203 → 195 | 554,095 → 350,278 | 1 |
| Queued | 1,378,283 → 1,289,456 | 134 → 132 | 203 → 195 | 565,260 → 377,753 | 1 |
| Packed | 2,806,063 → 2,700,369 | 134 → 132 | 203 → 195 | 956,645 → 785,882 | 1 |
| transfer | 540 | 1,206 → 1,188 | 3,411 → 3,099 | 194,349 → 171,726 | 1 |
| sprites | 525,218 | 586,097 → 586,078 | 1,596,866 → 1,325,908 | 441,549 → 261,878 | 12,159 → 10,225 |
| limits | 131,773 | 279,110 → 279,074 | 762,512 → 630,799 | 284,021 → 191,877 | 1 |
| wide | 12,363 | – | – | 7,586 | – |
| Recompile | 12,383 | – | – | 7,586 | – |
| spread | 12,363 | – | – | 7,586 | – |
| late | 12,363 | – | – | 7,586 | – |

</details>

## Thread clocks during counting

These are selected **host thread CPU** measurements with source
probes, QEMU block translation and the counting callbacks all
present. The groups and inputs are the same as above. A change
in host milliseconds can have the opposite sign from the change
in instruction count. Use the [paired procedure](WINDOWS.md) to
measure whole pictures without the probes.

<details>
<summary>Selected emulation-thread groups</summary>

| Input | Area | Picture 1 CPU ms | Pictures 2–16 mean CPU ms |
|---|---|---:|---:|
| integer | Blocks | 8.260 → 9.266 | 2.145 → 2.152 |
| vector | Blocks | 26.926 → 34.513 | 20.658 → 26.816 |
| calls | Compiler | 67.265 → 71.266 | 0.056 → 0.038 |
| calls | HLE | 5.458 → 3.105 | 1.940 → 1.753 |
| wide | Blocks | 178.004 → 188.802 | 5.206 → 3.915 |
| wide | Dispatch | 58.845 → 60.439 | 2.921 → 1.763 |
| spread | Compiler | 559.505 → 494.167 | 103.440 → 124.387 |
| late | Compiler | 521.809 → 484.998 | 120.920 → 115.197 |
| Direct | Vertex | 29.975 → 31.183 | 35.167 → 33.546 |
| Direct | Draw | 60.446 → 64.788 | 3.518 → 1.883 |
| Queued | Vertex | 23.451 → 22.053 | 31.709 → 27.027 |
| Packed | Vertex | 57.351 → 55.185 | 58.899 → 50.189 |
| SDK skin | Vertex | 17.136 → 12.616 | 15.243 → 15.613 |
| geometry | Bounds | 6.596 → 8.312 | 3.685 → 3.748 |
| geometry | Transform | 8.377 → 5.856 | 7.996 → 4.233 |
| geometry | Draw | 79.702 → 51.821 | 3.466 → 2.525 |
| textures | Texture | 34.397 → 153.530 | 37.181 → 50.668 |
| draws | Draw | 58.250 → 52.903 | 15.718 → 15.367 |
| sprites | Transform | 5.128 → 5.173 | 6.648 → 5.035 |
| sprites | Draw | 45.213 → 44.756 | 5.409 → 1.991 |
| limits | Transform | 4.508 → 4.943 | 3.430 → 3.739 |
| sas | Audio | 11.743 → 14.395 | 3.442 → 3.812 |
| vag | Audio | 5.715 → 9.167 | 5.667 → 4.569 |
| atrac | Audio | 0.381 → 0.682 | 0.027 → 0.054 |

</details>

## Other threads

Only the textures capture registered another worker with GLES
after removing softpipe. Its time was outside the named groups.
Its largest count on both sides was on picture 4. The software
renderer had five additional workers. Direct is shown as an
example of how the distribution changes between runs. These
numbers identify threads within each process. They do not
establish that the same thread handled the same work.

| Additional thread | Pictures | Mean instructions | Mean CPU ms | Peak instructions |
|---|---|---:|---:|---:|
| GLES textures 18 | 1 | 0 → 0 | 0.000 → 0.000 | 0 → 0 |
| GLES textures 18 | 2–16 | 787,786 → 787,443 | 3.047 → 1.942 | 10,955,788 (#4) → 10,949,774 (#4) |
| Software Direct 1 | 1 | 91,859,436 → 81,525,952 | 302.404 → 320.254 | 91,859,436 → 81,525,952 |
| Software Direct 1 | 2–16 | 89,123,988 → 90,398,034 | 313.386 → 387.255 | 144,127,261 (#12) → 150,913,204 (#12) |
| Software Direct 2 | 1 | 35,277,049 → 51,496,240 | 135.416 → 297.179 | 35,277,049 → 51,496,240 |
| Software Direct 2 | 2–16 | 34,473,079 → 38,868,459 | 120.604 → 210.525 | 57,010,631 (#12) → 59,649,602 (#12) |
| Software Direct 3 | 1 | 13,185,339 → 12,439,497 | 58.337 → 43.523 | 13,185,339 → 12,439,497 |
| Software Direct 3 | 2–16 | 7,693,102 → 5,879,314 | 31.952 → 19.216 | 15,073,655 (#6) → 8,295,325 (#2) |
| Software Direct 4 | 1 | 6,662,329 → 4,199,386 | 36.255 → 30.990 | 6,662,329 → 4,199,386 |
| Software Direct 4 | 2–16 | 3,581,832 → 1,326,654 | 21.556 → 9.789 | 6,287,250 (#11) → 5,455,575 (#7) |
| Software Direct 5 | 1 | 1,583,030 → 385,339 | 11.113 → 4.761 | 1,583,030 → 385,339 |
| Software Direct 5 | 2–16 | 184,157 → 234,639 | 0.954 → 1.222 | 769,118 (#11) → 943,019 (#11) |

The software renderer can assign tiles to the emulation thread
or another worker. A lower emulation-thread count in that renderer
can simply reflect which thread took a tile. See the [thread
breakdown](COUNTS.md#why-the-software-renderer-varies-between-runs)
for the earlier scheduling check.
