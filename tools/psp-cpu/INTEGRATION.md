# Combined measurements

## The first 22 switches

The [specific set of 22](README.md#all-22-together) was run against
off, on the ten default ELFs including mixed VAG and PCM voices.
This is a check for interactions. The [handheld evidence](PROFILE.md)
sets the priorities. Only a paired measurement on the A53 can
establish a saving there.

* Both builds used `--egl --layout --vertices --probe --work --bytes`.
  The control and candidate preserved the [two capture digests](README.md#exactness).
  The separate byte comparison covered 22,320,522,752 bytes.
* Use `report.py --summary off candidate` for the per-picture
  counts, memory instructions and timing. Use `report.py --threads
  off candidate` for the unrounded interval sums. Keep results for
  the two renderers in separate directories.
* Arrows run from off to on. CPU columns show **mean / slowest
  emulation-thread ms (picture)**. There are three QEMU runs per
  executable with counting disabled, so each 2–16 row contains 45
  samples. The host was shared with other jobs. No softpipe thread
  figures are included. The count pass is independent of the clocks.

### GLES work on the emulation thread

All ten GLES inputs did less work by instruction count, including
the first picture. For geometry the later mean fell from 1,285,577 to
1,097,531 instructions. The slowest later **host** sample rose from
42.61 to 51.98 ms. Texture processing showed a similar disagreement.
The later instruction peak fell, while the time peak rose from 57.86
to 113.76 ms. These runs do not justify switching on the set.

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU with 22 |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,951,805 → 3,859,979 | 3,951,805 (#1) → 3,859,979 (#1) | 57.37 / 75.97 (#1) | 89.90 / 147.31 (#1) |
| integer | 2–16 | 1,394,848 → 1,353,718 | 2,473,184 (#2) → 2,377,191 (#2) | 5.06 / 22.69 (#12) | 3.28 / 14.13 (#2) |
| vector | 1 | 6,440,730 → 6,354,272 | 6,440,730 (#1) → 6,354,272 (#1) | 123.41 / 182.65 (#1) | 69.23 / 76.68 (#1) |
| vector | 2–16 | 3,560,020 → 3,526,516 | 6,378,881 (#12) → 6,326,451 (#12) | 20.27 / 96.17 (#2) | 16.34 / 56.84 (#12) |
| skin | 1 | 6,466,329 → 6,351,230 | 6,466,329 (#1) → 6,351,230 (#1) | 86.49 / 100.87 (#1) | 154.70 / 160.89 (#1) |
| skin | 2–16 | 1,667,972 → 1,604,964 | 2,715,961 (#2) → 2,595,692 (#2) | 25.51 / 83.30 (#7) | 37.92 / 200.53 (#10) |
| draws | 1 | 5,680,618 → 5,561,304 | 5,680,618 (#1) → 5,561,304 (#1) | 139.75 / 186.88 (#1) | 139.68 / 180.82 (#1) |
| draws | 2–16 | 3,403,499 → 3,334,460 | 6,168,529 (#12) → 6,048,172 (#12) | 17.54 / 83.22 (#12) | 13.72 / 44.81 (#2) |
| textures | 1 | 14,227,510 → 13,966,698 | 14,227,510 (#1) → 13,966,698 (#1) | 100.18 / 117.12 (#1) | 109.09 / 134.26 (#1) |
| textures | 2–16 | 12,552,090 → 11,781,843 | 13,358,286 (#16) → 12,299,664 (#2) | 30.81 / 57.86 (#2) | 34.08 / 113.76 (#12) |
| sas | 1 | 4,613,507 → 4,555,509 | 4,613,507 (#1) → 4,555,509 (#1) | 86.47 / 109.89 (#1) | 62.48 / 80.51 (#1) |
| sas | 2–16 | 2,147,636 → 2,142,125 | 3,252,634 (#2) → 3,189,977 (#2) | 5.60 / 31.96 (#2) | 4.28 / 13.50 (#2) |
| calls | 1 | 14,382,994 → 14,277,332 | 14,382,994 (#1) → 14,277,332 (#1) | 166.07 / 226.83 (#1) | 158.19 / 219.84 (#1) |
| calls | 2–16 | 665,217 → 642,220 | 1,797,225 (#2) → 1,717,000 (#2) | 5.18 / 25.24 (#6) | 5.03 / 20.39 (#2) |
| geometry | 1 | 4,994,571 → 4,754,559 | 4,994,571 (#1) → 4,754,559 (#1) | 84.92 / 98.94 (#1) | 107.87 / 126.89 (#1) |
| geometry | 2–16 | 1,285,577 → 1,097,531 | 2,356,025 (#2) → 2,110,134 (#2) | 18.23 / 42.61 (#2) | 13.48 / 51.98 (#5) |
| vag | 1 | 4,878,262 → 4,820,394 | 4,878,262 (#1) → 4,820,394 (#1) | 74.68 / 88.27 (#1) | 83.27 / 120.47 (#1) |
| vag | 2–16 | 2,440,913 → 2,435,438 | 3,527,015 (#2) → 3,464,333 (#2) | 5.83 / 21.55 (#10) | 5.42 / 15.53 (#2) |
| atrac | 1 | 3,451,878 → 3,392,486 | 3,451,878 (#1) → 3,392,486 (#1) | 102.05 / 134.55 (#1) | 81.93 / 86.31 (#1) |
| atrac | 2–16 | 672,106 → 665,416 | 1,782,506 (#2) → 1,718,689 (#2) | 5.69 / 18.25 (#2) | 4.97 / 14.76 (#2) |

### Where the GLES counts changed

Each cell is the **difference in instructions summed across the stated
pictures**, candidate minus off. “Generated” includes JIT blocks, dot
helpers, fixed dispatch and shared helpers. This keeps the syscall
code moved from a helper into the block on the same side of the
accounting. “Vertex” includes the bounds scan, decode and transforms.
“Draw” includes setup, submission and state. “Textures” includes the
palette and hashes. “Sound” includes mixing and SAS voices. “Other”
includes HLE, depth, CPU callouts and the remaining emulation work.

These are disjoint [groups](report.py). A small instruction difference
in a group can come from address placement or a call boundary. No
audio implementation changed. Use the separate [copy-site](STREAMS.md#copies-returning-to-flush)
and [block](BLOCKS.md#combined-block-and-fixed-code-counts) checks for
individual mechanisms.

| Input | Pictures | Generated | Translate | Vertex | Draw | Textures | Sound | Other | Emulation total |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| integer | 1 | -33,835 | +4,164 | -74 | -61,908 | +0 | -48 | -125 | -91,826 |
| integer | 2–16 | -540,502 | +140 | -1,110 | -72,488 | +0 | -716 | -2,276 | -616,952 |
| vector | 1 | -26,691 | +2,470 | -74 | -61,918 | +0 | -48 | -197 | -86,458 |
| vector | 2–16 | -425,102 | -184 | -1,110 | -73,617 | +0 | -720 | -1,823 | -502,556 |
| skin | 1 | -8,467 | +5,545 | -9,226 | -102,772 | +0 | -48 | -131 | -115,099 |
| skin | 2–16 | -121,928 | -60 | -138,390 | -683,704 | +0 | -720 | -316 | -945,118 |
| draws | 1 | -14,185 | +3,013 | -4,106 | -103,876 | +0 | -48 | -112 | -119,314 |
| draws | 2–16 | -226,190 | +37 | -65,686 | -742,101 | +0 | -716 | -938 | -1,035,594 |
| textures | 1 | -7,286 | +3,193 | -2,058 | -69,831 | -207,442 | +0 | +22,612 | -260,812 |
| textures | 2–16 | -109,465 | +42 | -30,870 | -191,779 | -11,217,306 | +0 | -4,329 | -11,553,707 |
| sas | 1 | -406 | +4,700 | -74 | -61,976 | +0 | -52 | -190 | -57,998 |
| sas | 2–16 | -6,270 | +33 | -1,110 | -72,690 | +0 | -780 | -1,843 | -82,660 |
| calls | 1 | -18,183 | -25,318 | -74 | -61,918 | +0 | -48 | -121 | -105,662 |
| calls | 2–16 | -269,001 | -98 | -1,110 | -72,196 | +0 | -720 | -1,828 | -344,953 |
| geometry | 1 | -2,611 | +6,629 | -178,653 | -65,252 | +0 | +0 | -125 | -240,012 |
| geometry | 2–16 | -39,625 | -173 | -2,657,407 | -122,181 | +0 | +0 | -1,316 | -2,820,702 |
| vag | 1 | -411 | +4,654 | -74 | -61,749 | +0 | -60 | -228 | -57,868 |
| vag | 2–16 | -6,240 | +33 | -1,110 | -72,226 | +0 | -840 | -1,746 | -82,129 |
| atrac | 1 | -1,597 | +4,370 | -74 | -61,918 | +0 | -48 | -125 | -59,392 |
| atrac | 2–16 | -24,185 | +57 | -1,110 | -72,729 | +0 | -720 | -1,665 | -100,352 |

### Software renderer and worker threads

PPSSPP assigns [tile work](COUNTS.md#why-the-software-renderer-varies-between-runs)
to both the emulation thread and workers. Here `render` means
`BinManager::ProcessTiles`, so keep it and show where it ran.
The emulation-thread column includes its own tiles. The last column
is the change in measured instructions on **all** threads, including
work outside those tile calls. The columns overlap.

For textures the emulation thread gained 115,227,402 instructions
on pictures 2–16. Its tile work alone grew by 115,402,639 while
tiles on workers fell by 115,428,677. Outside those calls the
emulation thread did 175,237 fewer instructions. An emulation-only
total on this renderer can obscure even the direction of the change.

| Input | Pictures | Emulation total | Tiles on emulation | Tiles on workers | Emulation outside tiles | All threads |
|---|---|---:|---:|---:|---:|---:|
| integer | 1 | -127,170 | -95,170 | +88,317 | -32,000 | -38,853 |
| integer | 2–16 | +5,088,890 | +5,652,794 | -5,684,066 | -563,904 | -594,094 |
| vector | 1 | +963,772 | +990,073 | -995,017 | -26,301 | -31,103 |
| vector | 2–16 | +8,792,603 | +9,241,086 | -9,257,005 | -448,483 | -457,108 |
| skin | 1 | +1,666,813 | +1,678,306 | -1,775,832 | -11,493 | -142,216 |
| skin | 2–16 | +50,521,797 | +50,850,737 | -52,453,594 | -328,940 | -2,585,051 |
| draws | 1 | -1,148,392 | -1,134,329 | +1,137,025 | -14,063 | -11,328 |
| draws | 2–16 | +27,674,147 | +27,936,534 | -27,746,742 | -262,387 | +38,971 |
| textures | 1 | -10,746,803 | -10,737,066 | +10,745,272 | -9,737 | -1,649 |
| textures | 2–16 | +115,227,402 | +115,402,639 | -115,428,677 | -175,237 | -208,019 |
| sas | 1 | -29,065 | -32,465 | +35,824 | +3,400 | +6,759 |
| sas | 2–16 | -2,746,352 | -2,737,593 | +2,774,273 | -8,759 | +27,147 |
| calls | 1 | +1,074,124 | +1,119,544 | -1,117,869 | -45,420 | -43,745 |
| calls | 2–16 | +10,086,381 | +10,377,560 | -10,387,122 | -291,179 | -300,520 |
| geometry | 1 | -277,417 | -261,424 | -203,458 | -15,993 | -701,499 |
| geometry | 2–16 | +22,000,602 | +22,445,098 | -29,529,328 | -444,496 | -11,025,513 |
| vag | 1 | +192,800 | +189,254 | -190,628 | +3,546 | -2,381 |
| vag | 2–16 | +3,290,526 | +3,297,871 | -3,223,720 | -7,345 | +89,809 |
| atrac | 1 | +211,715 | +212,428 | -212,121 | -713 | -587 |
| atrac | 2–16 | +3,269,229 | +3,324,902 | -3,288,365 | -55,673 | -45,698 |

<details>
<summary>Software renderer instructions and slowest pictures</summary>

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU with 22 |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,115,950 → 2,988,780 | 3,115,950 (#1) → 2,988,780 (#1) | 44.20 / 71.27 (#1) | 42.25 / 44.23 (#1) |
| integer | 2–16 | 1,884,558 → 2,223,818 | 2,878,153 (#12) → 3,100,127 (#12) | 1.94 / 7.14 (#2) | 3.74 / 14.85 (#2) |
| vector | 1 | 5,260,157 → 6,223,929 | 5,260,157 (#1) → 6,223,929 (#1) | 49.29 / 65.82 (#1) | 53.58 / 69.74 (#1) |
| vector | 2–16 | 4,079,960 → 4,666,133 | 7,143,157 (#12) → 7,746,120 (#12) | 7.84 / 15.50 (#12) | 9.66 / 20.72 (#11) |
| skin | 1 | 39,159,724 → 40,826,537 | 39,159,724 (#1) → 40,826,537 (#1) | 250.97 / 388.64 (#1) | 271.22 / 293.04 (#1) |
| skin | 2–16 | 36,075,344 → 39,443,464 | 36,956,956 (#16) → 49,161,506 (#6) | 137.32 / 203.12 (#2) | 174.63 / 240.30 (#9) |
| draws | 1 | 5,331,108 → 4,182,716 | 5,331,108 (#1) → 4,182,716 (#1) | 44.99 / 56.60 (#1) | 37.25 / 43.31 (#1) |
| draws | 2–16 | 3,464,687 → 5,309,630 | 6,127,640 (#12) → 8,335,118 (#12) | 8.98 / 19.20 (#12) | 12.09 / 37.46 (#5) |
| textures | 1 | 18,027,956 → 7,281,153 | 18,027,956 (#1) → 7,281,153 (#1) | 77.05 / 89.08 (#1) | 58.34 / 72.55 (#1) |
| textures | 2–16 | 8,945,196 → 16,627,022 | 15,343,434 (#2) → 26,468,043 (#13) | 29.15 / 51.36 (#2) | 24.29 / 47.58 (#5) |
| sas | 1 | 3,425,962 → 3,396,897 | 3,425,962 (#1) → 3,396,897 (#1) | 48.15 / 52.95 (#1) | 63.59 / 96.10 (#1) |
| sas | 2–16 | 2,566,763 → 2,383,673 | 3,341,886 (#8) → 3,341,026 (#2) | 4.38 / 10.33 (#2) | 6.00 / 26.07 (#4) |
| calls | 1 | 13,195,080 → 14,269,204 | 13,195,080 (#1) → 14,269,204 (#1) | 189.08 / 197.17 (#1) | 107.13 / 128.26 (#1) |
| calls | 2–16 | 1,132,067 → 1,804,492 | 1,304,051 (#2) → 2,021,448 (#2) | 4.27 / 12.08 (#13) | 2.89 / 12.63 (#2) |
| geometry | 1 | 10,475,959 → 10,198,542 | 10,475,959 (#1) → 10,198,542 (#1) | 67.52 / 88.52 (#1) | 120.30 / 178.28 (#1) |
| geometry | 2–16 | 7,789,052 → 9,255,758 | 7,949,281 (#7) → 11,218,162 (#6) | 19.51 / 31.37 (#7) | 34.39 / 111.50 (#6) |
| vag | 1 | 3,510,336 → 3,703,136 | 3,510,336 (#1) → 3,703,136 (#1) | 45.13 / 58.06 (#1) | 52.15 / 55.52 (#1) |
| vag | 2–16 | 2,486,773 → 2,706,142 | 3,619,420 (#5) → 3,641,001 (#11) | 4.22 / 11.81 (#4) | 5.69 / 11.77 (#8) |
| atrac | 1 | 2,508,450 → 2,720,165 | 2,508,450 (#1) → 2,720,165 (#1) | 45.38 / 48.38 (#1) | 36.25 / 40.99 (#1) |
| atrac | 2–16 | 1,240,939 → 1,458,888 | 2,130,754 (#2) → 2,075,123 (#11) | 4.59 / 11.79 (#2) | 4.09 / 12.10 (#2) |

</details>

## With the indirect timeout change

Add [`--timeout`](BLOCKS.md#indirect-exits-with-time-left) to the
same 22 switches. The new pair matched the **entire 22,320,522,752
bytes** again on the 320 default pictures. In each renderer all
ten internal faults failed at the expected byte. The two binaries
without probes matched the ten-field digests, caught all 400 faults
across the two renderers and reproduced the internal fault hashes.

The build with 23 switches also matched the [reference results](README.md#reference-results),
including the same comparison output on the 14 general and three
branch cases that already fail. All 13 screenshots matched including
alpha. The [stream checks](STREAMS.md#cross-check-with-23-switches)
cover both successful and failed maps.

### Four larger call layouts

Each layout matched 1,116,026,240 bytes on the software renderer.
The independent reader matched 640 fields for the 23-switch build
and detected all 40 planted changes. The [previous counts](BLOCKS.md#combined-block-and-fixed-code-counts)
use the same inputs. Adding the timeout change left the sum and peak
of block plus fixed instructions and the W16 taken count unchanged.
W25 taken branches fell. Translation cost rose in every interval,
especially across the extra translations early in `spread` and
`late`. Whole-thread CPU times are mean / maximum under QEMU in
three shared-host runs of the 23-switch build.

| Load | Pictures | Block + fixed off | With 22 or 23 | Peak with either | Compiler change 22 → 23 | W25 taken 22 → 23 | W16 taken | CPU ms with 23 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| wide | 1 | 379,519 | 359,506 | 359,506 (#1) | +14,518 | 7,093 → 2,956 | 1,039 | 614.69 / 668.83 (#1) |
| wide | 2–16 | 4,745,557 | 4,460,614 | 297,448 (#2) | +14 | 106,781 → 44,732 | 1 | 5.20 / 13.89 (#2) |
| recompile | 1 | 381,566 | 361,553 | 361,553 (#1) | +14,518 | 7,093 → 2,956 | 1,039 | 608.88 / 651.59 (#1) |
| recompile | 2–16 | 4,780,122 | 4,495,123 | 302,676 (#9) | +742 | 106,780 → 44,733 | 52 | 11.61 / 125.30 (#9) |
| spread | 1 | 443,070 | 422,092 | 422,092 (#1) | +28,854 | 7,034 → 2,899 | 2,062 | 799.67 / 919.33 (#1) |
| spread | 2–16 | 5,146,900 | 4,857,380 | 420,676 (#3) | +76,338 | 105,210 → 43,173 | 6,144 | 212.81 / 915.16 (#2) |
| late | 1 | 445,088 | 424,109 | 424,109 (#1) | +28,854 | 7,034 → 2,899 | 2,063 | 533.54 / 577.42 (#1) |
| late | 2–16 | 5,144,957 | 4,857,479 | 422,695 (#3) | +76,388 | 105,216 → 43,173 | 6,147 | 145.63 / 615.99 (#2) |

## With the dispatcher change

Enable [`--dispatch`](BLOCKS.md#fall-through-after-a-system-call)
along with the [first 22](README.md#all-22-together) and `--timeout`.
On all **64 pictures** of the four larger call layouts the reduction
in fixed instructions from adding `--dispatch` was exactly the one
measured with that switch alone. It ranged from 2,090 to 6,238
per picture. Adding it preserved every row of the block trace,
including register traffic and branch outcomes.

On `wide`, 23 switches saved 284,943 block and fixed instructions
after picture 1. The last switch saved another 31,361, for a total
of 316,304 (6.7% of that code). This is a synthetic call pattern.
Neither the percentage nor the host clocks estimate A53 time.

Block and fixed counts are sums across the indicated interval.
The peak is the maximum for one picture. The compiler column gives
the separate change in translation work from adding the last
switch. Taken W25 and W16 branches were identical for 23 and 24.
CPU ms give the mean / slowest emulation-thread sample across three
shared-host runs with all 24 switches.

| Load | Pictures | Block + fixed off | With 23 → 24 | Peak with 24 | Compiler change 23 → 24 | W25 taken | W16 taken | CPU ms with 24 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| wide | 1 | 379,519 | 359,506 → 355,317 | 355,317 (#1) | +0 | 2,956 | 1,039 | 615.63 / 654.85 (#1) |
| wide | 2–16 | 4,745,557 | 4,460,614 → 4,429,253 | 295,355 (#2) | +0 | 44,732 | 1 | 5.43 / 13.29 (#2) |
| recompile | 1 | 381,566 | 361,553 → 357,365 | 357,365 (#1) | +0 | 2,956 | 1,039 | 442.73 / 617.07 (#1) |
| recompile | 2–16 | 4,780,122 | 4,495,123 → 4,463,655 | 300,480 (#9) | +0 | 44,733 | 52 | 8.29 / 114.75 (#9) |
| spread | 1 | 443,070 | 422,092 → 415,854 | 415,854 (#1) | +492 | 2,899 | 2,062 | 874.80 / 1007.81 (#1) |
| spread | 2–16 | 5,146,900 | 4,857,380 → 4,813,724 | 414,489 (#3) | -14,937 | 43,173 | 6,144 | 227.38 / 1011.54 (#4) |
| late | 1 | 445,088 | 424,109 → 417,872 | 417,872 (#1) | +0 | 2,899 | 2,063 | 786.91 / 1015.63 (#1) |
| late | 2–16 | 5,144,957 | 4,857,479 → 4,813,818 | 416,508 (#3) | +0 | 43,173 | 6,147 | 225.31 / 986.75 (#4) |

All 4,464,104,960 captured bytes matched on the four layouts. The
independent reader checked the executable without source probes
against all 640 field digests and detected 40 one-bit faults.
The same build passed the 12 unit tests, reproduced all 13 RGBA
screenshots and caught all 13 alpha changes. The full output of
the 74 general and eight branch tests matched the control,
including its 14 and three pre-existing failures respectively.
