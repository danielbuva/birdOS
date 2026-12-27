# Power inside a frame

Can birdOS guess how much work the next picture needs and run the processor only
as fast as that, without ever missing a picture and without a press showing any
later? **A study with a model and one lab program. Nothing is in a build, and no
milliwatt has been measured on a handheld.** 2026-12-25.

**Closed by the owner on 2026-12-25.** The answer below stands as the result: nothing
is to be built. The cable test is ready, has run on no handheld, and is optional
and not planned.

Labels: **source** was read (Linux 7.0.11 with our patches, the board's device
tree, the power chip's data sheet), **measured** is from a handheld and says
which, **model** is [frame_power.py](../tools/a53/frame_power.py), **host** ran
on a computer.

## The answer

**No, not enough to be worth building.** The model's likely value, with the
middle 90% of its guesses in brackets, for B's kind of chip (speed bin 5):

| System | With no delay at all | With memory spent | With delay spent |
| --- | --- | --- | --- |
| Light: Game Boy, NES, Master System, PC Engine | **0.7% (0.3 to 1.1), about 4 minutes of a charge**, by resting at the lowest voltage between frames | 2.2% (1.3 to 3.1), 12 minutes, by draft frames | 3.3% (2.2 to 4.8), 18 minutes, by the lowest voltage all the time: 0.7 ms later a press |
| Middle with room: Super Nintendo, Mega Drive | **nothing**: the rest is too short to pay for its two step changes | 3.5% (2.0 to 4.4), 18 minutes | 5.3% (3.3 to 6.6), 27 minutes: 2.5 ms later a press |
| Middle without room: Game Boy Advance, PlayStation | 0.1% by resting, 1.6% (0.8 to 2.3), 8 minutes, with a mark of progress in every core | not possible | 5.2% (3.3 to 7.3), 27 minutes, and late pictures in a scene that fills the frame |
| Heavy: Nintendo 64, Dreamcast, PSP, Saturn | **nothing** | nothing | nothing: they lose pictures (measured on B) |

Percent of what the whole handheld draws in that game. Minutes are of a full
charge of about nine hours in a light game, which is itself a guess.

Three facts of this chip decide it, each from source:

1. **One clock and one voltage for all four cores, and idle cores keep their
   power.** So the only saving is a lower voltage, and the lowest voltage runs at
   0.71 of the speed. A cycle there costs 0.67 of a cycle at the top.
2. **The time a frame leaves over is already spent.** [Late reading](FRAME_LATENCY.md#late-reading)
   reads the pad as late as the slowest recent frame allows. Whatever makes a
   frame's work longer moves that read earlier by the same time. Before late
   reading is on, the picture waits for its flip anyway, but the sound of the
   frame is written later by that time.
3. **The processor is a small part of the draw in the games that have time to
   spare.** A Game Boy game uses 23% of one core. The screen, the sound and the
   rest of the board do not change with the frame.

What remains free is the pause between frames. It exists only in light systems,
and it holds little: an idle chip at 0.90 V instead of 1.10 V, and the other
threads' work that happens to fall into it.

## What can move (source)

**Processor.** One PLL (`pll-cpux`) and one supply (the AXP717's DCDC1, 0.90 to
1.16 V) for the four Cortex-A53. The steps and their voltages by speed bin are
in [bird-perf.h](../tools/system/bird-perf.h). `frame_power.py steps` prints
what each is worth. Only the fastest step of a voltage is worth using:

| Bin 5 (B) | 1008 MHz | 1104 | 1200 | 1416 |
| --- | ---: | ---: | ---: | ---: |
| Voltage | 0.90 V | 0.95 | 1.02 | 1.10 |
| Speed | 0.71 | 0.78 | 0.85 | 1 |
| Cost of a cycle | 0.67 | 0.75 | 0.86 | 1 |

The study was made with these. Since then bin 5 has the maker's voltages
([Gaming stack](GAMING_STACK.md#hardware-facts-that-shape-policy)): 0.95, 1.00, 1.05 and 1.15 V. The shares of a
cycle hardly move: 0.68, 0.76, 0.83 and 1.

480 and 720 MHz share 0.90 V with 1008, and 1320 shares 1.10 V with 1416: slower
for nothing. Bins 0, 2 and 3 end their lowest voltage at 936 MHz, bin 1 at 792,
bin 4 at 600. 1512 MHz is the turbo setting's and off.

**A step change takes about a millisecond, estimated from source and never timed
on a unit.** Going up, the voltage comes first:

| Part | Time | From |
| --- | --- | --- |
| One register write to the power chip | about 0.3 ms | The bus has no `clock-frequency` in the board tree, so `i2c-mv64xxx` runs it at 100 kHz. The chip's register map is cached, so it is one write |
| The voltage ramp, 0.90 to 1.10 V | 0.31 to 0.39 ms | The driver's 640 µV/µs, which is the data sheet's default of one 10 mV step every 15.6 µs. The regulator core sleeps that long, in both directions |
| The clock | 0.1 to 0.5 ms | The cores move to the 600 MHz bypass clock, the PLL takes its new rate and is waited for in steps of up to 0.1 ms, the cores move back ([h700-pll.patch](../tools/system/h700-pll.patch) keeps that order) |

Going down, the clock comes first. No core stops during a change. The kernel's
`userspace` governor does it inside the write, so the write's length is the
change. `cpufreq-dt` offers no faster way.

**Graphics chip.** Its five steps from 420 to 600 MHz all run at 0.90 V on a
supply it shares with the rest of the chip, so a slower step saves no energy for
the same work. It sleeps after 50 ms without work, which at 60 pictures a second
never comes. For a core that draws in software the way to save its power is to
not use it at all: [the display plane](PLANE_DISPLAY.md).

**Memory.** Fixed at 1.10 V with no speed steps. RAM timing is off limits.

**Idle.** The board tree has no idle state that cuts power. An idle core stops
its own clock and keeps its voltage. [Cores that power down](IDLE_POWER.md#idle-cores-that-power-down)
are written, need the loader, and a game would hold them off anyway.

**Fast and then idle, or slow?** On this chip slow wins, whenever slow means a
lower voltage: the idle time after a fast frame costs as much leak at 1.10 V as
any other time. Inside one voltage fast is free, which is why 480 MHz helps
nobody ([the lowest clock](IDLE_POWER.md#the-lowest-clock-probably-helps-nobody)).

## Who waits for what

A frame of a light core with late reading, in ms after a flip (measured on C,
build 17, when the game had settled):

| | Game Boy | The slowest of the six cores tried |
| --- | --- | --- |
| Sleep, then read the pad | at 12.0 | at about 3.5 |
| The core's work, to the hand-over | 1.9 | 10.2 |
| Picture handed over | at 13.9 | at 13.4 to 14.0 |
| GPU, the kernel's commit, the blank | the rest, to 16.7 | the rest |

The work scales with the clock, but not all of it. "CPU time a picture" on B at
four clocks ([G3](GAMING_STACK.md#frames-and-button-delay-on-build-12)) fits `fixed + scaled * 1416 / MHz`
within 0.1 ms at every point: Game Boy 0.86 + 1.24 ms, Game Boy Advance 1.32 +
5.38, Super Nintendo 2.12 + 6.18. The fixed part waits for memory.

So there are only four places to take power from:

- **The sleep before the read.** Nobody waits. Free, if the top step is back
  before the read. This is "rest" below.
- **The work.** The press is waiting. A slower step here is a later picture, ms
  for ms.
- **After the hand-over.** The kernel's own work for the flip runs here and
  [the pacer's lead](../tools/system/bird-pace.h) of 1.5 ms is sized for the top
  step. Left alone.
- **A frame nobody reads for.** A game that reads the pad less often than it
  draws still gets the same read from RetroArch, so there is none.

## The ways, judged

| Way | What it does | Saves (model) | Price |
| --- | --- | --- | --- |
| **Rest** | The top step from just before the read until the flip, the lowest voltage for the sleep. Two step changes a frame | Light systems 0.7%. Others nothing | None in the middle of the range. A step up that comes late costs a whole picture: that is what a unit has to show |
| **Tail** | Where late reading finds no room, start each frame at the top and go low once what is left is sure to fit | 1.6% in Game Boy Advance and PlayStation | A mark of progress inside every core, and a bound that a recompiler can break |
| **Draft frames** | Run the next frame early at the lowest voltage with the buttons as they are, on a second copy of the core. If the pad changed, throw it away and run the first copy at the top. [RetroArch's second instance](RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames) turned around | 2.2% light, 3.5% Super Nintendo | **Memory** for the second copy, which the priorities put above battery. The five exact cores only. Sticks defeat it |
| **The lowest voltage always** | [Saver mode](GAMING_STACK.md#modes), in the build, off unless chosen | 3.3 to 5.3% | The work takes 1.3 times as long: 0.7 ms a press on Game Boy and 2.5 ms on Super Nintendo with late reading, the same on the sound without |
| **Predict and fill the frame** | What the research and the phone systems do: pick the slowest step that still ends before the deadline | The same as the line above, at most | The same, and a late picture for each wrong guess |

**Why predicting does not help here.** Every scheme that predicts a frame's work
uses the answer to make the work fill the time. That is the trade this project
does not make.

- **schedutil** (source, `kernel/sched/cpufreq_schedutil.c`) asks for 1.25 times
  the busiest core's use. For a Game Boy game that is under 480 MHz: the same
  voltage as 1008, no less energy for a cycle, and 3.1 ms later a press. It
  follows use that has already happened, so a scene that gets heavier loses
  pictures first.
- **Android's frame hints** (ADPF) let a game report each frame's length against
  a target. The Pixel's code turns the error into a floor for the scheduler's
  clamp. With the target at our own work time nothing changes. With a longer
  target it is the line above.
- **GameMode** sets the performance governor and priorities. Nothing per frame,
  nothing to save power. birdOS's games already hold the top step.
- **The deadline scheduler with GRUB-PA** (source, `sched-deadline.rst`) lowers
  the clock until reservations just meet their deadlines, and its own text warns
  that with a step change near the size of the period "setting a fixed CPU
  frequency results in a lower amount of deadline misses". A change here is a
  sixteenth of the period and half of a Game Boy frame's work.
- **Research.** Lo, Song and Suh (MICRO 2015) predict a job's time from its
  inputs and save 56% of the processor's energy against the performance governor
  on a phone board, with 0.1% misses where a controller that follows history
  misses 13%. Their "idling" variant, the performance governor that drops to the
  lowest step between jobs, is our "rest": worked out from their two results it
  took a third or more off the processor's energy there. Here the model gives
  9% of the processor's draw, which is 0.7% of the handheld's. Gu's thesis
  (2008) predicts a game's frame from its scene and judges by frame rate, never
  by the delay of an input.

## The model

`python3 tools/a53/frame_power.py` prints the table, `--bin N` for another speed
bin, `--json` for the numbers. What it guesses, each with a range it draws from:

| Guess | Least, likely, most | Why |
| --- | --- | --- |
| One core flat out at 1416 MHz, at the battery | 200, 350, 500 mW | B's drop of 10 mV from menu to game over a battery of 0.08 to 0.25 ohm. And 189 mW a core that others measured on a 20 nm A53 at 1300 MHz, scaled to 28 nm and through a regulator. The two agree |
| The idle cluster's leak at 1.10 V, and how much less at 0.90 V | 8, 25, 60 mW; 1.6, 2.0, 2.5 times | Unknown. **The guess that decides "rest"** |
| The clock of idle cores at the top step | 3, 10, 20 mW | Unknown. Bounded by B: 480 against 1008 MHz at the menu made no difference |
| Processor time of one step change | 0.06, 0.10, 0.20 ms | Five bus interrupts and the clock code |
| The whole handheld in a light game | 1.0, 1.4, 2.0 W | B used 7% of its charge in 45 minutes. The maker promises six hours of 3300 mAh |

**It holds the one measurement there is.** Vagrant Story at 1008 instead of 1416
MHz on B read 2.9 mV higher (1.0 to 4.4) and ran 1.2 to 1.6 °C cooler
([first unplugged run](IDLE_POWER.md#first-unplugged-run-on-b)). The model's
likely values give 78 mW, which is 3.0 mV (1.6 to 5.0) and 1.9 °C (1.6 to 2.2).
The temperature being at the low edge says the idle saving is more likely
smaller than guessed, which is against "rest".

The model has no per-frame trace: those files are not in the repository. It works from
the sums that the documents record.

## The smallest experiment

**One number decides "rest": what an idle chip saves at 0.90 V.** If that is
under 0.05 of a busy core (about 18 mW), resting cannot reach 10 mW and the idea
is dead. It also tells [the session with the owner](IDLE_POWER.md#the-one-session-with-the-owner)
what its `governor=performance` arm should read.

[frame-rest.c](../tools/a53/frame-rest.c) measures it on the cable with nobody
there. It needs no battery run, because it does not read milliwatts. It reads
the chip's own thermometer (steps of 0.081 °C, renewed every 250 ms) and
compares each arm with what a known piece of work does to the same thermometer:
2 ms of work every refresh is 12% of a busy core. Every result is in busy cores.

| Run | Arms | Time | Step changes |
| --- | --- | --- | --- |
| First | idle at the top step, idle at the lowest voltage, the known work | 24 minutes | 12 in all |
| Only if the first says go on | idle at the top step, the known work, the same with a rest between frames | 24 minutes | 120 a second for seven and a half minutes |

**The order of the arms favours none of them.** A thermometer on a chip does not
settle in a minute: heat from the arm before is still in a window, the case goes
on warming for half an hour, and the room drifts. With the arms simply in turn,
that makes every saving look smaller than it is, which would kill the idea for
the wrong reason. So a run has three arms in the six orders ABC BCA CAB ACB CBA
BAC, after one window that is not kept. Every arm then follows each of the
others three times and has the same mean time, and all three effects cancel out
of every comparison between arms.

Marks, in `frame_power.py read`:

- **The meter is trusted** only if the known work stands out from its own
  repeats by eight standard errors. Otherwise there is no verdict.
- **Every answer has its standard error.** Within two of them of its mark it is
  too close to call, and more rounds decide.
- **A window that still holds over 30% of the arm before** gets no verdict but
  longer windows: the order cancels what one arm leaves, not what two leave.
- **First run:** an idle chip saves 0.05 of a busy core or more, else KILLED.
- **Second run:** no frame begins before the top step is back, the work takes as
  long after a rest as without one, and resting saves 0.03 of a busy core or
  more. Then it is worth one battery run, and only then.

**On a computer (host):** [test-frame-power.py](../kernel/rocknix/tests/test-frame-power.py)
runs the program against a pretend handheld that keeps its own time, has a
thermometer that lags and reads in the real steps, and a chip whose idle saving
the test sets. It finds 40 mW as 0.114 of a busy core within 0.015 with the
thermometer drifting, and within 0.02 when a window still holds 18% of the arm
before. It says GO ON, ALIVE, KILLED and too close to call where it should, gives
no verdict when half of the arm before is still there, counts a step up of 2.6 ms
against 1.5 ms allowed as late frames, stops at 85 °C, and puts the governor and
the cores back after every ending, a worker that dies with two cores off
included. A
game that starts in the middle ends the run and keeps the governor its start
set. The program also compiles for the handheld's processor with every warning
an error (GCC 13, `-mcpu=cortex-a53`) and ran a short plan under user-mode
emulation. That proves the program and the reader, and nothing about a unit.

**What a unit can still show that no model can:** how long the slowest step up
takes with the charger's own traffic on the same bus, whether 120 voltage
changes a second can be heard in the speaker or headphones, how long the
thermometer takes to follow, and whether it sees 6 mW at all. The second run is
the first time these units would
change voltage in every frame. It uses only steps and the path the kernel
already uses at the menu, but at a rate nothing here has run. C's one
unexplained restart came on a clock change of the kernel before
the PLL fix, so the second run goes on B or A first, and it is the
coordinator's call whether it counts as an electrical experiment.

How to run it, should the question come back: [tools/a53](../tools/a53/README.md#power-inside-a-frame-isolated-lab-only),
check B43, which is optional and not planned.

## If a unit says it lives

Not designed further than this, on purpose, and not planned.

- It belongs in [bird-pace.h](../tools/system/bird-pace.h): `bird_pace_read`
  already returns when to read. Go low after the flip event, ask for the top
  step a budget before that time. A step up that overruns is a longer frame to
  the pacer, which then reads earlier by itself.
- **Rest on the bypass clock.** The cores already run from the 600 MHz bypass
  for a moment in every change. Staying there for the rest, with the PLL left
  at its rate, would take the lock wait out of the step up and all PLL changes
  out of the frame. 600 MHz at 0.90 V is a step the kernel does not offer on
  bin 5, so that is a kernel change for the owner to allow.
- Only for the cores that late reading has passed, restored by the launch owner
  like [saver](../tools/system/bird-perf.h), and with a reader row first.

## Where the battery is

For whoever looks for play time next, in the order the model suggests:

1. **The screen.** Not in this study. It is most of the draw and no frame changes it.
2. **Saver mode as it is.** 18 to 27 minutes of a charge for light and middle
   systems, a player's own choice, already in the build. Its price in delay is
   now known: 0.7 ms on Game Boy, 2.5 ms on Super Nintendo, once late reading is on.
3. **The graphics chip off for software cores**, through [the display plane](PLANE_DISPLAY.md). Unknown size. `frame-rest`'s yardstick can measure it on the cable.
4. **Idle cores without power**, either the [idle state](IDLE_POWER.md#idle-cores-that-power-down) or two cores switched off during a light game. `frame-rest --arms top,park,frame` puts a number on it in the same units.
5. **Rest between frames.** Last, and only if the first run says go on.
