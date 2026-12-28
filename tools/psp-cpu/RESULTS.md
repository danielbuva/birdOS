# Isolated instruction counts for the first twelve patches

These tables use the ten original inputs built with `--pcm`.
Each row changes just the named switch from [EXPERIMENTS.md](EXPERIMENTS.md).
The last row combines **only** those twelve. It predates the hash,
block-entry, syscall, vertex-stream and GE copy experiments.

* Every number is an executed AArch64 instruction count under QEMU.
  Keep the first picture separate from the next fifteen. A negative
  delta is fewer instructions. It does not predict processor time or
  order the workloads by importance.
* For each renderer, the control and thirteen candidates retained
  the same ELF and INI hashes, all ten field sizes and digests for
  16 pictures per input. That is 22,400 verified buffers and 6,720
  separate host timing samples per renderer. The host CPU means and
  slowest pictures for the targeted tests are in [the individual
  experiments](EXPERIMENTS.md).
* Use the same `--probe --egl --work` build options for the control
  and each candidate, enabling its additional switch at build time.
  Run the two renderer commands in [the comparison procedure](EXPERIMENTS.md#comparing-one-switch).
  To regenerate either table with [report.py](report.py), run this
  from the directory of results for that renderer.

```sh
python3 -B "$lab/report.py" --changes off normals positions colors bounds \
    flush batch extent link indirect dot bones depth all
```

## GLES

Only the emulation thread contributes. The reader discards every
row from the separate softpipe thread. A small delta can be within
[control repeat variation](COUNTS.md). Compare the code section the
patch actually changed and repeat the measurement.

### Picture 1

Emulation-thread instructions. First row is the control, subsequent rows give
each change from that control. Negative values mean fewer instructions.

| Build | integer | vector | skin | draws | textures | sas | calls | geometry | vag | atrac |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 3,951,486 | 6,442,088 | 6,466,282 | 5,679,198 | 14,226,413 | 4,349,631 | 14,382,536 | 4,993,310 | 4,878,771 | 3,451,429 |
| normals | +5 | +5 | -3 | -2,515 | -1,467 | -43 | +5 | -93,819 | +112 | +122 |
| positions | +11 | -37 | -2 | -1,490 | -722 | -236 | +22 | -69,490 | +69 | +91 |
| colors | +48 | +48 | 0 | +48 | +97 | -11 | 0 | -9,099 | -252 | +176 |
| bounds | +48 | 0 | 0 | 0 | 0 | 0 | +48 | -4,520 | +106 | -282 |
| flush | -563 | -563 | -183 | -37,859 | -9,612 | -611 | -563 | -2,986 | -456 | -386 |
| batch | +28 | +71 | +65 | +28 | -19,031 | +21 | +20 | +16 | +176 | +453 |
| extent | 0 | +48 | 0 | 0 | +610 | -146 | +48 | 0 | +551 | -340 |
| link | -28,771 | +2,386 | +7,931 | -3,286 | +471 | +4,589 | +12,008 | +7,132 | +4,972 | +4,639 |
| indirect | -674 | -714 | -2,769 | -2,754 | -1,677 | -742 | -20,304 | -1,577 | -651 | -1,077 |
| dot | -11 | -8,203 | 0 | 0 | +97 | -204 | +6 | -48 | -11 | +128 |
| bones | +48 | +48 | -9,404 | +48 | +97 | -48 | +48 | +428 | +155 | -291 |
| depth | +40 | -4 | +3 | +40 | -8 | +474 | -4 | -45 | +102 | -343 |
| all | -30,065 | -7,131 | -4,219 | -46,465 | -30,696 | +2,523 | -8,999 | -175,953 | +2,782 | +2,077 |

### Sum of pictures 2–16

Emulation-thread instructions. First row is the control, subsequent rows give
each change from that control. Negative values mean fewer instructions.

| Build | integer | vector | skin | draws | textures | sas | calls | geometry | vag | atrac |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 20,924,549 | 53,402,323 | 25,023,070 | 51,042,329 | 188,271,581 | 27,733,446 | 9,979,982 | 19,285,560 | 36,615,012 | 10,083,752 |
| normals | +937 | -957 | -1,278 | -46,970 | -87,690 | -727 | -341 | -1,403,471 | -356 | -1,772 |
| positions | -1,927 | -2,110 | -4,061 | -27,839 | -20,739 | -1,519 | -1,657 | -1,023,284 | -1,428 | -1,433 |
| colors | +3,820 | -111 | -1,619 | -2,916 | -50,573 | -1,870 | +366 | -134,526 | -691 | -864 |
| bounds | +494 | -996 | -1,430 | -5,322 | -64,360 | -143 | +319 | -66,023 | +1,361 | -295 |
| flush | -7,854 | -10,062 | -994 | -607,666 | -225,203 | -9,929 | -9,933 | -43,655 | -8,596 | -9,050 |
| batch | +1,561 | -2 | -2,116 | -2,741 | -8,876,614 | -250 | -54 | +569 | +1,452 | +127 |
| extent | +1,729 | -72 | -3,120 | -3,289 | -72,212 | +25 | -28 | -431 | -327 | -177 |
| link | -534,592 | -60,049 | -90,280 | -115,200 | -117,445 | +556 | -49,001 | -31,347 | -1,009 | -19,603 |
| indirect | -2,259 | -2,721 | -8,379 | -39,939 | +6,286 | -2,722 | -63,442 | -4,246 | -1,688 | -1,834 |
| dot | +203 | -139,398 | -2,276 | -2,611 | -56,768 | -1,354 | -1,287 | -234 | -624 | +353 |
| bones | +1,358 | -209 | -140,555 | -2,456 | -54,141 | -479 | +741 | -606 | +952 | +1,378 |
| depth | +5,203 | -2,123 | +331 | -1,434 | +14,517 | +521 | -1,342 | -590 | -1,049 | -135 |
| all | -546,287 | -208,762 | -236,946 | -793,863 | -9,163,985 | -15,331 | -122,829 | -2,733,778 | -13,211 | -32,240 |

## PPSSPP software renderer

This is a second check of correctness and generated code. The totals
include tiles that the emulation thread processed itself. The amount
that runs there can change sharply between runs of one executable.
For example, the twelve changes together on `draws` cost 39,648,206
more instructions after picture 1 on the emulation thread. Its tile
work alone grew by 39,864,536 instructions. Other work on this thread
fell by 216,330. See [the split by worker](COUNTS.md#why-the-software-renderer-varies-between-runs).
Keep these totals out of any estimate of GLES performance.

### Picture 1

Emulation-thread instructions. First row is the control, subsequent rows give
each change from that control. Negative values mean fewer instructions.

| Build | integer | vector | skin | draws | textures | sas | calls | geometry | vag | atrac |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 3,095,198 | 5,260,099 | 39,980,377 | 4,162,238 | 8,492,493 | 3,010,456 | 13,293,818 | 10,224,011 | 4,335,209 | 2,964,395 |
| normals | +551,601 | +107,394 | +864,467 | +65,617 | -3,532,807 | +552,866 | +53,061 | +4,451,776 | -601,110 | -354,302 |
| positions | +484,240 | +152,171 | +678,658 | +1,939,537 | -1,195,083 | +327,310 | +250,228 | +971,887 | -644,308 | -54,722 |
| colors | -151,407 | +247,096 | +2,120,845 | +3,174,824 | +5,151,460 | +475 | +472,886 | -29,002 | -625,298 | -476,780 |
| bounds | -211,944 | +152,091 | +6,901,346 | +2,062,214 | +4,963,026 | +227,852 | -41,060 | +24,572 | -143,730 | -435,893 |
| flush | +313,398 | +474,402 | -26,697 | +64,777 | -1,464,108 | +290,287 | +225,403 | +16,645 | -666,700 | -465,677 |
| batch | -13,600 | +155,143 | +5,552,164 | -294,311 | -909,553 | +151,766 | +526,159 | +1,356,634 | -203,256 | -524,073 |
| extent | -238,155 | -28,503 | +872,815 | -294,846 | -1,096,124 | +48,052 | +6,758 | +1,108,202 | -776,942 | -28,713 |
| link | -239,050 | +491,431 | -806,712 | +541,932 | -1,175,784 | +4,611 | -46,166 | +3,135,347 | -640,584 | +2,729 |
| indirect | +928,091 | +504,798 | +4,221,673 | +2,929,111 | +3,812,954 | +323,721 | +342,641 | +2,725,158 | -645,014 | +83,196 |
| dot | -172,330 | -7,612 | +1,537,457 | +2,814,243 | +7,334,884 | +295,123 | +284,143 | +408,749 | -513,845 | -457,755 |
| bones | -91,529 | +176,104 | +6,580,044 | +3,173,815 | -4,578,635 | +38,909 | +53,546 | +4,587,882 | -49,709 | -393,120 |
| depth | +322,477 | +171,097 | +8,637,409 | +523,288 | -774,513 | +152,120 | +54,286 | +2,099,156 | -625,362 | -390,958 |
| all | +151,194 | +252,793 | +676,842 | +2,571,945 | +246,685 | +3,854 | +429,919 | +248,389 | -746,358 | -174,145 |

### Sum of pictures 2–16

Emulation-thread instructions. First row is the control, subsequent rows give
each change from that control. Negative values mean fewer instructions.

| Build | integer | vector | skin | draws | textures | sas | calls | geometry | vag | atrac |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 28,114,516 | 60,512,860 | 564,242,763 | 43,967,815 | 107,476,959 | 32,219,732 | 17,246,028 | 117,757,646 | 46,078,840 | 23,932,444 |
| normals | +3,603,602 | +2,435,380 | +5,959,512 | +41,490,497 | +1,261,808 | +4,155,766 | +1,799,276 | +28,077,802 | -3,628,601 | -2,122,921 |
| positions | +7,718,423 | +4,645,897 | +26,776,818 | +45,188,584 | +12,536,147 | +3,483,807 | +2,639,939 | +29,257,788 | -2,688,063 | -2,820,620 |
| colors | -427,398 | +5,953,086 | +25,499,096 | +42,079,757 | +96,228,282 | -36,954 | +3,739,694 | +12,214,475 | -1,042,576 | -4,640,338 |
| bounds | +2,414,372 | -337,716 | +38,903,977 | +33,607,619 | +1,201,362 | -1,668,797 | +564,759 | +3,484,901 | -9,296,513 | -4,013,745 |
| flush | +4,035,329 | -345,357 | +8,012,927 | +36,610,264 | -3,007,503 | +2,001,835 | -3,223,624 | +14,867,952 | -1,372,917 | -3,091,451 |
| batch | +1,478,882 | +741,058 | +13,894,560 | +22,923,069 | +22,995,927 | +6,458,652 | +4,840,976 | +21,307,610 | -3,456,104 | -4,913,196 |
| extent | -25,617 | -1,107,265 | +3,618,670 | +32,825,213 | -6,506,373 | +1,761,936 | +3,922,821 | +24,677,664 | -4,105,828 | -4,365,240 |
| link | -1,539,190 | -2,648,744 | +31,111,411 | +25,794,161 | +7,607,853 | +1,024,002 | +1,875,558 | +22,511,329 | +295,591 | -2,825,640 |
| indirect | +583,908 | +4,655,533 | +63,038,012 | +36,902,072 | +14,947,358 | +2,877,503 | -5,079,107 | +47,824,426 | -1,533,595 | -9,627,733 |
| dot | +1,037,540 | +3,027,892 | +8,305,199 | +24,053,669 | -7,905,558 | +7,516,350 | -1,437,595 | +13,840,188 | -4,012,721 | -6,332,706 |
| bones | +2,009,096 | +2,297,242 | +61,004,702 | +41,719,999 | +12,303,625 | +2,300,787 | +5,986,022 | +58,387,203 | -2,557,265 | -4,027,531 |
| depth | -2,923,183 | +2,619,238 | +37,985,509 | +15,625,202 | +11,680,699 | +5,624,690 | +3,310,487 | +26,391,624 | +2,180,472 | -4,223,615 |
| all | +1,927,024 | +2,453,111 | +3,048,055 | +39,648,206 | +33,038,321 | +81,690 | +2,088,884 | +9,805,073 | +3,767,342 | +2,089,675 |
