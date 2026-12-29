# GLES control measurements

The original `sas` rows use `loads/build.sh loads --pcm`. See
[mixed SAS voices](#mixed-sas-voices) for the default load.

[Setup, loads and correctness checks](README.md). The tables use the
same ten 16-picture captures, with no optimization enabled. The two
sets of timings come from different processes.

## Memory instructions and elapsed time

Memory counts include pairs as one instruction and include prefetch.
Wall times are **mean / slowest** in ms with no profiler or capture
readbacks. They include waits for a software GL driver under emulation.
The largest elapsed sample was 31,760.14 ms on ATRAC picture 2.
These waits make elapsed time a poor guide to CPU work on a handheld.

| Load | Memory instructions on 1 | Mean on 2–16 | Wall ms on 1 | Wall ms on 2–16 | Largest absolute repeat difference in instructions on 2–16 |
|---|---:|---:|---:|---:|---:|
| integer | 977,346 | 271,304 | 303.00 / 486.96 | 1892.12 / 16683.97 (#2) | 5,257 |
| vector | 1,589,540 | 783,175 | 154.09 / 215.32 | 941.93 / 8204.91 (#2) | 49 |
| skin | 1,747,241 | 361,924 | 174.05 / 195.23 | 1281.19 / 3310.25 (#2) | 300 |
| draws | 1,890,683 | 1,294,309 | 116.10 / 129.02 | 1154.18 / 6876.68 (#3) | 493 |
| textures | 5,186,897 | 5,051,597 | 226.95 / 273.62 | 1323.02 / 3717.74 (#2) | 8,073 |
| sas | 1,402,379 | 722,575 | 124.38 / 153.75 | 1159.55 / 11744.32 (#2) | 417 |
| calls | 4,370,794 | 218,459 | 477.45 / 569.74 | 1354.43 / 13143.86 (#3) | 411 |
| geometry | 1,433,299 | 382,572 | 167.41 / 255.64 | 313.79 / 981.61 (#2) | 318 |
| vag | 1,523,914 | 860,901 | 203.53 / 304.85 | 1615.93 / 20508.14 (#3) | 224 |
| atrac | 942,191 | 168,002 | 588.98 / 658.58 | 3323.68 / 31760.14 (#2) | 590 |

The last column compares individual pictures between two profiles of the
same executable. The largest picture 1 difference was 459 instructions.
Translated block, fixed code, dot, compile, vertex, mixer and SAS counts
repeated exactly on all pictures. There was variation in draw, state,
texture, HLE and unscoped counts. A small change there needs a matched
repeat before it can be attributed to a patch.

## Work on the emulation thread

Each cell gives **mean AArch64 instructions / mean host thread CPU ms
per picture** from one instrumented profile. The host time here includes
QEMU block translation, the counting callbacks and thread clock reads.
It cannot be added to the independent timings in the README. Columns
are exclusive, rounded separately and shown in execution categories.
The more detailed `report.py --threads` tables keep the categories
separate inside each group. ATRAC3 decoding runs inside HLE dispatch.
The audio column includes the mixer and SAS synthesis.

### Picture 1

| Load | Blocks + dot | Dispatch + helpers | Translate | Vertex | Draw + state | Texture + palette | Audio + SAS | HLE dispatch | Remaining |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| integer | 1,139,169 / 43.672 | 3,643 / 9.168 | 1,345,391 / 45.139 | 540 / 0.217 | 1,402,599 / 106.182 | 1 / 0.001 | 12,892 / 0.397 | 19,000 / 2.231 | 29,299 / 7.396 |
| vector | 853,291 / 47.458 | 190,083 / 18.092 | 1,810,157 / 45.775 | 540 / 1.558 | 1,401,038 / 71.948 | 1 / 0.001 | 13,891 / 0.302 | 19,086 / 1.867 | 2,153,588 / 31.298 |
| skin | 200,654 / 30.384 | 28,483 / 18.207 | 3,492,551 / 36.497 | 562,684 / 24.091 | 1,940,825 / 88.262 | 1 / 0.001 | 8,960 / 0.258 | 11,927 / 1.363 | 220,187 / 6.917 |
| draws | 301,759 / 17.275 | 64,856 / 5.167 | 1,216,227 / 23.855 | 30,780 / 0.586 | 3,253,622 / 144.379 | 1 / 0.000 | 13,891 / 0.306 | 614,402 / 10.618 | 178,752 / 6.580 |
| textures | 147,221 / 20.594 | 34,001 / 12.586 | 1,596,813 / 36.325 | 24,380 / 2.581 | 2,060,896 / 126.383 | 9,937,427 / 170.125 | 13,843 / 1.360 | 311,732 / 12.953 | 100,277 / 8.172 |
| sas | 6,167 / 13.469 | 3,641 / 6.382 | 1,270,555 / 11.509 | 540 / 0.248 | 1,403,271 / 75.814 | 1 / 0.001 | 1,614,451 / 7.544 | 20,781 / 5.172 | 30,491 / 5.500 |
| calls | 230,815 / 264.573 | 72,559 / 73.063 | 12,397,640 / 239.996 | 540 / 0.243 | 1,402,999 / 123.305 | 1 / 0.001 | 13,891 / 0.430 | 197,156 / 5.084 | 68,426 / 8.455 |
| geometry | 60,563 / 16.039 | 6,519 / 5.250 | 2,433,915 / 30.475 | 92,044 / 1.672 | 2,259,719 / 85.450 | 1 / 0.000 | 13,677 / 0.519 | 38,461 / 23.455 | 32,368 / 1.308 |
| vag | 6,178 / 10.969 | 3,667 / 2.949 | 1,269,539 / 22.715 | 540 / 0.528 | 1,403,092 / 94.296 | 1 / 0.001 | 2,143,915 / 83.678 | 20,956 / 3.539 | 30,890 / 4.342 |
| atrac | 50,360 / 29.113 | 3,696 / 6.550 | 1,486,993 / 34.295 | 540 / 1.375 | 1,404,045 / 169.885 | 1 / 0.001 | 13,891 / 0.482 | 460,147 / 12.897 | 31,833 / 7.686 |

### Pictures 2–16

| Load | Blocks + dot | Dispatch + helpers | Translate | Vertex | Draw + state | Texture + palette | Audio + SAS | HLE dispatch | Remaining |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| integer | 1,213,428 / 6.110 | 2,038 / 0.692 | 6,926 / 0.072 | 540 / 0.016 | 113,510 / 1.955 | 1 / 0.001 | 13,837 / 0.213 | 18,512 / 0.768 | 26,502 / 1.549 |
| vector | 906,972 / 53.864 | 200,774 / 20.239 | 13,554 / 0.227 | 540 / 0.021 | 113,610 / 2.679 | 1 / 0.001 | 13,891 / 0.050 | 18,648 / 0.453 | 2,291,944 / 31.276 |
| skin | 192,700 / 6.804 | 23,261 / 2.866 | 3,059 / 0.064 | 562,684 / 31.699 | 650,573 / 5.924 | 1 / 0.001 | 13,891 / 0.126 | 12,001 / 1.144 | 209,828 / 4.047 |
| draws | 320,494 / 5.876 | 67,665 / 4.746 | 4,142 / 0.032 | 32,828 / 0.444 | 2,117,736 / 32.692 | 1 / 0.001 | 13,811 / 0.050 | 654,569 / 9.407 | 185,716 / 4.464 |
| textures | 147,216 / 5.357 | 32,216 / 2.598 | 4,297 / 0.118 | 24,380 / 0.501 | 820,103 / 13.168 | 11,087,841 / 70.714 | 13,843 / 0.038 | 312,070 / 5.502 | 107,145 / 2.844 |
| sas | 6,155 / 1.891 | 2,059 / 0.416 | 4,405 / 0.064 | 540 / 0.007 | 113,422 / 2.140 | 1 / 0.001 | 1,673,276 / 6.196 | 20,909 / 1.212 | 27,958 / 2.661 |
| calls | 231,056 / 9.026 | 55,256 / 3.800 | 5,094 / 0.358 | 540 / 0.009 | 113,595 / 2.658 | 1 / 0.008 | 13,891 / 0.060 | 196,812 / 2.775 | 48,919 / 4.383 |
| geometry | 60,515 / 0.986 | 3,903 / 0.354 | 4,419 / 0.085 | 91,191 / 2.394 | 986,893 / 16.046 | 1 / 0.001 | 13,891 / 0.081 | 38,590 / 0.984 | 31,138 / 1.405 |
| vag | 6,148 / 0.822 | 2,046 / 0.290 | 4,422 / 0.043 | 540 / 0.012 | 113,558 / 1.814 | 1 / 0.001 | 2,265,395 / 5.401 | 20,897 / 0.891 | 27,793 / 1.128 |
| atrac | 50,331 / 1.594 | 2,033 / 1.202 | 3,602 / 0.099 | 540 / 0.012 | 113,091 / 3.064 | 1 / 0.001 | 13,891 / 0.322 | 459,533 / 8.632 | 29,156 / 2.139 |

### Other threads

The softpipe render thread was removed in full before aggregation.
One other worker registered unscoped work during textures on pictures
2–16, with 13,510,346 instructions, 5,238,681 memory instructions and
45.098 ms of instrumented host thread CPU in total. Its maximum was
12,649,347 instructions in one picture. It is separate from the emulation
thread above. No other non-render worker registered work in this profile.

## Separating interpreter calls

`--callouts` is a separate diagnostic patch, off by default. Here is
the effect of adding those scopes to the GLES vector run. The two right
columns count nested work once. All counts are sums over the indicated
pictures. The comparison uses the same binary inputs, controller-free
workload and readback mode. All 160 buffer comparisons matched.

| Pictures | Emu instructions before | With callouts | Unscoped before | Still unscoped | MIPS fallback excluding quad helper | Quad memory helper |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 6,441,675 | 6,527,691 | 2,153,588 | 130,164 | 774,144 | 1,335,296 |
| 2–16 | 53,399,014 | 54,775,423 | 34,379,162 | 2,004,531 | 12,386,304 | 21,364,736 |

There are 14,336 quad memory calls per ordinary picture and 28,672 on
picture 12. The four loads and three stores in each inner iteration all
reach `Int_SVQ`. The first picture gains 86,016 counted instructions,
six per call, even after excluding the marker instructions. In the linked
executable the marker around `MIPSInterpretTrampoline` alone turns a tail
branch into a call with a stack frame. Counts in generated blocks, fixed
code, dot helpers and the compiler were unchanged. This overhead is why
the main control and candidate comparisons leave the extra scopes off.

## Detailed control by area and thread

This is a second GLES control with `--probe --egl --work`. It uses the
same inputs and all its captures match. Use the detailed control for
comparisons with [instrumented experiments](EXPERIMENTS.md). The extra
markers affect register allocation and the CPU profile.

These are selected rows of `report.py --threads`. They belong to the
emulation thread except for the named worker. Entries and instruction
counts are **picture 1 / sum of pictures 2–16**. A dash means the code
range was measured directly without entry markers. The last column
is the mean and slowest instrumented host CPU sample per picture, with
its index. It includes QEMU and counting overhead. Peaks in different
areas need not coincide. Softpipe is excluded.

| Load | Area | Entries | Instructions | CPU ms on 1 | CPU ms on 2–16 |
|---|---|---:|---:|---:|---:|
| calls | compile | 562 / 3 | 12,396,968 / 76,412 | 190.583 | 0.249 / 3.736 (#2) |
| calls | block | – | 230,815 / 3,465,841 | 194.583 | 15.786 / 29.574 (#3) |
| calls | fixed | – | 72,559 / 828,845 | 77.754 | 8.115 / 18.891 (#3) |
| calls | syscall | 2,078 / 31,170 | 196,925 / 2,952,383 | 8.847 | 7.894 / 53.731 (#3) |
| vector | dot | – | 589,824 / 9,437,184 | 14.024 | 9.663 / 15.304 (#4) |
| skin | vertex | 5 / 75 | 562,684 / 8,440,260 | 30.126 | 35.780 / 54.624 (#15) |
| geometry | bounds | 71 / 1,065 | 164,975 / 2,476,869 | 41.154 | 6.583 / 11.973 (#13) |
| geometry | software | 22 / 330 | 551,981 / 8,172,435 | 8.501 | 16.228 / 26.331 (#4) |
| geometry | project | 21 / 315 | 71,727 / 1,069,689 | 2.021 | 0.880 / 2.315 (#11) |
| draws | draw | 5,515 / 88,259 | 2,034,891 / 14,220,558 | 109.777 | 15.155 / 27.476 (#12) |
| draws | submit | 513 / 8,207 | 104,646 / 1,674,228 | 3.157 | 1.623 / 5.200 (#14) |
| draws | flush | 513 / 8,207 | 622,090 / 7,752,545 | 51.617 | 16.932 / 63.271 (#16) |
| draws | state | 1,026 / 16,414 | 223,843 / 3,833,663 | 20.090 | 7.253 / 27.971 (#7) |
| textures | texture | 256 / 3,840 | 9,216,419 / 155,527,787 | 100.223 | 82.865 / 133.097 (#10) |
| textures | palette | 257 / 3,855 | 51,914 / 778,710 | 0.754 | 0.703 / 2.305 (#14) |
| textures | texhash | 256 / 3,840 | 667,904 / 10,018,560 | 2.405 | 2.680 / 5.359 (#14) |
| textures worker 18 | other | – | 0 / 12,367,876 | 0.000 | 5.094 / 72.185 (#4) |
| sas | voice | 32 / 480 | 1,587,592 / 24,592,802 | 10.770 | 8.745 / 13.712 (#11) |
| sas | sas | 1 / 15 | 19,861 / 297,915 | 5.583 | 0.109 / 0.135 (#11) |
| sas | mix | 12 / 180 | 6,994 / 208,365 | 3.007 | 0.300 / 3.230 (#10) |
| vag | vag | 32 / 480 | 544,959 / 9,087,280 | 3.279 | 3.972 / 13.008 (#10) |
| vag | voice | 32 / 480 | 1,571,887 / 24,387,360 | 17.927 | 9.256 / 15.122 (#14) |
| vag | sas | 1 / 15 | 19,861 / 297,915 | 3.425 | 0.500 / 2.981 (#7) |
| vag | mix | 13 / 180 | 7,208 / 208,365 | 1.387 | 0.565 / 4.102 (#16) |
| atrac | syscall | 31 / 465 | 460,076 / 6,892,358 | 16.542 | 7.276 / 16.017 (#2) |
| atrac | mix | 12 / 180 | 13,891 / 208,365 | 0.584 | 0.097 / 0.772 (#10) |

* `block` is generated code. `fixed` includes dispatch and other fixed
  helpers. `dot` counts the ARM64 dot helper by its own address range.
* `draw` includes the command loop. `submit`, nonempty `flush` and
  `state` are charged separately. `project` excludes any separately
  marked clipping. The geometry load made no calls to the marked
  `ClipCullPrims` path. Direct tests cover clipped output as well.
* `palette` covers `LoadClut`. GLES overrides the function marked by
  `cluthash`. The [external counters](REPEATED.md) measure the actual
  GLES implementation and the lengths passed to XXH3.
* The texture worker's time was outside named scopes. Its identity in
  this process does not establish its role on the device.
* The VAG load made 32 `VagDecoder::GetSamples` calls per picture.
  `voice` excludes those samples' decoding, `sas` excludes work already
  charged to voices, and `mix` measures the output mixer. The ATRAC row
  measures the containing HLE dispatch including other system calls.
  The measurement switches only observe the audio path.

## Isolating audio calls

The `syscall` count includes a lot of work besides decoding. The
separate `site.so` plugin can measure just the call to
`atrac3_decode_frame` inside `Atrac3Audio::Decode`. It can also
measure `MixVoice` inside the SAS mixer and `ReadSamples` inside
`MixVoice`. Each count **includes nested calls**. Do not add the
sample reader to the voice total or the decoder to the HLE total.

Use the [whole-picture procedure](WINDOWS.md#reproduction) to prepare
and check the same uninstrumented pair. Keep the same loads, executables,
checks and audits. Change the plugin and pass one selector per run.

```sh
measure_calls() {
    site=$1
    shift
    python3 -B "$lab/window.py" measure --loads loads --plugin site.so --call "$site" \
        --binaries raw-off-build/PPSSPPHeadless raw-on-build/PPSSPPHeadless \
        --checks reference-gl experiment-gl --audits raw-off-audit raw-on-audit \
        --only "$@" --out "site-$site"
}
measure_calls atrac3 atrac
measure_calls voices sas vag
measure_calls samples sas vag
```

[window.py](window.py) finds the one matching direct ARM64 BL in
each caller. In counting mode the [plugin](profile/window.c) samples
the emulation thread's counters just after accounting for that BL
and before counting the block at its return address. It requires
one decoder call or 32 voice or sample calls per picture, all on
that thread, with none crossing a swap. Missing symbols, inlining,
extra call sites or a different number of calls invalidate the check.
The separate timing pass reads the calling thread's CPU clock at
the two boundaries without block counters. It still runs under QEMU.
The plugin test uses a nested call with exactly six instructions and
three memory instructions on every one of 16 intervals.

### Direct audio results

This pair used the software renderer, the provider link order and
no source probes. The control and the build with all twelve switches
gave the same instruction and memory counts on each picture, including
the variations from one picture to the next. For this renderer, use
the corresponding `reference-sw` and `experiment-sw` checks and
software-rendered audits in the example. Each entry gives the total
on **picture 1 / pictures 2–16**. Peaks are individual pictures after
startup. These are emulation-thread counts inside the calls.

| Input and call | Instructions, both | Memory instructions, both | Peak instructions |
|---|---:|---:|---:|
| PCM voices | 1,587,912 / 24,599,522 | 635,280 / 9,903,636 | 1,640,879 (#12) |
| PCM sample reads | 10,344 / 222,242 | 4,244 / 85,236 | 15,727 (#12) |
| VAG voices | 2,117,166 / 33,481,360 | 757,004 / 11,979,020 | 2,259,429 (#16) |
| VAG sample reads | 546,047 / 9,103,600 | 128,833 / 2,160,620 | 634,245 (#16) |
| ATRAC3 frame decode | 412,353 / 6,185,295 | 92,109 / 1,381,635 | 412,353 (all) |

Subtracting `ReadSamples` from `MixVoice` leaves 1,625,152 instructions
on **each** later picture for PCM and 1,625,184 for VAG. The difference
between these two test inputs comes almost entirely from reading and
decoding the samples. The 412,353 instructions for the synthetic ATRAC3
frame omit the HLE wrapper, queue and stereo output mixer.

The table below gives **mean / slowest** CPU ms inside those calls on the
QEMU host, two runs per build in off, on, on, off order. Other processes
were active. Identical work counts still gave quite different host maxima.

| Call | Off, 1 | All, 1 | Off, 2–16 | All, 2–16 |
|---|---:|---:|---:|---:|
| PCM voices | 7.40 / 7.46 | 11.33 / 14.18 | 5.48 / 17.79 (#13) | 5.05 / 8.71 (#15) |
| PCM reads | 1.83 / 3.27 | 1.02 / 1.58 | 0.46 / 4.84 (#8) | 0.46 / 3.23 (#15) |
| VAG voices | 35.14 / 58.14 | 8.58 / 8.81 | 5.45 / 12.27 (#7) | 6.29 / 12.30 (#5) |
| VAG reads | 1.83 / 2.75 | 2.89 / 4.86 | 1.19 / 4.37 (#2) | 2.15 / 10.28 (#8) |
| ATRAC3 frame decode | 4.44 / 5.28 | 5.19 / 7.33 | 3.29 / 6.50 (#8) | 3.56 / 10.13 (#6) |

## Mixed SAS voices

The current `sas` load uses the PCM setter on even slots and the VAG
setter on odd slots. The SDK import table and mixer counters are
independent checks. With `--probe --work` every picture in the mixed
control recorded one SAS mix, 32 voices and 16 decoder calls, on both
renderers. The reader checks for the VAG marker in the executable
even when there are no decoder records. All blocks use generated test
data. The compressed voices exercise all five predictors. The emulator's
sound code and output settings are unchanged.

GLES with `--work`, the same control executable for all three inputs.
Each instruction pair is picture 1 / total over 2–16. The voice column
excludes VAG decoding. The SAS column excludes both. The last two
columns show host emulation-thread CPU ms, mean / slowest over three
runs. PCM-only and VAG-only observations were collected earlier under
different host load. These rows describe test coverage.

| Input | VAG decode | Voice | SAS | Whole picture | Peak instructions on 2–16 | CPU ms on 1 | CPU ms on 2–16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 32 PCM | 0 / 0 | 1,587,592 / 24,592,802 | 19,861 / 297,915 | 4,349,631 / 27,733,446 | 2,970,542 (#2) | 159.78 / 199.57 (#1) | 9.12 / 39.26 (#2) |
| 16 of each | 273,234 / 4,583,902 | 1,579,555 / 24,489,530 | 19,865 / 297,975 | 4,613,255 / 32,215,686 | 3,252,639 (#2) | 202.15 / 217.37 (#1) | 11.55 / 76.16 (#2) |
| 32 VAG | 544,959 / 9,087,280 | 1,571,887 / 24,387,360 | 19,861 / 297,915 | 4,878,771 / 36,615,012 | 3,527,014 (#2) | 156.27 / 214.56 (#1) | 7.49 / 33.26 (#2) |

Use `loads/build.sh loads` for the mixed case and `loads/build.sh pcm-loads --pcm`
for the original control. Both build the same `vag.elf`. Fresh builds
matched the original hashes for all ten ELFs with `--pcm` and for all
nine unaffected ELFs by default. The mixed `sas.elf` SHA-256 is
`c0ba45b58a0cbf7ee0ecc3132f36b5fba40e6048050e7e94c29d7ba0ffb8fdd5`.
Compare identical inputs when testing a patch. The three input rows
intentionally have different audio and memory.

Repeating [the direct call measurement](#isolating-audio-calls) with
`--only sas` and the default mixed input, using the software renderer
without source probes, gave the following totals. Off and the original
twelve switches together produced **identical counts on each picture**.
The external state reader checked 160 buffers per build and caught all
ten planted faults. A separate byte comparison with `--bytes` matched
1,116,026,240 bytes on this input.

| Direct call | Instructions on 1 / 2–16 | Memory on 1 / 2–16 | Peak after 1 | CPU ms on 1 off / on, mean (max) | CPU ms on 2–16 off / on, mean (max) |
|---|---:|---:|---:|---:|---:|
| MixVoice | 1,853,109 / 29,080,152 | 696,245 / 10,950,587 | 1,953,667 (#16) | 3.70 (4.36) / 4.84 (5.01) | 1.87 (4.37 #11) / 2.52 (4.47 #12) |
| ReadSamples | 278,938 / 4,702,632 | 66,719 / 1,132,187 | 328,499 (#16) | 1.74 (1.86) / 1.50 (1.63) | 0.39 (0.50 #10) / 0.67 (1.72 #5) |

## Why the software renderer varies between runs

PPSSPP's own software renderer can run `BinManager::ProcessTiles` on
both the emulation thread and workers. That is the `render` row for
`--graphics software`. On GLES, `render` identifies the separate
softpipe thread, which the reader removes entirely. The two cases
have different accounting.

The table uses `report.py --threads` on **the same executable
twice** for textures, then on the two [transfer builds](COPIES.md#straight-ge-transfers)
for the separate transfer input. Each pair used the same renderer,
ELF and INI and produced identical captures. Entries sum AArch64
instructions in the stated interval. The emulation total includes
its own tile work. Worker columns are separate.

| Input and run | Pictures | Emulation total | Tiles on emulation | Tiles on workers | Emulation outside tiles |
|---|---|---:|---:|---:|---:|
| Textures first | 1 | 9,286,492 | 5,555,135 | 41,221,582 | 3,731,357 |
| Textures repeat | 1 | 7,427,600 | 3,696,479 | 43,080,703 | 3,731,121 |
| Textures first | 2–16 | 114,133,626 | 82,882,559 | 618,826,413 | 31,251,067 |
| Textures repeat | 2–16 | 159,719,680 | 128,465,934 | 573,350,751 | 31,253,746 |
| Transfer off | 1 | 9,525,894 | 510,436 | 793,890 | 9,015,458 |
| Transfer on | 1 | 10,152,007 | 30,544 | 1,275,409 | 10,121,463 |
| Transfer off | 2–16 | 18,904,077 | 13,429,328 | 6,106,020 | 5,474,749 |
| Transfer on | 2–16 | 14,582,300 | 9,373,799 | 10,189,477 | 5,208,501 |

For textures the same binary differed by **45,586,054** emulation
instructions after picture 1. Outside the tile scope the difference
was **2,679**. For transfers, 4,055,529 of the 4,321,777 fewer
emulation instructions came from a smaller share of tile work. The
remaining 266,248 are close to the 267,600 fewer instructions inside
the corresponding GLES transfer scope. The software picture 1
regression survives this check. The `draw` count alone rose from
6,943,952 to 8,050,410. Keep the full per-thread totals and use the
relevant scopes when judging a change.
