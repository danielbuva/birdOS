# Frame latency

From a button press to light on the panel, on each of the three ways a
picture reaches the screen: what each step costs, what changed, and what is
left. Started 2026-12-22. Labels as in [GAMING_STACK](GAMING_STACK.md):
**source** was read, **measured** has a device number behind it,
**model** is arithmetic on a model panel and **unknown** needs a unit.

[PRESS_PATH](PRESS_PATH.md) covers the whole path including sound.

## What runs in a game

The normal frontend keeps its fixed queue per core, waits for the preceding
flip before taking a new buffer, and paces repeated pictures and double-rate
modes. A missing buffer or failed display submission leaves the game able
to save. The failed submission gives its buffer back exactly once.
Automatic late reading and queue experiments are confined to the
[matched timing build](../tools/a53/press/README.md). A shorter queue that
wins a steady-input test can still lose pictures or starve sound in a burst.
Treat the trial results below as measurements of their named configurations.
They do not select a new default.

The panel runs 60.0006 Hz: one refresh is 16.67 ms (813 x 533 at 26 MHz).
Scanout of a refresh takes that long too, so the last line lights up to
16.7 ms after the first. That part is the same on every path below and only
a faster mode ([120 Hz or a matched rate](DISPLAY_REFRESH_PROPOSAL.md))
shortens it.

## Shared front: contact to the reader

