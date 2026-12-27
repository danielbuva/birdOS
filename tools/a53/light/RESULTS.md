# Instruction counts for six console cores

**Eighteen of the 19 changes are on in the system recipe**, after [times on a
handheld](#on-a-handheld). `mgba-wram` brought nothing there and is gone. Build 25 has
the first sixteen, `snes9x-half` and `pce-wave` came after it.
Everything below that section was counted in [the AArch64 lab](README.md)
before those times. With all switches on, the largest count
fell on each of 41 programs. A count says how many instructions ran. It cannot tell
which frame took the most time, how long the panel waited or how much
power the handheld used.

Nine more GBA switches came later and are [on too](#nine-more-for-the-game-boy-advance).
Their counts are on [their own page](GBA.md), and the totals here do not include them.

The branch started at `c6799c7a67c4fc2dd1fe051b26390835dd5e9223` and
merged `683446854cae27700798492e2268676f0c636852` in `e383d993a`.
**Old** uses that merged main revision, including its GBA tilt patch.
**New** uses the same pinned cores and the same options with all 19
switches on. The core recipe is at `af9574f4f`. The default build selects
none. Neither the emulator versions nor the original SNES pixel patch
changed. The [profiles](PROFILES.md) explain the ten most expensive
functions for each console on a training program and a diagnostic.

GCC 14.2 built the libraries on Debian 13 for AArch64. The five cores
with profile-guided builds used the same training cartridges on both
sides. mGBA used link-time optimization. The guest used its own C
library and compiler. The counts come from QEMU 10.0.13 in user mode
with `-cpu cortex-a53`. The byte comparisons ran directly on AArch64.
Neither run included the birdOS frontend or display.

## On a handheld

Handheld B with build 24, December 27, 2026, at 1416 MHz. Each core ran without
RetroArch, a screen or sound, on a core of its own. It played our training
cartridge first and then up to three games from the card. For 2,400 pictures the
sums of every picture, sample and saved position were compared with those of the
core without changes: **98 comparisons, none different.** Then two rounds by turns
measured the processor time of a picture, 1,800 pictures each.

Change of the processor time a picture in percent, all 19 switches on:

| Core | Training cartridge | Game A | Game B | Game C |
| --- | ---: | ---: | ---: | ---: |
| Gambatte | -35.2 | -32.3 | -36.0 | |
| Nestopia | -0.5 | -2.3 | -6.2 | |
| Snes9x | -9.5 | -6.1 | | |
| Genesis Plus GX | -7.5 | -5.2 | -5.1 | |
| Beetle PCE Fast | -15.8 | -1.7 | -12.8 | -1.8 |
| mGBA | -14.0 | -5.0 | -8.2 | -10.8 |

Each switch alone, the same programs in the same order. Differences below about
half a percent are noise.

| Switch | Percent | In the recipe |
| --- | --- | --- |
| `gambatte-steps` | between -31 and -34 | on |
| `gambatte-palette` | between -1.5 and -1.8 | on |
| `nestopia-sprites` | -0.5, -2.3, -6.2 | on |
| `snes9x-voices` | -5.6, -1.4 | on |
| `snes9x-palette` | -2.7, +0.3 | on |
| `snes9x-backdrop` | -0.3, -2.3 | on |
| `snes9x-half` | -0.4, +1.2, see below | on |
| `genesis-planes` | -4.2, -4.0, -3.2 | on |
| `genesis-envelopes` | -2.3, -0.3, -1.8 | on |
| `pce-io` | -0.5, -0.8, -11.9, -0.3 | on |
| `pce-ram` | -11.3, -0.2, -1.6, -0.4 | on |
| `pce-rows` | -4.2, -0.8, -0.2, -0.8 | on |
| `pce-wave` | -0.4, +0.4, +0.1, +0.6, see below | on |
| `mgba-thumb` | -7.2, -0.4, -0.4, -1.5 | on |
| `mgba-arm` | +0.7, -3.0, -4.7, -8.2 | on |
| `mgba-stall` | -4.2, -0.1, +0.2, -1.7 | on |
| `mgba-objects` | -0.2, -3.5, -0.4, -0.3 | on |
| `mgba-region` | -0.3, -0.6, -4.8, -1.0 | on |
| `mgba-wram` | -0.4, -0.3, -0.4, +0.2, see below | removed |

Three showed nothing on these programs. In the lab they help a kind of program that
was not among them, so they ran again on our own test programs of that kind, the same
day and in the same way, 12 comparisons without a difference:

| Switch | Percent |
| --- | --- |
| `snes9x-half` | `add.sfc` -24.0, `math.sfc` -24.1, `second.sfc` +0.2, `Frame.sfc` -0.2 |
| `pce-wave` | `modulation.pce` -11.0, `noise.pce` -10.9, `layers.pce` -0.3, `Frame.pce` -0.3 |
| `mgba-wram` | `switch.gba` +2.4, `waits.gba` +0.1, `work.gba` -0.9, `Frame.gba` -0.8 |

### Nine more for the Game Boy Advance

2026-12-27, B with build 24, the emulator of build 25 without and with the
[nine switches of GBA.md](GBA.md#the-nine-switches), measured the same way. Percent
of processor time a picture, all nine on. Every picture, sound sample, saved position
and the console's memory were the same.

| | Percent |
| --- | --- |
| Three real games, A, B and C | -10.7, -28.6, -17.6 |
| `Frame`, `game`, `switch`, `tiles`, `waits`, `work` | -26.6, -11.7, -12.9, -17.0, -9.1, -8.9 |

The slowest picture of game A went from 10.7 to 8.6 ms.

Then all nine against all nine **without** one group. A plus is what a picture costs more
without it, so what the group is worth where it stands. Three rounds, 110 runs, all the same
bit for bit.

| Left out | Game A | Game B | Game C | Mean of the six programs | Range of the six |
| --- | ---: | ---: | ---: | ---: | --- |
| `mgba-jump`, `mgba-change` | +1.9 | +21.1 | +7.7 | +2.6 | -3.6 to +11.4 |
| `mgba-arm-hold`, `mgba-arm-ram` | +1.7 | +17.6 | +7.8 | +2.5 | -1.3 to +7.9 |
| `mgba-flags` | +0.5 | +9.2 | +2.4 | +2.1 | +0.4 to +4.3 |
| `mgba-blocks` | +2.7 | -0.1 | +1.5 | +0.9 | -1.3 to +3.9 |
| `mgba-multiply` | +0.4 | -2.3 | -1.0 | +2.8 | -0.2 to +8.5 |

`mgba-multiply` is the closest call: it helps programs that multiply in a tight loop and
brings nothing in these three games: the slowest picture is 2% shorter in C and 1% longer in A.
It stays for the games that do multiply. The two Thumb switches were timed alone only, on top of the older ones: +0.1 to -12.4%.

The time of a whole game under RetroArch, with its picture and sound, was not
measured. Neither was the battery.

## Which changes to time first

Each row compares **one switch alone** with the original over 3,600 frames
on two programs. The numbers are instructions saved per frame at the mean
and at the peak. Negative savings mean more instructions. The order uses
the larger of the two peak savings. Changes that helped a difficult
frame most come first. This order does not predict a typical mix of
games. Peaks can move. Savings from separate switches need not add up.

| Rank | Switch and first commit | What changes | Frame, mean / peak saved | Second program | Mean / peak saved |
| ---: | --- | --- | ---: | --- | ---: |
| 1 | [`snes9x-half`](../../system/snes9x-half.patch) `e463a08d9` | Apply fixed half addition or subtraction to eight pixels at a time. | 0 / 0 | `math.sfc` | 2,269,028 / 2,527,942 |
| 2 | [`nestopia-sprites`](../../system/nestopia-sprites.patch) `edc594028` | Record the first opaque sprite at each position during fetch. | 128,815 / 129,126 | `sprites.nes` | 1,841,150 / 1,852,625 |
| 3 | [`gambatte-steps`](../../system/gambatte-steps.patch) `323b6a15c` | Pass packed stereo changes directly to the 32-tap filter. | 527,677 / 621,426 | `stereo.gb` | 827,377 / 1,807,498 |
| 4 | [`mgba-objects`](../../system/mgba-objects.patch) `115bc892a` | Compare four sprite pixels together when blending is off. | 19,607 / 22,222 | `tiles.gba` | 1,387,466 / 1,389,919 |
| 5 | [`mgba-thumb`](../../system/mgba-thumb.patch) `b253988dc` | Run Thumb handlers in one loop until the next event. | 732,474 / 733,406 | `switch.gba` | 332,810 / 333,368 |
| 6 | [`pce-wave`](../../system/pce-wave.patch) `e3177ed31` | Skip mixing steps that leave the output unchanged. | 5,519 / 1,698 | `noise.pce` | 275,598 / 718,958 |
| 7 | [`mgba-arm`](../../system/mgba-arm.patch) `af9574f4f` | Run ARM handlers in one loop until the next event. | 15,597 / 15,540 | `work.gba` | 475,296 / 475,692 |
| 8 | [`mgba-stall`](../../system/mgba-stall.patch) `200fab716` | Calculate short waits and one-cycle prefetch directly. | 372,213 / 396,089 | `waits.gba` | 59,461 / 261,805 |
| 9 | [`snes9x-palette`](../../system/snes9x-palette.patch) `d842b6fe4` | Look up eight tile colors together in short palettes. | 386,082 / 387,461 | `math.sfc` | -8,950 / -10,860 |
| 10 | [`pce-io`](../../system/pce-io.patch) `b638c68a8` | Stop copying 32 handler addresses on every read. | 140 / 140 | `pce-pad.pce` | 367,362 / 367,365 |
| 11 | [`snes9x-voices`](../../system/snes9x-voices.patch) `edf51227f` | Skip discarded interpolation and silent additions. | 327,043 / 267,865 | `voices.sfc` | -5,904 / 7,965 |
| 12 | [`pce-ram`](../../system/pce-ram.patch) `b9712ee1e` | Read and write the four work RAM mirrors directly. | 183,335 / 183,541 | `banks.pce` | 191,115 / 191,333 |
| 13 | [`pce-rows`](../../system/pce-rows.patch) `4d92b7e20` | Limit the sprite search to entries that can reach each group of 16 lines. | 115,171 / 115,296 | `layers.pce` | 105,209 / 141,326 |
| 14 | [`genesis-planes`](../../system/genesis-planes.patch) `3b7dc2c0f` | Select 16 background pixels without large priority lookups. | 189,457 / 20,220 | `layers.md` | 163,552 / 137,430 |
| 15 | `mgba-wram` `130a7d77d` | Use fixed waits for timed word accesses to internal RAM. | 104,894 / 105,067 | `work.gba` | 51,547 / 51,645 |
| 16 | [`mgba-region`](../../system/mgba-region.patch) `5675a4b5e` | Group tests for jumps in the same region. | 69,309 / 69,364 | `waits.gba` | 7,974 / 14,424 |
| 17 | [`genesis-envelopes`](../../system/genesis-envelopes.patch) `7bfa97f18` | Check once per batch for special FM envelopes. | 57,322 / 57,470 | `envelopes.md` | 14,146 / 57,470 |
| 18 | [`gambatte-palette`](../../system/gambatte-palette.patch) `322136dd9` | Look up eight colors together in a four-color palette. | 42,176 / 42,112 | `cgb-acid2.gbc` | 44,290 / 44,462 |
| 19 | [`snes9x-backdrop`](../../system/snes9x-backdrop.patch) `13fed5b5e` | Reuse one color where the second layer contributes nothing. | 0 / 0 | `spctest.sfc` | 1,786,751 / 0 |

The names in this table are the selections to use with `LIGHT_CHANGES`
in the [lab](README.md#build). The original 14 commits predate the switches.
Use the patches from the current recipe. Commit `2eabb1216` separated the
SNES palette from the existing pixel patch. Each selection alone, none and
all together passed recipe preparation. Replaying the optional patches on
the affected files checked all 106 within-core combinations without fuzz.
This is a source check. The lab built and tested the 19 individual choices
and the combination for each core. Each individual choice passed the
training comparison, including reloads, and matched its core's original
accuracy results.

The NES gain depends on overlapping sprites. The regular training scene
showed almost no gain in the cycle model. SNES palette lookup cost 10,860
extra instructions at the peak of `math.sfc`. With all eight voices busy,
the voice change also added a little work on average. The backdrop helps
many frames of `spctest.sfc`, but the largest frame still initializes video
memory. It ranks last for the peak. Direct PC Engine work RAM accesses
saved instructions in the bank test. The separate 72-frame pad trial
spent 2.67% more instructions checking for RAM on a path that mostly
reads devices.

### Game Boy Advance

With just the earlier Thumb and sprite switches, `Frame.gba` averaged
8,546,179 instructions and peaked at 8,602,272. With the four further
changes it averaged 7,941,493 and peaked at 7,973,506. Both peaks occurred
at frame 2,711.

1. A branch in the same region already avoided remapping. The new test
   groups the idle conditions and sets the alignment bit from the CPU
   mode. A jump still updates the last address and clears prefetch.
   For a short wait, one sequential fetch is enough. The remaining
   prefetch calculation keeps the previous overlap and fills at most
   seven slots ahead.
2. A timed internal RAM word read has a fixed wait of two cycles before
   prefetch adjustments. A write has one. Keeping these cases separate
   avoids a general bank lookup. The code still rotates unaligned reads.
   External RAM has variable waits. It keeps the old handling.
3. The ARM loop uses the original handlers and decode slots. Even a failed
   condition advances the pipeline, charges cycles and checks the next
   event. The gain is clearest in `work.gba`, which runs code from both
   internal and external work RAM.

The first grouping of region tests and broader word access changes
gave worse results in the trial runs. A smaller ARM dispatch table also
added work. The [profiles](PROFILES.md#game-boy-advance) show the remaining
cache risk. Compared with the earlier two switches in a 24-frame trial
of `switch.gba`, the four changes cut instructions by 6.69% but raised
the cycle estimate by 0.67%.

## All 41 programs

The first frame is 1. Each mean includes the first 3,600 frames, rounded
to the nearest instruction. The frame number in parentheses is the first
one to reach the maximum in that run. The peak change compares maxima,
even when they occur on different frames. A negative percentage means a
lower maximum. The last column counts from loading to the first picture.

The frame counter brackets the frame time callback and `retro_run`,
including frontend callbacks and the closing mark. Loading, recording
states and comparing output are separate runs. In repeats, a few
instructions in the first GBA frame varied. Changing the scratch path
reproduced a 12-instruction difference in the C library. The peaks and
the frames where they occurred stayed the same.

| Program | Old mean | New mean | Old peak (frame) | New peak (frame) | Peak change | First picture, old → new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `Frame.gb` | 1,211,033 | 641,183 | 1,865,077 (1,805) | 1,201,539 (1,805) | -35.58% | 2,629,293 → 2,149,922 |
| `stereo.gb` | 4,040,927 | 3,171,391 | 7,813,595 (1,546) | 5,963,998 (1,546) | -23.67% | 2,629,293 → 2,149,922 |
| `dmg-acid2.gb` | 984,600 | 457,123 | 1,585,907 (9) | 796,627 (9) | -49.77% | 2,620,122 → 2,140,831 |
| `cgb-acid2.gbc` | 1,023,000 | 487,737 | 1,732,211 (13) | 885,100 (13) | -48.90% | 2,883,904 → 2,390,071 |
| `daa.gb` | 1,079,080 | 547,113 | 1,494,435 (21) | 833,448 (21) | -44.23% | 2,652,063 → 2,172,262 |
| `reg_f.gb` | 1,078,660 | 546,667 | 1,686,270 (9) | 926,955 (9) | -45.03% | 2,640,976 → 2,160,767 |
| `tima_reload.gb` | 1,160,970 | 628,971 | 1,845,100 (9) | 1,066,825 (9) | -42.18% | 2,719,734 → 2,239,320 |
| `blocking_bgpi_increase.gb` | 927,961 | 389,712 | 1,316,613 (5) | 778,037 (5) | -40.91% | 2,899,590 → 2,405,980 |
| `Frame.gba` | 9,298,260 | 7,941,493 | 9,357,900 (2,711) | 7,973,506 (2,711) | -14.79% | 1,140,430 → 1,105,072 |
| `switch.gba` | 6,789,458 | 6,004,687 | 6,821,842 (2,695) | 6,033,619 (1,467) | -11.55% | 1,140,196 → 1,104,838 |
| `tiles.gba` | 14,196,432 | 11,472,072 | 14,345,408 (1,345) | 11,593,325 (1,345) | -19.18% | 1,140,243 → 1,104,879 |
| `waits.gba` | 4,160,681 | 3,763,203 | 6,772,943 (956) | 5,864,604 (956) | -13.41% | 1,140,360 → 1,104,996 |
| `work.gba` | 5,696,494 | 5,161,768 | 5,727,478 (2,711) | 5,189,661 (2,711) | -9.39% | 1,140,339 → 1,104,975 |
| `arm.gba` | 1,458,400 | 1,349,338 | 2,807,094 (2) | 2,680,522 (2) | -4.51% | 969,245 → 936,831 |
| `thumb.gba` | 1,458,405 | 1,349,342 | 2,806,476 (2) | 2,680,001 (2) | -4.51% | 950,560 → 917,378 |
| `memory.gba` | 1,458,405 | 1,349,342 | 2,805,147 (2) | 2,678,034 (2) | -4.53% | 938,555 → 904,614 |
| `sram.gba` | 1,458,404 | 1,349,341 | 2,805,142 (2) | 2,678,058 (2) | -4.53% | 937,375 → 903,531 |
| `Frame.nes` | 4,740,013 | 4,611,199 | 4,813,526 (890) | 4,684,400 (890) | -2.68% | 2,824,090 → 2,824,140 |
| `sprites.nes` | 6,756,721 | 4,915,571 | 6,843,992 (330) | 4,991,367 (1,202) | -27.07% | 2,793,574 → 2,793,624 |
| `mmc5_multiplier_check.nes` | 4,772,726 | 4,650,427 | 4,778,945 (205) | 4,656,546 (205) | -2.56% | 4,108,579 → 4,108,633 |
| `holy-mmc1.nes` | 4,357,121 | 4,237,424 | 4,443,312 (133) | 4,320,912 (133) | -2.75% | 3,237,530 → 3,237,596 |
| `Frame.sfc` | 4,705,788 | 4,000,724 | 4,782,623 (24) | 4,135,790 (24) | -13.52% | 4,294,913 → 3,773,290 |
| `voices.sfc` | 4,829,479 | 4,457,362 | 4,914,329 (24) | 4,527,394 (24) | -7.87% | 4,295,615 → 3,773,992 |
| `math.sfc` | 7,761,474 | 4,921,668 | 8,322,846 (24) | 5,123,913 (24) | -38.44% | 4,295,052 → 3,773,427 |
| `add.sfc` | 7,857,289 | 4,802,441 | 8,403,029 (24) | 4,988,090 (24) | -40.64% | 4,294,233 → 3,772,608 |
| `second.sfc` | 7,535,399 | 7,505,444 | 8,070,697 (24) | 8,028,488 (24) | -0.52% | 4,295,615 → 3,773,992 |
| `cputest-full.sfc` | 5,468,732 | 3,295,252 | 9,543,684 (1) | 8,926,946 (1) | -6.46% | 6,407,141 → 5,885,520 |
| `cputest-basic.sfc` | 5,424,413 | 3,237,989 | 9,543,684 (1) | 8,926,946 (1) | -6.46% | 6,407,423 → 5,885,802 |
| `spctest.sfc` | 5,404,926 | 3,208,374 | 9,543,294 (1) | 8,926,557 (1) | -6.46% | 6,425,247 → 5,903,627 |
| `Frame.md` | 2,502,063 | 2,255,284 | 3,634,914 (1) | 3,557,224 (1) | -2.14% | 7,709,122 → 7,616,708 |
| `layers.md` | 3,748,624 | 3,527,748 | 4,305,989 (3,082) | 4,111,242 (3,082) | -4.52% | 7,695,137 → 7,602,723 |
| `envelopes.md` | 2,567,341 | 2,363,739 | 3,634,914 (1) | 3,557,224 (1) | -2.14% | 7,709,216 → 7,616,802 |
| `m68k_opcode_sizes.bin` | 3,500,509 | 3,248,384 | 5,156,072 (4) | 5,019,610 (4) | -2.65% | 5,588,755 → 5,512,957 |
| `md-pad.bin` | 2,777,553 | 2,474,944 | 3,583,925 (1) | 3,498,009 (1) | -2.40% | 7,654,267 → 7,553,627 |
| `Frame.pce` | 1,876,071 | 1,571,906 | 2,535,413 (1,290) | 2,269,109 (3) | -10.50% | 2,244,338 → 2,211,195 |
| `layers.pce` | 2,204,990 | 1,928,410 | 2,965,333 (1,292) | 2,659,093 (1,292) | -10.33% | 2,226,180 → 2,189,127 |
| `noise.pce` | 2,482,472 | 1,908,343 | 3,649,317 (1,290) | 2,631,488 (12) | -27.89% | 2,244,338 → 2,211,195 |
| `banks.pce` | 1,945,336 | 1,633,392 | 2,604,901 (1,290) | 2,296,434 (1,290) | -11.84% | 2,244,338 → 2,211,195 |
| `registers.pce` | 2,385,610 | 2,252,906 | 3,047,238 (1,290) | 2,918,203 (1,290) | -4.23% | 2,244,358 → 2,211,215 |
| `modulation.pce` | 2,556,311 | 1,972,052 | 3,631,104 (533) | 3,066,830 (533) | -15.54% | 2,244,358 → 2,211,215 |
| `pce-pad.pce` | 1,860,477 | 1,543,306 | 1,860,642 (2,641) | 1,543,468 (2,641) | -17.05% | 2,100,495 → 1,784,455 |

## From loading to the first picture

All 41 programs delivered a nonempty software image during the first
call to `retro_run`. A blank image with pixel data counts. A request to
repeat a picture does not. The interval starts just before
`retro_load_game` and ends inside the first video callback. It excludes
opening and initializing the library, staging a memory buffer in the
driver and showing the picture on the panel. The driver took at most
7,924 instructions to stage a file. Reads performed inside a core count
toward its load. There is no estimate of card delay here.

The table shows all six training cartridges and every other program above
five million. Both counters agreed after accounting for six instructions
around the markers. The first part includes the return check and its
marker. The rest includes the query for sound and picture settings.

| Program | Old load | Old rest | Old total | New load | New rest | New total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `Frame.gb` | 1,525,762 | 1,103,531 | 2,629,293 | 1,525,762 | 624,160 | 2,149,922 |
| `Frame.gba` | 629,391 | 511,039 | 1,140,430 | 629,394 | 475,678 | 1,105,072 |
| `Frame.nes` | 1,498,780 | 1,325,310 | 2,824,090 | 1,498,829 | 1,325,311 | 2,824,140 |
| `Frame.sfc` | 1,041,576 | 3,253,337 | 4,294,913 | 869,549 | 2,903,741 | 3,773,290 |
| `cputest-full.sfc` | 948,910 | 5,458,231 | 6,407,141 | 776,883 | 5,108,637 | 5,885,520 |
| `cputest-basic.sfc` | 949,192 | 5,458,231 | 6,407,423 | 777,165 | 5,108,637 | 5,885,802 |
| `spctest.sfc` | 966,570 | 5,458,677 | 6,425,247 | 794,543 | 5,109,084 | 5,903,627 |
| `Frame.md` | 4,074,170 | 3,634,952 | 7,709,122 | 4,059,446 | 3,557,262 | 7,616,708 |
| `layers.md` | 4,074,190 | 3,620,947 | 7,695,137 | 4,059,466 | 3,543,257 | 7,602,723 |
| `envelopes.md` | 4,074,264 | 3,634,952 | 7,709,216 | 4,059,540 | 3,557,262 | 7,616,802 |
| `m68k_opcode_sizes.bin` | 4,094,942 | 1,493,813 | 5,588,755 | 4,080,218 | 1,432,739 | 5,512,957 |
| `md-pad.bin` | 4,070,304 | 3,583,963 | 7,654,267 | 4,055,580 | 3,498,047 | 7,553,627 |
| `Frame.pce` | 247,173 | 1,997,165 | 2,244,338 | 247,187 | 1,964,008 | 2,211,195 |

Eight totals exceeded five million in both builds. Every load alone
fell below the threshold. No individual symbol or outside library
accounted for five million instructions across the full interval.

* **Mega Drive** crossed it on all five programs. In the original training
  run, building the background pattern cache cost 2,272,732 instructions,
  setting up the renderer cost 1,948,627 and initializing the Z80 cost
  657,414. The opcode test did less drawing and still exceeded five million.
* **SNES** crossed it on the three diagnostics. These are the only cases
  where the part after loading alone exceeded five million. On
  `spctest.sfc` the two video memory write handlers cost 1,944,180
  instructions together. The DMA transfer loop and its clock updates
  took another 1,673,299. Both CPU tests show the same pattern.
* **NES** started 50 to 66 instructions higher. The sprite work happens
  during play. There is no evidence here of a shorter NES start.

The first picture can come well before steady play. In particular, the
GBA training program takes about 1.1 million instructions to produce
the first picture, then averages nearly eight million with the switches on.

## What matched

The [comparison commands](README.md#run-the-full-comparison) used generated
files, free diagnostics, the same button sequence, a fixed clock and empty
per-player directories. The two builds ran in separate processes. A
comparison waited for both to finish each frame before either continued.

* For each training program, two copies of the original agreed over 240
  frames. The two builds then agreed over 3,600 frames with snapshots,
  1,800 with a reload and 1,800 without snapshots or memory queries.
* Each of the 17 other generated programs ran for 3,600 frames. At frame
  2,400 each side read the other's state from frame 1,200. All 18 distinct
  diagnostic programs ran for 3,600 frames apiece without a reload.
  These runs use the default options. Some tests end on a still screen.
* Across 169,200 frames of old against new, all visible row bytes,
  125,985,646 signed stereo pairs and callback records matched. The records
  include input polls, repeated pictures, pitch, dimensions, frame and sample rates,
  audio batch boundaries and order. That checks timing visible to the
  frontend. It does not measure wall time or prove every internal event
  for every possible input.
* All 158,423 pairs of serialized buffers matched byte for byte, including
  the immediate checks after 23 two-way reloads. No state fields were
  masked. The reader compared system RAM and cartridge RAM where available.
  It skipped cartridge RAM queries in the reload runs because a query can
  finish a pending write. No real save files were used.
* On every core the reader rejected all eight faults. The test flipped one bit
  in turn in picture, sound, serialized state, RAM and cartridge RAM. It
  also changed the sample rate, changed an audio callback boundary and
  skipped a reload. Each had to fail in the expected stream. The block
  counter measured 3 and 5 instructions in two known intervals. The reader
  rejected 14 damaged frame traces and 48 bad startup cases.

### CPU and memory

The ARM and Thumb tests link the actual interpreter files from each tree
against the same synthetic bus. They compare the whole CPU, memory and
an ordered record of accesses and events. The ARM grid covered 2,099,072
cases across 4,096 dispatch slots, 16 conditions and 16 flag combinations,
including extra cases for interrupts, mode changes and page edges. That
samples operands. The Thumb grid covered 4,194,336 cases across all
65,536 instructions and all flag combinations.

Stores into the two prefetched words left those instructions unchanged
in the pipeline. Stores into the next two words changed what ran. A test
that incorrectly replaced an already fetched word failed. So did an ARM
build with one extra cycle on a failed condition and separate faults in
the CPU, bus and event log.

The memory test compared 7,660,800 waits and prefetch positions, then
4,000,000 jumps, accesses and open bus reads. Those included 2,124,508
timed accesses to work RAM. It checked where a short path handed off to
the full bus and with which arguments. The full cores ran the device
handlers in the program tests. Five faults changed a wait, prefetch
position, jump mask, memory value or open bus result. All were caught.

### Drawing and sound

The SNES test checked 65,536 tile and backdrop cases in each of nine
color modes, including color and depth faults. The fixed half addition
and subtraction tests each compared all 4,294,967,296 color pairs.
The other focused tests covered packed stereo changes and filter phases,
Game Boy tile indices, GBA sprite spans, NES priority and sprite hits,
both Mega Drive background priority tables, PC Engine bank mappings and
sprite bounds. These tests exercise inputs the training programs rarely
produce.

### Accuracy tests

The [wide comparison](../../cloud/core-accuracy/) ran each case twice on
both builds. The terminal results, evidence, options and pictures agreed.
The comparison passed six tests, including checks for changed evidence.

Thirteen accuracy cases passed. The same six failed on both builds.

| Test | First difference from the expected result |
| --- | --- |
| Game Boy, dmg-acid2 | 6,254 of 23,040 pixels differ under the default palette. The reference palette passes. |
| Game Boy, Mooneye timer reload | The six result registers all read 0x42. |
| GBA, ARM | Test 522, storing multiple registers with the base in the list. |
| GBA, Thumb | Test 230, storing multiple registers with the base in the list. |
| SNES, full CPU test | Test 0027, an indirect address at a page boundary. |
| SNES, basic CPU test | Test 01d6, a word read at a bank boundary. |

The GBA runs used the core's built-in BIOS replacement. See the
[known failures](../../cloud/core-accuracy/FAILURE_ANALYSIS.md) for details.
Correcting the original emulation errors would change the requested output.

## What the counts cannot settle

No further picture or sound change in these trials earned a switch.
In the initial 120-frame trials on the original branch base, the PC Engine
empty-row change saved only 2.06% on the training program. The GBA palette
trial saved 1.27%. One NES drawing change added 4.14%. One SNES change
covers flat backdrop rows with color math. For Game Boy
the remaining filter work contributes to the sound. For Mega Drive the
remaining FM steps advance the chip. There is no evidence here for skipping
either. Startup work was counted only.

On a handheld, time the original and each switch alone at the same
clock and temperature, then time the useful combination. Alternate the
order and use the same input. Record CPU time, the slowest frames, how
often they miss a display deadline, and sound underruns. Check instruction
and data cache misses, especially for the two GBA loops and Mega Drive
drawing. For startup, measure both cold and warm loads through the first
visible picture, including card reads and the panel. A lower instruction
count by itself is insufficient reason to enable a switch.
