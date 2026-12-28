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

## Default inputs with 24 switches

On ten inputs including mixed SAS, all 24 switches together matched
**22,320,522,752 bytes** across 320 pictures, half on each renderer.
The [breakdown and method](README.md#all-22-together) are the same
as for 22. The new pair also caught all 20 injected byte errors at
the expected offsets. The separate reader matched both renderers'
[reference digests](README.md#exactness) on the executables without
source probes. It detected all 400 injected errors and reproduced
the 20 fault hashes from the internal check.

### Work on GLES

Mean and peak emulation-thread instructions fell on all ten inputs
in both intervals. On pictures 2–16 of `calls`, generated code
accounted for 300,372 of the 375,157 instructions saved. On
`textures`, texture and palette processing accounted for 11,246,746
of 11,592,318. These breakdowns apply only to the specified inputs.

The mean column is emulation instructions per picture, off → on.
All signed columns are **changes summed over the interval**. The
first seven use the [same groups as above](#where-the-gles-counts-changed)
and add up to Emu. Workers excludes the entire softpipe thread.
Small audio count changes are possible when the compiler lays out
the executable differently. The sound implementation is unchanged
and all 1,964,032 captured stereo bytes across both renderers matched.

<details>
<summary>GLES instructions by group and thread</summary>

| Input | Pictures | Mean on emulation thread | Generated | Translate | Vertex | Draw | Texture | Sound | Other | Emu | Workers |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| integer | 1 | 3,951,805 → 3,860,089 | -33,927 | +4,318 | -74 | -61,908 | +0 | +0 | -125 | -91,716 | +0 |
| integer | 2–16 | 1,394,848 → 1,353,715 | -541,172 | +154 | -1,110 | -72,401 | +0 | +0 | -2,465 | -616,994 | +0 |
| vector | 1 | 6,440,730 → 6,354,437 | -26,787 | +2,624 | -74 | -61,918 | +0 | +0 | -138 | -86,293 | +0 |
| vector | 2–16 | 3,560,020 → 3,526,595 | -425,770 | -170 | -1,110 | -73,008 | +0 | +0 | -1,321 | -501,379 | +0 |
| skin | 1 | 6,466,329 → 6,351,581 | -8,627 | +6,063 | -9,226 | -102,772 | +0 | +0 | -186 | -114,748 | +0 |
| skin | 2–16 | 1,667,972 → 1,604,941 | -122,417 | -46 | -138,390 | -684,382 | +0 | +0 | -230 | -945,465 | +0 |
| draws | 1 | 5,680,618 → 5,560,352 | -15,278 | +3,167 | -4,106 | -103,876 | +0 | +0 | -173 | -120,266 | +0 |
| draws | 2–16 | 3,403,499 → 3,333,338 | -242,999 | +51 | -65,686 | -742,435 | +0 | +0 | -1,357 | -1,052,426 | +0 |
| textures | 1 | 14,227,510 → 13,966,313 | -7,877 | +3,417 | -2,058 | -69,831 | -207,442 | +0 | +22,594 | -261,197 | +0 |
| textures | 2–16 | 12,552,090 → 11,779,269 | -117,543 | +56 | -30,870 | -194,517 | -11,246,746 | +0 | -2,698 | -11,592,318 | +23,603 |
| sas | 1 | 4,613,507 → 4,555,732 | -501 | +4,858 | -74 | -61,918 | +0 | -4 | -136 | -57,775 | +0 |
| sas | 2–16 | 2,147,636 → 2,142,169 | -6,984 | +47 | -1,110 | -72,688 | +0 | -60 | -1,205 | -82,000 | +0 |
| calls | 1 | 14,382,994 → 14,278,489 | -20,836 | -21,552 | -74 | -61,918 | +0 | +0 | -125 | -104,505 | +0 |
| calls | 2–16 | 665,217 → 640,207 | -300,372 | -84 | -1,110 | -72,389 | +0 | +0 | -1,202 | -375,157 | +0 |
| geometry | 1 | 4,994,571 → 4,754,763 | -2,763 | +6,937 | -178,653 | -65,252 | +0 | +0 | -77 | -239,808 | +0 |
| geometry | 2–16 | 1,285,577 → 1,097,462 | -40,758 | -159 | -2,657,407 | -121,161 | +0 | +0 | -2,248 | -2,821,733 | +0 |
| vag | 1 | 4,878,262 → 4,820,372 | -507 | +4,808 | -74 | -61,924 | +0 | -8 | -185 | -57,890 | +0 |
| vag | 2–16 | 2,440,913 → 2,435,449 | -6,948 | +47 | -1,110 | -72,209 | +0 | -120 | -1,624 | -81,964 | +0 |
| atrac | 1 | 3,451,878 → 3,392,641 | -1,693 | +4,524 | -74 | -61,918 | +0 | +0 | -76 | -59,237 | +0 |
| atrac | 2–16 | 672,106 → 665,423 | -24,885 | +71 | -1,110 | -72,489 | +0 | +0 | -1,833 | -100,246 | +0 |

</details>

### Work on the software renderer

On `geometry`, after picture 1, the emulation thread ran 94,651,403
more instructions in tile processing and 480,551 fewer outside it.
Worker tile work fell by 102,159,141. The [split between threads](COUNTS.md#why-the-software-renderer-varies-between-runs)
can change even when comparing the same executable to itself.
On pictures 2–16 the emulation count fell on three inputs and
the all-thread total fell on eight. The all-thread count rose by
1,916 on `sas` and 33,762 on `vag`.

<details>
<summary>Software instructions by thread, including tile work</summary>

The mean is per picture. Signed values are interval sums.
Emu includes its tile work. Workers includes worker tile work.
All is the sum of Emu and Workers.

| Input | Pictures | Mean on emulation thread | Emu | Emu tiles | Emu outside tiles | Worker tiles | Workers | All |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| integer | 1 | 3,115,950 → 3,277,428 | +161,478 | +193,387 | -31,909 | -194,927 | -194,940 | -33,462 |
| integer | 2–16 | 1,884,558 → 1,817,100 | -1,011,881 | -449,558 | -562,323 | +451,247 | +451,260 | -560,621 |
| vector | 1 | 5,260,157 → 5,386,769 | +126,612 | +152,800 | -26,188 | -152,494 | -152,339 | -25,727 |
| vector | 2–16 | 4,079,960 → 4,092,982 | +195,343 | +642,518 | -447,175 | -594,838 | -595,415 | -400,072 |
| skin | 1 | 39,159,724 → 39,203,317 | +43,593 | +35,655 | +7,938 | -103,976 | -135,191 | -91,598 |
| skin | 2–16 | 36,075,344 → 38,633,428 | +38,371,258 | +38,346,399 | +24,859 | -40,020,455 | -40,762,796 | -2,391,538 |
| draws | 1 | 5,331,108 → 6,344,057 | +1,012,949 | +1,026,550 | -13,601 | -1,007,151 | -1,001,669 | +11,280 |
| draws | 2–16 | 3,464,687 → 5,531,293 | +30,999,096 | +31,262,200 | -263,104 | -31,240,508 | -31,142,356 | -143,260 |
| textures | 1 | 18,027,956 → 9,942,049 | -8,085,907 | -8,076,790 | -9,117 | +8,077,210 | +8,077,206 | -8,701 |
| textures | 2–16 | 8,945,196 → 8,636,270 | -4,633,891 | -4,470,767 | -163,124 | +4,549,149 | +4,554,914 | -78,977 |
| sas | 1 | 3,425,962 → 3,277,934 | -148,028 | -151,605 | +3,577 | +154,999 | +155,064 | +7,036 |
| sas | 2–16 | 2,566,763 → 2,565,693 | -16,045 | -7,145 | -8,900 | +18,518 | +17,961 | +1,916 |
| calls | 1 | 13,195,080 → 14,404,106 | +1,209,026 | +1,252,821 | -43,795 | -1,254,453 | -1,254,311 | -45,285 |
| calls | 2–16 | 1,132,067 → 1,155,378 | +349,676 | +671,615 | -321,939 | -627,745 | -629,079 | -279,403 |
| geometry | 1 | 10,475,959 → 10,559,077 | +83,118 | +100,528 | -17,410 | -551,455 | -769,695 | -686,577 |
| geometry | 2–16 | 7,789,052 → 14,067,108 | +94,170,852 | +94,651,403 | -480,551 | -102,159,141 | -105,739,193 | -11,568,341 |
| vag | 1 | 3,510,336 → 3,790,196 | +279,860 | +276,184 | +3,676 | -277,373 | -281,926 | -2,066 |
| vag | 2–16 | 2,486,773 → 3,076,709 | +8,849,040 | +8,857,824 | -8,784 | -8,811,367 | -8,815,278 | +33,762 |
| atrac | 1 | 2,508,450 → 3,588,580 | +1,080,130 | +1,080,292 | -162 | -1,088,537 | -1,088,589 | -8,459 |
| atrac | 2–16 | 1,240,939 → 1,519,843 | +4,183,565 | +4,238,499 | -54,934 | -4,224,352 | -4,250,708 | -67,143 |

</details>

### Shared-host clocks

A lower count can coincide with a worse slow picture. For example
the later GLES mean on `textures` fell by 772,821 instructions,
while the slowest sample rose from 57.86 ms (#2) to 85.95 ms
(#12). Other QEMU jobs were active during these runs.

<details>
<summary>Mean / slowest emulation-thread CPU ms with picture number</summary>

Three timing passes without the counting plugin give three samples
for picture 1 and 45 samples for the later interval, per executable.

| Input | Pictures | GLES off | GLES 24 | Software off | Software 24 |
|---|---|---:|---:|---:|---:|
| integer | 1 | 57.37 / 75.97 (#1) | 81.48 / 88.25 (#1) | 44.20 / 71.27 (#1) | 42.70 / 48.17 (#1) |
| integer | 2–16 | 5.06 / 22.69 (#12) | 4.06 / 37.13 (#3) | 1.94 / 7.14 (#2) | 2.83 / 9.09 (#9) |
| vector | 1 | 123.41 / 182.65 (#1) | 108.37 / 119.37 (#1) | 49.29 / 65.82 (#1) | 74.97 / 86.45 (#1) |
| vector | 2–16 | 20.27 / 96.17 (#2) | 12.03 / 44.74 (#12) | 7.84 / 15.50 (#12) | 10.52 / 20.42 (#15) |
| skin | 1 | 86.49 / 100.87 (#1) | 118.83 / 149.25 (#1) | 250.97 / 388.64 (#1) | 271.51 / 307.68 (#1) |
| skin | 2–16 | 25.51 / 83.30 (#7) | 20.87 / 56.74 (#5) | 137.32 / 203.12 (#2) | 172.17 / 234.99 (#5) |
| draws | 1 | 139.75 / 186.88 (#1) | 87.70 / 113.91 (#1) | 44.99 / 56.60 (#1) | 44.46 / 49.19 (#1) |
| draws | 2–16 | 17.54 / 83.22 (#12) | 14.00 / 54.37 (#3) | 8.98 / 19.20 (#12) | 16.04 / 39.80 (#12) |
| textures | 1 | 100.18 / 117.12 (#1) | 91.13 / 100.74 (#1) | 77.05 / 89.08 (#1) | 80.48 / 99.44 (#1) |
| textures | 2–16 | 30.81 / 57.86 (#2) | 32.86 / 85.95 (#12) | 29.15 / 51.36 (#2) | 37.96 / 109.00 (#9) |
| sas | 1 | 86.47 / 109.89 (#1) | 106.66 / 113.62 (#1) | 48.15 / 52.95 (#1) | 50.63 / 63.16 (#1) |
| sas | 2–16 | 5.60 / 31.96 (#2) | 6.89 / 25.26 (#2) | 4.38 / 10.33 (#2) | 4.91 / 10.27 (#2) |
| calls | 1 | 166.07 / 226.83 (#1) | 217.20 / 240.01 (#1) | 189.08 / 197.17 (#1) | 169.98 / 206.32 (#1) |
| calls | 2–16 | 5.18 / 25.24 (#6) | 6.10 / 46.63 (#8) | 4.27 / 12.08 (#13) | 3.79 / 9.55 (#2) |
| geometry | 1 | 84.92 / 98.94 (#1) | 104.47 / 138.38 (#1) | 67.52 / 88.52 (#1) | 131.34 / 157.94 (#1) |
| geometry | 2–16 | 18.23 / 42.61 (#2) | 14.54 / 64.31 (#3) | 19.51 / 31.37 (#7) | 42.35 / 62.78 (#4) |
| vag | 1 | 74.68 / 88.27 (#1) | 100.40 / 115.43 (#1) | 45.13 / 58.06 (#1) | 38.42 / 42.82 (#1) |
| vag | 2–16 | 5.83 / 21.55 (#10) | 7.97 / 22.09 (#14) | 4.22 / 11.81 (#4) | 4.77 / 7.84 (#2) |
| atrac | 1 | 102.05 / 134.55 (#1) | 82.02 / 93.12 (#1) | 45.38 / 48.38 (#1) | 66.78 / 74.64 (#1) |
| atrac | 2–16 | 5.69 / 18.25 (#2) | 5.31 / 38.66 (#2) | 4.59 / 11.79 (#2) | 5.27 / 14.08 (#2) |

</details>

## Full comparison

These are the full byte checks of all 24 switches against off.
Count each ELF and renderer combination once. The SDK skin load
appears in both the default and vertex studies, so the extra rows
below exclude it. Each of 32 combinations covers 16 swaps.

| Inputs | Renderer | Pictures | Matched bytes |
|---|---|---:|---:|
| [Ten default loads](#default-inputs-with-24-switches) | GLES | 160 | 11,160,261,376 |
| Ten default loads | Software | 160 | 11,160,261,376 |
| [Direct, queued, packed](STREAMS.md#access-sizes-on-the-weighted-inputs) and [GE transfer](COPIES.md#a-separate-block-transfer-input) | GLES | 64 | 4,464,103,424 |
| Direct, queued, packed and GE transfer | Software | 64 | 4,464,103,424 |
| [Four larger call layouts](#with-the-dispatcher-change) | Software | 64 | 4,464,104,960 |
| **Total** | | **512** | **35,712,834,560** |

This covers 267,386,880 RGBA bytes including alpha, 3,140,608
stereo mixer bytes, all 34,359,738,368 bytes of main RAM,
1,073,741,824 of VRAM, 8,388,608 of scratchpad and 438,272 of
registers and control state across the captures. Each comparison
checked the same ELF and configuration, the binary pair's hashes,
per-picture lengths, original field digests and the byte streams.

The independent [timing executable audit](WINDOWS.md#checking-the-timing-builds)
also checked the ten fields in every picture on each of the two
executables. Each detected 320 one-bit changes to private copies,
one per field per input and renderer. These 640 faults include
the 400 for the default set. The 20 in-process faults and the
separate GL stream tests are additional. This is a coverage total.
The loads have no common frequency from which to estimate a speedup.

## With the generated vertex loop

Add [`--vertexstep`](STRIDES.md) to the 24 switches above. The
same 512 pictures matched all **35,712,834,560 bytes**. The
same 640 external and 20 in-process faults were caught. All
12 native tests passed, 13 screenshots matched, and the two
upstream sets reproduced the control's 60/74 and 5/8 outcomes.

* On the four weighted GLES inputs the 25-switch build and the
  24-switch build agreed on every decoder destination, producer
  access count, vertex and index payload. The four mapping conditions
  covered 268 vertex chunks and 260 index chunks. The reader caught
  72 errors. In the normal case, 71,339,112 bytes still went from
  the decoder to mapped storage. The overlapping stores remain.
* On all four larger call layouts, block and fixed-code counts,
  branch paths and register transfers matched the 24-switch build
  on every picture. For the 1,024-target list without invalidation,
  block plus fixed work on 2–16 stayed at 4,429,253 instructions,
  compared with 4,745,557 on the control.
* On GLES all 14 inputs had lower mean and peak instruction counts
  after picture 1 than with all switches off. Nevertheless the
  slowest host CPU sample increased on ten of the 14. The first
  transfer picture also went from 9,719,714 to 11,336,567
  instructions, including an increase of 1,612,902 in draw and
  state work. Memory tracking inside the transfer can vary between
  runs of the same executable. Keep the first picture in the report.
* On the software renderer, 11 of 18 inputs had lower mean counts
  on 2–16 and eight had lower peaks. Excluding the tile work on
  the emulation thread changed the former count to 17. These totals
  depend on how the renderer split work between threads.

The following tables compare **off → all 25**. CPU values give
the mean / worst host milliseconds (picture) across three runs.
The count and timing runs used the emulation thread, with other
tests running concurrently on the same computer.

<details>
<summary>GLES, 14 inputs</summary>

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,951,805 → 3,860,110 | 3,951,805 (#1) → 3,860,110 (#1) | 57.37 / 75.97 (#1) | 144.48 / 184.89 (#1) |
| integer | 2–16 | 1,394,848 → 1,353,750 | 2,473,184 (#2) → 2,377,237 (#2) | 5.06 / 22.69 (#12) | 4.14 / 18.05 (#2) |
| vector | 1 | 6,440,730 → 6,354,399 | 6,440,730 (#1) → 6,354,399 (#1) | 123.41 / 182.65 (#1) | 106.87 / 111.38 (#1) |
| vector | 2–16 | 3,560,020 → 3,526,650 | 6,378,881 (#12) → 6,326,849 (#12) | 20.27 / 96.17 (#2) | 12.89 / 33.29 (#4) |
| SDK | 1 | 6,466,329 → 6,351,854 | 6,466,329 (#1) → 6,351,854 (#1) | 86.49 / 100.87 (#1) | 180.47 / 229.69 (#1) |
| SDK | 2–16 | 1,667,972 → 1,605,041 | 2,715,961 (#2) → 2,595,766 (#2) | 25.51 / 83.30 (#7) | 31.12 / 87.96 (#15) |
| draws | 1 | 5,680,618 → 5,560,432 | 5,680,618 (#1) → 5,560,432 (#1) | 139.75 / 186.88 (#1) | 90.62 / 95.62 (#1) |
| draws | 2–16 | 3,403,499 → 3,333,345 | 6,168,529 (#12) → 6,045,428 (#12) | 17.54 / 83.22 (#12) | 15.04 / 97.38 (#12) |
| textures | 1 | 14,227,510 → 13,966,308 | 14,227,510 (#1) → 13,966,308 (#1) | 100.18 / 117.12 (#1) | 173.94 / 306.89 (#1) |
| textures | 2–16 | 12,552,090 → 11,767,653 | 13,358,286 (#16) → 12,299,858 (#2) | 30.81 / 57.86 (#2) | 38.50 / 91.07 (#3) |
| sas | 1 | 4,613,507 → 4,555,472 | 4,613,507 (#1) → 4,555,472 (#1) | 86.47 / 109.89 (#1) | 301.34 / 450.54 (#1) |
| sas | 2–16 | 2,147,636 → 2,142,152 | 3,252,634 (#2) → 3,190,054 (#2) | 5.60 / 31.96 (#2) | 9.75 / 71.20 (#14) |
| calls | 1 | 14,382,994 → 14,278,510 | 14,382,994 (#1) → 14,278,510 (#1) | 166.07 / 226.83 (#1) | 372.51 / 609.66 (#1) |
| calls | 2–16 | 665,217 → 640,266 | 1,797,225 (#2) → 1,714,909 (#2) | 5.18 / 25.24 (#6) | 5.12 / 12.10 (#2) |
| geometry | 1 | 4,994,571 → 4,754,778 | 4,994,571 (#1) → 4,754,778 (#1) | 84.92 / 98.94 (#1) | 149.21 / 217.96 (#1) |
| geometry | 2–16 | 1,285,577 → 1,097,623 | 2,356,025 (#2) → 2,110,078 (#2) | 18.23 / 42.61 (#2) | 18.81 / 140.24 (#16) |
| vag | 1 | 4,878,262 → 4,820,531 | 4,878,262 (#1) → 4,820,531 (#1) | 74.68 / 88.27 (#1) | 95.09 / 115.15 (#1) |
| vag | 2–16 | 2,440,913 → 2,435,458 | 3,527,015 (#2) → 3,464,350 (#2) | 5.83 / 21.55 (#10) | 8.74 / 37.83 (#10) |
| atrac | 1 | 3,451,878 → 3,392,565 | 3,451,878 (#1) → 3,392,565 (#1) | 102.05 / 134.55 (#1) | 116.29 / 144.89 (#1) |
| atrac | 2–16 | 672,106 → 665,444 | 1,782,506 (#2) → 1,718,730 (#2) | 5.69 / 18.25 (#2) | 6.33 / 32.71 (#2) |
| Direct | 1 | 5,445,859 → 5,112,933 | 5,445,859 (#1) → 5,112,933 (#1) | 77.56 / 79.12 (#1) | 165.94 / 207.19 (#1) |
| Direct | 2–16 | 2,041,539 → 1,747,234 | 3,036,219 (#2) → 2,695,983 (#2) | 50.31 / 145.63 (#12) | 57.11 / 215.71 (#15) |
| Queued | 1 | 5,598,179 → 5,281,877 | 5,598,179 (#1) → 5,281,877 (#1) | 120.78 / 138.49 (#1) | 214.60 / 271.17 (#1) |
| Queued | 2–16 | 2,035,002 → 1,757,150 | 3,031,137 (#2) → 2,707,098 (#2) | 32.05 / 67.79 (#12) | 60.19 / 158.04 (#4) |
| Packed | 1 | 7,823,126 → 7,512,337 | 7,823,126 (#1) → 7,512,337 (#1) | 206.80 / 208.47 (#1) | 260.07 / 273.73 (#1) |
| Packed | 2–16 | 3,859,746 → 3,581,578 | 5,738,489 (#12) → 5,328,794 (#12) | 95.23 / 152.74 (#2) | 120.52 / 221.34 (#14) |
| transfer | 1 | 9,719,714 → 11,336,567 | 9,719,714 (#1) → 11,336,567 (#1) | 98.25 / 118.36 (#1) | 113.46 / 121.72 (#1) |
| transfer | 2–16 | 304,699 → 280,846 | 1,601,990 (#2) → 1,521,164 (#2) | 2.66 / 17.28 (#2) | 3.53 / 17.00 (#2) |

</details>

<details>
<summary>Software renderer, 18 inputs</summary>

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,115,950 → 3,150,790 | 3,115,950 (#1) → 3,150,790 (#1) | 44.20 / 71.27 (#1) | 45.10 / 54.58 (#1) |
| integer | 2–16 | 1,884,558 → 1,666,686 | 2,878,153 (#12) → 2,739,078 (#12) | 1.94 / 7.14 (#2) | 2.78 / 9.10 (#2) |
| vector | 1 | 5,260,157 → 6,467,372 | 5,260,157 (#1) → 6,467,372 (#1) | 49.29 / 65.82 (#1) | 96.91 / 112.25 (#1) |
| vector | 2–16 | 4,079,960 → 3,595,160 | 7,143,157 (#12) → 6,464,611 (#12) | 7.84 / 15.50 (#12) | 11.14 / 23.81 (#2) |
| SDK | 1 | 39,159,724 → 39,292,701 | 39,159,724 (#1) → 39,292,701 (#1) | 250.97 / 388.64 (#1) | 267.10 / 272.19 (#1) |
| SDK | 2–16 | 36,075,344 → 41,651,025 | 36,956,956 (#16) → 45,585,277 (#4) | 137.32 / 203.12 (#2) | 180.68 / 242.96 (#7) |
| draws | 1 | 5,331,108 → 6,856,952 | 5,331,108 (#1) → 6,856,952 (#1) | 44.99 / 56.60 (#1) | 67.31 / 118.62 (#1) |
| draws | 2–16 | 3,464,687 → 5,804,703 | 6,127,640 (#12) → 11,682,946 (#12) | 8.98 / 19.20 (#12) | 15.58 / 62.91 (#13) |
| textures | 1 | 18,027,956 → 13,395,354 | 18,027,956 (#1) → 13,395,354 (#1) | 77.05 / 89.08 (#1) | 62.43 / 64.69 (#1) |
| textures | 2–16 | 8,945,196 → 8,241,043 | 15,343,434 (#2) → 15,259,052 (#7) | 29.15 / 51.36 (#2) | 28.87 / 104.45 (#8) |
| sas | 1 | 3,425,962 → 3,810,845 | 3,425,962 (#1) → 3,810,845 (#1) | 48.15 / 52.95 (#1) | 49.68 / 53.67 (#1) |
| sas | 2–16 | 2,566,763 → 2,151,428 | 3,341,886 (#8) → 2,819,183 (#7) | 4.38 / 10.33 (#2) | 3.85 / 10.65 (#2) |
| calls | 1 | 13,195,080 → 13,122,323 | 13,195,080 (#1) → 13,122,323 (#1) | 189.08 / 197.17 (#1) | 181.84 / 188.87 (#1) |
| calls | 2–16 | 1,132,067 → 989,315 | 1,304,051 (#2) → 1,983,714 (#11) | 4.27 / 12.08 (#13) | 4.80 / 21.99 (#9) |
| geometry | 1 | 10,475,959 → 12,458,043 | 10,475,959 (#1) → 12,458,043 (#1) | 67.52 / 88.52 (#1) | 155.48 / 187.47 (#1) |
| geometry | 2–16 | 7,789,052 → 11,327,765 | 7,949,281 (#7) → 15,663,667 (#11) | 19.51 / 31.37 (#7) | 47.83 / 66.34 (#6) |
| vag | 1 | 3,510,336 → 3,633,904 | 3,510,336 (#1) → 3,633,904 (#1) | 45.13 / 58.06 (#1) | 49.97 / 55.55 (#1) |
| vag | 2–16 | 2,486,773 → 2,748,836 | 3,619,420 (#5) → 3,640,617 (#11) | 4.22 / 11.81 (#4) | 4.63 / 11.35 (#11) |
| atrac | 1 | 2,508,450 → 2,582,306 | 2,508,450 (#1) → 2,582,306 (#1) | 45.38 / 48.38 (#1) | 45.64 / 55.68 (#1) |
| atrac | 2–16 | 1,240,939 → 918,736 | 2,130,754 (#2) → 2,080,208 (#3) | 4.59 / 11.79 (#2) | 5.14 / 17.08 (#2) |
| Direct | 1 | 109,436,849 → 109,778,441 | 109,436,849 (#1) → 109,778,441 (#1) | 970.82 / 1139.05 (#1) | 621.25 / 669.08 (#1) |
| Direct | 2–16 | 110,822,642 → 111,489,973 | 170,788,394 (#12) → 171,623,417 (#12) | 697.35 / 1652.33 (#12) | 548.55 / 926.38 (#12) |
| Queued | 1 | 109,490,564 → 111,493,475 | 109,490,564 (#1) → 111,493,475 (#1) | 499.36 / 527.82 (#1) | 651.48 / 729.10 (#1) |
| Queued | 2–16 | 110,156,862 → 111,317,756 | 170,800,347 (#12) → 171,603,278 (#12) | 466.01 / 867.86 (#12) | 631.46 / 1271.02 (#12) |
| Packed | 1 | 149,157,097 → 148,202,868 | 149,157,097 (#1) → 148,202,868 (#1) | 701.21 / 853.39 (#1) | 915.65 / 1139.18 (#1) |
| Packed | 2–16 | 184,630,736 → 151,911,765 | 252,356,136 (#12) → 219,905,051 (#12) | 700.60 / 1064.81 (#12) | 891.67 / 1504.39 (#12) |
| transfer | 1 | 9,525,894 → 11,406,735 | 9,525,894 (#1) → 11,406,735 (#1) | 44.45 / 60.12 (#1) | 91.89 / 106.82 (#1) |
| transfer | 2–16 | 1,260,272 → 843,809 | 1,508,102 (#2) → 1,617,570 (#8) | 2.07 / 8.00 (#2) | 3.23 / 14.54 (#2) |
| wide | 1 | 49,557,051 → 48,922,858 | 49,557,051 (#1) → 48,922,858 (#1) | 630.72 / 731.37 (#1) | 1684.43 / 3310.24 (#1) |
| wide | 2–16 | 1,450,801 → 1,052,238 | 2,011,715 (#4) → 1,987,452 (#12) | 5.77 / 13.05 (#2) | 16.43 / 92.48 (#2) |
| recompile | 1 | 49,108,155 → 48,690,543 | 49,108,155 (#1) → 48,690,543 (#1) | 676.25 / 719.70 (#1) | 652.77 / 754.38 (#1) |
| recompile | 2–16 | 1,361,951 → 1,486,755 | 3,814,781 (#9) → 4,233,819 (#9) | 11.47 / 101.68 (#9) | 11.59 / 106.25 (#9) |
| spread | 1 | 98,690,862 → 98,419,709 | 98,690,862 (#1) → 98,419,709 (#1) | 880.54 / 953.55 (#1) | 1288.00 / 1443.70 (#1) |
| spread | 2–16 | 20,352,831 → 20,047,650 | 97,614,764 (#4) → 98,228,014 (#4) | 260.08 / 982.02 (#2) | 333.72 / 1300.54 (#3) |
| late | 1 | 98,588,204 → 98,440,874 | 98,588,204 (#1) → 98,440,874 (#1) | 541.59 / 791.92 (#1) | 1090.97 / 1370.15 (#1) |
| late | 2–16 | 20,587,522 → 20,212,330 | 98,393,735 (#4) → 97,581,237 (#4) | 128.55 / 708.36 (#2) | 289.11 / 1287.69 (#2) |

</details>

## With direct rectangle expansion

Add [`--rects`](RECTANGLES.md) to the previous 25 switches.
Include the `sprites` and [`limits`](RECTANGLES.md#mixing-the-direct-and-staged-paths)
ELFs on both renderers. The [coverage check](README.md#recheck-the-coverage-totals)
with `--expect 20 36` verified **40,176,933,376 matched bytes
across 576 pictures**. That includes 300,810,240 picture bytes
and 3,527,680 sound bytes. All 720 external and 20 in-process
faults were detected. The 26-switch build passed all 12 native
tests and matched all 13 screenshots including alpha. The same
14 of 74 upstream comparisons and 3 of 8 branch cases failed
with identical output to the control.

* The normal mapped path on the three rectangle loads accepted
  22,364,160 of 24,330,240 vertex bytes. Across four mapping
  conditions the stream checks matched 260 vertex and 256 index
  chunks for these loads and the triangle control. They caught
  114 faults. The mixed limit test added 72 vertex and 64 index
  chunks and caught 34 faults. The four weighted inputs matched
  the 25-switch routing and accesses again, with 72 faults caught.
* On the four larger call layouts, counts of block entries,
  register transfers and fixed instructions still matched the
  24-switch build. The [repeated transfer test](COPIES.md#four-repeats-per-build)
  found 54,151 instructions outside memory tracking on picture 1
  and 813,975 on pictures 2–16, versus 71,903 and 1,080,255 off.
  The tracking work on picture 1 still varied between runs.
* On GLES, all 16 emulation-thread mean and peak instruction
  counts fell for pictures 2–16. Only four mean CPU times and
  eight CPU peaks fell. The texture load also ran 11,800,317 →
  13,516,031 instructions on other workers. This excludes the
  softpipe render thread.
* On the software renderer, four of 20 mean instruction counts
  and eight peaks fell on that thread. Outside its tile work,
  17 of 20 counts fell. Queued, packed and limits were the
  exceptions. The total across emulation and worker threads
  fell on 17 inputs.

Below, **off → all 26** covers the emulation thread. CPU is
mean / slowest host ms (picture) across three shared-host runs.
Counts and clocks come from separate runs. Do not use these
results to rank inputs or estimate Cortex-A53 time.

<details>
<summary>GLES, 16 inputs</summary>

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,951,805 → 3,859,744 | 3,951,805 (#1) → 3,859,744 (#1) | 57.37 / 75.97 (#1) | 140.65 / 178.98 (#1) |
| integer | 2–16 | 1,394,848 → 1,353,442 | 2,473,184 (#2) → 2,376,908 (#2) | 5.06 / 22.69 (#12) | 6.15 / 25.11 (#6) |
| vector | 1 | 6,440,730 → 6,354,129 | 6,440,730 (#1) → 6,354,129 (#1) | 123.41 / 182.65 (#1) | 104.14 / 108.52 (#1) |
| vector | 2–16 | 3,560,020 → 3,526,402 | 6,378,881 (#12) → 6,326,567 (#12) | 20.27 / 96.17 (#2) | 12.23 / 26.32 (#2) |
| SDK | 1 | 6,466,329 → 6,351,907 | 6,466,329 (#1) → 6,351,907 (#1) | 86.49 / 100.87 (#1) | 199.61 / 271.19 (#1) |
| SDK | 2–16 | 1,667,972 → 1,604,974 | 2,715,961 (#2) → 2,595,753 (#2) | 25.51 / 83.30 (#7) | 34.18 / 66.49 (#15) |
| draws | 1 | 5,680,618 → 5,538,931 | 5,680,618 (#1) → 5,538,931 (#1) | 139.75 / 186.88 (#1) | 98.09 / 100.23 (#1) |
| draws | 2–16 | 3,403,499 → 3,310,395 | 6,168,529 (#12) → 6,002,566 (#12) | 17.54 / 83.22 (#12) | 16.75 / 47.88 (#2) |
| textures | 1 | 14,227,510 → 13,957,291 | 14,227,510 (#1) → 13,957,291 (#1) | 100.18 / 117.12 (#1) | 222.27 / 408.62 (#1) |
| textures | 2–16 | 12,552,090 → 11,764,529 | 13,358,286 (#16) → 12,289,188 (#2) | 30.81 / 57.86 (#2) | 43.89 / 158.89 (#14) |
| sas | 1 | 4,613,507 → 4,555,424 | 4,613,507 (#1) → 4,555,424 (#1) | 86.47 / 109.89 (#1) | 87.10 / 90.33 (#1) |
| sas | 2–16 | 2,147,636 → 2,141,869 | 3,252,634 (#2) → 3,190,069 (#2) | 5.60 / 31.96 (#2) | 7.20 / 16.70 (#11) |
| calls | 1 | 14,382,994 → 14,278,229 | 14,382,994 (#1) → 14,278,229 (#1) | 166.07 / 226.83 (#1) | 264.38 / 289.79 (#1) |
| calls | 2–16 | 665,217 → 639,861 | 1,797,225 (#2) → 1,714,601 (#2) | 5.18 / 25.24 (#6) | 6.06 / 23.14 (#2) |
| geometry | 1 | 4,994,571 → 4,755,050 | 4,994,571 (#1) → 4,755,050 (#1) | 84.92 / 98.94 (#1) | 135.37 / 150.46 (#1) |
| geometry | 2–16 | 1,285,577 → 1,097,741 | 2,356,025 (#2) → 2,110,419 (#2) | 18.23 / 42.61 (#2) | 19.83 / 50.88 (#5) |
| vag | 1 | 4,878,262 → 4,820,075 | 4,878,262 (#1) → 4,820,075 (#1) | 74.68 / 88.27 (#1) | 88.46 / 97.60 (#1) |
| vag | 2–16 | 2,440,913 → 2,435,132 | 3,527,015 (#2) → 3,464,021 (#2) | 5.83 / 21.55 (#10) | 7.30 / 24.07 (#14) |
| atrac | 1 | 3,451,878 → 3,392,284 | 3,451,878 (#1) → 3,392,284 (#1) | 102.05 / 134.55 (#1) | 101.57 / 134.73 (#1) |
| atrac | 2–16 | 672,106 → 665,158 | 1,782,506 (#2) → 1,718,422 (#2) | 5.69 / 18.25 (#2) | 5.91 / 20.44 (#2) |
| Direct | 1 | 5,445,859 → 5,112,866 | 5,445,859 (#1) → 5,112,866 (#1) | 77.56 / 79.12 (#1) | 148.70 / 156.03 (#1) |
| Direct | 2–16 | 2,041,539 → 1,747,180 | 3,036,219 (#2) → 2,695,929 (#2) | 50.31 / 145.63 (#12) | 65.90 / 256.24 (#9) |
| Queued | 1 | 5,598,179 → 5,281,829 | 5,598,179 (#1) → 5,281,829 (#1) | 120.78 / 138.49 (#1) | 383.98 / 739.08 (#1) |
| Queued | 2–16 | 2,035,002 → 1,757,083 | 3,031,137 (#2) → 2,707,001 (#2) | 32.05 / 67.79 (#12) | 75.30 / 304.55 (#10) |
| Packed | 1 | 7,823,126 → 7,512,315 | 7,823,126 (#1) → 7,512,315 (#1) | 206.80 / 208.47 (#1) | 234.32 / 244.97 (#1) |
| Packed | 2–16 | 3,859,746 → 3,581,454 | 5,738,489 (#12) → 5,329,003 (#12) | 95.23 / 152.74 (#2) | 98.95 / 152.69 (#12) |
| transfer | 1 | 9,719,714 → 9,644,381 | 9,719,714 (#1) → 9,644,381 (#1) | 98.25 / 118.36 (#1) | 111.35 / 135.65 (#1) |
| transfer | 2–16 | 304,699 → 280,437 | 1,601,990 (#2) → 1,520,910 (#2) | 2.66 / 17.28 (#2) | 3.75 / 22.41 (#2) |
| sprites | 1 | 5,758,135 → 5,276,819 | 5,758,135 (#1) → 5,276,819 (#1) | 118.52 / 129.80 (#1) | 110.70 / 119.93 (#1) |
| sprites | 2–16 | 3,244,165 → 2,790,451 | 5,862,189 (#12) → 5,021,346 (#12) | 17.05 / 60.81 (#12) | 12.74 / 25.84 (#12) |
| limits | 1 | 3,226,990 → 3,169,255 | 3,226,990 (#1) → 3,169,255 (#1) | 123.51 / 128.72 (#1) | 127.51 / 175.86 (#1) |
| limits | 2–16 | 1,538,969 → 1,314,045 | 5,208,195 (#4) → 4,386,619 (#4) | 14.87 / 90.89 (#4) | 9.99 / 53.62 (#4) |

</details>

<details>
<summary>Software renderer, 20 inputs</summary>

| Input | Pictures | Mean instructions | Peak instructions | CPU off | CPU on |
|---|---|---:|---:|---:|---:|
| integer | 1 | 3,115,950 → 2,948,694 | 3,115,950 (#1) → 2,948,694 (#1) | 44.20 / 71.27 (#1) | 39.83 / 44.90 (#1) |
| integer | 2–16 | 1,884,558 → 2,080,305 | 2,878,153 (#12) → 3,704,409 (#12) | 1.94 / 7.14 (#2) | 3.03 / 7.90 (#2) |
| vector | 1 | 5,260,157 → 5,555,748 | 5,260,157 (#1) → 5,555,748 (#1) | 49.29 / 65.82 (#1) | 76.63 / 89.39 (#1) |
| vector | 2–16 | 4,079,960 → 4,393,131 | 7,143,157 (#12) → 7,736,529 (#12) | 7.84 / 15.50 (#12) | 11.10 / 18.69 (#2) |
| SDK | 1 | 39,159,724 → 39,190,829 | 39,159,724 (#1) → 39,190,829 (#1) | 250.97 / 388.64 (#1) | 284.27 / 294.93 (#1) |
| SDK | 2–16 | 36,075,344 → 39,339,627 | 36,956,956 (#16) → 48,163,136 (#3) | 137.32 / 203.12 (#2) | 182.18 / 258.77 (#9) |
| draws | 1 | 5,331,108 → 5,412,285 | 5,331,108 (#1) → 5,412,285 (#1) | 44.99 / 56.60 (#1) | 54.72 / 65.79 (#1) |
| draws | 2–16 | 3,464,687 → 5,552,696 | 6,127,640 (#12) → 6,478,937 (#6) | 8.98 / 19.20 (#12) | 14.77 / 40.83 (#12) |
| textures | 1 | 18,027,956 → 8,501,199 | 18,027,956 (#1) → 8,501,199 (#1) | 77.05 / 89.08 (#1) | 129.28 / 187.35 (#1) |
| textures | 2–16 | 8,945,196 → 9,249,151 | 15,343,434 (#2) → 21,568,843 (#13) | 29.15 / 51.36 (#2) | 40.31 / 117.53 (#5) |
| sas | 1 | 3,425,962 → 3,432,938 | 3,425,962 (#1) → 3,432,938 (#1) | 48.15 / 52.95 (#1) | 103.70 / 213.39 (#1) |
| sas | 2–16 | 2,566,763 → 2,847,386 | 3,341,886 (#8) → 3,351,710 (#16) | 4.38 / 10.33 (#2) | 6.29 / 29.07 (#4) |
| calls | 1 | 13,195,080 → 13,821,941 | 13,195,080 (#1) → 13,821,941 (#1) | 189.08 / 197.17 (#1) | 183.74 / 190.67 (#1) |
| calls | 2–16 | 1,132,067 → 1,487,609 | 1,304,051 (#2) → 1,988,403 (#8) | 4.27 / 12.08 (#13) | 5.72 / 30.93 (#10) |
| geometry | 1 | 10,475,959 → 17,785,217 | 10,475,959 (#1) → 17,785,217 (#1) | 67.52 / 88.52 (#1) | 174.64 / 205.91 (#1) |
| geometry | 2–16 | 7,789,052 → 13,392,499 | 7,949,281 (#7) → 15,219,333 (#16) | 19.51 / 31.37 (#7) | 70.39 / 150.15 (#9) |
| vag | 1 | 3,510,336 → 4,795,749 | 3,510,336 (#1) → 4,795,749 (#1) | 45.13 / 58.06 (#1) | 62.67 / 83.64 (#1) |
| vag | 2–16 | 2,486,773 → 3,268,312 | 3,619,420 (#5) → 3,648,980 (#15) | 4.22 / 11.81 (#4) | 5.29 / 13.33 (#2) |
| atrac | 1 | 2,508,450 → 2,667,834 | 2,508,450 (#1) → 2,667,834 (#1) | 45.38 / 48.38 (#1) | 47.37 / 48.11 (#1) |
| atrac | 2–16 | 1,240,939 → 1,500,072 | 2,130,754 (#2) → 2,080,832 (#7) | 4.59 / 11.79 (#2) | 5.41 / 16.75 (#2) |
| Direct | 1 | 109,436,849 → 109,319,664 | 109,436,849 (#1) → 109,319,664 (#1) | 970.82 / 1139.05 (#1) | 676.01 / 718.04 (#1) |
| Direct | 2–16 | 110,822,642 → 110,962,369 | 170,788,394 (#12) → 170,592,390 (#12) | 697.35 / 1652.33 (#12) | 522.93 / 902.83 (#12) |
| Queued | 1 | 109,490,564 → 109,528,559 | 109,490,564 (#1) → 109,528,559 (#1) | 499.36 / 527.82 (#1) | 511.63 / 613.49 (#1) |
| Queued | 2–16 | 110,156,862 → 110,162,451 | 170,800,347 (#12) → 170,860,456 (#12) | 466.01 / 867.86 (#12) | 507.63 / 942.98 (#12) |
| Packed | 1 | 149,157,097 → 148,885,921 | 149,157,097 (#1) → 148,885,921 (#1) | 701.21 / 853.39 (#1) | 848.79 / 928.77 (#1) |
| Packed | 2–16 | 184,630,736 → 152,159,644 | 252,356,136 (#12) → 225,937,980 (#12) | 700.60 / 1064.81 (#12) | 830.80 / 1246.86 (#12) |
| transfer | 1 | 9,525,894 → 9,267,058 | 9,525,894 (#1) → 9,267,058 (#1) | 44.45 / 60.12 (#1) | 63.85 / 65.05 (#1) |
| transfer | 2–16 | 1,260,272 → 644,327 | 1,508,102 (#2) → 1,224,016 (#12) | 2.07 / 8.00 (#2) | 2.53 / 10.49 (#2) |
| sprites | 1 | 14,421,800 → 32,349,351 | 14,421,800 (#1) → 32,349,351 (#1) | 133.14 / 178.02 (#1) | 116.54 / 158.11 (#1) |
| sprites | 2–16 | 26,653,674 → 24,334,522 | 57,153,207 (#12) → 36,820,638 (#12) | 113.84 / 222.45 (#5) | 82.43 / 179.26 (#12) |
| limits | 1 | 2,041,644 → 3,384,203 | 2,041,644 (#1) → 3,384,203 (#1) | 61.99 / 72.75 (#1) | 97.67 / 174.76 (#1) |
| limits | 2–16 | 4,550,073 → 4,640,571 | 15,689,906 (#11) → 16,284,484 (#8) | 17.54 / 94.29 (#4) | 16.98 / 56.20 (#4) |
| wide | 1 | 49,557,051 → 49,976,208 | 49,557,051 (#1) → 49,976,208 (#1) | 630.72 / 731.37 (#1) | 921.40 / 1063.73 (#1) |
| wide | 2–16 | 1,450,801 → 1,123,304 | 2,011,715 (#4) → 1,992,782 (#8) | 5.77 / 13.05 (#2) | 8.49 / 29.11 (#2) |
| recompile | 1 | 49,108,155 → 49,915,406 | 49,108,155 (#1) → 49,915,406 (#1) | 676.25 / 719.70 (#1) | 697.79 / 790.19 (#1) |
| recompile | 2–16 | 1,361,951 → 1,504,660 | 3,814,781 (#9) → 3,474,408 (#9) | 11.47 / 101.68 (#9) | 12.92 / 132.61 (#9) |
| spread | 1 | 98,690,862 → 98,268,049 | 98,690,862 (#1) → 98,268,049 (#1) | 880.54 / 953.55 (#1) | 1031.38 / 1140.71 (#1) |
| spread | 2–16 | 20,352,831 → 20,752,952 | 97,614,764 (#4) → 97,924,670 (#4) | 260.08 / 982.02 (#2) | 291.58 / 1096.99 (#4) |
| late | 1 | 98,588,204 → 99,265,170 | 98,588,204 (#1) → 99,265,170 (#1) | 541.59 / 791.92 (#1) | 1128.44 / 1229.72 (#1) |
| late | 2–16 | 20,587,522 → 20,826,998 | 98,393,735 (#4) → 97,938,685 (#4) | 128.55 / 708.36 (#2) | 295.38 / 1115.90 (#4) |

</details>