| Step | Cost | State |
| --- | --- | --- |
| Contact to interrupt | 0.03 to 0.06 ms (estimate) | Keep, it rejects noise |
| Pad driver, press | 0.30 ms guest median, was 7.88 | Installed since 2026-12-21 ([input latency](INPUT_LATENCY.md)) |
| Sticks | 3.15 ms guest median | Installed. [Half of that while held](INPUT_LATENCY.md#sticks) waits |
| Reader wakes | One wakeup; a game that reads once a frame waits 0 to 16.7 ms for its next read | [Late reading](#late-reading) is the lever |

## Menu: launcher straight to the framebuffer

Injected press to pixels written: 3.2 ms median, 3.4 ms p95 at rest (measured
on C, n=40), plus scanout. No compositor, no frame loop. Nothing here is
worth trimming before the game paths.

## RetroArch on direct KMS

| Setting | Press to the next queued flip, median | State |
| --- | --- | --- |
| Inherited: video thread, three images | 39 to 41 ms (measured on B) | Most cores |
| Unthreaded only | 41.6 to 43.3 ms on GB and SNES (measured on B) | No gain, as [the source audit](RETROARCH_LATENCY.md) expected |
| Unthreaded, two images | 24 to 26 ms (measured on B) | In source for Gambatte, Snes9x, Genesis Plus GX, Nestopia, Beetle PCE Fast, Gearsystem ([decision](GAMING_STACK.md#retroarch-frame-queue-on-b)) |
| And RetroArch's automatic frame delay, capped at 1 ms | 1 to 2 ms more, inside the spread (measured on B) | Replaced by late reading |
| And [late reading](#late-reading) | About 10 ms less on a light core (model) | In source, off until check B6 |

The two-image saving came from the image count, not from dropping the thread:
unthreaded with three images was no faster.

mGBA, PCSX-ReARMed and PicoDrive kept the old queue after losing frames;
the other cores are not measured yet. The slow Dreamcast and N64 pictures
belong to the gaming thread, and GBA's 59.7275 Hz launch to another thread.

### Where the remaining 25 ms goes (model, matches B)

With two images RetroArch queues a flip and waits for it. The loop then reads
the pad at once, runs the core and queues the next flip, which shows at the
next refresh. So a press waits for the next read (0 to 16.7 ms) and then one
whole refresh: 16.7 to 33.4 ms plus the core's few ms. B measured 17.4 to 32.8
ms, median 26.5, on GB. A Game Boy frame costs about 2.5 ms even at 480 MHz,
so about 13 ms of that refresh is idle time between reading the pad and the
flip.

### Late reading

The panel trial is **off**. The game normally starts as soon as the last flip
allows. A light game then spends much of the refresh waiting with an old
answer. With two images, late reading spends that time before the game reads
the pad. [The same clock](../tools/system/bird-pace.h) handles a spare
image and late reading. [The RetroArch patch](../tools/system/bird-pace.patch)
uses it in the run loop, the KMS driver and the PipeWire driver.

The clock starts with the kernel time of the last flip. It knows how many
refreshes each picture must stay on screen and whether a flip is pending.
The start of the next run is at most one frame minus the work allowance
and 1.5 ms for the display worker after the preceding flip. That can be
before the flip with a spare image. The wait ends at an absolute time.

The allowance comes from two places.

- Set `BIRD_PACE_BUDGET_US` in the trial process to a peak in microseconds
  from **separate control runs** of that workload. Include timer error, drawing,
  GPU work and any excess over the allowance for the display worker. Use the
  slowest clock and busiest scene the game can reach. Without a bound, or
  with an invalid one, the loop only observes at its original depth.
- After the initial fill, keep the largest time seen from the intended wake
  to the later of CPU handoff and GPU completion. A DMA fence gives the
  latter. A slow frame can increase the allowance for the rest of the mode.
  The loop cannot forget a spike just before it happens again.

Take the fence as soon as the buffer is drawn. Waiting for the preceding
flip first can let the GPU finish and the buffer forget its completion
time. Keep the two buffers and their fences separate until that flip
arrives. If the work has already finished at the request, charge through
the request itself. Outside the trial, acquire the buffer after the wait
as usual.

The loop waits for 120 measured pictures before moving the read later.
It moves later by at most 80 microseconds per picture, within sound's rate
correction. If getting rid of the spare would save less than 3 ms, keep
it. Try a positive delay only if the work allowance leaves at least 3 ms.
The limits below can shorten it further.
The writer takes a snapshot of the ring without locking the graph. Leave
enough sound for the next pull and the work about to start. Shorten the wait
immediately when the reserve falls. With a short queue there may be no
wait left to cancel. If the remaining sound covers less than half a frame
and could run out during the work, give the writer its spare frame back.
On a missing or restarting stream,
give up the wait. Even a partly empty pull is counted if the writer has
already filled the ring again.

A late flip or short pull while delaying ends the trial in this mode.
The first unexpected miss still counts against it. No clock can predict
an unannounced stall. If the control cannot bound it, keep today's queue.
Losing GPU time or the panel clock also prevents further delay. Use only
unthreaded KMS on a single internal panel without a TV driver, within 1%
of the game's rate or twice that rate. A save or load, the menu, pause,
rewind and a change of pace discard the timing in progress. A repeat still
owes the preceding picture all its refreshes.

### The queue that shrinks

With three images available the game can start up to a refresh early.
The trial takes the part of that head start it can spare and spends it
waiting before the next input read. The wait stays outside the video
callback. A core that sends sound after video can still return from
the callback at the original time.

Two failures limit how far the read can move.

- After a state reload the 64 ms sound stream can start empty. A later
  write may cost one extra short pull even if less sound is missing in
  total. Check the count and the missing duration after each run.
- Fast forward can start while the GPU is still drawing the last normal
  picture. A burst of work behind that picture can cost a refresh when
  ordinary play resumes. Finishing the CPU work alone is insufficient.

Reserve the largest measured time from the planned read through both
CPU and GPU completion, plus 0.5 ms, before the preceding picture's
last refresh. The control allowance still applies to the target flip.
At 60 Hz this leaves part of the head start in place even with both
settings on. For a game with two images, late reading can still start
after the flip.

At double rate the preceding picture stays for a second refresh.
Shrinking alone stops at the first. With both settings the read can
move later if the work still fits before the second. When crossing
zero with a flip pending, wait for the flip even at zero delay.
Otherwise one read could come a frame early.

| Trial on unthreaded KMS | `video_max_swapchain_images` | `video_frame_delay_auto` |
| --- | --- | --- |
| Fixed short control | 2 | false |
| Fixed long control | 3 | false |
| Late reading | 2 | true |
| Shrinking queue | 4 | false |
| Both together | 4 | true |

Four asks for a spare, at most three images in use. `video_frame_delay`
caps a positive delay in milliseconds below 20 or as a percentage of the
frame from 20. Zero leaves it uncapped. Managed sessions still select
their original two or three images and write automatic delay off.
For games normally using the video thread, compare against that setting
as well. Losing speed on the single thread rules the change out.

[The replay](../tools/a53/press/README.md) models 36,000 runs per row,
one press every 7.3 ms, a 60 Hz panel and a 64 ms sound ring starting
empty. Run `check-frame-pace.c` with `cold` to reproduce it. Values are
median and p99 milliseconds from a press to the flip. Both ways of
shrinking give the same values here.

| Work | Two | Two and late | Three | Shrink, with or without late reading |
| --- | --- | --- | --- | --- |
| Light | 24.9 / 33.1 | 15.3 / 23.5 | 41.6 / 49.8 | 30.8 / 39.0 |
| Middle | 24.9 / 33.1 | 21.3 / 29.4 | 41.6 / 49.8 | 36.6 / 44.7 |
| Slowdown over ten minutes | 24.9 / 33.1 | 24.9 / 33.1 | 41.6 / 49.8 | 34.8 / 45.7 |
| Fills a frame | 26.0 / 49.0 | 26.0 / 49.0 | 41.6 / 49.8 | 41.6 / 49.8 |
| A 20 ms run every 5 s | 25.0 / 33.2 | 25.0 / 33.2 | 41.6 / 49.8 | 41.6 / 49.8 |
| Pairs of slow frames | 25.2 / 48.7 | 25.2 / 48.7 | 41.6 / 49.7 | 41.6 / 49.7 |
| A 60 ms stall every 40 s | 24.9 / 33.1 | 24.9 / 33.1 | 41.6 / 49.8 | 41.6 / 49.8 |

In the light test the median saving with a spare is 10.8 ms. In the
middle test it is 5.0 ms. On the 20 ms runs, all three policies with
a spare have no late picture and one short pull including startup.
Two images give 120 late pictures and 238 short pulls. The tests count
extra refreshes, early pictures, drops and the duration of lost sound
too. An unexpected stall can still lose the first picture. The clock
then keeps the full queue and the trial fails.

At 120 Hz the light test gives 32.7 ms with three images, 25.0 ms for
shrinking and 22.5 ms with both settings. No short pulls in these three.
The `table` command starts with the ring half full for comparison. At
60 Hz that gives 41.6, 32.4 and 32.4 ms respectively. The different
initial fill can change the peak when a write waits for room.

For a new trial use the [recording and comparison tools](../tools/a53/press/README.md).
Reject any increase in late pictures, repeated refreshes or sound gaps,
including in the busy part of the run. Check the sound at the output too.

### Trial on a unit (check B6)

The procedure and results below describe the earlier controller. The old
commands alone leave the new controller observing, since they do not supply
a time allowance. The older acceptance rule allowed an extra late picture.

[late.py](../tools/a53/gaming-trial/late.py) runs it with B19, and what the short queue does to GBA and PlayStation,
from memory, with build 17 or newer. It writes a game's own override file inside `shadow.sh`'s copy, so the card stays as it is.
One launch takes about 95 s: 26 s to settle, 40 presses, 40 s of play with the card's sound counter, then 0.7 s of eight busy processes.

```sh
bash shadow.sh on; bash lab.sh on; echo probe2.so >mode
bash quiet.sh python3 -B late.py late   >>late.jsonl    # GB, SNES, FC, MD, PCE, GG: off late late off, about 40 minutes
bash quiet.sh python3 -B late.py hidden >>late.jsonl    # FC, SNES: off hidden both both hidden off, 20 minutes
bash quiet.sh python3 -B late.py queue  >>late.jsonl    # GBA, PS: off short shortlate shortlate short off, 20 minutes
bash quiet.sh python3 -B late.py sound  >>late.jsonl    # GB, SNES at 48 ms of sound: off sound sound off, 13 minutes
bash quiet.sh python3 -B late.py shrink >>late.jsonl    # GBA, PS: off shrink shrinklate shrinklate shrink off, 20 minutes
bash lab.sh off; bash shadow.sh off
python3 -B latesum.py late.jsonl                        # on the host: a row for each launch, then PASS or FAIL
```

- **`shrink` needs a RetroArch built from `main` after 2026-12-24.** An older one takes 4 for three images and says so by a gain of nothing.
- 1416 MHz, muted, USB power. Each game needs one saved position in play (`pace2.py GAME 1 prep` makes one), at a place where START pauses
  and the paused picture stands still. `touch stop` ends it after the launch under way.
- `GAME=off,late,late,off` in place of a block's name runs one game.
- **Passes** if the median is at least 3 ms sooner (8 ms to a changed picture for the hidden frame), the slowest tenth no slower, p99 between flips
  no longer than a refresh, at most one more late flip, at most one more in the burst, and no new sound gap or dry card. `sound` has only the last
  two to pass: how much sooner it is heard is [press-sound.c's](AUDIO_SESSION.md#measuring-it-on-a-unit) to say.
- `no GPU time` means Panfrost gave no fence and the delay stayed off: that is a bug. A lead that ends at 4000 us says the commit is slower than assumed.
- A core that passes goes into `bird-session.h` beside the short queue. Then ten minutes in a heavy scene of each, and the owner plays.

**First run, on C, build 17, 2026-12-24 (measured by the gaming thread, two starts each way, 40 presses a start):** sooner, but less than
the model says, and not free. No core is switched on.

| Core | Press to picture, two starts as installed | With late reading | Sooner | By the marks |
| --- | --- | --- | ---: | --- |
| Gambatte | 24.8, 23.6 | 20.0, 21.5 | 4.1 | Pass |
| Gearsystem | 23.9, 26.5 | 21.5, 21.2 | 3.3 | Pass |
| Beetle PCE Fast | 25.7, 25.0 | 20.7, 20.3 | 5.1 | Late pictures, sound count |
| Nestopia | 23.8, 24.5 | 20.3, 21.7 | 3.4 | Late pictures, sound count |
| Genesis Plus GX | 23.9, 24.8 | 21.7, 21.7 | 2.9 | Too little |
| Snes9x | 24.9, 25.3 | 24.1, 22.4 | 2.1 | Too little, late pictures, sound count |

Read again from the traces, two things in the trial itself were wrong:

- **The late pictures were the busy burst, not play.** Seven of the eight fall at 40.0 s, on the first picture of the eight busy processes: the
  game had to share its core and handed over after 17.3 to 21.3 ms. They were counted as play. In play it is one picture in about 28,000 (Snes9x,
  handed over after 14.0 ms and still shown a refresh late). The six marks above still have the old count.
  The burst says something true all the same: there is less room when birdOS works beside a game, such as when a save is written.
- **The presses probably came too early.** They began 6 s into the game, and the slow pictures of a start are remembered for 17 s. Later, in play,
  the wait was as long as planned: Gambatte handed over 13.9 ms after a flip instead of 1.9, the others 13.4 to 14.0 instead of 3.3 to 10.2.
  So a settled game should gain more than the table says. The script now lets a game settle for 26 s.

**The short queue on C, the same day** (build 17, two starts each way, 40 presses a start). Press to picture:

| Game | Three images, as installed | Two images | Two and late reading |
| --- | --- | --- | --- |
| V-Rally 3 (GBA) | 40.2, 42.8 | 26.8, 24.7 | 24.0, 23.5 |
| Vagrant Story (PlayStation) | 38.0, 40.4 | 26.4, 26.1 | 25.8, 25.4 |

13 to 16 ms sooner, with no late picture in play in any of the 12 starts. In the busy burst V-Rally 3 lost 4 or 5 pictures with two images and
none with three. Its slowest frame takes 16.7 ms, so it has no room to spare. The [shrinking queue](#the-queue-that-shrinks)
would keep the full spare after seeing such a cost. This fixed-queue trial did not test it. Late reading found no room in either game.

### Heavier games with the fixed short queue

On C, build 17, two starts each way, 40 s of play, about 2005 pictures:

| Game | Sooner | Late pictures, two images / three | Slowest 1 % | Late in the busy burst |
| --- | ---: | --- | --- | --- |
| Tobal 2 (PlayStation) | 17.5 ms | 0, 2 / 0, 0 | 16.7 / 16.7 ms | 4, 6 / 0, 0 |
| Soul Blade (PlayStation) | 15.9 ms | 0, 0 / 0, 0 | 16.7 / 16.7 ms | 2, 6 / 0, 0 |
| A heavy GBA game | 16.2 ms | 0, 0 / 0, 0 | 16.7 / 16.7 ms | 1, 0 / 0, 0 |
| Gran Turismo 2, in a race | 4.5 ms | **396, 395** / 0, 2 | 33.3 / 21.6 ms | 11, 10 / 1, 2 |

A whole picture sooner in the first three. **Gran Turismo 2's late pictures are no fault of the queue.** The disc is a European
one, 50 pictures a second on a 60 Hz panel, so every fifth has to stay for two refreshes: 400 of 2000. That the three
images as installed show none is a fault of the probe, which wrote down when the program noticed a flip, not when it happened. A
program with a spare picture notices it one picture later.

Two more things that the numbers so far may hide, and what the trial does about them since 2026-12-24, 16:20 UTC:

- The probe now also writes the kernel's own time of each flip, and `latesum.py` counts how many refreshes each picture stayed. Late means
  one refresh more than the game's own pace needs.
- As installed, a thread of its own shows the pictures. The first one queued after a press can then still be the one before it, which makes
  "as installed" look up to a picture faster than it is. `late.py` now looks at the panel's buffer in every start, row by row, and
  "change", from the press to the first other picture in the rows that stand still while the game is paused, compares the ways fairly.

Gran Turismo 2 again with the kernel's flip times (C, two starts each, 40 presses a start), still by the first queued picture: as installed 20.8 and 21.3 ms,
two images 29.0 and 28.8, the queue that shrinks 41.7 and 41.7, before it had time to shrink. Each start showed about 1,615 pictures for one refresh and 393
for two, none late. The last two ways both draw in the game's own thread, so between them it is fair: the third image costs this game 12.7 ms. How much of the 20.8 is
the picture before is what "change" has to answer.

Nothing is switched on for these cores until that is measured again.

`latesum.py` now prints for each launch how long after a flip the next picture was handed over, and for every late picture when it was and
whether the game or the kernel was slow. `late6` is late reading that never waits more than 6 ms.

RetroArch's own automatic
delay, which ours replaces, took Kirby from 23.7 to 13.5 ms press to picture on
B, but gave 4 and 4 late pictures around the 0.7 s burst against 0 and 0. That is
the gain to expect and the fault ours has to avoid.

### Twice the rate: each picture shown for two refreshes

At 120 Hz a 60 fps game shows every picture twice, with no black frames. The
press-to-flip time stays what it is at 60 Hz, with or without late reading
(model). What it gains is scanout: 8.3 ms instead of 16.7, so the middle of the
screen lights 4 ms sooner and the last line 8 ms, and a picture that is late is
late by 8.3 ms.

`video_swap_interval = "0"` in the same override file asks for it, off by
default. [bird-refresh.patch](../tools/system/bird-refresh.patch) then takes a
mode at twice the game's rate if the panel lists one
([how it chooses](DISPLAY_REFRESH_PROPOSAL.md#twice-the-rate-120-hz-panel-only)),
and the KMS context, which used to ignore the swap interval, holds each flip
back until its refresh. Without such a mode the game runs at 60 Hz as always. In
the guest every flip came exactly two refreshes after the last. If B shows that
it costs battery it becomes a configurator option, since that is a trade an
owner should choose.

### What RetroArch itself costs per frame

**Guest (qemu-user), 2026-12-22, tasks 59 and brief 17.** Instruction and byte
counts for one frame of an authored game that scrolls, changes colors and plays
sound. They hold on any host, but say nothing about time, cache misses or the
kernel. [frame-cost](../tools/a53/README.md#cost-of-a-frame-offline) prints them.
The frontend is the pinned source with our patches up to bird-exact, built with
Ubuntu's GCC 14.2 and not the birdOS toolchain, on Mesa 24.0.9's real panfrost
driver with a GPU that does nothing. Two images, no video thread, 48 kHz. mGBA ran
with the video thread and three images, as shipped. The built-in pad is connected
and nothing is pressed.

| Instructions per frame | Gambatte | Nestopia | Snes9x | Genesis Plus GX | Beetle PCE Fast | Gearsystem | mGBA |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sound conversion | 73,800 | 85,800 | 73,100 | 82,800 | 82,500 | 82,800 | 104,200 |
| Hotkeys, menu and loop | 50,000 | 50,000 | 50,000 | 50,000 | 50,000 | 50,000 | 84,100 |
| Reading the pad | 23,800 | 27,400 | 28,200 | 32,600 | 41,400 | 28,200 | 39,800 |
| Picture upload | 11,900 | 32,400 | 22,000 | 25,600 | 23,300 | 15,700 | 16,700 |
| Drawing and flip | 25,600 | 25,600 | 25,600 | 25,600 | 25,600 | 25,600 | 25,600 |
| Rest of the video driver | 4,100 | 4,100 | 4,100 | 4,100 | 4,100 | 4,100 | 20,600 |
| **Frontend before** | **189,600** | **225,800** | **203,600** | **221,300** | **227,300** | **206,800** | **291,500** |
| Hotkeys, menu and loop, now | 4,100 | 4,100 | 4,100 | 4,100 | 4,100 | 4,100 | 4,200 |
| Reading the pad, now | 7,500 | 7,400 | 7,700 | 7,900 | 8,200 | 7,700 | 9,600 |
| **Frontend now** | **127,500** | **159,900** | **137,200** | **150,600** | **148,100** | **140,300** | **181,200** |
| Less | 33% | 29% | 33% | 32% | 35% | 32% | 38% |
| Core | 2,049,000 | 5,231,000 | 6,339,000 | 3,250,000 | 2,407,000 | 9,084,000 | 10,800,000 |
| Picture bytes copied | 48 KB | 230 KB | 118 KB | 147 KB | 127 KB | 98 KB | 169 KB |

The first version of this table was too low for hotkeys and the pad: the lab's
pad was refused by RetroArch, so it measured a handheld without buttons. Gambatte's
core was 1,555,000 then, for a reason nobody looked for.

**Analysis, task 91:** the published Gambatte rows are not a matched
regression pair. Between `31234fd` and `6d332ab`, the Gambatte archive lock,
its source-option generation and build flags, and the authored Game Boy
source and embedded fixture generator are unchanged in the repository.
The QEMU frame-cost script and plugin are byte-identical; their defaults
are 120 skipped and 120 measured frames. These are repository facts, not
proof of the actual binary, settings or frame range used by either run.
The recorded frontend differs (patches through bird-pipewire versus
bird-exact), and the latter measurement repaired the lab pad's refusal
by reporting a device number (`frame-unit.c`). The two summaries name
the same substitute GCC 14.2, Mesa 24.0.9, 48 kHz and two-image unthreaded
path, but contain no matched core/ROM digest, final effective settings,
per-frame raw counts or callback digest. The core increase of 494,000
(about 31.8%) instructions per frame is unexplained; neither the pad
correction nor the frontend patches alone establish its cause.

To reconcile, use one identical core and one authored ROM with recorded
SHA-256s, one compiler/flags/library set, a fresh disposable profile and
identical frame windows. Compare old/new frontend with the old/new pad
shim as separate factors, keeping the configured input and run-ahead
settings explicit. Repeat each arm, retain raw frame counts and symbol
attribution, record the actual accepted pad state and independently
check same video/audio/RAM evolution with the existing core observer.
If content or frame evolution differs, do not attribute the difference
to instruction efficiency. If necessary vary core binaries or flags
separately after reproducing both measurements; current main also has
a later Gambatte state-continuity patch (`ae751bc`) that was not part
of these rows. These are translated guest instruction counts, not
physical timing. No new run in this analysis.

**Verified core-only matched slice, task 91 (2026-12-22).** This
does not reproduce the older full-front-end rows above. Exact locked
current Gambatte and Genesis Plus GX source preparations at `d42ef12`;
independent pre-continuity roots differed from them only in the
25 and 13 respective continuity patch files. The earlier Gambatte
refused-state handling and generated options stayed identical.
Debian AArch64 GCC14.2, same rootless flags/headers, dynamic source-built
QEMU-user10.0.13 and [single-frame ordinary dispatch observer](CORE_COMPILER_FLAGS.md#matched-normal-core-dispatch-not-full-frontend-timing-task-41).
Current ELF digests match the baseline outputs in that PGO section;
old Gambatte SHA-256 `0e831eec8e8f6f876a3507d760c4dd710b6fea618e1f3f8b1256e95e1b3c7757`,
old Genesis `02d50a70f1bd5c6e1e12fb521f4c826b13c0751276d89d2296cfa253c5588bce`.

Each arm ran the same original held-out program normally for 120 warm
and 240 observed calls, identical pulse schedule, no save/read in the
ordinary comparison. Only count the single calls at indices 120/135
where the complete ordinary reference matched. The Color program did
**not** match: picture 240/240, audio and all rows 190/240, so no matched
dispatch comparison is accepted for that scene. The other three
ordinary rows match in every picture, sound and observed callback field
for all 240 calls. The actual marked counts include core and callback
digest work, not a frontend or hardware instruction retirement count.

| Core diagnostic / frame index | Pre-continuity | Current | Delta |
| --- | ---: | ---: | ---: |
| Gambatte Pair 120 | 1,582,337 | 1,582,333 | -4 |
| Gambatte Pair 135 | 1,581,936 | 1,581,932 | -4 |
| Genesis SMS 120 | 2,809,918 | 2,809,918 | 0 |
| Genesis SMS 135 | 2,811,157 | 2,811,157 | 0 |
| Genesis GG 120 | 1,439,403 | 1,439,403 | 0 |
| Genesis GG 135 | 1,439,958 | 1,439,958 | 0 |

Source attribution: the Gambatte continuity patch does change some
ordinary work, including `libretro.cpp`'s frame-balance arithmetic,
the 15-bit noise LFSR catch-up correction in `channel4.cpp` and
preserving the pending LYC interrupt when rebasing the cycle counter
in `video.cpp`. Other changes record/restore state and initialization.
Those correctness changes can change audio even without saving; the
Color mismatch is not an efficiency comparison or a reason to revert
them. Genesis's normal core-frame body is unchanged: its patch changes
state/audio-buffer bookkeeping and layout/init/shutdown; ordinary
matched counts do not show a per-frame cost in these two diagnostics.
This does not attribute effects in other games, nor explain the prior
1.555M→2.049M unmatched full-frontend numbers. Keep all correctness
changes. Matched full frontend, remaining cores and broader ordinary
scenes still open; no production or hardware change.

**Further matched slice:** exact independently prepared Gearsystem/PCE
Fast roots differ by just the nine files of their respective state
patches. The rebuilt current ELF hashes match the earlier builds in
[the core continuity evidence](RETROARCH_LATENCY.md#task-90-multiple-ordinary-inputstarting-scene-controls-qemu-user).
Pre-continuity Gearsystem SHA-256
`62b7e72798413558149b5d6be970e07548a1154e4a797bba925c40d90a572fab`;
pre-continuity PCE Fast
`6071338626c536d66d5c9546f1633516c9c5c423fbd073b540ff43adf40d700c`.
Same rootless compiler, original Sega SMS/GG and PCE diagnostics,
ordinary play 120 warm + 240 observed calls. All three current versus
old ordinary picture/audio/full-row comparisons are 240/240.

| Core diagnostic / frame index | Pre-continuity | Current | Delta |
| --- | ---: | ---: | ---: |
| PCE 120 | 3,057,155 | 3,057,155 | 0 |
| PCE 135 | 3,050,351 | 3,050,351 | 0 |
| Gearsystem SMS/GG | not accepted | not accepted | — |

The first Gearsystem marked SMS run returned an invalid dispatch
report; the counter refused it. The cause (single-vCPU/interval/count
requirement) is not isolated. No retry around the marked scope, no
raised limit or partial count. GG's independently completed ordinary
output comparison remains valid, but no dispatch number inferred.
Gearsystem's patch adds state-size counting and audio/PSG/filter-tail
restore methods; PCE adds PSG/CD/ADPCM/blip-tail continuity and keeps
the state-layout allocation after a size query. Neither patch changes
the ordinary frame execution bodies. The exact paired PCE counts
therefore add a useful normal-work control, distinct from a measured
save/query cost or any device timing. Snes9x/Yabasanshiro and full
frontend comparison remain unmeasured.

**Snes9x selected build and Saturn scope.** The current Snes9x recipe
selects a ROM-load patch, not a state-continuity patch; ordinary frame
bodies are not changed by that selected patch. A fresh verified
current-source rootless AArch64 GCC14.2 link needed the target zlib
headers/library (Debian signed ARM64 1.3.1), which were absent in the
first build attempt. The actual selected build then linked, SHA-256
`a8e84c5a9e3383fd3a36d6ca3d61dad14efe0fb47af903376052c4064b189ed1`.
Original `Frame.sfc`, SHA-256
`24a01d0fc5a461f703e51e8aa28a408dacdcb6b8c6c2a4c9537856e2dae2cd3f`,
120 warm/240 normal calls, pulse input: 240 distinct picture digests,
240 sound-active observations and 32 pressed replies. The selected
current build's confirmed ordinary marked rows at indices 120/135
count 6,888,413 and 6,886,073 guest dispatches. This is an unpaired
current baseline, not a before/after continuity claim. Keep the
selected load checks; no old load regression reproduced here.

The Saturn/Yabasanshiro state change does affect ordinary work (the
default follow sound thread polls during normal play, and cold/new
dynamic compilation preserves the emulated memory-cycle counter).
Other changes restore interrupt and sound continuation. The separate
sound-thread patch must remain in both arms of any comparison.
The existing authored headless CPU/sound probe uses dummy display
callbacks; the selected recipe's ARM64 dynarec/GLES renderer and real
frontend context are not established by that probe. A headless
ordinary CPU/audio comparison has a useful but narrower contract:
same follow mode, separate cold/warm execution and exact output,
no pretend full-frame rendering or device-timing claim. Matched
Saturn runtime and full frontend remain open.

The frontend is small. At one instruction per cycle 200,000 of them are 0.14 ms at
1416 MHz (**model**), so none of this is worth a millisecond. It is worth battery,
because it runs 60 times a second in every game.

What became of the five largest costs:

1. **Hotkeys and pads for five players: done, 62,000 to 110,000 less. In build 20
   and later.** RetroArch asked for the buttons of five players and searched every
   hotkey in each frame. Now a pad, keyboard or mouse is an event
   ([bird-input.h](../tools/system/bird-input.h),
   [bird-input.patch](../tools/system/bird-input.patch)). Hotkeys are searched only
   while their button is held, and a player costs something only once that player has a
   pad. `input_max_users` stays 5, so a pad can come during a game. Nothing new
   is read or checked at launch. A hotkey bound without the modifier, a key held on a
   keyboard, a mouse, network commands or Game Focus bring the full search back.
   [check-input.py](../tools/system/check-input.py) plays random presses with up to four
   pads, a keyboard and a mouse that come and go, against the builds with
   and without the patch: 238 runs of 3,000 frames in 17 button layouts, and the game and the
   hotkeys saw the same in every frame (**guest**). Two
   deliberately broken builds were caught. With `--commands` it times the command port instead. Left for a unit:
   check B25. From build 24 a frame also keeps a copy of the pad's buttons, 16 bytes, so that
   [Menu comes first](GAME_MENU.md#buttons-in-a-game). In 510 more runs everything else read the same, except in 7 where a
   keyboard was unplugged with a key down: RetroArch never hears that it was let go, and it now counts as held.
2. **The resampler, 50,000 to 72,000: stays in RetroArch, and no core changes for it.**
   A core that gives 48 kHz saves nothing. Nestopia already does, and pays the
   most of all but mGBA. RetroArch has no short way for equal rates, and with rate control the
   ratio is never exactly 1 (source). Dropping the filter (`nearest`) would
   save 42,000 on Snes9x, but is audible. So the gain is all or nothing:
   [does anything have to be resampled?](#does-anything-have-to-be-resampled)
3. **Sound that isn't vectorized: tried, not worth it.** RetroArch's NEON code for floats, volume and
   clipping needs `-D__ARM_NEON__` on 64-bit and saves 19,000 to 23,000 instructions a frame. On B the
   sound path took 6% fewer cycles with it, at most 0.014 ms a frame (isolated, 12 rounds), so the switch is gone.
4. **Copying the picture, 48 to 230 KB.** The core draws into its own memory and the
   driver copies that into a texture. The copy itself is 6,000 to 30,000
   instructions, and also pushes the core's data out of the 32 KB cache, which this
   count can't show. The way out is a core that draws
   [into the buffer it is given](#which-cores-can-draw-into-a-buffer-they-are-given).
   **16-bit pixels from Nestopia: dropped, because colors are lost** (host). They would halve
   its copy, but in 16 of its 17 palettes 9 to 32 of the 421 to 436 colors fall together with
   another, and most of the 512 entries change, by up to 7 of 255. Only its `rgb`
   palette keeps all 116. Inside, Nestopia draws 16-bit numbers into a table of 512 colors, so
   a player that takes numbers and table gets the half copy with every color.
5. **The GPU for one rectangle, 24,000.** Building the draw and the flip costs the
   same for every core, before the GPU's own work. The plane driver removes the
   drawing part. mGBA pays more: its video thread copies the picture a second time
   (84 KB) and takes about 330 locks per frame.

Also seen: about 26 system calls per frame here, but 8 are clock reads that a unit
answers without entering the kernel. The network command socket costs one more read
per frame, and 250 instructions.

### Does anything have to be resampled?

**Source and arithmetic, 2026-12-22. Not on the speaker or headphones, as far as the
source shows.** Two things have to hold.

- **The clock can be set to the core's rate.** The sound PLL is 24 MHz times a number with a
  17-bit fraction (register `0x178`), so one step at 98.304 MHz is 18 Hz, 0.19 ppm. The
  fraction alone spans about -2.3 to +1.7% around 24.576 MHz, more than the 0.5% that
  RetroArch's rate control uses.
- **Picture and sound keep that ratio.** The panel's and the codec's clocks come from
  the same 24 MHz crystal, so one number for each core rate and refresh rate holds for
  good. Rate control exists for two clocks that drift apart, which this handheld doesn't
  have.

What stands in the way today: the codec driver (`sun4i-codec`, `get_mod_freq`) refuses every rate
outside the two usual families, such as 32,040 Hz, and PipeWire holds the card at 48 kHz.
Still needed: a rule for the queue after a missed picture. Bluetooth and
USB have clocks of their own and HDMI expects a standard rate, so these are resampled once, in
the server. Unknown until a unit: whether the fraction can move without a click, and
whether the codec sounds right at odd clocks. This belongs to the
[player](PLAYING_GAMES.md), which writes to the codec itself, and not to RetroArch.

| Core | Rate it gives |
| --- | --- |
| Nestopia | 48,000 |
| Genesis Plus GX, Beetle PCE Fast, Gearsystem | 44,100 |
| Snes9x | 32,040 |
| Gambatte | 32,768. 65,536 with its `cc` resampler |
| mGBA | 65,536 for GBA |

### Which cores can draw into a buffer they are given

**Source, pinned cores, 2026-12-22. Nothing changed or measured.** None of the seven asks
RetroArch for a buffer (`GET_CURRENT_SOFTWARE_FRAMEBUFFER`), so each needs a small change.

| Core | Can it | What it takes |
| --- | --- | --- |
| Nestopia | Yes | Its last step writes to any address and row length. It only writes. 32-bit pixels |
| Gambatte | Yes | `runFor` takes the address and row length on every call, and it only writes. Blending two pictures needs its own copy |
| Genesis Plus GX | Yes | Each line is made in private memory and then written to `bitmap.data` by `bitmap.pitch`. The light gun cursor writes too. The two-field picture writes every second line, so it needs the last buffer |
| Beetle PCE Fast | Yes | Writes line by line to `surf->pixels`, and never reads. The change is the address before each frame |
| Gearsystem | Yes | `RunToVBlank` takes the address and converts the finished picture into it. Rows are packed, so it needs a row length. The glasses option skips pictures |
| mGBA | Only with care | `setVideoBuffer` takes both. But it doesn't draw lines that didn't change, so the buffer must still hold the last picture. With one buffer that is always so. With two or three it must draw every line |
| Snes9x | Partly | It draws into `GFX.Screen` with a fixed row of 1,024 bytes and reads it back when a game changes to 512 columns or lines in mid-picture, and in its hires blend. Those pictures need a private copy |

## Kiosk: games under bird-kiosk

PPSSPP, DraStic, OpenBOR, MPV and every port draw into
[bird-kiosk](../kernel/rocknix/stock-root/bird-kiosk.c), which puts their
buffer on the panel.

**Before (source).** The kiosk followed wlroots' tinywl example: when a page
flip ended it committed the scene at once, then sent frame-done. An SDL game
with vsync waits for frame-done and then hands over its next buffer, so the
buffer arrived just after a commit. It waited for the next flip to end, was
committed then, and reached the panel at the refresh after that. Hand-over to
the start of scanout was therefore one wait for the next flip plus one
refresh: up to **33.3 ms** for a game that hands over right after frame-done.
The simple structure was why it existed: it can never commit while a flip is
pending and needs no timing.

**Off on `main` since 2026-12-23, on in builds 12 and 13.** The change below is
right with a test program and [showed no clear gain in games](#the-kiosk-that-waits-only-while-it-helps-a-build-13).

**After (source, host).** A finished flip still sends frame-done at once, so
games get the whole refresh to draw. The commit now waits until 3 ms before
the next predicted refresh, taken from the last presentation time
([bird-kiosk-pace.h](../kernel/rocknix/stock-root/bird-kiosk-pace.h)). A
buffer that arrives before then is on the panel at that refresh. Client
commits during the wait join that commit instead of starting another frame,
as Sway does with `max_render_time`. A buffer that misses the deadline is
committed as soon as it arrives, so it is never later than before.

| Step for a game at 60 pictures a second | Before | After |
| --- | --- | --- |
| Press to the game's next read | 0 to 16.7 ms | Same |
| Game draws | its own time | Same |
| Hand-over to start of scanout, drawn within about 12.7 ms of frame-done | 16.7 to 33.3 ms (model) | at most 16.7 ms (model) |
| Hand-over to start of scanout, drawn later | 16.7 to 33.3 ms | Same or one refresh less |
| Scanout | 0 to 16.7 ms | Same |

So the kiosk path loses **one refresh, 16.7 ms**, for every game that draws in
time. The model replays both policies for every hand-over time in 0.1 ms steps
([check-kiosk-pace.c](../kernel/rocknix/tests/check-kiosk-pace.c)): no buffer
is shown later, and every buffer before the deadline is shown one refresh
sooner.

**Costs and risks.**

- One more kiosk wakeup per shown frame while pictures flow (the timer). None
  when the screen is still.
- If the kiosk wakes too late to commit before the refresh, that refresh
  repeats the old picture once. Load on the CPU makes that more likely: the
  kiosk runs at normal priority (source, [bird-run.h](../tools/system/bird-run.h)).
  The device checks below look for exactly this.
- The 3 ms lead covers the timer's rounding to whole milliseconds, the
  wakeup, a GPU composite and the atomic commit. Today the kiosk composites
  every picture, not only while a bar is up. [FRAME_PATH](FRAME_PATH.md) has a
  change that ends that. The lead is provisional until measured.

For trials only, `BIRD_KIOSK_COMMIT_LEAD_MS=3` set on a kiosk started by hand
turns the waiting on. The launch path passes a fixed environment and never sets it.

## Device checks

On B, in a disposable trial like the [RetroArch frame queue](GAMING_STACK.md#retroarch-frame-queue-on-b),
with a build that has this kiosk. Keep the CPU at 1416 MHz.

1. Build the lab client with the kiosk sysroot and the ROCKNIX libraries,
   as [test-bird-kiosk.sh](../kernel/rocknix/tests/test-bird-kiosk.sh) builds
   its smoke client, from `tools/a53/kiosk-latency.c` plus the sysroot's
   `gen/xdg-shell-protocol.c`. It never goes into SYSTEM.
2. Start `bird-kiosk` by hand with the launch environment from `kiosk_start`
   in bird-run.h, once with `BIRD_KIOSK_COMMIT_LEAD_MS=3` and once without.
   Under each, run `kiosk-latency --frames 1200` with `--work 0`, `8`, `12`
   and `15`, alternating old and new. It prints one JSON line.
   - Expect `commit_to_presented_ms` p50 near 33 minus the work before and
     near 16.4 minus the work after, for work up to 12.
   - Reject if `refreshes_without_new_frame` or `discarded` rise against
     lead 0 at the same work.
3. Repeat step 2 with four `nice -n 0` busy loops. If repeats appear, try
   leads 4 and 5, and give the kiosk real-time priority 1 like the menu (a
   bird-run.h change for whoever owns it). Keep the smallest lead that adds
   no repeats.
4. Raise the volume bar during a run: the kiosk then composites with the GPU.
   No added repeats.
5. One PPSSPP, one DraStic and one OpenBOR game, old kiosk against new, with
   the 240 fps camera of [input latency](INPUT_LATENCY.md#needs-c) item 7.
   Check that sound and game speed don't change.
6. Leave a game and return to the menu: no hang, the menu comes back.

`--input /dev/input/eventN` adds press to presented for the injected south
button, as the RetroArch trials injected it.

### Results on B, build 12 (steps 1 to 3)

1416 MHz, 1200 pictures a run, two runs each, 2026-12-22. Old is lead 0.

| Drawing time | Hand-over to scanout, old | New | Repeats at rest, old / new | Repeats with four busy loops, old / new |
| --- | ---: | ---: | --- | --- |
| 0 ms | 33.0 ms | 16.6 ms | 0, 0 / 0, 0 | 0, 0 / 0, 11 |
| 8 ms | 25.0 ms | 8.6 ms | 0, 0 / 0, 0 | 0, 0 / 1, 3 |
| 12 ms | 21.0 ms | 4.6 ms | 0, 0 / 0, 0 | 0, 0 / 55, 15 |
| 15 ms | 18.0 ms | 2.9 and 18.3 ms | 0, 0 / 1, 1 | 14, 10 / 363, 273 |

The model holds: one refresh sooner for every game that draws in time. Under
load the new timing repeats pictures the old one did not. Real-time priority 1
for the kiosk did not cure it (same day, repeats plus discards under load, old /
new): 1, 0 / 1, 6 at 0 ms, 0, 0 / 5, 1 at 8 ms, 0, 0 / 28, 26 at 12 ms, and 14, 15
/ 218, 229 at 15 ms. A program that hands over near the deadline is sometimes in
time and sometimes not, and each change repeats or drops a picture.

Builds 12 and 13 have this fixed lead of 3, so a kiosk game that needs 12 ms or
more can repeat pictures under load there. For comparison, Mario Kart DS at lead
0: press to picture 39.5 and 39.8 ms (40 presses each), 13 and 39 pictures shown
twice in 30 s.

### The kiosk that waits only while it helps (A, build 13)

In source, switched off (`KIOSK_COMMIT_LEAD_MS` 0). The kiosk waits only while pictures
make the deadline, and goes back to committing at once when one lands a refresh
late. Run from memory on A, 1416 MHz, 1200 pictures a run, two runs each. Lost is
repeats plus discards.

| Drawing time | Hand-over to scanout, lead 0 | Adaptive | Lost, lead 0 | Adaptive |
| --- | ---: | ---: | --- | --- |
| At rest, 0 ms | 33.0, 33.0 ms | 16.6, 16.6 ms | 0, 0 | 0, 1 |
| 8 ms | 25.0, 25.0 ms | 8.6, 8.6 ms | 0, 0 | 1, 1 |
| 12 ms | 21.0, 21.0 ms | 4.6, 4.6 ms | 0, 0 | 1, 0 |
| 15 ms | 18.0, 18.0 ms | 2.8, 18.0 ms | 0, 0 | 0, 0 |
| Four busy loops, 0 ms | 32.9, 32.9 ms | 32.9, 32.9 ms | 0, 0 | 3, 1 |
| 8 ms | 24.9, 24.8 ms | 24.7, 23.9 ms | 0, 0 | 0, 3 |
| 12 ms | 18.8, 20.0 ms | 18.0, 20.8 ms | 0, 0 | 0, 0 |
| 15 ms | 13.6, 12.3 ms | 13.7, 12.7 ms | 16, 17 | 13, 11 |

It keeps the whole gain at rest up to 12 ms, and under full load gives it up
instead of losing pictures: at most 3 in 1200, where the fixed lead lost up to 363.
Real-time priority 1 changed nothing at rest and was worse at 15 ms under load
(27 and 25 lost against 19 and 22), so the kiosk stays at normal priority. With the
volume bar moving at 12 ms of drawing it lost 0 and 8, against 0 and 0.

**In real games it gains too little to ship.** Same race, accelerator held, 40
presses a launch, on A, 2026-12-23. Press is the button until the first picture
handed over after it is on the panel, by the presentation time the kiosk reports.

| Launch | Press, median | Slowest tenth from | Worst | Pictures in 30 s | Shown for 1 / 2 / 3 / 4 refreshes |
| --- | ---: | ---: | ---: | ---: | --- |
| Mario Kart DS, lead 0 | 40.3 ms | 47.6 ms | 50.7 ms | 1,638 | 1477 / 161 / 0 / 0 |
| | 40.3 ms | 52.1 ms | 58.1 ms | 1,437 | 1079 / 354 / 4 / 0 |
| | 33.9 ms | 66.3 ms | 71.8 ms | 1,394 | 1045 / 294 / 55 / 0 |
| Mario Kart DS, adaptive | 35.4 ms | 71.0 ms | 84.7 ms | 1,189 | 745 / 283 / 158 / 3 |
| | 30.3 ms | 52.6 ms | 61.5 ms | 1,550 | 1308 / 235 / 7 / 0 |
| | 35.2 ms | 49.3 ms | 61.4 ms | 1,412 | 1025 / 387 / 0 / 0 |
| WipEout Pulse, lead 0 | 134.6 ms | 157.6 ms | 170.5 ms | 444 | 0 / 0 / 19 / 388, 37 longer |
| WipEout Pulse, adaptive | 136.4 ms | 170.9 ms | 181.6 ms | 449 | 0 / 0 / 48 / 354, 47 longer |

Mario Kart DS may gain about 5 ms, but one launch varies more than that, and the
slowest presses are no better. WipEout gains nothing. A game that gains needs a
steady drawing time under one refresh, which neither has. So the wait is off, and
the next try is a port that draws a steady 60 a second, then the camera check
above. The menu came back after every launch.

**Only a program that waits for the panel can gain** (model, 2027-01-02, the kiosk's own
[pace code](../kernel/rocknix/stock-root/bird-kiosk-pace.h) against made-up programs, two minutes each):

| Program | Hand-over to scanout, lead 0 | Adaptive |
| --- | ---: | ---: |
| Waits for the panel, draws 4 ms | 28.5 ms | 11.9 ms |
| Waits for the panel, draws 11 ms | 22.0 ms | 5.4 ms |
| Own clock, 59.94 pictures a second | 9.5 ms | 9.5 ms, never waits |
| Own clock, 29.97 pictures a second | 9.6 ms | 9.6 ms, never waits |

A program with its own clock slower than the panel's 60.0006 Hz finds no flip pending for most pictures, so they
already go out at once. And 30 pictures a second never make the 60 in a row that the wait asks for. PPSSPP is such
a program, so the wait can help it only after its clock follows the panel.

**Two bigger problems showed up.** WipEout Pulse draws about 15 pictures a second in
this race, and Mario Kart DS 40 to 55 with the CPU about 75% idle. Both cost more
than any kiosk timing can win back. The race runs at full speed since [PPSSPP 2.0.2](EMULATORS.md#wipeout-on-psp), and
[DSperate](DSPERATE.md) is being built for the DS.

## What is left, in order

1. Why WipEout Pulse and Mario Kart DS miss pictures (above). Then the kiosk's wait with a steady port.
2. RetroArch: the [late reading trial](#trial-on-a-unit-check-b6),
   then the same queue test for the cores not yet measured. The
   [plane driver](PLANE_DISPLAY.md) removes the GPU's share of each frame, which
   leaves room for a longer delay. It is an experiment that waits for B.
3. The program's own picture on the panel (check B14), then
   kiosk priority, if step 3 above shows late commits.
4. SDL under the kiosk: re-measure the [double-buffer trial](KIOSK_SDL.md)
   against the new kiosk. SDL's default order (wait for frame-done, then hand
   over) is the case this change helps most.
5. Scanout: a 120 Hz or matched mode halves or aligns the last step, if a
   person confirms the panel takes it.

### Additional authored scene coverage needed (task 83, analysis)

Source review at `eb8237c`. The existing translated-guest table
covers one original diagnostic per core, not a distribution of game
workloads or line-ready costs. Keep the checked-in frame ROM sources
and existing observer/profiler; author and hash distinct scenes
before counting them as new coverage: quiet control, ordinary tile
churn, dense and overlapping sprites, raster scroll, multilayer/
window or console equivalent, sustained sound, CPU/IRQ and ordinary
DMA work, and mixed active-input render/audio. These are workload
profiles to implement and verify, not ten already tested games.

Require actual changing picture, appropriate audio/progress evidence
and exact final output in matched normal runs. First attribute core
symbol groups when available; retain unknown/inlined or ambiguous
groups as unattributed. Do not infer line readiness from total
translated-block size, a host trace, or an idle picture. Existing
QEMU-user dispatch evidence for the launcher is a different
instrumentation interval; a frame or scanline study needs proper
markers, thread attribution and a supported bounded counting path.
No player implementation, core timing change or hardware result
follows from this proposed coverage.
