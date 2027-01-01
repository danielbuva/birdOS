# From a button to a flip

These are lab tools. Nothing in this folder runs in a managed game.
For isolated controls and trials only, set `press_trial=1` in
[`apps.sh`](../../system/apps.sh) before building the frontend. This defines
`BIRD_PACE_TRIAL` for the frame clock, the GPU fences and the PipeWire
observer. Both sides of a comparison need the same link. The instrumented
link discards unreferenced function sections to stay inside the same
read-ahead ceiling. Compare exported symbols and run the media check on it.
An ordinary build checks that the hooks and the budget lookup are absent.
Use the same hardware mode, audio route, core, game, settings and scene.
[Frame latency](../../../docs/FRAME_LATENCY.md#late-reading) describes the two
RetroArch switches. First compare a fixed short queue with late reading.
Then compare three images with the shrinking queue, alone and with late
reading. Also keep a control with the normal video thread if the core uses it.

## Replaying a workload

From the repository root, on the host, with a C11 compiler and Python 3.

```sh
./run-host-tests.sh bird-pace press-replay
cc -O2 -std=c11 kernel/rocknix/tests/check-frame-pace.c -o "$scratch/pace"
"$scratch/pace" table
"$scratch/pace" cold
"$scratch/pace" stress
```

Both tables use identical work, timer and display worker times for each
policy, with a bound supplied before each test. The first assumes a
primed stream. The second starts empty. Stress covers the 40, 48
and 64 ms rings, four offsets into the sound cycle and both panel rates.
The normal checks also exercise repeated pictures, fast forward, a menu
or state change, a second display, loss of fence times and sound starvation.

The model calls [the same controller](../../system/bird-pace.h) the frontend
uses. It overlaps CPU and GPU work, waits for the preceding flip before
submitting the next and gates runs that need more than one refresh. It
models a 48 kHz sound ring with 0.5% rate control. The steady run starts
with half the requested time in the ring. With `--cold`, use what
`pwire_open` puts in it. At 64 ms that is nothing. At 40 and 48 ms the
ring has extra room and the driver fills it halfway to the requested size.
Count short pulls from the start, even before the first write.
Both ways of shrinking reserve the peak time through GPU completion
before the previous picture's last refresh. Check sound after video
and the first ordinary picture after fast forward. The writer feeds
the ring once per run. Real cores can write in several pieces.
Bursts, a slow display worker and a late timer have separate costs.
A constant clock and the same sequence of work for all policies are
assumptions.

### Which recording

| `replay.py` input | Evidence | Limits |
| --- | --- | --- |
| `costs` | A planned wake, actual wake, handoff, GPU finish, target and flip for each measured picture | Use a continuous one-picture-per-run scene with valid fences. Keep the matching `trace` beside it. |
| `clock` | [frame-clock.c](../gaming-trial/frame-clock.c) counts one CPU thread including video for every core run | Other threads and the GPU are missing. A repeated picture cannot answer a press. Multiple callbacks need `--group-redraws` for stress only. |
| `swaps` | `gl-replay/swaps.c` process CPU between swaps | Includes other threads. Parallel CPU time may exceed elapsed time. |
| `stamps` | Increasing integer nanoseconds, JSON array, optionally gzipped | Includes waits. Stress only. |
| `intervals` | Elapsed milliseconds, JSON array, optionally gzipped | Use only when the original timestamps are missing. Stress only. |

In `costs`, `handed` includes locking the drawn buffer and asking for the
fence. A `gpu` time before `handed` can mean that the work was already
over. Use zero remaining GPU time in that case. A failed or unfinished
fence ends the trial. The display worker still needs its own allowance.

With `costs --screen` every control and test needs its own `trace`.
The recorder can finish writing a valid file even if the driver stopped
measuring partway through a game. Compare against every flip after the
first five, which can include startup. A missing time there, even just
one, rules out screening. `observe.py` reports the first such flip as
`first_untimed`. A standalone `costs` file can still replay a workload.

For any input except `costs`, supply an estimated `--gpu-us`. The tool
assumes 100 microseconds of timer error without a recorded wake and 300
microseconds for the display worker. Change these with `--wake-us` and
`--commit-us`. The worker's time is not in a GPU fence. With `clock`,
`--cpu-scale 4` quadruples the work in both the controls and test as a
stress case. This cannot turn a computer into a handheld.

```sh
python3 -B tools/a53/press/replay.py clock --gpu-us 1800 --screen --exercise \
    --control first.clock --control second.clock third.clock fourth.clock
python3 -B tools/a53/press/replay.py costs --all-phases --ring-ms 48 \
    --control a/costs --control b/costs c/costs
```

Use at least two independent controls covering the whole scene at the
slowest expected clock. Record fresh runs for validation. The model
tracks the CPU and GPU separately. When either takes more than a frame,
its remaining work carries into the next run on the same processor.
The GPU also waits for the CPU to finish submission. The peak includes
this backlog, timer error and any commit time beyond the driver's lead.
Allow the largest peak plus the largest of one observed spread, a quarter
of the peak and 1.5 ms, with a minimum total of half a 60 Hz refresh.
`--budget-us` supplies a known bound directly. Zero leaves the clock
observing. `--envelope` uses the recording's own peak and can only test
the arithmetic. It knows the future.

With clock recordings, pass `--cpu-scale 1 --cpu-scale 4 --cpu-scale 8`
together with `--screen` to set a single allowance from the slowest
controls. A failure at any of those speeds rules out that policy.
`budget_us` is the allowance tested. Only `trial_us` under the individual
policy gives a value to try. It stays zero on a loss, insufficient gain,
a grouped redraw or a screen without `--exercise`. These values apply
only to the workload and assumptions tested.

Even if the GPU has finished, at 120 Hz the previous picture needs
two refreshes. The driver waits until 0.5 ms into the second refresh
before submitting the next picture. Leave 1.5 ms for the display worker,
or its specified cost if larger. That leaves at most 6.33325 ms for a
late wake. If `worst_wake_ns` from any control or test exceeds
`wake_limit_ns`, `gate` rules out the trial. The report still includes
every replay. With `clock` input this checks the assumed `--wake-us`.
A quiet recording cannot bound the timer under other loads.

`--screen` runs 32 combinations per held-out recording and speed,
including both starts at 64 ms. Add `--exercise` for 128. It tries the
sound write before and after the video callback,
both in normal play and with these simulated events over the same trace.

- CPU work rises from one third to the full recorded cost by halfway.
  The allowance still comes from full-cost controls.
- A quarter of the way through, restore a state. Add 7 ms of work and
  discard timing across the break. For stress, reopen the stream at the
  chosen fill here and again when fast forward ends. The driver can
  also keep a running stream through those events.
- At halfway, fast forward for 12 runs. At two thirds, skip one audio
  write. At five sixths, signal a second display for the rest of the run.

Use long scenes so the controller has time to settle between events.
A short recording may never leave warmup. These events are assumptions,
even when all the costs come from a real game.

An increase in late or early pictures, refreshes held, dropped pictures, short pulls
or time without sound rejects that policy. Check the running totals at
each core run, including repeats, and once more after the last flip.
`first_picture` and `first_sound` locate the first excess in each category.
Tests and runs count from one, in input order. A later recovery cannot
erase the failure. Losing timing while delaying also fails. The tool exits
nonzero on any rejection, even if a different policy passes.
A trial also needs at least 3 ms off the median on each ordinary 60 Hz,
64 ms comparison, in each sound order tested. The simulated events can
reject a policy but do not count toward its gain. A policy that stayed at its original depth earns no
credit. Keep failures for the workload even if later runs pass. A new
scene can always exceed what has been observed.

## Reading an actual run

Build the normal frontend from [apps.sh](../../system/apps.sh). To record,
use the matching SDK and libretro headers, with `cc` below set to the
cross compiler. The kit lives outside the image.

```sh
"$cc" -O2 -fPIC -shared tools/a53/press/record.c -ldl -o "$kit/record.so"
"$cc" -O2 -fPIC -shared -DBIRD_PRESS_CAPTURE -I"$retroarch/libretro-common/include" \
    tools/a53/gaming-trial/frame-clock.c -ldl -o "$kit/button.so"
PYTHONPATH=tools/system/save-count python3 -B tools/a53/gaming-trial/opening/button.py write "$games"
```

For timing, preload `record.so` in just the trial RetroArch process.
It needs an empty private `/run/bird-lab` in memory and writes at exit.
Use isolated saves. Set the per-game overrides described in
[the queue table](../../../docs/FRAME_LATENCY.md#the-queue-that-shrinks).
For controls with costs use the corresponding trial mode without
`BIRD_PACE_BUDGET_US`. Setting it to the independently qualified budget
allows movement. Check the delay actually moved. The two fixed controls
produce empty costs. Compare play speed and output sound separately.

Only for the generated button games, open `button.so` as the core with
`/run/bird-lab/frame-core.so` linked to the real core and an empty
`frame-clock` made with [frame_clock.py](../gaming-trial/frame_clock.py).
Use an ordinary software core without run-ahead, filters or blending.
`record.so` timestamps use CLOCK_MONOTONIC. Each file ends with its count.

| Mark | What was observed |
| --- | --- |
| I, U | Button down or up in the batch the joypad driver read |
| R, C | Start of a core run and the answer to its first request for A |
| G, Z | Color at the center of the game picture, or no readable picture |
| Q, V, D | Framebuffer submitted, kernel flip and its later dispatch |
| B | Missing bytes on a sound pull, including zero for a complete pull |

Save each run in its own directory. For the solid colors, `edges` is a
JSON list of `[down, write_start_ns, write_end_ns]` or
`[down, write_start_ns, flip_ns, sequence, framebuffer, before, after]`
if the display was also sampled. The second form checks the actual
changed framebuffer against the submitted picture. Compare the same
number of pictures and presses. Capture shorter pieces before the trace
fills. A timer and a kernel flip cannot tell when the glass changed.

```sh
python3 -B tools/a53/press/observe.py three
python3 -B tools/a53/press/observe.py --control three shrink both
```

## When the game reads

Run the same test in four fresh directories, once with the default and
with `--poll 0`, `--poll 1` and `--poll 2` below. With early polling
the pad can be read before the run starts (`pad_before_run`). With late
polling the first state request inside the run does the read. Normal
polling can look the same if the core calls the poll callback just
before asking for A. Check the core's own override as well.

`extra_game_runs` counts runs after the first new answer until the game
draws the other color. `older_pictures` counts earlier flips after the
edge. The two can overlap. The measured interval ends at the flip.
`estimated_scan_ms` adds 53 blank lines and then 0, 240 or 479 visible
lines at [the panel's timing](../../../docs/AHEAD_OF_LIGHT.md#what-the-hardware-does).
For `--refreshes 2` the estimate assumes double the pixel clock.
It excludes the switch, driver time before injection and pixel response.
Do not use the estimate for an external screen.

## A game's own delay

Use [game_read.py](game_read.py) and [game-read.c](game-read.c) on the
computer to count runs in a particular scene. They use the unmodified
software core and the [row lab's frontend](../ahead/ahead-core.h).
Give them an unpacked test copy with no player data beside it, in an
isolated directory. The program and core must target the same machine.
This example uses a native compiler and the Linux loader.

```sh
cc -std=c11 -O2 -Iapps/player tools/a53/press/game-read.c -ldl -o "$kit/game-read"
python3 -B tools/a53/press/game_read.py "$kit/game-read" "$core" "$copy" \
    --before 180:start:4 --at 600 --button a --hold 1 --window 32
```

The probe uses the first choice of each legacy libretro option unless
`AHEAD_CORE_OPTIONS` supplies a list like `key=value,key=value`. A core
that only supports newer option lists may behave differently. Check that
the scene is running before interpreting an absent response.
`control_changes` counts changes to the control picture in the window.
`distinct_rows` is the largest number of different rows in one control
picture. A static image of one repeated row deserves another check.

The example presses Start for four runs starting at run 180. Count from one.
Each run of the core gets one stable pad state. Compare a released pad
with A down on run 600. Repeat both in reverse order. Start a new process
and empty save directory each time. Each pair with the same input must
agree on the pad requests and the checksum of every visible source row in
the window. The picture before the test press must match across all four.

`sample_offset` counts runs before the core first asks for that button
during the press. `extra_runs` counts further runs until the first row
differs from the control. A missing sample or no visible difference in
the window gives null. Neither is evidence of a same-run response.
The first and last rows count from zero in the game image, before any
scaling or cropping. A different image can be a change to a later scene,
even when the game did nothing immediately. Repeat at adjacent runs and
at different points in play.

These are counts. They do not locate a read of an emulated register
within the run. At one run per 60 Hz refresh each extra run would cost
about 16.67 ms before the display queue and the scan. Only a measured
flip of the responding picture can tie that estimate to the panel.

## Checking wake times against the panel

[panel-clock.c](panel-clock.c) runs with the menu still visible. It opens
the display read-only and waits for the panel's vertical blanks. It never
submits a picture. Build it with the target compiler and kernel headers.

```sh
"$cc" -std=c11 -O2 -Wall -Wextra -Werror tools/a53/press/panel-clock.c -o "$kit/panel-clock"
```

On an idle handheld with just the 60 Hz panel lit, run `panel-clock probe`
first. Check the measured period against the mode. The first interval
can be short as the driver starts reporting blanks. Six startup intervals
go to standard error before measurement. Run `panel-clock` once each with
`three`, `shrink`, `both`, `two` and `late`, then in reverse order.

Each run covers 900 refreshes. The columns are the refresh counter,
planned read, actual wake, simulated finish, target blank, actual blank
and signed delay. Times are monotonic nanoseconds. The final line gives
the mode, count, missing timing flag, stop flag and late count. Reject a
missing refresh, either flag, a late count or a finish less than 1.5 ms
before its blank. Compare column six minus column three over the last
400 rows, after warmup and the gradual change in delay.

This measures the scheduler and the refresh clock. It assumes 3 ms of
work, a 9 ms allowance and 32 ms of sound in reserve. The read and finish
are timer wakes. It cannot show when an actual game samples the button,
whether a frame reaches the display or how much sound remains.

## Exercising the binary without a panel

On Linux AArch64 in a disposable container, build `virtual.c` as
`$kit/virtual.so` with the same SDK, `-O2 -fPIC -shared -ldl` and the
pkg-config C flags for libdrm, libudev and libpipewire-0.3. Use
[mesa-stand-in.py](../../system/mesa-stand-in.py) on the corresponding
built Mesa tree to make `$kit/mesa.so`. The GPU finishes immediately.
A clock stands in for scanout. The synthetic PipeWire graph services
the pulls due when the writer enters or blocks. At 48 kHz it rounds the
driver's requested cycle down to a power of two, 512 samples at 64 ms,
256 at `--ring-ms 48` and 128 at `--ring-ms 40`. There is no competing
stream. This exposes partial requests. It cannot measure output underruns.

Use empty private tmpfs mounts on `/dev/input`, `/run/udev`,
`/run/bird-lab`, `/run/bird` and `/storage`. No physical devices are
needed. `lib` holds the loader and the target libraries. Additional
library paths go in `--extra-libs`. This is an example with an assumed
work allowance, for checking the switches only.

```sh
python3 -B tools/a53/press/virtual.py --kit "$kit" --lib "$lib" --exe "$retroarch_exe" \
    --core "$core" --game "$games/ZZTEST-button.gb" --out "$results" \
    --budget-us 9000 two three late shrink both tv fence
```

`tv` substitutes an HDMI connector. `fence` removes GPU finish times.
Both must leave the long queue in place. Each run uses its own config,
saves and log. Inspect timing loss in the log as well as in the report.
Scheduling jitter on the host can cause real misses in this test.

## PSP

[psp-present.patch](psp-present.patch) belongs only to the lab. The
normal build contains neither the switch nor the observer.
In normal play the emulation thread can finish a drawing job, wait for
the speed limiter and only then ask the render thread to swap. With
`BIRD_PSP_EARLY_PRESENT=1` it queues that same swap behind the drawing job
before waiting for the same absolute deadline. This applies only to
threaded OpenGL in a running game with a deferred wait, after startup.
A resize, fast forward or an alternate speed keeps the old order.
The swap interval, frames in flight, frame skipping and the PSP clock
stay as configured. Without a wait there is nothing to overlap.

### Which picture

`swaps.py` reads [kgame.py](../gaming-trial/kgame.py) JSON lines with
a [probe3.c](../gaming-trial/probe3.c) trace. It counts presentations
after each injected tap and before the first swap after SDL reports it.
A presentation sequence counts refreshes even when the same image stays
on screen. Interpolation between the two surrounding times estimates the
tap's phase. The trace alone cannot identify the responding picture.
Never add a second compositor delay to the reported total.

To identify the response, make a disposable copy of the provider's patched
source tree and object files. Set `lab` to this directory. Use the
provider SDK and LLVM with MIPS support. The following commands assume a
configured Ninja tree in `build`. Keep this binary separate from the image.

```sh
git apply "$lab/psp-present.patch"
git apply "$lab/psp-probe.patch"
cp "$lab/psp-observer.h" SDL/
ninja -C build -j3 PPSSPPSDL
python3 -B "$lab/../../cloud/check-psp-dialog.py" --button-disc "$games/ZZPRESS-button.iso"
```

Use an isolated empty home, application settings and saves, plus an empty
private `/run/bird-lab` in memory. For the generated disc only, set
`BIRD_LAB_PAIRS=24` in the instrumented process and pass the disc by that
name. The lab injects alternating Z key events into SDL, then quits.
It begins measuring at the SDL queue. Hardware polling adds time before
that point. The game reads the PSP controls once per vertical blank.
To test about 30 pictures a second, use a fresh directory with the same
disc name and add `--half-rate` after the output path. The game then
waits two blanks between reads. In both cases it requests one of two
alternating framebuffers after each read, green with a face button
down and purple otherwise. A read can still see the old button state.
Each response must reach the expected buffer, render task and swap before
the next edge. A different game can draw and sample in a different order.

| Mark | Event |
| --- | --- |
| I, C | SDL injection and the mapped face buttons |
| K, G | PSP controller sample and the buttons returned to the game |
| F, L | Game requests a buffer and the emulator selects the display buffer |
| B | Emulated vertical blank and its nominal duration in ns |
| E, W, H | End of drawing, choice of order, completion of both calls |
| P, T | Enqueue and dequeue a present task for a particular frame slot |
| S, V | Swap starts and returns on the render thread |

### Presentation and speed

To reach the compositor, build `feedback.so` separately. Use
`wayland-scanner` on the build host and set `xml` to the SDK's
`wayland-protocols/stable/presentation-time/presentation-time.xml`.

```sh
wayland-scanner client-header "$xml" presentation-time-client-protocol.h
wayland-scanner private-code "$xml" presentation-time.c
"$cc" -std=gnu11 -O2 -fPIC -shared -I. "$lab/feedback.c" presentation-time.c \
    -lwayland-client -o feedback.so
```

Preload it only in the observed Wayland client. Each swap requests
feedback for the SDL window on its own event queue. A different clock,
lost feedback inside the recording or a discarded response invalidates
the measurement. The last few commits can be pending at quit. The
compositor's presentation time still excludes the scan to the row and
the panel's response. Without this library the last timestamp is the
start of the swap.

A headless kiosk can return presentation timestamps with every refresh
counter and flag set to zero. Use `--headless` only for that case. It
counts older buffers that the compositor presented, with no estimate of
physical refreshes. The panel check rejects these reports. Headless
timers can run slower than the emulated display.

Copy `psp` and, when present, `presented` from `/run/bird-lab` into a fresh
directory for each run. Compare the same settings with the switch unset
and set. Run the speed test without injected keys in a repeatable scene.

```sh
python3 -B tools/a53/press/psp.py --panel control early
python3 -B tools/a53/press/psp.py --skip 60 --span 1800 --control stock1 early1
python3 -B tools/a53/press/psp.py --skip 60 --span 1800 --control stock2 early2
```

`--skip` and `--span` affect speed only. Compare the same count of emulated
vertical blank intervals and check that the nominal durations match.
Speed is emulated duration divided by elapsed time. `trend_percent`
also estimates speed from a straight line fitted to all the blank times.
This makes a late wake at the very end easier to spot. Check both
measures and inspect long intervals too. With `--control` each comparison
must use the same number of emulated intervals, nominal time and render
slots. Require at least one early presentation within the speed window.
A longer elapsed time, lower fitted speed, skipped swap or discarded
presentation fails the pair. Even a noisy failure blocks a recommendation.
Repeat with the order reversed and keep both results. A faster swap cannot
excuse slower play. Check demanding scenes at full speed on the handheld. An offscreen
run can show the order of the calls, but cannot establish how much time
the display or GPU takes.
