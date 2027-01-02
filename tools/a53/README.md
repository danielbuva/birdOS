# Measuring the RG34XX-SP Cortex-A53

Offline reports from boot samples and device traces, and a check of linked
code. Nothing here runs on the boot path or ships on the card. The extracted
decoder, hash, restore and drawing screens needed earlier loaders and a
retired release. They are in Git up to `36a9702`.

## Which reader covers what

**A feature lands with its reader** (2026-12-22). A change to how birdOS
draws, plays sound, reads buttons, places threads or starts is not finished until
a tool here can compare it with the build before it, on the first build that has
it. Same commit, or the one after. If a tool already covers it, add the row. The
phase lead keeps this table true.

| Feature | Trial, as an arm | Measured by | Not covered yet |
| --- | --- | --- | --- |
| Games on the display's plane ([PLANE_DISPLAY](../../docs/PLANE_DISPLAY.md)) | `--arm plane` | [play-trace](#play-trace-isolated-lab-only): late pictures, GPU awake, wakeups, threads. [Pacing probe](#retroarch-pacing-probe-isolated-lab-only): press to flip through its commits | Copied bytes are in the driver's own log only |
| Console rates and 120 Hz ([DISPLAY_REFRESH](../../docs/DISPLAY_REFRESH_PROPOSAL.md)) | `--arm 59.73`, `--arm 119.46` | play-trace, with stays in ms so rates compare. The probe judges lateness by the session's own interval. [refresh-look](#a-look-at-another-refresh-isolated-lab-only) for the switch itself | |
| RetroArch late reading ([FRAME_LATENCY](../../docs/FRAME_LATENCY.md#late-reading)) | `--arm late` | Probe: `read_to_next_queued_dispatch_ms`, the time from reading the pad to the picture. `runner_evidence` keeps the delay, slowest frame, lead and late flips that the frontend logs, and the report refuses a run without GPU times. play-trace for late pictures | |
| Kiosk commit time | `--arm lead0` | [kiosk-latency](#kiosk-frame-queue-client-isolated-lab-only) | |
| Keymap the kiosk hands out, with and without letters | | [kiosk-keymap.py](kiosk-keymap.py) | |
| Kiosk without its own copy ([FRAME_PATH](../../docs/FRAME_PATH.md#the-kiosk-change)) | `--arm scanout` | kiosk-latency for the wait, play-trace for GPU awake and late pictures | |
| Films on the video decoder ([VIDEO_DECODE](../../docs/VIDEO_DECODE.md#trial-on-b)) | `--arm decoder` | play-trace for core time and wakeups, MPV's own count of dropped pictures | The decoder's own clock and power |
| RetroArch's cost per frame ([FRAME_LATENCY](../../docs/FRAME_LATENCY.md#what-retroarch-itself-costs-per-frame)) | a build | [frame-cost](#cost-of-a-frame-offline): instructions and bytes, exact on any host | Time and cache misses: play-trace on B |
| Only the pads that exist ([FRAME_LATENCY](../../docs/FRAME_LATENCY.md#what-retroarch-itself-costs-per-frame)) | a build | frame-cost for the count. [check-input.py](../system/check-input.py): two builds read the same buttons, also with pads that come and go | Real pads: B25 |
| Preemptive frames ([RETROARCH_LATENCY](../../docs/RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames)) | `--arm preempt` | [check-runahead.py](../system/check-runahead.py): is the core exact. Probe for press to picture, play-trace for late pictures at a press | |
| PipeWire and press to sound ([AUDIO_SESSION](../../docs/AUDIO_SESSION.md)) | `--arm q256` | Probe: `W`, the first buffer with sound in it that RetroArch hands to PipeWire. play-trace for the sound threads' wakeups | Underruns inside a real game: press-sound plays its own programs |
| Buffers under 64 ms, and SDL's sound ([steps](../../docs/AUDIO_SESSION.md#measuring-it-on-a-unit)) | `audio_latency`, `SDL_AUDIO_SAMPLES` | [press-sound](#press-to-sound-isolated-lab-only): button to the speaker's monitor through the whole server, gaps, card underruns, the least that was left. In a RetroArch core and in an SDL program | Headphones on a radio link |
| Thread placement ([SCHEDULING](../../docs/SCHEDULING.md)) | `--place` | play-trace | |
| Saturn's sound thread ([GAMING_STACK](../../docs/SATURN.md#saturns-sound-chip-in-batches)) | `--arm batch` | play-trace: CPU time and wakeups of each thread, late pictures. It marks a thread that never sleeps. In a batch run that means the game keeps the chip's interrupt on, so no gain is expected there | Whether the sound is the same: [check-saturn.py](../system/check-saturn.py) on the host, ears on B |
| Page tables and page size, `va39=1` ([three levels](../../docs/KERNEL_SPECIALIZATION.md#three-level-page-tables)) | `--arm va39` | play-trace: `page_tables` in every run, `--tlb` for translation misses, late pictures, CPU time | How many misses walk the tables: the A53 has no counter for it |
| Games ahead of the light, sound at their own rate ([PLAYING_GAMES](../../docs/PLAYING_GAMES.md)) | step 0, no build | [light-race](#drawing-ahead-of-the-light-isolated-lab-only): late lines and the time left. [codec-rate](#a-tone-at-a-games-own-rate-isolated-lab-only): the codec's real rate, gaps, and clicks from a recording | |
| A game's rows shown while the frame is drawn ([AHEAD_OF_LIGHT](../../docs/AHEAD_OF_LIGHT.md)) | lab, no build | [ahead/core-race](ahead/README.md): a changed core against the panel's own clock, drawing nothing. Frames on screen, pictures a refresh late, torn refreshes, the gain, and how long each frame was kept from running | That a write reaches the glass at once: light-race's sweep, with eyes |
| The small player ([bird-play](../../apps/player/README.md)) | `Bird/dev/small-player`, or the kit's mounts | Its own last line in `exec.log`: first picture and sound from power-on, late pictures, sound breaks. [check-player.py](../system/check-player.py): the same bytes as RetroArch. [guest/run.py](../../apps/player/guest/run.py): every refresh | Time and power, until C has run it |
| First light, `panel_light=1` | a build | refresh-look `switch_ms`, and film | The boot log can't see light |
| Start of birdOS, with bird-ready | a build | `tune.py profile`: loader, kernel, menu, storage, apps | |
| First loader stage | a loader digest | `layout.py` for SPL and proper, [first_stage.py](#split-u-boot-text) for linked work, card transfers and BL31 messages, `tune.py profile` for the first proper marker and its seven intervals | No breakdown on old loaders. The final interval includes BL31 and early proper. |
| Fewer libraries at each start ([first cuts](../../docs/COMPONENTS.md#first-cuts)) | `--arm cut` | [start-cost](#start-cost-isolated-lab-only): time, core time, page faults and mapped files of one program start. `tune.py profile` for the autostart steps, `load-map.py --system` for what each program opens | |
| Volume and brightness message without a shell | a build | Programs started for one key: `processes` in `/proc/stat` before and after twenty presses with the lab's pad helper, against the build before | Key to message on the screen |
| [Recent games](../../docs/RECENT_GAMES.md) | a build | `bird-nav-latency.py --button menu`: press to the first and last changed pixel of opening and closing. `bird-bench.py` and `journey.py` for "selection to active scope", where the shorter write is, and for boot and return with the list shown and hidden | The reads behind the menu have no time of their own |
| Idle cores that power down ([IDLE_POWER](../../docs/IDLE_POWER.md#idle-cores-that-power-down)) | `--arm rest`, `rest=1` | [core-wake](#core-wake-isolated-lab-only): what a wake costs with the state off, on and held. play-trace: `powered_down_pct`, which must be 0 in a game. `idle_power.py rest=1` for [the draw at the menu](../../docs/IDLE_POWER.md#measuring-it) | Milliwatts in a game |
| A rest at the lowest voltage between frames ([FRAME_POWER](../../docs/FRAME_POWER.md)), a study: nothing is in a build | `frame-rest --arms top,frame,rest` | [frame-rest](#power-inside-a-frame-isolated-lab-only): the time of every step change, frames that began before the top step was back, the work's own time after a rest, and what each arm saves in busy cores by the chip's thermometer. [frame_power.py](frame_power.py) `read` gives the verdict | Milliwatts, and a real game: it plays a loop of its own |
| Code for the A53 itself ([CORTEX_A53](../../docs/CORTEX_A53.md)) | `zstd_registers=1`, `only_a53=1`, a compiler flag | [why](#why-a-program-takes-its-cycles) for a core or a program outside a game, [core_model.py](#what-the-core-does-with-short-sequences) for a rule, [cycles.py](#where-a-program-would-lose-cycles) to find the line without a handheld. A complete start decides for the kernel | Kernel code by cause: `why` counts user time |
| DSperate drawing | [Generated DS scenes](../dsperate/lab/README.md) | cycles.py for geometry, software 3D and both 2D engines. The lab compares pictures across worker counts | Thread overlap and press to picture on a unit |
| Graphics drivers: a draw's cost ([MESA_COUNTED](../../docs/MESA_COUNTED.md)) | a build | [gpu_reads.py](#where-a-driver-reads-back-from-graphics-memory) for loads from uncached memory, `tools/cloud/mesa-draws.c` for processor time a picture on a unit | Time of the graphics chip |
| Graphics drivers: is every picture right | a build | [gl-replay](gl-replay/README.md): a recorded game through both drivers and the software renderer, bit for bit. Its first day found tiles missing with the installed driver and the new one | Ports, Vulkan |
| Graphics drivers: what a picture asks of the chip | `LD_PRELOAD`, no build | [gpu-frame](#a-pictures-jobs-for-the-graphics-chip-isolated-lab-only): jobs of geometry and of pixels a picture, time in the hand-over calls and in waits, each slot's busy time | When inside a picture a job starts and ends: that needs the kernel's trace |
| Lid, menu idle, memory | | `tune.py standby`, `power`, `memory` | |

## Build and review

The shared native builder reports the SHA-256 prefix, linked .text address and
size, and backward branch targets by address modulo eight for both launchers
and bird-sha256. Use `BIRD_A53_ANALYZE=0` to skip the reports. Missing analysis cannot defeat
compiler, size, signature or firmware checks. The release build still works
with this directory absent.

```sh
python3 -B tools/a53/layout.py final-launcher /path/to/bird-launcher --detail
./run-host-tests.sh a53 bird-local-binary launcher catalog hwdb
```

Detail uses llvm-objdump. Addresses are virtual link addresses. A stripped
binary still has direct call sites and branch targets. Back edges can include
error handling. Stack references include saved registers. Adjacent ALU
instructions without an obvious destination dependency and adjacent load
consumers are scheduling hints. None of these counts prove pairing, stalls,
spills or execution frequency.

Use `python3 -B tools/a53/layout.py pages CANDIDATE --against CONTROL`
for linked AArch64 or armhf userspace, including stripped cores. This
reads ELF program headers only. It counts the union of 4 KiB virtual
pages, executable and initially writable ranges, and distinct file
pages. A shared file page can map twice. Zero-fill can reserve address
space without reading a file. Segment tail bytes include padding the
linker may move. Hold the ABI constant. Omit `--against` for one file.
These are static spans. Check live `smaps`, faults and workload timings
before acting. The kernel image uses its own mapping rules.

The standby worker
kept 26928 file bytes while its executable range fell from six to five
pages. C's isolated executable PSS also fell from 24 to 20 KiB in 16
pairs. Program headers matched readelf on both birdArch builds and all
38 cores. In particular, Mupen64Plus-Next reserves 38574 writable pages
and the since-removed armhf DeSmuME 34774. Check which are touched before changing either.

[profiles.json](profiles.json) records reviewed defaults and scopes. Ordinary
builds compare the **whole binary** to reviewed bytes. A match says nothing
about clocks, cache, or the cost of a frame. Product choices live in the actual
source or build recipe so offline builds can reproduce them without the tool.
Never inject flags from a search result. Update the recipe, provenance,
focused tests and profile together after review. Use a separate commit for
each product decision. Roll back by reverting that decision. A new compiler,
shifted function, changed neighbor, instrumentation or different target
requires a new screen even when only the implementation details changed.

## Before connecting

Read the local device-lab README and [dev plan](../../DEV_PLAN.md).
Check the saved 70% limit,
USB power, lid, idle, verified cache and release. Use the lab's late suspend
guard procedure after reboot series on this OS. Never substitute a lab for
a different pairing. These tools do not reboot, flash, write a release,
change clocks, or relax perf policy.

Take at least five matched warm samples with bird-bench, including the clock.
Use a fresh ignored output directory. A cached hit cannot use the uncached
bb-warm reference. Offline ranking and comparison need no device.

```sh
python3 -B tools/a53/tune.py profile --boots "$before/boot.jsonl"
python3 -B tools/a53/tune.py profile --boots "$before/boot.jsonl" --after "$after/boot.jsonl"
```

The profile uses bird-bench validation. It ranks the relevant measured
intervals to order the search: before Linux, kernel to launcher, launcher to
usable menu, then storage and applications after it. Firmware and SD reads share the pre-Linux
interval. The launcher interval includes input. Don't sum overlapping
intervals or treat these numbers as isolated CPU profiles.

With firmware ticks the ranking includes the counter to the first proper
marker. With `--after`, compare that marker even across the introduction
of [SPL marks](../../docs/BOOT_CONTRACT.md#boot-report-abi-verified).
For each group the reader uses the raw device tree cells. It reports the
median change and whether the ranges overlap. It only compares the seven
intervals within the marker when every boot on both sides has a complete
record. Keep restarts and power-ons separate and record the exact loader
digest with each capture. This is advisory. The trial still needs the
training and recovery checks in the results.

### Charge and workload observations

After verifying the enrolled pair and the [lab conditions](../../DEV_WORKFLOW.md#screen-off-charging),
capture one workload at a time. Keep the private boot identifier off Git.
The optional collector only reads live values. An example for a ten-minute
observation on C/C follows. The local wrapper prints identification first.

```sh
python3 -B kernel/work/device-lab/lab.py C run "set -- 41; $(cat tools/a53/power.sh)" >"$out/power.raw"
sed '1d' "$out/power.raw" >"$out/power.tsv"
python3 -B tools/a53/tune.py power --trace "$out/power.tsv"
```

The analyzer rejects mixed boots and out-of-order samples. It splits at
gaps over 30 seconds and changes in power source, limits, health, CPU
mask or display signals. In fake suspend C retained an enabled DSI
connector and fb0 blank 4 even as backlight power changed from 4 to 0.
Use the backlight, brightness and DSI fields together. Older traces lack
those observations and report null for them. Record the useful work and thermal conditions
separately. The 15-second observer adds wakeups. Match its cadence in
both arms. An unchanged percentage over a short span is inconclusive.
Inspect repeated gauge steps and settled voltage under the same load.
The AXP717 current offset is unknown. A positive raw reading or a
charging label cannot establish net gain. No watts or joules are inferred.

### Short menu standby transitions

Use `python3 -B tools/a53/tune.py standby --trace "$out/standby.jsonl"`
for a supervised, externally powered RG34XX-SP menu comparison. The
15-second power samples cannot resolve close, park and wake. Supply one
JSON object per cycle in chronological `abba` or `baab` blocks, excluding
warmups. Each adjacent pair compares two workers on the same boot.

* Record `arm` (a or b), worker `sha256`, `boot` UUID, USB `online` boolean
  and input limit `usb_ua`. Hold the wrapper, workload, settings, sample
  methods, warmup and rest times constant. Use the same powered guard.
* `before`, `asleep` and `after` each contain the CPU mask, CPU and GPU
  governors, bl_power, raw brightness, mute boolean, sorted exclusively
  held event numbers and H700 pad poll interval in ms. Check actual
  grab contention, mute and restoration. Record the parked CPU `khz`.
* `boottime_ns` contains close dispatch, blank, parked, start and end of
  a settled observation of at least two seconds, open dispatch, lit
  panel and wake-ready marker, all on CLOCK_BOOTTIME. Supply `adc` totals
  at the two window edges, summing the 5070000.adc interrupt across CPUs.
* Include sleeping worker tree `pss_kib` as a list, post-wake `survivors`
  count and `settings_changed` boolean. Inspect these even on a timing win.

The report gives medians, ranges and paired B minus A values. It rejects
incomplete transitions and mismatched restoration. Interrupts per second
measure driver activity. Neither those counts nor software backlight
events establish battery savings or physical button-to-photon latency.

## Evidence and hypotheses

The [Arm Cortex-A53 TRM](https://documentation-service.arm.com/static/5e9075f9c8052b1608761519)
describes instruction fetch, branch prediction, the two-way instruction
cache and implementation options. [LLVM's A53 scheduling model](https://github.com/llvm/llvm-project/blob/main/llvm/lib/Target/AArch64/AArch64SchedA53.td)
models in-order issue of up to two micro-ops and an optimistic three-cycle
load latency. These inform placement and dependency experiments. They do
not identify the cause of a timing delta. [What A really does](../../docs/CORTEX_A53.md)
is measured: both models are wrong in places, and the second-level cache holds
1 MB where Linux says 256 KiB. [OpenTuner](https://dspace.mit.edu/entities/publication/22997d7b-f8bd-41a4-8c43-ec833e57bf96)
motivates domain-specific choices and directing more trials to promising
options.

For the firmware's overlapped card reads, use the [frame report](../../kernel/uboot-fast/jump/README.md#lz4-frame-choices).
It compares the actual block boundaries and decoded Image with the last
input the loader can see before transfer completion.

## What the core does with short sequences

`core_model.py` writes 11,776 short instruction sequences. Each asks one
question that a compiler or our own scheduling answers with a guess: which two
instructions start together, how long a result takes to reach each kind of
reader, what a loop's address costs, and how memory answers. `core-model.c`
runs them on one core with the processor's own counters and prints one JSON
line each. It is plain user code: nothing is installed or changed.

```sh
python3 -B tools/a53/core_model.py emit "$out/core-model.S"
"$cc" -O2 -Wall -Wextra -Werror -static -mcpu=cortex-a53 \
  tools/a53/core-model.c "$out/core-model.S" -o "$out/core-model"
"$out/core-model" --dry 1                         # any AArch64 host: do all of them run?
core-model --core 3 --only loop/ >rows.jsonl      # on a unit from /tmp, clock held
python3 -B tools/a53/core_model.py read rows.jsonl
```

A sequence is compared with a control that differs in one thing, so the cost of
the loop around it cancels. A lab session holds the clock and puts it back.
[CORTEX_A53](../../docs/CORTEX_A53.md) keeps the answers.

## Why a program takes its cycles

`why` runs a command three times, once for each set of counters, and prints the
share of cycles in which the core started nothing, by its own cause: empty
queue, instruction cache, a result not ready, an address not ready, a load
miss, a full store buffer. What is left is `working`. The command must do the
same work each time.

```sh
"$cc" -O2 -Wall -Wextra -Werror -static -mcpu=cortex-a53 tools/a53/why.c -o "$out/why"
why --core 3 gambatte ./core-observe ./gambatte_libretro.so Frame.gb play 120 600 0
```

It covers user time only, and a cause is not yet a cure: `interlock` can mean a
better order of instructions, or a chain that no order can shorten.

## How fast memory takes Linux's page records

`page-records` fills 30 MB the way Linux fills its page records at every start, and in
other ways, with 1, 2 and 4 cores. Two more ways write only zeros, which is the floor the
memory sets. `page-records.sh` runs it at 1416 and 1008 MHz and puts the clock back.

```sh
zig cc -target aarch64-linux-musl -mcpu=cortex_a53 -O2 -static tools/a53/page-records.c -o "$out/page-records"
```

## Where a program would lose cycles

`cycles.c` runs a program in QEMU's user emulator and sends every executed
instruction through a model of the core: which two start together, when each
result is ready for which reader, taken branches, guesses and caches. The rules
are the ones measured on A. `cycles.py` names the functions and lines that cost
most, with the cause. No handheld is needed.

```sh
python3 -B tools/a53/cycles.py build "$out/cycles.so" --headers "$qemu/include/qemu"
"$qemu/build/qemu-aarch64" -plugin "$out/cycles.so,out=$out/run" ./core-observe ./x_libretro.so Frame.md play 120 600 0
python3 -B tools/a53/cycles.py report "$out/run"
python3 -B tools/a53/cycles.py show "$out/run" render_bg_m5
```

For just one part of a user program, use `-plugin cycles.so,out=NEW,window=on`
with a fresh output name. Put `__asm__ volatile("hint #42" ::: "memory");`
before and after that part. The model starts with empty caches at the first
marker and counts through the instruction before the second. Missing, extra
or adjacent markers leave no report. Use one thread.

**It ranks causes and candidates. It never decides.** Against A's counters
seven runs of four cores came out 4 to 7% too fast, all on the same side, and a
change came out within 3 points: the vectorized Game Boy resampler -26% against
-25% on A, the profile-guided core -33% against -31%. On single sequences the mean error is 0.3%
for loops, 2% for waits, 4% for pairs. Copies with `ldp` or `ldr q` and a moving base
come out 9 to 24% too fast. It doesn't know the prefetcher, address translation,
the store buffer, the other three cores or the kernel. One second of A's time takes
about half a minute, so take a few hundred frames.

`test-a53-cycles.py` compares 34 sequences with A's numbers when
`QEMU_PLUGIN_HEADERS` names the folder with `qemu-plugin.h`.

### Linux's start in the model

The same model reads a whole start, from reset to the first instruction that leads into
`/init`, in about ten seconds:

```sh
python3 -B tools/a53/cycles.py start "$out/run" --plugin "$out/cycles.so" --qemu "$qemu_h700" \
    --dtb rg34xx-sp.dtb --image Image --map System.map --steps 20 --at driver_init
```

`$qemu_h700` is the [emulated board](../cloud/README.md), built with `--enable-plugins`. The report gives a sum in
milliseconds, the functions that take most of it with their cause, the initcalls that take
longest and when each `--at` function first ran. `--order FILE` counts as if the functions
named in the file lay in front of the others, in that order, which prices a new layout
without a build.

**What it is good for:** comparing two kernels, and choosing what to work on. Before
Linux's own clock it agrees with A's marks: 1.05 against 1.0 ms to check the device tree, 1.66
against 2.6 to unpack it, 0.82 against 1.1 to set up the scheduler.

**What it can't tell:** one core does everything, also what another core does beside the
start on a handheld. No device is waited for: no power chip, card or panel. Lines
of memory cost what [B measured](../../docs/CORTEX_A53.md#memory): data the whole wait for the first three of a row and
then 60 cycles, code the whole wait for every second line. Until 2026-12-26 the next line cost a guessed 40, and
the same kernel's start came out 5% shorter (130.4 against 137.7 ms): forecasts of a new layout made before then promise too much. Two runs of one kernel differ by up to 2 ms, so compare the median of three.
Without `stop=` every number of the model is what it was before.

## Where a driver reads back from graphics memory

A driver that maps the graphics chip's memory uncached waits for RAM at every load from it, about
0.25 µs, as long as 280 instructions. Counts of instructions and the model above don't show that.
`gpu-reads.c` finds those loads while a program draws with Mesa's stand-in for the chip
(`-Dtools=drm-shim`), and `gpu_reads.py` names them. Take away a run that only starts and stops.

```sh
python3 -B tools/a53/gpu_reads.py build "$out/gpu-reads.so" --headers "$qemu/include/qemu"
"$qemu/build/qemu-aarch64" -plugin "$out/gpu-reads.so,out=$out/start" -E LD_PRELOAD="$shim" ... ./mesa-draws port 0 800
"$qemu/build/qemu-aarch64" -plugin "$out/gpu-reads.so,out=$out/run" -E LD_PRELOAD="$shim" ... ./mesa-draws port 6 800
python3 -B tools/a53/gpu_reads.py report "$out/run" --less "$out/start" --per 4800
```

2026-12-26: the OpenGL ES driver (24.0.9, all uncached) reads only the indices of draws that name no
range: 36 times a draw today, 6 with `mesa_counted`. **Look at the driver's flags first.** The Vulkan
driver (26.3.3) reads 6 to 39 descriptors a draw, and B showed that this costs nothing: on our kernel it
maps its own buffers cached (`PAN_KMOD_BO_FLAG_WB_MMAP`). The stand-in claims an older kernel and can't tell.

### What a change of a driver will bring

`gpu_reads.py price gl 6198 7.8 6169 5.8` turns counted instructions and uncached reads of a draw into time.
The prices come from B at 1416 MHz with small draws. Every change goes into `predictions.jsonl` as a line with
`"model": "draw"`, the counts before and after, what the price says and later what B measured. `"fitted"`
marks those that the prices were made from: they show how well two prices describe eight changes (within
2.8 points), not that they foretell. The first three that were foretold on 2026-12-26 all came out better than said, by
3 to 5 points: −13.7 instead of −10.3%, −18.8 instead of −16.0%, −9.6 instead of −4.8%. The direction and the
order were right. The last one replaced reads that cross a line of memory; such a read is probably two trips, and the count takes it
for one (a guess, not looked at).
The fifth was the first that promised too much: draws whose constants sit in a buffer that changes for every draw, −45.1%
foretold, −31% measured (17.8 to 12.3 µs a draw). Both drivers were slower than priced, by 3.1 and 4.2 µs, so
something costs time that neither count sees; the program's own writes into the uncached buffer are the likely part (a guess).
With a buffer that the program fills itself, take the difference in µs from the price, not the share.
`variants.py` leaves all of them out of the cycle model's usual error.

| What | Price | Where from |
| --- | --- | --- |
| An instruction, OpenGL ES 24.0.9 | 1.5 ns | B, fitted |
| An instruction, Vulkan 26.3.3 | 1.1 ns | B, fitted |
| An uncached load of up to 16 bytes | 0.25 µs | B, fitted, and 0.26 µs from reading long index lists |
| An uncached pair of 16 bytes (`ldp q`) | 0.21 µs, so half the time a byte | C, reading the whole screen, medians of six runs: 71.3 ms with loads of 4 bytes, 18.2 with 16, 9.0 with pairs |
| A graphics job that others wait for, however small | about 0.08 ms of the graphics chip | B, Vulkan, one job or three before each draw against none |

What didn't pay, so nobody tries it again without a new reason:

- Fewer reads from the Vulkan driver's own buffers: cached already, see above.
- One small graphics job before a draw instead of three: 5% of 0.12 ms. The waiting costs, not the work. Only
  fewer jobs help: one for up to 64 draws costs 0.007 ms a draw (measured on B, 800 draws: 204 ms, then 137, and 131
  without any). For 8 draws 145 ms, for 256 no better than for 64.
- Fewer threads for such a job: 1 to 2% with short index lists.
- Copying a shader before every round of the compiler's passes, or skipping repeated matches of
  commutative operations: no gain in compile time.
- Six ideas for the OpenGL ES driver from a second reader of its source (2026-12-26). Keeping split vertex streams
  together: none of our emulators sends such a layout. Keeping the vertex buffer's reference, and one reservation for both
  attribute arrays: counted, within 0.1%. Tighter bounds for partial updates: nothing on birdOS reports damage. Asking for
  depth only where a tile was drawn: Mesa turned exactly that off for this chip because pictures broke. Checksums that
  skip unchanged tiles: unsound in Mesa itself. The two that remain, a depth clear without a full-screen draw and no
  write-back of a stencil nobody changed, were counted in seven games on B the same day: one drawn or late clear every
  third picture up to three a picture, and a stored depth about once a picture that five of six PSP games never read. Too little to build for.
- Two for the Vulkan driver (same day). Fewer comparisons of memory handles when work is sent: a picture has a dozen, so
  nothing to win. Leaving out draws with an empty scissor: a question at every draw for something our programs already
  leave out themselves. What did help is counted: constants of a stage uploaded only when they changed (one of two
  uploads, 2.4% of a PSP-style draw), and two shortcuts in the shader compiler's schedulers (1.8% fewer
  instructions, the same shader text).

What found the drawing faults of 2026-12-26 ([MESA_REPAIRS](../../docs/MESA_REPAIRS.md)), and what let one through:

- Read the source for a claim, then draw it on the real chip with today's driver as the control. Of nine faults read out of the
  source five show on B. For the other four the test pictures were right without the repair too. A count or an emulated chip shows none of this.
- Where reading less is the gain, ask who may change what is no longer read. The driver noted a change of the constants only when
  a buffer was bound, not when a bound one was written. So the picture test needs each way to change a value: another buffer,
  another place in the same one, a write into the bound one, and a write through a mapping.
- A program that crashes can hide a wrong picture before it. The control had both, and only its crash was seen, because its
  output was still in memory. Picture tests write each line out at once.
- When a new driver shows a wrong picture, run the control as far as the same picture before blaming the new one.

What a test scene hides (2026-12-26). 800 small draws a picture showed little time left for the graphics chip in the Vulkan
driver's search for each draw's vertices. A real PSP scene on A spent 22 of 50 s on its vertex engine, OpenGL 3.7. The scene has some 14 draws
in each piece of work and one of them has more than 1,024 indices, for which one thread still went through them one
by one: about 0.7 ms (computed from two samples). The repair, measured on A since: 0.3 to 0.8 ms less for a **picture**
with several such draws, not for each. The samples had counted waiting as work. So count what a real game sends first, the
sizes of its draws and of its pieces of work, and give the test the same mix. `BIG=3000 vk-draws port 100 14` does.

**Measure the file that ships.** Counts, flags and even the name of the build folder decide what the compiler does with a
[profile](../../docs/MESA_COUNTED.md#new-counts). A lab build did 16 to 42% less work than today's driver, the real one 11 to 36%, and nothing but
a count of instructions of the real file showed it. So a gain is only claimed from the build's own file, and every build from
counts reads its log for functions that got none. `gambatte` and the four other counted cores can't have this fault: they
are counted and built in the same folder with the same flags.

[test-a53-gpu-reads.py](../../kernel/rocknix/tests/test-a53-gpu-reads.py) checks the counting and the prices.

## Trying many forms of one function

`variants.py` takes a hot function with a few choices written into it (`#if K_COPY == 1`),
builds the combinations, throws out every one with a different result, asks the model above
what each would cost and climbs to the best. Then a handheld runs them **all**, not only the
best three, so it also finds what the model got wrong. Choices the model can't judge, such as
prefetches, are marked and measured too.

```sh
python3 -B tools/a53/variants.py search spec.json --out "$out/forms" --plugin "$out/cycles.so" --qemu "$qemu/build/qemu-aarch64"
python3 -B tools/a53/variants.py pack "$out/forms" --why "$out/why" --to "$out/kit"
# on the unit, the kit under /tmp:  python3 -B try_all.py --hours 3
python3 -B tools/a53/variants.py read "$out/forms" runs.jsonl --unit B --save
```

[try_all.py](try_all.py) runs a kit for hours with nobody there. It writes one line after each run, waits while the
battery is under 22%, a sensor is over 72 °C or a game runs, goes on after a stop, holds the clock and
puts it back. `read` compares each run with the present form in the same round, and shows what each choice alone changes.
A unit measures the whole program, so `read` compares with the estimate for the whole and not for the counted functions
alone. The kit must keep the search's arguments: two Dreamcast kits ran another scene and looked 6 to 19 points off, while
the same run was 1 to 2 off.
`--save` adds the best measured and the best estimated form to `predictions.jsonl`, so every later search
says how far off the estimates usually are.

The forms are ideas of whoever writes them. The loop finds out which of them pay together. It changes nothing in
a recipe: the winner goes into the source by hand, without the choices, and through its own correctness check.

## Split U-Boot text

For a `package` build the two ELFs can be reviewed independently.
`layout.py` compares the complete linked ELF to the named profile.
The [package checks](../../kernel/uboot-fast/README.md#build) bind those
symbols to the bytes in the loader. SPL text starts after the eGON
header and includes the entry code and its reserved data. The ROM read
also includes read-only data, initialized data and trailing padding.

```sh
python3 -B tools/a53/layout.py spl-fe50103b "$REFERENCE/spl.elf" --detail
python3 -B tools/a53/layout.py spl-first-stage-1 "$CANDIDATE/spl.elf" --detail
python3 -B tools/a53/layout.py spl-first-stage-2 "$SECOND/spl.elf" --detail
python3 -B tools/a53/layout.py proper-stage-marks "$CANDIDATE/u-boot.elf" --detail
python3 -B tools/a53/first_stage.py "$CANDIDATE" --against "$REFERENCE"
python3 -B tools/a53/first_stage.py "$SECOND" --against "$CANDIDATE" --mode 4x50
```

The last two commands use the [linked SPL replay](../../kernel/uboot-fast/check/spl_card.py)
with the same LPDDR4 and SDHC models on both sides. The reader accepts
the exact `fe50103b` package or a direct FIT. It checks
the ELF against the packaged bytes and verifies the loaded data. It counts
visits to instruction addresses in the SPL after `board_init_f` returns
until BL31, including loops. `hottest` groups these by linked function.
This omits work replaced by model hooks, including timer loops.
`requested_delays_us` sums the `udelay` arguments in that interval.
`before_read_visits` counts visits before the first instruction of
`h_spl_load_read`. `read_to_bl31_visits` includes that instruction and
all later work through handoff. The matching delay totals and ordered
`before_read_waits_us` list distinguish setup waits from reads.
`barriers` counts the DMB, DSB and ISB among them. `readl` and `writel` hide a DMB each: a card read by
descriptors runs 24 of them and 3 more for every piece, and an instruction count doesn't price that.
A loader that goes on with the boot ROM's card session (`keeps_rom_session`) is replayed on the path where it has to start
the card anew, with 400 kHz and ACMD41. An ordinary start does less, so don't take that part as its cost.
A loader with `spl:fixed-places` counts its first read at `mmc_bread`. The replay of that kind hasn't been tried yet.
`fit_fifo_words` counts CPU reads at the FIFO for the firmware sectors,
excluding the short data replies during card setup. `fit_dma_bytes` counts
the bytes written by the simulated controller through the linked SPL's
descriptor tables. The two must account for exactly the sectors requested.
`descriptors` counts the entries actually used. For the first DMA change,
compare the `spl-card-idma` profile with `spl-first-stage-1`. The model
advances the engine one buffer per poll. Actual poll counts depend on
the card. None of these counts model cache misses or device latency.

Use `--mode` to give the card one or four lines at 25 or 50 MHz
(`1x25`, `1x50`, `4x25` or the default `4x50`). Each run checks the
linked driver's chosen width and divider. `sd_frame_clocks` counts only
the [SD data frames](../../kernel/uboot-fast/jump/README.md#bus-time-in-ordinary-reads).
Divide by the requested MHz for an ideal lower bound in microseconds.
The real frequency and negotiated mode remain unknown.

`setup_commands` counts the commands before the first block request.
`setup_frame_clocks` uses the response flags, lengths of the SCR and
switch status replies and the width at each command. The reader
requires the 400 kHz divider and excludes initialization pulses, idle
clocks, turnaround and busy time. Use `--busy-replies 54`, for example,
to insert 54 busy ACMD41 replies before ready on both sides. A pair
of commands adds 192 clocks per round. The linked delays are reported
separately. Keeping the number of replies fixed tests sensitivity to
that count. A physical card may need more polls with a shorter interval.

`images` reports each payload's bytes, separate sectors (`null` for an
embedded image), and the number of placement stores by width in bytes.
These are CPU writes to each image from linked `memmove` or `memcpy`.
This excludes controller and FIFO writes and counts an overlapping
move just once. The sum must agree with the independent FEL layout
calculation. `fit_overhead_bytes` counts every transferred byte outside
the three payloads, including repeated sectors and padding.

The same command replays the BL31 notices
separately for the reference and quiet images. The profile keys cover
the complete SPL ELF and the flat BL31 in the FIT. `bl31_setup_visits`
counts instruction visits from `bl31_main` to the first GIC setup, omitting
two architectural extension calls. `bl31_notice_calls` counts executed
calls to the logger and `bl31_uart_bytes` counts writes to the 16550 data
register, including CR and LF. The UART is immediately ready in the model.
For the symbols used to check the change, run
`python3 -B tools/a53/layout.py bl31-reference "$CANDIDATE/bl31-reference.elf" --detail`.
That ELF describes the original ROCKNIX image. The linked check verifies
the four replacements separately against the actual FIT.

`bl31_tree_visits` counts a separate interval from
`bl31_plat_runtime_setup` to the final cache clean. It reuses the
control tree pointer found earlier, skips the intervening GIC and PMIC
setup and substitutes a synthetic L2 geometry for two register
instructions. The replay verifies the packed tree, the secure memory
reservation and the three L2 properties. `bl31_tree_self_moves` and
`bl31_tree_self_bytes` count calls to TF-A's `memmove` with identical
addresses and check the total against its byte stores.
`bl31_tree_packed_bytes` is the final tree size in RAM. Both intervals
are partial traces, with no timing model.

Run `python3 -B tools/a53/layout.py b-safe-proper PATH/TO/u-boot.elf --detail`
on the linked control, before stripping. The original report saw only
608 bytes at `0x4a000000`. The SD driver and decoders live in
`.text_rest` at `0x4a001000`. Decode each section at its own link address.
The byte count includes embedded data and alignment within each section.
The gap between sections does not count. For a split image the text digest
covers both ranges with addresses and lengths. A single section keeps its
original byte digest.

Skip data marked by the [Arm ELF mapping symbols](https://github.com/ARM-software/abi-aa/blob/main/aaelf64/aaelf64.rst#mapping-symbols)
when counting branch targets. Without those symbols a literal can still
look like an instruction. The copy-loop fixture continues to index the
original contiguous section.

On B's experimental safe-loader ELF the two sections total 254,560 bytes.
The report matched LLVM on 6,421 distinct non-call targets, 2,535 of them
reached by backward edges, and 960 call targets. The FAT window build,
SD trace build and both together also matched. The combined image has
258,656 bytes of text. Within it the linked MMC command function spans
50 lines of 64 bytes versus 40 without tracing. These are address spans.
Compare actual timings with tracing disabled before accepting a change.

## Boot to direct KMS and back

A KMS allocation can precede joypad and audio initialization. To compare
a resumed RetroArch session, join the observed events on the device clock
before calculating distributions. This offline command accepts a matched
bird-bench series and a nonempty subset with complete traces. A same-boot
session comparison needs one healthy clocked sample from that boot.
Boot distributions and regression reports still need at least five boots.
The command never opens a device or injects input.

```sh
python3 -B tools/a53/tune.py journey --boots boot.jsonl --launches launches.jsonl
```

Keep a separate capture for each pairing, loader, release, set of overrides,
core, workload and probe configuration. The release ID alone cannot
identify a bind mount. “First observed” means the start of this capture.
Start before the first launch of the boot for a cold launch observation.
For optional coldplug/read-ahead log overlap bounds, collect the matching
clocked bird-bench sample after the first launch's `buffers` observation.
Only new native PID 1 marks, a unique successful service start/exit and
a bounded <=1 ms suspend gap qualify. The lower/upper bounds are logged
service lifetime overlap, not resource contention or a latency estimate.
Missing/old or ambiguous samples leave these measurements absent.
Each launch line is one JSON object with these fields.

* Copy the full `boot_id` from the device and `session_token` from
  bird-return-latency's current_session. Use its exact runner log. Count
  `index` from zero per boot, in order. Record `settings` as a one-element
  list containing computed, cached, native (legacy trial) or direct.
  Use the route actually taken, including on fallback. Missing settings
  are reported separately.
* Record `events` in CLOCK_BOOTTIME milliseconds. Timestamp the injected
  selection immediately before writing the evdev event (`select`), first
  observed session record (`registered`), then the first observations of
  core loading, auto-load request, KMS New FB, joypad and audio start in the new
  exec.log (`core`, `load`, `kms`, `joypad`, `audio`). Check log rotation or
  truncation before reading. The C experiment polled every 5 ms. Record
  `buffers` on observing both audio start and three New FB messages. The
  later state-read message (`state`) can fall outside the observation.
  Record `exit` before the session-checked helper and `menu` from the fresh
  first-frame marker using bird-return-latency's realtime conversion.
* Preserve all `stages` as ordered [stage, uptime seconds] pairs from
  the runner and `frames` as a list of [pushed, dropped] threaded video
  counts. Require true `gamepad` (provider owns H700 evdev), `pcm` (running
  playback), `loaded`, `saved` (see below) and `restored`
  (exact launcher resume bytes and renewed evdev ownership). Use disposable
  state. Preserve failed screens separately and investigate before comparing.

The original frontend announced success when queuing a load. On C, eight
exits just after registration saved before reading, including four explicit
load failures. All eight now fail the evidence check. Require one request,
one positive-length read and one successful later save of the same path.
Record `load_proof=legacy-read` for that limited older evidence. The source
frontend reports `queued` and must confirm application before saving
(`load_proof=applied`). A failure, duplicate or preservation marker rejects
the row. Earlier JSONL without this field remains readable. Do not upgrade
its claims without the corresponding logs. Test cancellation separately
against the original state bytes and thumbnail.

The standalone standard-library helpers in journey.py can also be used
in a disposable device probe. Create `watch = LogObserver()` **before**
selection. Call `watch.poll(now)` at each observation until true or a
bounded timeout. Supply a no-argument CLOCK_BOOTTIME ms function as
`now`. Merge `watch.events` into events and `runner_evidence(log_text)`
into the launch after the session log closes. This assumes the direct
runner's truncate-before-provider contract and exclusive session. These
readers do not control input, trigger exit or verify ownership. A stalled
observer can coalesce several markers into one sample. Keep its version
and polling interval fixed across comparisons.

See Journey in test-a53.py for a synthetic queued example. The report
splits first and repeat, pending and ready, and settings cache status.
It checks session identity, duplicates and ordering. Runner clock ticks
are truncated to 10 ms. A gate still outstanding at selection can overlap
runner setup. Modeled waits start at usable and usable + 2 s. Compare
each endpoint directly. Buffer allocation, the PCM check and frame totals
cannot identify a particular presented frame, audible sample or input
response. Keep the actual navigation delay in counter totals. The spans
include storage, scheduling and logging delays and cannot establish CPU
utilization or critical dependencies by themselves.

Several frontend binaries can use the same settings path. To compare
them, record a short `mode` label on each launch and pass the complete
capture with `journey --boots FILE --launches FILE --trace DESIGN.json`.
Keep the warm-up in the capture. A design for two repeats per mode is

```json
{"boot_id":"<same boot UUID>","start":1,"control":"base",
 "blocks":[["base","trial"],["trial","base"]]}
```

`start` is the first zero-based repeat index. Every block contains each
mode once, balanced by position over the run. The check covers the
whole session chronology, including the lead-in. Selected rows must
match the planned order, be ready at selection and keep one settings
path per mode. For optional memory comparisons record `mem.processes`
keyed by PID and `mem.totals`, with `Pss` and `Anonymous` in KiB from
smaps_rollup. Read every scope member at a fixed delay. The check
recomputes sums. Independently verify membership, binary hashes,
governors, display state, storage and content. The paired field reports
the distribution of differences from each block's control. Compare it
with raw ranges, frame totals and repeat boots. No automatic selection.

The first session record (`registered`) may still say `starting`.
To measure when the runner publishes the actual invocation, sample
`/run/bird/content-session.pid` in the observer loop. On the first
active record, add `scope.record` with the complete eight-line contents
including the final newline, and `scope.observed` with the same
CLOCK_BOOTTIME ms clock as the other observations. Require identical
sampling in each arm. The report verifies the boot, runner, token,
system slice, unit and unique invocation. A negative lead over the
core log is possible because the child runs while registration finishes.
These spans overlap the launch path. They describe when the record was
seen and cannot date the manager's own internal transition.

To locate return costs, optionally observe three more CLOCK_BOOTTIME
marks on **every** compared launch. Arm inotify on the disposable save
directory and a pidfd on the verified frontend before exit. Record
`published` for the target automatic state's close or move into place,
`thumbnail` for the corresponding PNG and `reaped` when the pidfd
becomes readable. The last mark observes exit, before or after the parent
waits. Ignore staging filenames. Check final bytes and the next load.
Document the event used for each build. A close alone cannot establish
durability. The observer can wake for several events together. The four
adjacent spans use a single clock and add up to exit to menu. They can
overlap runner cleanup and cannot be added to those separate intervals.

Journey ranks the **slowest selection** within each group using one
disjoint path. Split at the later of selection and application/storage
readiness. A pending gate can cover nearly the entire wait to start the
runner. Only count the residual to provider once. A runner timestamp
truncated just before the gate is clamped to the gate for this partition.
The component medians, service, log and cleanup rows are diagnostic.
Do not add them together. Investigate dependency stalls with a separate
trace before assigning any span to CPU or I/O.

### Kiosk frame-queue client (isolated lab only)

[kiosk-latency.c](kiosk-latency.c) is a fullscreen Wayland client for
bird-kiosk. It hands over a buffer after each frame-done, like an SDL game
with vsync, and reports hand-over to presented from wp_presentation, repeated
refreshes and, with `--input`, press to presented. Build and run it as
[frame latency](../../docs/FRAME_LATENCY.md#device-checks) says. Never put it
in SYSTEM.

### A look at another refresh (isolated lab only)

[refresh-look.c](refresh-look.c) shows a moving picture on the built-in panel
at another mode and always puts the old mode back: after its time, on any
button, a signal, an error, or a crash of its drawing half. The RG34XX-SP's
two panels advertise the same modes, so its tests require a positive ID from
the original panel. Start with the menu on screen and no app or game open.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -Wall -Werror -Wno-sign-compare -Ilauncher \
    tools/a53/refresh-look.c -o "$scratch/refresh-look"
```

`--console` shows each console's rate in turn
(check B5). Those modes need not be in the
panel's file: a mode that only moves mode 0's front porches is made on the spot,
on the original panel only.

For the RG35XX SP, compile with `-Idevices/rg35xxsp` in place of
`-Ilauncher`. Use `--sp60 --seconds 3` with the device idle. This one
test checks the board, the v2 panel description and both the active and
advertised 640×480 timing. It keeps the 24 MHz pixel clock and moves the
front porches from 24 and 32 to 42 and 14. The resulting totals give
exactly the RG34XX-SP's refresh rate, since 24,000,000 / (738 × 542)
equals 26,000,000 / (813 × 533). The test returns to 720 × 560 totals
and checks the framebuffer ID. A clean flip trace cannot establish whether
the picture is aligned or free of flicker. Check all four edges by eye.

The upper white block moves on every refresh, the lower one on every second
refresh. At a real 120 Hz the upper one is clearly smoother. The twelve cells at
the bottom light one per refresh, so a slow-motion film shows whether each
refresh reached the glass. The JSON line has the frame times, missed refreshes
and `switch_ms`, the time from the last picture of one mode to the first of the
next. The host test simulates both panels and failures during the switch.
Keep the lab program out of SYSTEM.

### Play trace (isolated lab only)

[play-trace.c](play-trace.c) watches a running game from outside for one window
and prints one JSON line: each thread's core time, wakeups, core moves, cycles
and cache misses, interrupts per core, time at each CPU clock, and how long each
picture stayed on the screen. No change to the game or kernel. Never put it in
SYSTEM.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -static -Wall -Wextra -Werror \
    tools/a53/play-trace.c -o "$scratch/play-trace"
```

Copy it to `/tmp` and run it as root over SSH while the game plays:

```sh
/tmp/play-trace --cost                                     # what it costs itself
/tmp/play-trace --seconds 30 --label mario64 >>/tmp/t.jsonl
/tmp/play-trace --seconds 30 --label mario64 --place 'retroarch=e' >>/tmp/t.jsonl
python3 -B tools/a53/play_trace.py report t.jsonl          # on the Mac
python3 -B tools/a53/play_trace.py compare t.jsonl
```

- `--arm NAME` names what else this run tries: a build, a setting, a refresh.
  `compare` sets every arm and placement against the runs with neither, or
  against `--control ARM`. Alternate them like placements.
- `--tlb` counts first-level TLB misses of data and code per thread instead of
  cache misses, because six counters can't hold both. Take it as extra runs, and
  compare only runs that have it. Most of these misses hit the main TLB, so the
  number bounds the page walks and isn't their count.
- **`page_tables`** has the width of an address (48 bits is four levels, 39 is
  three), all page tables, and those of the busiest thread's process.
- `--place NAME=CPUS[,fifo:N|,nice:N]` moves matching threads for the window and
  puts them back, also on Ctrl-C. CPUS is a hex mask, so `e` is cores 1 to 3. A
  killed trace (`kill -9`) leaves them moved until the game exits.
- **Pictures** are read once a refresh, 1 ms before the next, so they include
  every flip on both display paths and nothing between two refreshes. `late`
  counts pictures that stayed longer than the usual stay. A steady 30 fps game
  isn't late. A still picture that the game shows again counts as shown only when
  it is a new buffer.
- **`energy_model`** is cycles times voltage squared from
  [bird-perf.h](../system/bird-perf.h), where 1.00 is one core flat out at 1416
  MHz. It is a model without leakage, memory, GPU or panel. Compare two runs of one
  scene, never two games.
- **`trace`** says what the tool cost and what it missed. The reader refuses
  runs with lost records.
- `compare` wants the same number of runs per placement, taken in ABBA order.

Checked on recorded and live loads by
[test-play-trace.py](../../kernel/rocknix/tests/test-play-trace.py) and in
[a four-core guest](../cloud/README.md#play-trace-guest). Neither says anything
about time on a unit.
[SCHEDULING](../../docs/SCHEDULING.md#trial-on-b) has the trials.

### A picture's jobs for the graphics chip (isolated lab only)

[gpu-frame.c](gpu-frame.c) is loaded in front of a game and stands between it and the kernel. It needs no build
and changes nothing on the card. For each picture it notes every job handed to the chip (geometry or pixels; a job
of pixels is one pass), how long the call took, how long the program waited for the chip, and at the picture's end
the chip's own count of how long each of its two slots was busy for this program.

```sh
aarch64-linux-gnu-gcc -O2 -shared -fPIC tools/a53/gpu-frame.c -o gpu-frame.so -ldl
echo 1 > /sys/devices/platform/soc/1800000.gpu/profiling    # on the handheld; back to 0 afterwards
BIRD_GPU_FRAME=/tmp/game.gf BIRD_GPU_FRAME_SECONDS=60 LD_PRELOAD=/tmp/gpu-frame.so <the game's command>
python3 tools/a53/gpu_frame.py game.gf
```

A picture ends at `eglSwapBuffers`, also for a program that asks its library for that name as SDL does, or at a
page flip. "Chip idle at least" is the picture's time less both busy times: the slots can work at once, so the chip
may have stood still longer. What it costs the game: two clock reads a call and one read of a small file a picture.
It answers `dlsym` for the whole program, so a program that looks up the *next* definition of a name through it
gets the reader's next one: don't combine it with another preloaded library. Host test:
`./run-host-tests.sh gpu-frame`. On a handheld it has not run yet.

### Core wake (isolated lab only)

[core-wake.c](core-wake.c) wakes a sleeping core from core 0 and from its own timer
and prints one JSON line: time to the first instruction, time of the same small job
right after it, and instructions per sleep and wake. Three arms, `off`, `rest` (it
may lose power) and `held` (a game's zero latency request), in the order a b c c b a.
It puts the state back. A kernel or loader without the state gets only `off`. It
switches no core off, but `rest` does cut core power, so **never on C**. Never put it
in SYSTEM.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -static -Wall -Wextra -Werror \
    tools/a53/core-wake.c -o "$scratch/core-wake"
/tmp/core-wake --core 1 --wakes 200    # as root, menu idle, about 40 s
```

Checked in [a four-core guest](../cloud/README.md#idle-cores-guest).

### Power inside a frame (isolated lab only)

[frame-rest.c](frame-rest.c) plays a game's loop without a game and asks what the
chip saves at its lowest voltage: idle, with a rest between frames, and all the
time. It reads no milliwatts. It compares each arm with what a known piece of work
does to the chip's own thermometer, so every answer is in busy cores, and it needs
no battery run. [FRAME_POWER](../../docs/FRAME_POWER.md#the-smallest-experiment) has
the question and the marks. The study is closed and this has run on no handheld:
a run is optional and not planned. It uses the kernel's `userspace` governor and
only the steps the kernel offers, and a second process puts the governor and the
cores back whatever ends it. Never put it in SYSTEM.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -static -pthread -Wall -Wextra -Werror \
    tools/a53/frame-rest.c -o "$scratch/frame-rest"
```

As root over SSH, on the cable, the menu on the screen and idle for three minutes
first (it has dimmed by then and the chip has settled), lid open, nobody touching it:

```sh
/tmp/frame-rest --label b-cable >>/tmp/frame-rest.jsonl          # 24 minutes: top, low, frame
python3 -B tools/a53/frame_power.py read frame-rest.jsonl        # on the Mac: GO ON or KILLED
/tmp/frame-rest --arms top,frame,rest >>/tmp/frame-rest.jsonl    # only after GO ON, 24 minutes
/tmp/frame-rest --arms top,frame,cap >>/tmp/frame-rest.jsonl     # saver's own saving, beside it
/tmp/frame-rest --arms top,park,frame >>/tmp/frame-rest.jsonl    # two cores switched off
```

- **Arms:** `top` and `low` are an idle chip at the top step and at the fastest
  step of the lowest voltage, `park` the top step with cores 2 and 3 switched off,
  `frame` the known work (`--work-us`, 2 ms of every refresh on core 1), `rest`
  the same with the lowest voltage between frames, `cap` the same at the lowest
  voltage all the time. A window is 75 seconds, of which the first 25 do not count.
- **At most three arms in a run, in an order that favours none.** With three it
  is the six orders ABC BCA CAB ACB CBA BAC after one window that is not kept:
  every arm follows each of the others three times and has the same mean time.
  So a room that warms, a case that warms slowly and the heat that the arm before
  left behind cancel out of every comparison, settled thermometer or not. The
  reader takes all the runs in one file together.
- **`rest` changes the voltage 120 times a second**, for seven and a half minutes
  of its run. Nothing here has done that before. On B or A first, and
  [the coordinator's call](../../docs/FRAME_POWER.md#the-smallest-experiment).
- **The meters** are read by a thread of their own, four times a second at moments
  that have nothing to do with the frame: four thermometers, and once a second the
  battery's and the cable's voltage. On the cable only the thermometer can be
  believed, and `read` says when it can't: the known work must stand out from
  its own repeats by eight standard errors.
- **The answer** comes with its standard error. Within two of them of a mark it
  is TOO CLOSE TO CALL, and `--rounds 2` or `3` decides. `read` also says how
  much of the arm before a window still held on the thermometer. Over 30% it
  gives no verdict and asks for longer windows.
- **It refuses** while a game runs, above 65 °C, under 20% charge, without the
  `userspace` governor, or when the offered steps are not a table
  [bird-perf.h](../system/bird-perf.h) knows. It stops at 85 °C, and when a game
  starts: that game keeps the governor its start set. A `kill -9` of both
  processes leaves the `userspace` governor at one step until the next game or
  restart.
- **Unplugged** the same lines read the battery's voltage. `--arms top,low` with
  `--rounds 3`, then `read --ohm 0.15`, turns its difference into milliwatts,
  with the resistance that [idle_power.py](idle_power.py) finds.
- `python3 tools/a53/frame_power.py` alone prints the model's table, `steps` what
  each speed bin offers.

Checked on a pretend handheld by
[test-frame-power.py](../../kernel/rocknix/tests/test-frame-power.py), compiled for
AArch64 with GCC 13 and run under user-mode emulation. That says nothing about a
unit.

### Start cost (isolated lab only)

[start-cost.c](start-cost.c) starts one program many times and prints one JSON
line: time from the request to its exit, core time, page faults, how many files
its loader mapped, and the first start on its own. It changes no setting and no
core mask, so C may run it. Never put it in SYSTEM.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -static -Wall -Wextra -Werror \
    tools/a53/start-cost.c -o "$scratch/start-cost"
```

As root over SSH, menu idle, three lines for each program on each build:

```sh
for i in 1 2 3; do
    /tmp/start-cost --arm now -- /usr/bin/true
    /tmp/start-cost --arm now -- /usr/bin/bash -c :
    /tmp/start-cost --arm now -- /usr/bin/kmod --version
    /tmp/start-cost --arm now -n 10 -- /usr/bin/retroarch --version
done >>/tmp/start.jsonl
python3 -B tools/a53/start_cost.py now start-12.jsonl start-13.jsonl    # on the Mac
```

Take the same lines with `--arm cut` on the build with the cuts. A program that
stays open or draws doesn't belong here. `files` includes the program itself and
its loader. Checked on a host only.

### Press to sound (isolated lab only)

[press-sound.c](press-sound.c) times an injected button to the sample leaving the
sound card and counts gaps, for RetroArch and SDL games. Build and steps:
[AUDIO_SESSION](../../docs/AUDIO_SESSION.md#measuring-it-on-a-unit).

### Drawing ahead of the light (isolated lab only)

The other half of this lab, with real cores, the rule for a late row and a kit for a unit, is [ahead/](ahead/README.md).

[light-race.c](light-race.c) is step 0 of [how birdOS plays games](../../docs/PLAYING_GAMES.md#build-order).
It plays a core that draws 160 lines into the one buffer on the panel, `--spare` milliseconds ahead of the
light, and never flips. It uses the game's own layer if the kernel can scale it, else the menu's, with
each line written three times. So it needs no trial kernel. It puts the menu back like refresh-look does.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -static -Wall -Wextra -Werror -Wno-sign-compare -Ilauncher \
    tools/a53/light-race.c -o "$scratch/light-race"
```

As root over SSH, menu on screen, after `bird-dim off`:

```sh
/tmp/light-race --sweep             # someone watches, about a minute
/tmp/light-race                     # ten minutes: 1.5 ms spare, 11 ms of work
/tmp/light-race --busy 4            # the same with four busy loops
```

In the sweep the middle third of the picture gets less and less time, 0.1 ms every two seconds, from 2 to
-1 ms. The number on screen is that time in tenths, red below zero. Press any button when the bar breaks. `spare_ms`
is then what the display reads ahead, which no program can see. In the long runs `late` counts lines finished after
their light, `early` lines that replaced one not yet shown, and `ahead_ms` how close it came. A line can also
tear with less time left than the sweep found, so compare `least` with that. `panel_line` compares the clock with
the line counter of the panel's controller. If the two values are more than a few lines apart, don't
trust either before finding out why.

### A tone at a game's own rate (isolated lab only)

[codec-rate.c](codec-rate.c) is the other half of step 0. It plays 440 Hz straight into the codec's ring at
32,040, 32,768, 44,100, 48,000 and 65,536 Hz and moves the sound clock while it plays. The kernel offers only the usual rates,
so the program writes the two words of the sound PLL itself through `/dev/mem`, after checking that they hold exactly what
the kernel sets, and puts them back whatever ends it. Nothing but sound runs from that PLL.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -static -Wall -Wextra -Werror \
    tools/a53/codec-rate.c -lm -o "$scratch/codec-rate"
/tmp/codec-rate > /tmp/codec.json   # as root, menu silent for five seconds, about four minutes
/tmp/codec-rate --busy 4            # the same with four busy loops
```

Each rate plays three times: `steady`, `nudge` (the fraction moves by one step, 0.1% and 0.5%) and `jump` (to the
kernel's setting and back, so the PLL locks again). `measured_hz` is what the codec really used, `gaps` how often the ring ran dry
and `least_left_ms` how close it came. No program can hear a click. Record the headphone socket with a cable, start the recording first,
and let the reader look:

```sh
python3 tools/a53/codec_rate.py recording.wav codec.json    # pitch, clicks, slips and gaps of each tone
```

Both were run against pretend devices on a host, and their display and sound calls on a real arm64 kernel in an emulator, too
slow there to judge any timing. Neither has run on a unit. Never put them in SYSTEM.

### RetroArch pacing probe (isolated lab only)

The packaged AArch64 frontend imports DRM page flips, udev reads and ALSA
writes. Build the tiny observer outside every product and search recipe.
Use the same ROCKNIX sysroot, Clang and LLD as the local launcher.

```sh
clang --target=aarch64-linux-gnu --sysroot="$TOOLCHAIN/aarch64-rocknix-linux-gnu/sysroot" \
    -fuse-ld=lld -mcpu=cortex-a53 -O2 -Wall -Werror -fPIC -shared -nostdlib \
    -Wl,-z,now tools/a53/retroarch-probe.c -o "$scratch/probe.so"
python3 -B tools/a53/tune.py pacing --launches one-session.jsonl --trace one-session.events
```

Only use on the reviewed frontend in disposable state. The pinned symbols
must exist, or the observer aborts before main. In a temporary bind of the
runner, set LD_PRELOAD on **only the actual 64-bit RetroArch command**.
Never set it in the global profile. Start with /run/bird/ra-trace absent.
After process exit move that exclusive file to the matching private session
before another launch. Use the journey row including an array `buttons` of
CLOCK_BOOTTIME ms at BTN_SOUTH injections. Check boot and token with journey
first. No trace is self-identifying. A crash can leave an empty file.

One bounded RAM buffer, flushed on exit. S is the library constructor,
Q an accepted page flip or the plane driver's commit, D a successful
drmHandleEvent return, W a PipeWire buffer that isn't silent, A or P
a positive ALSA write or successful nonempty Pulse write, X an ALSA
EPIPE and I the down event in a 32-event udev joypad read. Match that
batch size to the pinned input driver. No other input during the trial.
F and E reject failed display operations. Compare first write and first
dispatch directly with the log observer. A dispatch can service other
events. Require matching counts and inspect the frontend frame totals.
The first dispatch after a post-read submission can still contain older
content. These are software proxies. They cannot establish affected pixels,
audible onset, absence of server underruns or guest accuracy. Late
intervals are over 1.5 times the session's usual one, so 50, 60 and 120 Hz
sessions read the same way. Exit drains are separate.
Retest uninstrumented launch and return. Never promote the observer.

Cold starts on C stalled after dispatch three even though audio writes and
flips had begun. The cadence proxy starts at the first of twelve dispatches
after the first audio write, all gaps at most 25 ms before exit. Missing
runs remain null. Check raw intervals and tails. This retrospective screen
does not identify emulated content, audio delivery or response to a button.

### Isolated application dependencies

A direct library list misses modules loaded by the core, graphics and audio
drivers. Use the [runtime inventory](../retroarch/README.md) with one
private process snapshot after startup or an array of concurrent snapshots
from the same isolated root (for example MPV and bird-kiosk). The latter
also reports the union and which paths contribute to more than one process.
Capture them in the same session and verify the files against the inventory
first. Path identity alone cannot detect a replacement between samples.

```sh
python3 -B tools/a53/tune.py runtime --trace root.json --launches session.json
```

Capture absolute `root` and `exe` via the supervisor's /proc/PID/root and
/proc/PID/exe links. Collect `maps` as distinct absolute file paths from
executable mappings in /proc/PID/maps, including the frontend. Use the host
mount view. Require a separate root, complete mapped dependency chains and
no unknown paths. The report partitions the sample into the executable's
recursive NEEDED set and additional mappings, counting each file once.
File lengths measure payload, not residency. A single snapshot misses
transient loads, JIT memory and non-executable data. Independently verify
the archive, mounted inputs and running bytes. A matching path alone
cannot distinguish two builds of a core. A probe changes this inventory.

Journey accepts `settings=["native"]` for an explicitly controlled layered
configuration trial. Keep its results separate from cached and computed
settings. Retain the ordered session and five-boot requirements.

### Core compatibility and unpaced execution

The direct frontend probe cannot tell whether a new core restores the
same machine state. Build `core-probe.c` with the selected target compiler,
`-O2 -std=c11 -ldl` and the frontend's `libretro-common/include` directory.
Calling it with one absolute core path reports its API identity and
extension list after eager binding. No content is needed in this mode.

Use trusted builds and a disposable RAM root under /run/bird. Place
/core-probe, /reference.so, /source.so, their loader and libraries and a
copy of an authorized test cartridge there. Keep real saves, states,
settings and hardware mounts outside. No sandbox is implied. Run
`sh core-check.sh ROOT /Test.gb` from the device's system shell. Capture
stdout alone in a private TSV file. Discard the entire scratch root after
every trial, including failures. Run the offline gate with

```sh
python3 -B tools/a53/tune.py core --trace cross.tsv
```

This software-rendered, audio-producing test uses default options, an A
input pattern and no external BIOS. It rejects empty output, malformed
traces, indistinguishable reset/reload, different same-build or cross-load
output and missing ABBA timings. Compare 240 calls after reset, after 120
calls and a new save, and after loading either save into a **fresh**
process. Compare those three groups separately. After loading content,
call retro_get_system_av_info before querying capacity in every process.
This call can finish a pending frame and initialize audio. Older traces
that skipped it need a separate matched control. Nestopia caches its first snapshot
size. mGBA can shrink once the save type is known. Allocate the initial
capacity with zeroed padding, preserve the exact byte count and never feed
a mismatched size to the core. A difference in allocation alone does not
prove restoration. Require different callback hashes from reset. Supply
the frontend logger even for quiet runs. MAME 2003-Plus calls it on the
first path message without checking availability. Missing callbacks now
cause orderly unload and an error. Fatal probe assertions terminate the
disposable child without running handlers against live worker threads.

Check silence_matches even when callbacks and hashes agree. FNV-1a on
zero-valued stereo S16 input multiplies the accumulator by the prime
four times per sample pair. Modular exponentiation checks older traces
offline. A matching hash is weak audio evidence. A different hash alone
cannot establish audible sound or synchronization.

If a core registers a frame-time callback, the probe copies the
registration and sends its reference interval immediately before each
call, including warm-up and prime. This models unpaced execution. It
cannot reproduce missed deadlines or a real display clock. Retain the
negotiation mode when comparing against older runs.

Generate eight small diagnostic inputs in a new directory with
`python3 -B tools/a53/replay-fixtures.py DIR`. See the
observed controls.
Use separate folders for each write and the corresponding reads.
Test.tic and Test.saved.tic draw the same frames, using volatile and
persistent counters. The first should fail the reset distinction on
the pinned TIC-80. The second tests only persistent memory. Matching
hashes there cannot establish that an entire VM was restored.

Add `--active-tic80` to generate `Test.active.tic` without changing
these eight files or the optional active Fake-08 cartridge. This
original volatile Lua fixture has an explicit palette, triangle
waveform and SFX bank, a moving bar, a second bar growing with button
input, and a periodic tone whose pitch depends on the volatile
progress counter. Use `BIRD_CORE_PAD=1` and the observer's ordinary
`pulse` (Retro A maps to TIC B, `btn(5)`) versus mask `0` in fresh
folders and verify real picture/input/nonzero audio before testing
ordinary play/write/read/reset. It does not use `pmem`; a write's
acceptance or the unchanged input snapshot alone cannot establish
exact continuation. Generation and format checks alone do not
establish emulator behavior.

Use BIRD_CORE_DEFAULTS=1 to answer v0 option queries with the first
value registered by the core. Keep copies because registration data
can be freed immediately. Use BIRD_CORE_PRIME=1 for a separate manual
restore experiment when frame zero is unsupported. This runs one frame
on the reader and reset control before the measured calls. Apply flags
equally to both arms and record them outside the trace. Never count a
primed restore as automatic load.
Some frontend audio and
frame duplication history may be absent from snapshots. FNV-1a signatures
of visible pixel data and stereo samples screen for divergence. They
cannot prove accuracy or validate arbitrary states. Timings omit hashing
and include callbacks, after loading the reference state. Endpoint clocks
do not prove fixed frequency. Peak RSS includes the whole process. Use
the full frontend for frame pacing, battery and interaction acceptance.

#### Per-frame evidence

Build `core-observe.c` beside `core-probe.c` with the same include path,
compiler and libraries. Use a fresh disposable working directory per
call. With just the core path it checks binding, initialization and
teardown without content. For a software-rendered diagnostic, run
each line separately with absolute paths to scratch copies.

```sh
core-observe "$core" "$game" play 0 360 0
core-observe "$core" "$game" play 0 360 pulse
core-observe "$core" "$game" play 0 360 pulse:1
core-observe "$core" "$game" reset 120 240 pulse
core-observe "$core" "$game" reload 120 240 pulse
core-observe "$core" "$game" write 120 240 pulse "$state"
core-observe "$core" "$game" read 120 240 pulse "$state"
```

The last three arguments before a state are warm-up calls, observed
calls and a held port-zero joypad bit mask, `pulse` for the ordinary A
pulse, or `pulse:MASK` for another port-zero joypad bit mask (for example
`pulse:1` for B). Pulses press the selected buttons for the first eight
calls of every 60; the original `pulse` remains equivalent to `pulse:0x100`.
The reader starts the input sequence at the warm-up index without
replaying that prefix. Only `BIRD_CORE_PRIME=1` gives the reader a first
frame. `reset` calls retro_reset after warm-up. `reload` unloads the
content and loads it again in the same initialized library. Check for
`bird-unloaded` and `bird-reloaded`. Compare against a fresh play run
with the same button phase and account for any files left by the first
session. This is separate from a new process or a battery import.
All three work without a serializer. Legacy option defaults are on.
Set `BIRD_CORE_PAD=1` to connect a joypad to port zero after loading.
Keep the selection fixed across comparisons. fMSX can query every
button and still ignore the replies without that selection.

Check the exit status and `bird-closed` after `bird-bound`, `bird-init`
and, for content, `bird-loaded` (format, fps, sample rate, requested
snapshot capacity). Some cores change their requested capacity after warm-up.
For a separate diagnostic, `BIRD_CORE_REQUERY_STATE=1` in the writer only
queries again just before allocation and regular serialization; the initial
`bird-loaded` report is unchanged and `bird-capture-capacity` records the
actual allocation. Both sizes must be nonzero and at most 64 MiB. The default
single initial query is unchanged, and a reader still consumes the exact
unchanged state emitted by its writer. This is not a compatibility verdict.
Filter `bird-frame` lines from core output. Each
reports the step, button queries, pressed replies, pixels, picture hash,
stereo pair count, non-silent pairs, stereo hash, left first 64, left
remainder and right hashes. Identical pictures compare equal regardless
of frame number. A zero-pixel call can repeat the last frame.

For authored fixtures only, `BIRD_CORE_RAM` and `BIRD_CORE_SAVE` take
byte offsets. The last two columns show up to four bytes there, `none`
for unavailable memory or `-` when disabled. Compare a program's own
counter with idle and held input. A callback alone proves only that a
core asked. These observations have overhead and are excluded from
timings.

#### Original DOS fixture (experimental)

Build the original 8086 COM as the only entry in a deterministic ZIP using
GNU x86 binutils (no third-party program or assets):

```sh
python3 -B tools/a53/frame-roms/build-dos.py /absolute/new/scratch/FrameDOS.zip
```

The cyan VGA bar moves two pixels per retrace. The red bar tracks the number
of queued keys actually consumed, modulo 32, and the PC speaker tone changes
with retraces and input. DOSBox Pure's generic port-zero mapping binds X to
Space; compare matched `play` runs with `BIRD_CORE_PAD=1`, mask `0` versus
`pulse:512`, in independent disposable folders. The observer's input reply
count alone does not establish that the guest received a key. For snapshots,
compare ordinary `write` and fresh `read` against uninterrupted play and
reset; requery capacity separately if needed. Do not infer exact continuation
from accepted serialization or from an unchanged state file alone. The
fixture has no disk persistence and is stopped by closing the content.

#### Original Neo Geo Pocket Color fixture (experimental)

The authored `frame-roms/FrameNGP.c` moves a geometric tile with the
console D-pad, changes its palette/tone with the console A button, and
animates an independent bar. It uses original geometry and generated
tones, with the MIT-licensed NgpCraft startup and small open polling
Z80 driver credited in source. No vendor libraries, external BIOS,
commercial ROM or generated file is committed. Build with the exact
[NgpCraft source pin](https://github.com/Tixul/NgpCraft_Toolchain/tree/de310fdf8921bed0da2da1ad14c4b643644d038c)
whose tar.gz SHA is checked by the builder:

```sh
python3 -B tools/a53/frame-roms/build-ngp.py "$NGPCRAFT_SOURCE_ARCHIVE" /absolute/new/scratch/Frame.ngc
python3 -B tools/a53/frame-roms/build-ngp.py --silent "$NGPCRAFT_SOURCE_ARCHIVE" /absolute/new/scratch/FrameSilent.ngc
```

Both source-build variants have pinned observed ROM hashes, independent
private temporary compiler caches and no automatic download; the optional
host test uses `BIRD_NGPCRAFT_SOURCE` to select the verified input. The
selected Beetle NGP maps libretro B (bit0) to console A, so compare
ordinary `play 0 720 pulse:129` (Right + console A) against idle `0`.
A normal authored-state writer/reader or the existing explicitly
selected `check-runahead.py --rom … --keys 0x9f --slow` test measures
exactness; do not add a new allowlist or confuse no fixed SAVE_RAM
exposure with flash persistence. See [the measured NGP replay](../../docs/RETROARCH_LATENCY.md#original-active-ngp-diagnostic-task-69).

#### Ordinary-play process memory (experimental)

Build a **separate** `core-observe.c` with `-DBIRD_CORE_SESSION_MEMORY`
using the same compiler, headers, flags and core as the normal observer.
In an independently booted AArch64 QEMU system guest (or native Linux
host explicitly recorded as such), run each executable in its own
disposable directory against the same authored diagnostic:

```sh
core-observe "$core" "$game" play 0 720 pulse >ordinary.out
core-observe-memory "$core" "$game" play 0 720 pulse >observed.out 2>memory.log
cmp ordinary.out observed.out
```

For a glibc target (2.33 or later), the separate opt-in build with both
`-DBIRD_CORE_SESSION_MEMORY -DBIRD_CORE_ALLOCATOR_MEMORY` reports target
`mallinfo2()` counters at the same stages. It does not read `/proc` and
may be used in QEMU-user as allocator accounting, not as PSS/RSS,
resident-page or device evidence. `arena_bytes`, `live_bytes`,
`mmap_bytes`, `mmap_count` and `free_bytes` are glibc allocator fields;
`mmap_bytes` includes allocator mapping overhead. Compare an ordinary
play output byte for byte against the observer before interpreting a
counter. The ordinary zero-warm `play` restriction is unchanged. Do not
time either instrumented memory build.

Check both exits, `bird-closed`, all frame digests and fixture-specific
progress. The observer accepts only ordinary play with zero warm calls.
It logs the selected **own-process** `/proc/self/smaps_rollup` counters in
KiB after metadata binding, init, load/AV/pad setup, the first nonempty
software frame and after the ceiling of ten times the initial negotiated
fps in successful `retro_run` calls. Missing counters are `NA`, not
zero; an unobserved stage and silence are explicit. Use enough calls to
reach the target for that core's fps. The observed software callback
is not necessarily a useful displayed frame; establish content progress
using the diagnostic, and keep hardware-rendered and audio-silent
coverage separate. This is nominal emulated duration, not paced time.

The records deliberately state `scope=process-context-unverified`.
Save guest kernel/architecture/page-size evidence and exact core,
observer and content hashes alongside them; confirm that the executable
runs directly inside a booted AArch64 system guest, not user-mode QEMU.
User-mode QEMU's self-proc counters can describe the host emulator with
JIT and runtime overhead and are **not ARM64 process memory**. No PFNs or
unrelated process data are read by this observer. The measurements
include the whole observer, core, shared libraries, stdio and heap/stack;
reading proc and reporting counters adds its own small footprint and
can perturb residency. Repeated matched ordinary/observed callbacks
check behavior, not zero measurement overhead. No hardware or startup
latency claim. This slice does not establish touched code pages, table
initialization, individual file activity or embedded hardware rendering;
keep those separate from aggregate PSS/RSS.

The test-only runner `tools/cloud/check-core-memory-guest.py` packages one
of four fixed original diagnostics, not arbitrary ROMs:
`--fixture prosystem` (default), `fake08`, `tic80-volatile` or
`tic80-persistent`. Supply the exact named prepared AArch64 core, matching
pinned header and target library directory, expected kernel/core hashes,
and the cross compiler. It checks each core's normal ELF dependencies
and packages only the matching target closure. `--prepare-only` compiles
and packages without booting. The actual test uses fresh ordinary and
observed processes, byte-identical full stdout, changing software
pictures, all five memory stages and the guest's architecture/page size.
For both TIC-80 controls it witnesses only the original program's first
pmem word: the volatile counter leaves it zero while the persistent
counter changes it. The original programs are silent and are not
input-response, durable file, or complete serialize/reload tests;
the memory observations do not qualify run-ahead or general continuity.

#### Direct linkage control

A shared object lets one frontend run selectable packs. To isolate the
price of that choice use the same probe and core objects for both arms.
For Gambatte at 2ba7e29 keep the A53 PIC objects from the core Makefile.
Build a second shared object with `-Wl,-z,pack-relative-relocs` added at
link only. Check BIND_NOW, RELR and GLIBC_ABI_DT_RELR before running
against the source glibc 2.41. In the matching SDK with the core source
under src, the core's libretro.h on the include path and a clean tree, run

```sh
aarch64-linux-gcc -I. -O2 -mcpu=cortex-a53 -DBIRD_DIRECT_CORE -c core-probe.c -o probe.o
aarch64-linux-g++ -o direct -Wl,-z,pack-relative-relocs probe.o $(find src -name '*.o' | sort) -lm -lpthread
aarch64-linux-objdump -d --disassemble=main direct
aarch64-linux-strip direct
```

Use `/direct direct` in place of `/core-probe /source.so` in a fresh
process for each case. The direct binary rejects library paths. Inspect
for direct branches to retro_run, retro_load_game and retro_unserialize.
Include process startup to count loader work done before main.

C/C, CPU0 480 MHz endpoints, RAM root, blank 4. All six orders twice for
metadata, once for 240 unpaced calls after restore. Medians [range] in ms.

| Gambatte | Process to exit, n=12 | 240 calls, n=6 |
| --- | --- | --- |
| Shared | 40.145 [39.953–44.145] | 588.710 [588.601–590.726] |
| Shared RELR | 40.794 [40.539–41.232] | 588.513 [588.167–591.778] |
| Direct RELR | 37.002 [36.481–37.564] | 587.517 [586.908–592.518] |

Direct branches survived linking. All nine 26,858-byte state exchanges
matched by audio and video, as did each separate reset and continuous
group. This measures a minimal consumer. Retain loadable packs pending
a paced frontend and whole-session comparison. RELR alone cut the GB
library from 4,641,208 to 3,682,816 bytes but slowed the median. At n=8
per arm ABBA BAAB twice, metadata changed 137.27 → 127.23 ms for FBNeo,
96.98 → 98.96 for MAME 2003 Plus, 41.68 → 37.75 for Stella and
52.67 → 50.29 for Genesis Plus GX. No global linker flag change.

### Cost of a frame (offline)

`frame-cost.py` counts what RetroArch does per frame outside the core. It needs no
device. Results are guest results ([the table](../../docs/FRAME_LATENCY.md#what-retroarch-itself-costs-per-frame)):
instructions and bytes, never time. On Linux:

1. Build QEMU 10 or later with `--target-list=aarch64-linux-user --enable-plugins`.
   Distribution packages often leave plugins out.
2. Build the plugin for the host and the preload for AArch64. The second needs the
   headers of libdrm, libudev and PipeWire.

   ```sh
   gcc -O2 -Wall -shared -fPIC -I"$qemu/include/qemu" $(pkg-config --cflags glib-2.0) \
       tools/a53/frame-cost.c -o "$scratch/frame-cost.so"
   aarch64-linux-gnu-gcc -O2 -shared -fPIC -I/usr/include/libdrm -I/usr/include/pipewire-0.3 \
       -I/usr/include/spa-0.2 -D_REENTRANT tools/a53/frame-unit.c -o "$scratch/frame-unit.so"
   ```
3. Build the pinned Mesa with our patch for AArch64 and `-Dtools=drm-shim`, and
   RetroArch and the core with their usual recipe, unstripped or with their debug files.
4. Run it. `$rocknix` is the pinned ROCKNIX RetroArch package, for its H700 settings
   and pad profile. Extra `key=value` words replace a frontend setting.

   ```sh
   python3 -B tools/a53/frame_roms.py "$scratch/roms"
   python3 -B tools/a53/frame-cost.py --work "$scratch/run" --top 20 \
       --retroarch "$retroarch" --core "$cores/snes9x_libretro.so" --rom "$scratch/roms/Frame.sfc" \
       --qemu "$qemu/build/qemu-aarch64" --plugin "$scratch/frame-cost.so" \
       --preload "$scratch/frame-unit.so" --preload "$mesa/lib/libpanfrost_noop_drm_shim.so" \
       --library-path "$mesa/lib:$libraries" --seed "$rocknix/sources/H700/retroarch.cfg" \
       --pad-profile "$rocknix/retroarch-joypads/gamepads/H700 Gamepad.cfg" input_max_users=1
   ```

Every instruction belongs to the nearest caller that starts a task, so a `memcpy` in
the upload counts as upload. Functions without a name count for their caller. Clock
reads appear as system calls because this QEMU setup has no vDSO.

`frame_roms.py` holds seven authored cartridges, one per console. Each scrolls,
changes colors in the middle of a frame, plays several channels, moves a sprite with
the pad and writes battery RAM. The sources and their build are in `frame-roms/`.
[check-runahead.py](../system/check-runahead.py) plays the same ones
([results](../../docs/RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames)).

### Core page residency

PT_LOAD lengths overstate some costs and miss allocations outside the
object. Build a separate `core-probe.c` with `-DBIRD_CORE_PAGES` for
supervised memory snapshots only. The normal build has no stops. Never
use a stopped process to time a workload. Use the disposable root and
unprivileged child described above. Pin every input and run a separate
uninterrupted control with the same callback digest. No deployed code
or optimizer command needs access to a running process.

The observer writes `bird-pages STAGE` to stderr and stops itself.
Use wait4 with WUNTRACED on that child only, verify SIGSTOP, record
the matching snapshot and continue it. Bound the run and reap on error.
With no game the stages are metadata and defaults (v0 registration).
For a replay they are metadata, init, loaded (including AV query) and
played (after the measured interval in the control). Retain the launch
mode and input hash. Separate write, read and reset series.

Use `plan = layout.load_pages(binary)`. For a private loader mapping
with 4 KiB pages and matching inode, file and offset, subtract the
first aligned link address from the mapped base. Supply
`layout.observed_loads(plan, read_flags)` with a callback taking the
link page and page count. Add the load bias in pages. Read that span of
[pagemap](https://docs.kernel.org/admin-guide/mm/pagemap.html) for the
stopped child. Return only each little-endian entry shifted right by
61. Never record page numbers. The file flag includes shared anonymous
memory. A present page can be shared or faulted ahead. Count completely
zero-filled pages separately from mixed data tails. Process totals include
libraries, stack and heap. Writable ELF flags precede RELRO.

Run `python3 -B tools/a53/layout.py pages CORE.so --resident rows.jsonl`.
One object per repetition carries boot, core, hash (binary SHA-256),
iteration, mode (`observe`), text (probe answer) and stages. Replays
also carry workload (input SHA-256). Each stage has stage, regions
(the observed_loads result) and process (Rss, Pss, Anonymous,
Private_Dirty and Swap in KiB from smaps_rollup). Results are median,
minimum and maximum. Keep the sample count. Reject mismatched builds,
outputs, boots, incomplete stages, overlapping load pages and timings.

### Isolated reading engines

Run `python3 -B tools/a53/tune.py reader --trace reader.jsonl` on complete
ABBA or BAAB blocks. A is the bundled port and B the source reader. On a
disposable root per trial series with matching loader, font, library search
path, power state and cache conditions, run `./luajit check-reader.lua book.txt`
in each tree. Use the probe from tools/system, a file containing hello and
a newline, a private KO_HOME and BIRD_READER_PIXELS pointing to a fresh file.
Leave BIRD_READER_INPUT unset. Require successful exit and both engine
markers. Record one JSON object per trial with app (control or src), khz
before fork, monotonic ns from fork through wait4 including the pixel write,
Linux wait4 maxrss (KiB), minflt, majflt and pixels (SHA-256 after wait).
Keep outliers. Reject a different raster even if both sides changed together.
The hash covers MuPDF. CoolReader must also lay out text. A start frequency
cannot establish a continuous clock and this probe excludes the kiosk, user
interface, book restoration and physical presentation.

#### Prepared language catalogs

C/C RAM root, CPU0 480 MHz endpoints, USB, panel blank 4. One warm-up
pair then ABBA BAAB twice per UI language. Eight fresh processes per arm,
median [range] ms. Keep reader, LuaJIT, UI strings and book identical.
Measure chroot through exit. Require actual gettext locale and translation
before timing claims. The one-page run requires the original raster and
CoolReader completion as above. These comparisons exclude the actual
window, storage, input, content fonts beyond the fixture and menu return.

| Work | Control | Candidate |
| --- | --- | --- |
| Spanish language menu, all PO → three UI languages with PO | 592.994 [589.062–666.180] | 593.104 [587.482–602.577] |
| Spanish menu, PO → prepared, same 42 items | 594.129 [588.479–602.456] | 50.613 [49.989–50.906] |
| English menu, same 42 items | 24.743 [24.468–24.882] | 24.551 [24.225–24.829] |
| Spanish gettext plus both page engines | 854.996 [849.004–860.834] | 298.511 [297.900–302.694] |
| English gettext plus both page engines | 271.920 [271.395–272.522] | 271.519 [271.158–272.201] |

Peak RSS medians through page exit were 17678 → 17408 KiB in Spanish
and 16386 → 16148 KiB in English. Spanish minor faults rose 1829 → 1864.
No major faults. Separate ABBA checks covered French, German and Arabic
and the English fallback for omitted languages. A fast fallback is not
a translated result. Two independent preparations of all 52 catalogs
matched by SHA-256. Recheck after changing translations, reader, loader,
ABI, VM or fonts. Keep the [composition rules](../system/README.md#language-resources).

Vietnamese has two menu IDs. The old vi_VN choice returned English in
both attempts, 28.440 and 30.965 ms. A hard link to the vi data restored
Ngôn ngữ, median 41.133 [41.003–42.926] ms, four attempts. The reduced
es,fr root fell back to English. C/C 480 MHz, wait4 around a fresh RAM
process through gettext and exit. Eight per arm with and without the
alias on the same full inputs. The primary vi path took 41.072
[40.787–41.271] → 41.250 [40.859–41.436] ms. English 28.367
[28.283–28.723] → 28.268 [28.192–28.522]. No clear latency change on
either working path. These observations exclude rendering and user input.

With prepared catalogs in both arms, the separate plural reset check
used the same C/C page protocol, eight per arm. Spanish 298.968
[298.088–299.731] → 298.688 [297.862–298.941] ms and English 271.840
[271.757–280.842] → 271.603 [271.180–272.195]. Same raster. Keep the
correct fallback. Neither timing shows a reliable speed difference.

PPSSPP used to copy every INI into a fresh profile. Six isolated RAM
installs per arm in all orders after warm-up. Original cp 230.511
[229.057–231.650], staged rsync 1664.744 [1662.538–1724.068], split
copy 265.014 [263.902–266.863] ms. Discard both alternatives. On a
separate matched ABBA BAAB ×2 compare original cp 230.313
[228.968–233.916] with a prepared template 209.726 [208.530–210.547].
Validate config bytes and the catalog link. These exclude the emulator.
Recheck first and repeat launch on actual media.

### RetroArch settings

`python3 -B tools/a53/tune.py settings --trace gb.jsonl` checks the private
GB setup screen. Each ABBA or BAAB block pairs a computed invocation with
its cache hit. Use one JSON line per invocation with variant old/new,
phase computed/cached, elapsed ms, minor and major child faults, before
and after lists of string CPU mask, kHz, blank state and charge. Reject
changed clocks, cores, display, incomplete blocks or mismatched output.
Keep every sample. This screen does not model concurrent multicore work.

C/C CPU0 480 MHz blank 4, copied input records, H700 defaults and the
bird-saves-v1 layout for GB/Lab.gb. Time from host-on-device invocation
of chroot through run-content.sh --retroarch and return. Both roots used
the new SDK in RAM, a zero-exit frontend and a stand-in for global sync.
The control corrected BusyBox grep context to compare working hotkeys.
Reset config, option file and cache key before each pair. Compute digest
as SHA-256 of Python json.dumps on the list of append, base and Gambatte
option line lists, then raw .opts and .governor strings as two more members.
Sort lines stably by text before the first equals. Store the append lines
for video_ctx_scaling separately as ctx in original order. For this default
only, accept an empty entry and false in either order in the control, and
one empty entry in the candidate. The pinned frontend defaults to false.
Never generalize that equivalence to custom profiles.

df7c5b4, eight pairs each. Miss 4258.043 [4241.459–4335.659] to 1793.543
[1784.264–1804.683] ms. Median minor faults 107466.5 to 43381, zero major.
Hits 143.699 [139.244–151.510] to 144.607 [137.929–150.647] ms. No hit
claim. Earlier candidate hit reached 292.871 ms and its duplicate scaling
keys changed order. Keep that counterexample. Recheck real boot-to-content
and persistence on matched immutable roots before promotion.

The ordered settings fixture compares the same runner against the
ebda3e0 generator with its two removal expressions corrected to match
the key followed by optional blanks and an equals sign. The original
prefix match discarded 35 netplay preferences, four shader preferences
and even video_shader_dir. A first digest disagreement caught this.
Check all 40 independently against the source template. The fixture uses
the legacy save path, GB/Test.gb, a retained gambatte_custom option, the
source Bash and coreutils, copied input records and zero-cost global sync
and frontend stand-ins. Reset the profile for each miss. Hash json.dumps
of the verbatim retroarch.cfg and Gambatte.opt strings, append lines
stably sorted by key, governor, opts and captured frontend argv (last
seven log lines). This reviewed digest requires a single empty scaling
entry in **both** arms. Never mix the two controls.

C/C blank 4 CPU0 480 MHz. Two ABBA BAAB repetitions, eight per arm.
Computed 1764.035 [1752.688–1771.862] → 1030.065 [1022.828–1102.951] ms.
Minor faults 41843.5 → 14830. Median peak RSS 15928 KiB in both.
Cached 151.871 [147.868–156.169] → 152.074 [148.179–157.812] ms.
An unmatched original comparison gave 149.821 → 155.414 ms hits with
different config length. Keep the longer input and check cache and
multicore costs separately on immutable roots. This experiment excludes
the real frontend, storage flush, multiplayer and physical responsiveness.

### Controller lookup

C/C closed, CPU0 480 MHz. First isolate
input_autoconfigure_scan_config_files_external with the real udev
identity, physical path and standard directory in RAM. Measure with
CLOCK_MONOTONIC and getrusage around just the call. Six ABBA BAAB
groups, 24 each. Full scoring took 172.991 [172.484–174.237] ms and
37 median minor faults. The direct check took 0.858 [0.780–1.222] ms
and 14. No major faults. All returned H700 Gamepad.cfg. Both selected
a synthetic physical override when present.

Then run the same source frontend in both arms under a private mount
namespace with copied Test.gb, Gambatte, real udev, null video, ALSA
null, RGUI, autosave and autoload. Mount the complete 517 profiles
under /tmp/joypads with a tmpfs-backed /storage/joypads upper. Use
a hidden .keep in the upper for A to force full scoring and remove
it for B. Time the chroot subprocess through --max-frames=60 and
exit. Require successful load, save, port 1, synchronous audio, no
errors and one H700 open per run. Count IN_OPEN on the merged
directory including its own open. Three warm ABBA BAAB groups, 12
per arm, 518 → 1 opens, 919.777 [902.192–946.262] → 694.242
[665.920–731.252] ms. Peak RSS medians 26068 → 26038 KiB overlap.
No major faults. The disabled and null audio driver pilots emitted
errors. Only ALSA null satisfied the audio check. This measures a
headless process lifetime. Do not add it to the lookup result or
predict KMS, physical input, battery use or concurrent startup from it.

### Compiled controller bindings

The single-profile control is ae087d9. Use the same headless workload
with both upper directories empty. Confirm the custom overlay separately
by editing through the merged mount. Writing underneath a mounted overlay
gave stale results. Discard the initial save creation before timing restores.
Check successful state load and save, ALSA null, configured port 1, no
errors, CPU0 and blank panel before accepting a row.

Run `python3 -B tools/a53/tune.py pad --trace pad.jsonl`. One object per
successful 60-frame subprocess, arm a (one profile) or b (compiled).
Record khz and end in kHz, monotonic ns, Linux wait4 cpu (user + system
ns), maxrss KiB, minflt and majflt, merged directory IN_OPEN count opens
and H700 count h700. The report checks balanced blocks, endpoint clocks
and lookup counts, retaining the longest run with CPU cost. Differences
are B minus A means within each block. Wall minus CPU includes scheduling
and measurement overhead. It cannot attribute a wait to storage.

For an independent binding check append pad-probe.c after a newline to a
disposable copy of the patched tasks/task_autodetect.c and repeat the same
frontend make step. Never put this probe in the image. Run in the same
chroot with the correct ABI library paths. Its constructor compares the
real parser with the generated data before main, resetting poisoned slots
between trials. Check 48 successful rows per ABI. The comparison covers
every key, axis, validity flag, absent labels and both names. It does not
exercise physical hotplug, downstream remaps or frame presentation.

C/C closed CPU0 480 MHz, 24 per arm, µs median [range], including first
access. AArch64 751 [716–2666] → 79 [35–138], armhf 863 [853–3396] →
69 [39–449]. Both agreed on 33 active of 96 slots. Ordinary AArch64
frontend through exit, 24 each in six ABBA BAAB blocks, 679.797
[648.643–755.577] → 678.374 [647.466–690.159] ms, 1 → 0 merged profile
opens. Median matched block difference −3.832 [−29.428 to +7.767] ms.
The 755.577 ms control used 662.185 ms CPU with zero major faults.
RSS medians 26034 → 26044 KiB overlap. Both stripped files were 16664760
bytes. Retain the simpler lookup in private builds. No demonstrated
whole-session or physical gain. Recheck on a new driver, overlay,
profile, frontend, toolchain or workload.

### Settings publication

C/C closed, CPU0 at 480 MHz, blank 4. Reset the same 4787-byte system.cfg
in RAM for each chroot + bash profile + edit through process exit. Check
bytes, status and inode. Two ABBA BAAB groups, eight each, same SDK.
Compare e259844c with 617b4293. Medians and full ranges in ms.

| Edit | Inherited | Scoped lock | Median minor faults |
| --- | --- | --- | --- |
| Delete absent netplay.mode | 72.784 [72.223–74.453] | 48.067 [46.917–48.764] | 1134.5 → 660.5 |
| Set audio.volume to 23 | 94.500 [94.093–95.811] | 87.321 [86.156–88.029] | 1623.5 → 1306 |
| Set sleep.cpugovernor to powersave | 95.063 [94.390–96.396] | 87.129 [85.875–87.838] | 1615.5 → 1303.5 |

No major faults. Eight inode replacements became zero for absent deletes.
The mktemp pilot improved misses but regressed both real sets to about
103 ms. Keep shell noclobber and scoped cleanup in this private image.
Recheck the need for persistent session edits before any more tuning.

### Bluetooth encoder control

The existing server plugins offered more codec choices than the base
SDK. bluez-probe.c drives the pinned PipeWire private codec interface
directly. Negotiate stereo at 48 and 44.1 kHz, MTU 1000. Repeat a fixed
PCM block and time 32 packet encodes including FNV-1a over payloads.
Check frame counts, total bytes including headers and payload hashes
against C/C in tools/system/apps.sh. Recheck the ABI on upgrades.

C/C closed, CPU0 480 MHz, blank 4 checked before and after each process.
A used installed plugins, B source plugins in a RAM chroot with SDK
library defaults, C the same with Cortex-A53 -O3 for FDK and LDAC only.
ABC CBA BCA ACB CAB BAC, six observations per cell, median [range] ms.

| Codec and kHz | A | B | C |
| --- | --- | --- | --- |
| AAC 48 | 124.264 [124.026–124.528] | 139.739 [139.323–140.326] | 122.048 [121.938–122.668] |
| AAC 44.1 | 132.054 [131.809–132.267] | 148.628 [148.488–148.906] | 129.685 [129.484–129.817] |
| LDAC 48 | 16.292 [15.787–16.641] | 17.703 [17.674–18.192] | 16.197 [16.114–16.263] |
| LDAC 44.1 | 16.158 [16.063–16.393] | 17.932 [17.602–17.944] | 16.052 [15.996–16.352] |
| aptX 48 | 99.939 [99.890–100.285] | 96.490 [96.442–96.831] | 96.658 [96.512–96.861] |
| aptX 44.1 | 100.177 [99.830–102.609] | 96.367 [96.322–96.396] | 96.372 [96.298–96.631] |

All 108 outputs matched their vectors. Keep C for further comparison.
LDAC overlaps A. The aptX plugin stayed at -O2 in both source arms.
The final staging path changed the LDAC bitrate helper's ELF string
table size. Its text and rodata matched. Both encoders and all three
plugins matched the trial binaries byte for byte. No congestion, radio,
audible latency, adaptive bitrate, power or sustained pacing result.

### Linked opcode tables

The Genesis Plus GX comparison
separates resource generation from instruction dispatch. Two 65536-entry
tables remained after generating localized differences. The offset trial
kept opcode order and used one local aligned read-only table per M68K
implementation. Emit each entry as a signed word relative to the table
base, retain the referenced handler symbols, add the base before calling.
Check the linked dynamic relocations and fresh-process replay. Keep the
pointer implementation in the recipe. Faster loading coincided with
a higher median during execution. Check placement and contention over
longer matched runs before attributing the difference to the extra add.

### Memory across applications

Run `python3 -B tools/a53/tune.py memory --trace "$out/mem.jsonl"` on
[bird-bench snapshots](../../DEV_WORKFLOW.md) from one boot. Compare
active and returned samples with their preceding `menu-idle` baseline.
Use separate labels for startup, accepted resume and play. Sample both
RAM sizes separately. A snapshot can miss a peak. Keep the observer,
output route, library and settle time comparable.

PSS apportions shared pages. Its anonymous, file and shmem components
round independently. USS overlaps those totals. File PSS includes data
as well as code. Do not add cache, shmem, CMA or framebuffer sizes to PSS.
Name groups include short-lived helpers and can merge processes. Check
individual mappings, scope membership and driver allocations before
attributing growth. A different idle service set invalidates a leak
comparison even on one boot.

#### Original Lynx fixture (experimental)

`frame-roms/FrameLynx.c` is an original geometry/controller and audio
diagnostic using the open cc65 Lynx drivers, also available as a silent
control. Supply the exact verified Debian cc65 2.19-2 amd64 package
locally; the builder checks package and resulting ROM SHA-256 and
writes only the new scratch file:

```sh
python3 -B tools/a53/frame-roms/build-lynx.py "$CC65_PACKAGE" /absolute/new/scratch/Frame.lnx
python3 -B tools/a53/frame-roms/build-lynx.py --silent "$CC65_PACKAGE" /absolute/new/scratch/FrameSilent.lnx
```

No automatic downloads or generated ROM in Git. The optional
`BIRD_CC65_PACKAGE` host fixture checks two independent builds of each
variant. See [ordinary measured Lynx replay](../../docs/RETROARCH_LATENCY.md#original-active-lynx-diagnostic-task-69).
