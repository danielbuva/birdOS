# Drawing a game just ahead of the panel's light

Can birdOS show a console game while it is still being emulated, row by row, just ahead of where the panel is
reading, so that a press shows sooner than a finished picture allows? A study with its experiment, 2026-12-25.
**Nothing here is in a build or on a unit.** The lab is [tools/a53/ahead](../tools/a53/ahead/README.md).
**Device** was measured on the unit named, **guest** is counted in an emulator, **host** ran on a computer,
**model** is calculated, **estimate** is a guess with a reason, **source** was read. Milliseconds.

## In short

**It is possible here, and it is worth 1 to 4 ms more than [late reading](FRAME_LATENCY.md#late-reading), not half of
today's delay.** Most of what can go, goes with late reading, which is written and off.

- **Where the time is.** A press waits 8.3 ms on average until the game next reads the buttons. No way of showing a
  picture touches that. From the read to the light on the top row it is 18.3 ms today, almost all of it waiting.
  Late reading leaves the slowest picture and 3.2 ms: 4.8 to 9.5. Drawing ahead waits for the first rows instead of
  the whole picture: **3.8 to 6.6 with a flip, 2.5 to 5.4 with a copy** (model from counted instructions, middle game).
  For a Mega Drive game that is a press at about 27 ms today, 15.6 with late reading, 12.9 and 11.6 ahead.
- **The floor.** The consoles themselves, on a tube television, take 1.1 to 5.0 ms from the read to the top line. A copy
  comes within 0.4 to 2.0 ms of that, a flip within 1.6 to 3.1. Below that there is only the wait for the read.
- **Not in these numbers:** stretching a picture to the panel's size, which our own player does with the processor
  (estimate 1.5 to 3.5 ms a picture, the kit times it). Late reading waits for all of it, a picture drawn ahead for a
  seventh. So in our player as it is, the gain is larger than stated by most of that time.
- **The cores.** Five cores hand over every row as they draw it, with a patch of 52 to 434 lines each: Gambatte (Game Boy
  and Color), mGBA (GBA), Nestopia (NES), Snes9x (SNES), Genesis Plus GX (Mega Drive, Master System). In 950 games and
  1.2 million frames no row, no picture and no sound sample differs from the pinned core (host).
- **A late line.** A rule keeps a picture off the screen unless its first rows are drawn. A frame that is not ready shows
  nothing, and the picture before it stays for one more refresh, whole. Checking that promise found a hole in the plan
  of [PLAYING_GAMES](PLAYING_GAMES.md#drawing-ahead-of-the-light): rows copied into the one picture the panel reads can
  be cut off halfway by a stall that begins in the wrong tenth of a millisecond. **A flip cannot.** With a flip no
  single stall shorter than the reach (4 ms unless set otherwise) showed two pictures in 0.7 million tries, and a late
  flip only repeats a picture. A stall longer than a frame's lead on the light, after it went on screen, tears with any
  design that shows a picture before it is finished. How often that happens is the one thing only a unit can say.
- **What it costs.** 0.3 to 0.8% more emulator work in the middle game, 7.4% in the worst. No memory: two pictures as
  our player has today. A few KB of storage. Battery cannot be claimed without an unplugged run. Upkeep: five patches,
  and the 950 games again after every change of a core. [The prices](#what-it-costs).
- **The experiment.** Built and run on a computer: the rule against 12 million made-up frames and nine broken copies of
  itself, the changed cores against a pretend panel that checks every refresh. For a handheld there is
  [a kit](#on-a-handheld) that draws nothing and installs nothing: ten minutes a game say how often a frame is held up
  on that unit and what it would have gained.
- **If it passes:** a presenter with a flip in [bird-play](../apps/player/README.md), which needs no kernel change, one
  core at a time. The copy, 1.2 to 1.4 ms faster, only with the display engine's scaler and a unit's own stall counts.

## Where the time goes now

A system on RetroArch's short queue (two images, the six light systems), from [PRESS_PATH](PRESS_PATH.md) and
[FRAME_LATENCY](FRAME_LATENCY.md#where-the-remaining-25-ms-goes-model-matches-b). The middle Mega Drive game of the
counts below, at 1.0 ns an instruction:

| Stage | Today | Late reading | Ahead, a flip | Ahead, a copy |
| --- | ---: | ---: | ---: | ---: |
| Contact, interrupt, pad driver (guest) | 0.35 | 0.35 | 0.35 | 0.35 |
| Wait until the game reads the buttons, 0 to 16.7 (model) | 8.3 | 8.3 | 8.3 | 8.3 |
| The read until the panel takes the picture (model) | 16.7 | 5.3 | 2.6 | 3.0 |
| The blank, until the top row is read (model) | 1.66 | 1.66 | 1.66 | none |
| **Press to the light on the top row** | **27.0** | **15.6** | **12.9** | **11.6** |
| Until the light is in the middle of the screen | 7.5 more | 7.5 more | 7.5 more | 7.5 more |

Measured for today's column: 23 to 26 from the press to the queued flip (device, B, and about 23 on C), against 25.3
here.

- **Today** the loop reads the buttons right after a flip, the core works 3.4 ms and the finished picture waits 13 ms
  for the next flip.
- **Late reading** sleeps first. It reads when the slowest picture of the last 17 seconds would still be ready 1.5 ms
  before the blank. What is left is that picture, the 1.5 ms and the blank.
- **Ahead of the light** does not wait for the picture's end. The panel needs 15 ms to read a picture from top to
  bottom, and the core draws it in 1 to 6. So the frame only has to be far enough along when the light arrives,
  and far enough ahead of it afterward.

## What the hardware does

| Fact | Value | From |
| --- | --- | --- |
| Panel | 720 by 480, parallel RGB, no memory of its own: it shows a line while it is sent | source |
| Timing | 813 by 533 clocks at 26 MHz: 60.0006 Hz, a line every 31.27 µs | source, the lit mode |
| Reading a picture | 480 lines in 15.009 ms, top to bottom, then a blank of 53 lines, 1.657 ms | model |
| A game's row | read over 2 to 3.3 panel lines: every 62.5 µs (NES) to 104 µs (Game Boy) | model |
| Where the pixels come from | The display engine reads the picture from memory as each line is sent. There is no copy in between that is a whole picture old | source, [PLANE_DISPLAY](PLANE_DISPLAY.md#what-the-planes-allow-source) |
| What waits for the blank | Only a new picture's address: a flip. A write into the picture being read, a size, a position, the scaler's weights act at once | source, the same page |
| How far ahead it reads | Two to three rows for the scaler's taps: 0.1 to 0.3 | estimate, the sweep below shows it |
| Where the light is | The kernel gives every blank's time. A program that does not own the screen can ask too (`DRM_IOCTL_CRTC_QUEUE_SEQUENCE`). The earliest of 64 is the truth, since an interrupt is handled late, never early | source, host |
| Line counter | A word of the timing controller (0x06511000 + 0xfc, bits 27 to 16) is said to hold the line it is on. The lab reads it to compare, nothing depends on it | source, on no unit |
| 60 Hz against each console | One emulated frame for each refresh, as today: the game runs up to half a percent fast or slow and the sound follows. So the light and the game's own line counter never drift apart. [Console rates](DISPLAY_REFRESH_PROPOSAL.md) (on main, off) change the length of a refresh, nothing else | source |
| Rotation | None. The mode is 720 by 480 as the picture lies | source |

**What only eyes or a camera can show** (A1, `light-race --sweep`, never run):
that the glass lights from the top line down, as the picture lies, and how soon a write to memory is on the glass. A
panel that is built turned would light from a side, and no race by rows would be possible.

The [button test](../tools/a53/press/README.md#when-the-game-reads)
connects these estimates to one particular flip. A generated game reads
a button and fills the screen with one of two colors. Count how many runs
it takes to produce the other color, then how many older pictures reach
the panel first. Only then add the time to scan to a particular row.
A camera is still needed for the direction of the scan, its origin and
the time the liquid crystal takes.

**Not known, and worth up to 1.4 ms for every picture, raced or not:** where in the blank the panel takes a flip. The
model takes the start of the blank, where the kernel reports it. A mode with a shorter blank would give the difference
to every flipped picture. Neither is tried.

**What cannot race:** a 50 Hz game on a 60 Hz panel, a game that changes its picture's size in play (that frame is
shown whole), a core that draws with the GPU, and a shader over the picture. They keep whole pictures and late reading.

## Four ways to put a picture on the screen

`c` is the slowest picture of the last 17 seconds, from the read to its end. `B` is the blank, 1.657. `L` is the
spare time, 1.5, as in [bird-pace.h](../tools/system/bird-pace.h). The read to the light on the top row:

| Way | Read to top row | What it needs |
| --- | --- | --- |
| **Two images and a flip** (installed) | 16.7 + B = 18.3 | Nothing |
| **Late reading** (written, off) | c + L + B | Nothing more |
| **A whole picture copied in the blank** | c + 0.4 + L | One picture that the panel reads and the game's picture copied into it in the blank, 0.4 before the top row. Only quick enough if the display engine scales it ([its trial](PLANE_DISPLAY.md#trial-on-b) is owed). No changed core. 1.26 better than late reading, always |
| **Ahead of the light, a copy** | the first quarter of the rows + 0.4 + L | Changed cores. The same one picture |
| **Ahead of the light, a flip** | the first seventh of the rows + B + 0.3 + L | Changed cores. Two pictures and a flip, as [bird-play](../apps/player/README.md) has today |

The quarter and the seventh come from the reach of 4 ms: the rows the light gets to within 4 ms of the last moment
to decide have to be drawn at that moment. A flip has to be asked for before the blank, a copy can wait until 0.4 ms
before the top row, so a copy has 1.56 ms longer and needs more rows by then.

Rule of thumb, with `b` the share of a frame before its first row (2% for NES, 29% for GBA): a flip gains
`0.85 (1 - b) c - 0.3` over late reading, a copy `0.75 (1 - b) c + 1.26`. Heavy games gain most. A game with very
quick pictures gains little with a flip, and where it would gain nothing it is simply shown whole. The 0.3 is charged
to the flip only: it is asked for 0.3 before the blank and the 1.5 comes on top, where late reading has 1.5 for both.

## What a core has to do

A libretro core runs one frame and hands over the finished picture. Nothing in the interface gives a row earlier.
RetroArch was asked for it in 2018 ([`retro_set_raster_poll`](https://github.com/libretro/RetroArch/issues/6984)) and
never built it. The lab adds two functions that a frontend may call or not:

```c
void retro_set_bird_line(void (*line)(unsigned first, unsigned count, const void *pixels, unsigned width, size_t pitch));
void retro_set_bird_strip(unsigned lines);      /* Gambatte, Nestopia, Snes9x */
```

A call says that rows `first` to `first + count - 1` of the coming picture are final. Rows come from the top, in order,
once. A call with `count` 0 takes back what was handed over: then only the finished picture counts. A core that is never
asked behaves as the pinned one. [The whole contract](../tools/a53/ahead/README.md#what-a-core-is-asked-for).

| Core | Patch | What it took |
| --- | ---: | --- |
| mGBA | 52 lines | It draws a line at a time already: one call a line. A second pass over the picture (color correction, blended frames) leaves it whole |
| Genesis Plus GX | 129 | The same. Borders, the television filter, the light gun's cross and two fields in one picture leave it whole |
| Gambatte | 209 | It runs the console in pieces of about nine lines and says after each how many rows are final. Switching the screen off or on takes them back |
| Snes9x | 255 | It draws only when a register changes. Now also every eight lines, without moving the redraws a game causes itself. A row can be half as wide as the finished picture. Only the usual 224 rows |
| Nestopia | 434 | The same, stopping short of the blank so that no frame ends an instruction sooner. And it turned its colors into pixels at the end of a frame: that moved to each strip |

Checked by playing every game twice with the same buttons, pinned core and changed core, and comparing a sum of every
picture and of every frame's sound. The changed core also has every handed-over row held against its finished picture
(host, `lab.sh check-sets`, a quarter of an hour on four processors):

| Set | Games | Frames | Different |
| --- | ---: | ---: | ---: |
| Game Boy and Color: the Free Games catalog | 76 | 182,400 | 0 |
| Mega Drive and Master System: homebrew | 62 and 65 | 190,500 | 0 |
| NES: test programs and homebrew, strips of 1 and of 8 lines (1 more that the pinned core does not run) | 289 and 82 | 469,800 each | 0 |
| SNES: test programs and homebrew, strips of 1 and of 8 | 164 and 14 | 168,600 each | 0 |
| GBA: test programs and homebrew (6 more that the pinned core does not run) | 116 and 82 | 227,400 | 0 |

The builds for the handheld's processor, which are the ones in the kit, were compared in the same way under an
emulated processor on a sample: 72 of these games and the kit's five cartridges, 600 frames each, the same (guest,
`ARCH=arm64 lab.sh check`).

What the test programs are there for: a split screen, a palette changed in the middle of a picture, the SNES's wide
and interlaced modes, a Mega Drive that changes its width, a Game Boy that switches its screen off. Each is either
handed over right or taken back.

**Not done:** Beetle PCE Fast and Gearsystem, the other two cores on the short queue. Both draw line by line (source).

## A late line never shows

### The rule

[ahead-screen.h](../tools/a53/ahead/ahead-screen.h), 355 lines with no clock and no screen in them:

1. A frame starts its head start before the panel reads its first row. The head start is the largest that any of the
   last 1,024 frames needed, and 1.5 ms.
2. Rows that the core hands over are kept back. Nothing of the frame can be seen.
3. At the last moment the frame goes on screen only if every row that the light reaches within the reach (4 ms) of that
   moment is drawn. From then on each row is written as the core hands it over.
4. Otherwise nothing of it is shown. That refresh repeats the picture before, whole. The game is not slowed: its sound
   plays, and the next frame starts on time.
5. The clock is read after every write. A row that was not in place 0.1 ms before the light read it is counted. Nothing
   can be late on the screen without the count saying so.

### What it promises, and the hole that was in it

[ahead-check.c](../tools/a53/ahead/ahead-check.c) plays the rule in made-up time against a screen that keeps every row
the light read: 30,000 worlds of 400 frames with heights, strips, speeds and reaches taken by chance (host).

| Worlds | Frames | Result |
| --- | ---: | --- |
| Calm: every frame within its head start | 3.0 million | Every frame went on screen but 86 whose core's calls are further apart than the blank is long. No row late |
| One stall shorter than the reach, at any moment by the clock | 3.0 million, 1.48 million such stalls, half with a flip | **With a flip: no row late, nothing torn. With a copy: 2,099 frames with a row late, and two pictures on the screen in 1,933 of them**, all counted |
| A frame that wakes up to 6 ms late, and a stall | 3.0 million | Nothing late: 1.8 million frames stayed off the screen instead |
| Wild: stalls up to 60 ms, cores that are too slow, rows taken back, wrong rows, no picture | 3.0 million | 53,325 refreshes showed two pictures. Every one was among the 134,787 the rule had counted |

The 2,099 are the hole. With one picture, a frame goes on screen by copying its kept rows: a burst of writes. A stall
that begins inside that burst leaves the top of the new picture above the rest of the old one, however short the reach
it was measured against. No order of writing closes it, because the first row written commits the frame. Waiting with
the first row until a whole reach before the light would close it, and give the gain away. The checker lets a row take
up to 0.4 µs to write, which is a game's own small row: a burst of 0.01 to 0.1 ms. Rows that the processor has stretched
to the panel's size are 6 to 10 KB each, the burst is many times longer, and the hole grows with it.

**A flip closes it.** The kept rows are in a second picture that the panel does not read. Going on screen is one request
to read that picture from the next blank on: it happens or it does not. A stall before it costs the frame its place. The
presenter has to keep to three things, which the checker and the lab hold it to:

- Rows are kept back only in the picture the panel does not read.
- It knows from the flip's event at which blank the panel took it, before it draws the next frame.
- A flip that came too late for its refresh is taken at the next: that picture shows one refresh late, whole, and the
  frame after it has no free picture and is not shown.

A whole picture copied in the blank has the same hole. With a flip it is simply late reading.

**What no rule can promise.** Once a frame is on screen, a stall longer than its lead on the light tears it: the
picture was committed before the work was done. The reach is how much of that is ruled out, and it is paid for in rows
that must be ready, so in head start. At a reach of 15 ms the rule shows finished pictures only.

### When to go on screen

A frame that has its rows early can go on screen early or wait for the last moment. While it waits, a stall of any
length costs only its place. Once it is on, a long stall tears. The rule knows three ways:

- **At the last moment.** Safest against long stalls. But the core has to be running in that short time, so a stall of
  0.3 ms there repeats a picture.
- **As soon as it can.** A short stall costs nothing. A long one tears.
- **With a lead in hand:** before the last moment only once a stall of 8 ms beginning right then would not let the
  light reach the first row that is missing. Between the two, and the default.

What one stall costs, from the rule itself in made-up time (host, `ahead-check --stalls 4000`): consoles shaped like the
middle game of the counts below, reach 4 ms, a stall every eighth frame at a moment taken by chance. For every 100
stalls: pictures that came a refresh late, and after the stroke how many of those refreshes showed two pictures.

| Console | Stall | Late reading | A flip at the last moment | A flip with 8 ms in hand | A flip as soon as it can | A copy at the last moment | A copy as soon as it can |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Game Boy and Color | 0.5 ms | 0.0 | 0.0 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 |
| Game Boy and Color | 1.5 ms | 0.0 | 5.3 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 1.7 / 0.00 | 1.4 / 0.00 |
| Game Boy and Color | 3.0 ms | 13.8 | 16.0 / 0.00 | 11.1 / 0.00 | 10.3 / 0.00 | 13.7 / 0.08 | 13.3 / 0.03 |
| Game Boy and Color | 8.0 ms | 43.9 | 47.1 / 0.00 | 42.1 / 0.00 | 41.9 / 0.48 | 44.1 / 0.23 | 43.8 / 0.15 |
| Mega Drive | 0.5 ms | 0.0 | 3.1 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 1.4 / 0.00 | 0.0 / 0.00 |
| Mega Drive | 1.5 ms | 0.0 | 9.0 / 0.00 | 2.4 / 0.00 | 0.0 / 0.00 | 7.2 / 0.05 | 1.2 / 0.00 |
| Mega Drive | 3.0 ms | 25.1 | 22.1 / 0.00 | 15.7 / 0.00 | 12.3 / 0.00 | 23.1 / 0.20 | 17.0 / 0.03 |
| Mega Drive | 8.0 ms | 55.8 | 52.5 / 0.00 | 46.1 / 0.00 | 45.4 / 2.68 | 54.1 / 0.38 | 47.9 / 0.12 |
| NES | 0.5 ms | 0.0 | 3.2 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 2.4 / 0.00 | 0.0 / 0.00 |
| NES | 1.5 ms | 0.0 | 9.0 / 0.00 | 5.0 / 0.00 | 0.0 / 0.00 | 8.2 / 0.08 | 1.9 / 0.00 |
| NES | 3.0 ms | 34.2 | 22.3 / 0.00 | 18.3 / 0.00 | 13.3 / 0.00 | 24.3 / 0.20 | 17.8 / 0.03 |
| NES | 8.0 ms | 64.1 | 52.5 / 0.00 | 48.5 / 0.00 | 48.4 / 4.90 | 55.1 / 0.35 | 49.9 / 1.40 |
| SNES | 0.5 ms | 0.0 | 3.0 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 2.3 / 0.00 | 0.0 / 0.00 |
| SNES | 1.5 ms | 0.0 | 8.7 / 0.00 | 1.5 / 0.00 | 0.0 / 0.00 | 8.0 / 0.05 | 1.8 / 0.00 |
| SNES | 3.0 ms | 29.9 | 25.8 / 0.00 | 18.8 / 0.00 | 15.2 / 0.00 | 27.3 / 0.18 | 21.1 / 0.08 |
| SNES | 8.0 ms | 59.7 | 55.4 / 0.00 | 48.4 / 0.00 | 48.0 / 3.25 | 58.5 / 0.45 | 52.1 / 0.28 |
| GBA | 0.5 ms | 0.0 | 0.2 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 |
| GBA | 1.5 ms | 0.0 | 6.0 / 0.00 | 0.0 / 0.00 | 0.0 / 0.00 | 2.0 / 0.00 | 1.2 / 0.00 |
| GBA | 3.0 ms | 0.3 | 23.8 / 0.00 | 13.2 / 0.00 | 11.4 / 0.00 | 21.6 / 0.03 | 20.9 / 0.00 |
| GBA | 8.0 ms | 45.3 | 53.4 / 0.00 | 42.8 / 0.00 | 42.1 / 1.07 | 52.6 / 0.10 | 51.9 / 0.08 |

`profile.py --stalls` prints all nine lengths. What the table says:

- **A flip with a lead in hand never tore,** also at 8 ms, twice the reach. It repeated no picture for stalls up to
  0.5 ms, and fewer than a flip at the last moment at every length.
- **Drawing ahead repeats a picture where late reading does not, for stalls of 1 to 3.5 ms.** That is its price: the
  head start is what a stall can use up, and a shorter head start is the whole gain. The GBA rows show it most, because
  its usual picture is much quicker than its slowest and late reading keeps all of that as slack. Beyond 3 ms it is the
  other way round on the other four.
- **A copy tears** 0.03 to 0.45 times in 100 stalls, at lengths where a flip never does, and that is with a game's own
  small rows.

So: **a flip, with a lead in hand.** The reach, the lead and the spare time are dials for a unit's own stalls.

## The floor, console by console

[line-count.c](../tools/a53/ahead/line-count.c) counts, in an emulated ARM processor, the instructions from the read
to each row of each frame: 600 frames of every game after 300 to warm up, a button every 13 frames (guest).
[profile.py](../tools/a53/ahead/profile.py) turns the counts into times and into what the rule needs. 1.0 ns an
instruction is about the handheld in play, 0.6 and 1.3 bracket it. Only `core-race` on a unit measures time.

| Console | Games | Work a frame, million instructions (heaviest game) | First row after | Handing over rows costs (most) |
| --- | ---: | ---: | ---: | ---: |
| Game Boy and Color | 76 | 1.32 (2.46) | 9% of the frame | 0.57% (0.71%) |
| Mega Drive | 62 | 3.40 (4.44) | 9% | 0.80% (0.96%) |
| NES, strips of 8 | 82 | 4.65 (5.61) | 2% | 0.29% (2.08%) |
| SNES, strips of 8 | 14 | 4.67 (10.46) | 16% | 0.69% (4.81%) |
| GBA | 82 | 3.84 (11.40) | 29% | 0.45% (7.35%) |

From the read to the light on the top row at 1.0 ns, middle game, reach 4 ms, 1.5 ms spare (model):

| Console | The console itself | Today | Late reading | Ahead, a flip (slowest game) | Gain (least to most) | Ahead, a copy (slowest game) | Gain (least to most) | A flip at a reach of 0 / 2 / 8 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Game Boy and Color | 1.1 | 18.3 | 4.8 | 3.8 (7.6) | 0.9 (-0.3 to 4.6) | 2.5 (6.1) | 2.3 (1.2 to 5.4) | 1.9 / 3.6 / 4.2 |
| Mega Drive | 2.4 | 18.3 | 7.0 | 4.3 (6.8) | 2.7 (-0.1 to 6.3) | 3.0 (5.3) | 4.0 (1.5 to 7.6) | 2.2 / 4.0 / 4.9 |
| NES | 1.3 | 18.3 | 8.0 | 4.4 (4.6) | 3.5 (3.3 to 4.6) | 3.3 (3.6) | 4.7 (4.4 to 5.7) | 1.8 / 3.7 / 5.6 |
| SNES | 2.4 | 18.3 | 8.7 | 5.3 (6.8) | 3.3 (2.5 to 7.1) | 4.3 (6.2) | 4.4 (3.7 to 7.6) | 2.7 / 4.4 / 6.6 |
| GBA | 5.0 | 18.3 | 9.5 | 6.6 (more than a refresh) | 2.9 (0.9 to 8.0) | 5.4 (more than a refresh) | 4.1 (2.2 to 8.6) | 4.0 / 5.8 / 7.8 |

At 0.6 and at 1.3 ns, late reading, a flip, a copy: Game Boy 4.2, 3.7, 2.2 and 5.3, 3.9, 2.6. Mega Drive 5.5, 4.0, 2.5
and 8.2, 4.5, 3.3. NES 6.0, 4.0, 2.7 and 9.4, 4.6, 3.7. SNES 6.5, 4.6, 3.4 and 10.3, 5.9, 5.1. GBA 6.9, 5.3, 4.0 and
11.4, 7.6, 6.5.

- **The console itself** reads the pad at the start of its own blank, in most games, and its tube lights the top line
  when that blank ends: 10 lines on a Game Boy, 20 on a NES, 37 and 38 on a SNES and a Mega Drive, 68 on a GBA
  (source, arithmetic). A copy is within 0.4 to 2.0 ms of it. Nothing can be sooner than the game's own first row:
  0.1 to 1.1 ms of work, which with the 0.2 ms a write must keep is the floor of any race, 0.3 to 1.3.
- **A reach of 0** is the race without a net: a flip before anything is drawn. It is 1.6 to 2.6 ms quicker than a
  reach of 4 and tears at every stall. A reach of 2 costs a flip almost what 4 does, because the flip is asked for
  1.96 ms ahead in any case. That is why 4 is the default.
- **The slowest game** has one frame in its 600 that is far slower than the rest, and the head start follows the
  slowest for 17 seconds, as late reading's does.
- **Seven of the 82 GBA games** have a picture that does not fit a refresh at 1.0 ns. They drop pictures today too.
- **These games are light.** They are free homebrew and test programs. Bought games measured on B took 2.1 ms for
  a Game Boy picture, 6.7 for GBA and 8.3 for a SNES game with an extra chip (device), against 1.3, 3.8 and 4.7 here.
  By the rule of thumb the SNES game gains 5.6 with a flip and 6.5 with a copy.
- **The model stretches a picture over all 480 lines.** A Game Boy picture at three times its size leaves 24 lines
  dark above it, 0.75 ms, which a raced frame gains and a flipped one does not.
- **The model leaves out the work of bringing a picture to the panel's size.** In RetroArch the GPU does it, and late
  reading waits until the GPU has finished. In our own player the processor does it, 1.0 to 1.4 MB of writes a
  picture. Neither has been timed for itself on a unit (estimate for the processor, from the work: 1.5 to 3.5 ms).
  Late reading pays all of it between the read and its flip. A picture drawn ahead pays only the share of the rows it
  needs by then: a seventh with a flip, a quarter with a copy. So in our player as it is, late reading is slower than
  the table says by that time, drawing ahead by a seventh of it, and the gain is larger by six sevenths. With
  [the display engine's scaler](PLANE_DISPLAY.md) nobody pays it and the tables stand. The kit times the processor's
  share on a unit.

## Scaling and filters

- **Each row, when it comes.** Our player scales with the processor today: up to 1.4 MB a picture, the same bytes
  whether written at the end or row by row. A row of the game becomes two to three and a third lines of the panel,
  written before the light reaches the first of them. Written at the end, all of it stands between the game's last
  row and the flip. Written by rows, only the first rows' share does.
- **A filter that needs the row below** (smooth scaling) writes each line one row late. That is one row's time, 0.06
  to 0.1 ms, and belongs in the 0.2 ms every write keeps.
- **The display engine's scaler** would read the game's own small picture and scale it as it is sent, 8 taps across
  and 4 down ([PLANE_DISPLAY](PLANE_DISPLAY.md)). Then a row is 0.3 to 1.3 KB instead of 6 to 10, and only then is a
  copy in the blank quick enough. It needs the kernel patch of that page and its trial on B.
- **Frames, scanlines and the LCD grid** are a layer of their own over the game ([PICTURE_FRAMES](PICTURE_FRAMES.md))
  and do not care how the game's layer is filled.
- **A shader on the GPU** needs the whole picture. Those games keep late reading.

## Sound

Nothing changes in what is played. Every refresh still runs one frame of the game and yields one frame of sound. A
frame that stays off the screen has still run, so its sound is there. The frame only starts later in the refresh than
with late reading, by the 1 to 4 ms it gains, and its samples arrive that much later: a fixed shift, which the ring
before the codec (32 ms in the program, 10.7 at the codec, [PRESS_PATH](PRESS_PATH.md#the-sound)) holds many times
over. The press is heard sooner by the same 1 to 4 ms, no more. Shorter sound is its own work
([AUDIO_SESSION](AUDIO_SESSION.md#review-of-the-smaller-buffers)).

## What it costs

Against late reading in our own player, for the owner to weigh:

| | Price | How it is known |
| --- | --- | --- |
| Latency | A gain of 0.9 to 3.5 ms (flip) or 2.3 to 4.7 (copy) from the read to the picture, more in heavy games. Against it: a repeated picture where late reading has none, for stalls of 1 to 3.5 ms | model, host |
| Processor | 0.3 to 0.8% more emulator work in the middle game for handing rows over, 2 to 7.4% in the worst game of a console. One wake-up a frame, one flip a frame, as today. Writing by rows is the same bytes | guest |
| Memory | None. A flip uses the two pictures our player has. A copy would use one | source |
| Battery | Not known. The work is the same within a percent, but no saving or cost is claimed without an unplugged run | |
| Storage | Under 5 KB a core | host, the built files |
| Upkeep | Five patches that follow each core's revision, and `lab.sh check-sets` over the 950 games after every change of a core or a patch. The two functions are ours alone: RetroArch does not know them | |
| Risk | A game that tears on a unit with long stalls. The count sees every one, so a player can go back to whole pictures for that game by itself | host |

Nothing of this is paid by anything that is installed: RetroArch and its cores are untouched, and the changed cores
exist only in the lab.

## With late reading and pictures calculated ahead

| | Takes off | For which games | Costs |
| --- | --- | --- | --- |
| [Late reading](FRAME_LATENCY.md#late-reading) | 9 to 13.5 of the 18.3 (model). 2 to 5 in a first run on C that pressed too early | Every core on the short queue, in RetroArch as it is | Nothing. Written, off |
| Ahead of the light | 0.9 to 4.7 more | Five cores, in our own player only | The table above |
| [A picture calculated ahead](RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames) | 16.7 of the game's own delay, which the other two do not touch | The cores that play on exactly from a saved state | The frame's work again whenever a button changes |
| [The queue that shrinks](FRAME_LATENCY.md#the-queue-that-shrinks) | 0 to 10.8 in the 60 Hz model | The systems with three images, none of which can race | Written, off |
| [The display engine's scaler](PLANE_DISPLAY.md) | The stretching of every picture, out of the time between the read and the flip: not timed, 1.5 to 3.5 in our player by estimate | Every core that draws with the processor, in RetroArch and in our player | A kernel patch, written, its trial on B owed |

- **Late reading comes first.** It is most of the gain, costs nothing, needs no changed core and works in RetroArch.
  Drawing ahead replaces its timing for the five cores and keeps its memory of slow frames. Where a frame's head
  start would not be shorter than late reading's, the game is shown whole.
- **The scaler and drawing ahead overlap.** Each takes the stretching out of the wait: the scaler all of it, for every
  core and without changing one, drawing ahead six sevenths of it for five cores. With the scaler in place drawing
  ahead gains what the tables say, without it more.
- **They add up with a picture calculated ahead.** The hidden runs hand over no rows. The head start is the hidden
  work and what the shown frame needs. A Mega Drive game would go from 27 + 16.7 for a press to about 13.
- **What is left after all three** is the wait for the game's own read, 8.3 ms on average, and the light's way down
  the screen. Only a faster panel shortens those ([120 Hz](DISPLAY_REFRESH_PROPOSAL.md), if the panel takes it).

## What others learned

- **[Blur Busters' "lagless raster follower"](https://www.blurbusters.com/blur-busters-lagless-raster-follower-algorithm-for-emulator-developers/)**
  (2018): the emulator's picture is shown in slices, each with a flip that does not wait for the blank, just ahead
  of the light. A slice that is late shows as a tear for one refresh. It needs a graphics card that can flip in the
  middle of a picture, and the light's position, which is guessed from the times of the blanks where no counter is.
- **WinUAE** (2018) was the first to ship it, with 4 to 10 slices a picture, and reports a delay near the original
  machine's.
- **GroovyMAME** delays the whole frame toward the end of the refresh and shifts the blank: late reading, by hand.
- **RetroArch** has a frame delay by hand and an automatic one, and run-ahead. The request for a row hook in libretro
  has stayed open since 2018. [Its long delay study](https://forums.libretro.com/t/an-input-lag-investigation/4407/726)
  measures the same stages as [PRESS_PATH](PRESS_PATH.md).
- **[Clock Signal](https://www.github.com/TomHarte/CLK/issues/1145)** discusses the same for its own emulators.
- Nothing was found for VICE, for an ARM handheld or for Linux's display interface without a graphics card.

What is different here: the panel is fed straight from memory, so no flip in the middle of a picture is needed, and a
write is the slice. The panel, its timing and the processor are one fixed set. And where the others accept a rare
tear, this rule gives up the frame instead. None of them names the hole of the half-finished copy, because a slice
that is flipped has none.

## The experiment on a computer

All host or guest. A computer cannot say how long anything takes on the handheld, and this one holds a program up for
more than 4 ms about once in a thousand frames, for up to 29 ms. What it can show is that the parts are right.

| What | Result |
| --- | --- |
| The rule in made-up time | 12 million frames in 30,000 worlds, [above](#what-it-promises-and-the-hole-that-was-in-it) |
| Nine broken copies of the rule | Each found out by the checker: too few rows, half the reach, a late row not counted, on screen after the light, a decision while the refresh before still reads, the same for a finished picture, a forgotten half picture, rows left that the core took back, a flip asked for too late |
| The changed cores against the pinned ones | 950 games, [above](#what-a-core-has-to-do) |
| A core that lies about a row | The probe and the pretend screen both see it |
| The changed cores against a pretend panel | 32 runs of half a minute, 53,754 frames, 57,503 refreshes read: the five cores with a middle and a heavy game each, with a flip and with a copy, then one SNES game with stalls of 1, 3 and 8 ms put into every 20th frame, in four ways. **No refresh showed two pictures that the rule had not counted**, none was left unjudged, and a flip's two pictures were never used wrongly. The rule counted 18 refreshes with a late row, and the light did read two pictures in 3 of them. Torn frames: 3 in the 13 runs with a flip and a lead, none in the 3 with a flip at the last moment, 1 in the 3 as soon as it can, 11 in the 13 with a copy, every one in a run where this computer held a frame up for more than 4 ms. 54 pictures came a refresh late, where late reading alone would have had 83. The stalls put in were learned: the head start grew within the 17 seconds it remembers, and pictures kept going on screen at a smaller gain |

The pretend panel is `core-race --panel model --screen`: pictures in memory that a pretend light reads row by row at the
real panel's times, with the core slowed seven times. Every refresh it read is held against the core's finished
pictures. It must be the frame's own picture if the frame went on screen, else the last one that did. Anything else
is two pictures in one refresh, and must be one the rule counted.

`kernel/rocknix/tests/test-ahead-screen.py` repeats the first, second, fourth and a short fifth row in half a minute.

## On a handheld

**State: nothing has run on a unit.** [The kit](../tools/a53/ahead/kit/KIT.md) is a folder with `core-race`, the five
changed cores and a script, built for the units' processor and started under an emulated one. It plays a game in step
with the panel's real refreshes and works out what the rule would have done. It draws nothing, so the menu stays on
screen. It makes no sound, reads no save, installs and mounts nothing, and writes only below `/run`.

1. **AL1** `sh race.sh look`: the kit's own five cartridges, a minute each, then half a minute each with the pretend
   screen for a flip and for a copy. Ten minutes.
2. **AL2** `sh race.sh game CORE FILE`: ten minutes of a real game, for seven games. The summary says how many frames
   fell behind by more than 0.3, 1, 2 and 4 ms, how many pictures would have come a refresh late and how many torn,
   beside what late reading alone would have had in the same run, and the gain by the unit's own clock.
3. **AL3** `sh race.sh ways CORE FILE`: the same game five minutes in each of four ways of going on screen.
4. **AL4** `sh race.sh busy CORE FILE`: three minutes beside four busy loops, only where the unit's owner agrees.
5. **AL5**, with eyes or a camera: the sweep of A1. The kit cannot show
   that a write reaches the glass at once.

**It goes on** if in every ten-minute run at rest no refresh is torn, no more pictures come late than with late reading
and 36 (one frame in a thousand), the gain is at least 2 ms for NES, SNES and Mega Drive, and the line counter stays
within two lines of itself. **It ends** if refreshes tear at rest that a longer reach or lead does not remove, or if the
gain on those three is under 1.5 ms. [The kit's page](../tools/a53/ahead/kit/KIT.md#what-decides) has both in full.

Every run also times what the player's own scaling of a picture takes on that unit, into ordinary memory, which is
the number missing from [the floor](#the-floor-console-by-console).

What the kit cannot say, and the first presenter has to measure: how long before the blank a flip must be asked for on
this kernel (0.3 ms is taken here, late reading keeps 1.5 for everything), and where in the blank it is taken.

## Build order if it passes

1. **The kit on C,** through the thread that has the unit. Its stall counts set the reach, the lead and the spare time.
2. **A presenter with a flip in bird-play** for one core, Genesis Plus GX or mGBA. The player has the two pictures, the
   flips and late reading's clock already. New are the rule, a scaler that works by rows, and the flip's event. Measured
   with play-trace against late reading in the same player, and with the sweep.
3. **The other cores,** one at a time, each after `check-sets`.
4. **The copy** only if a unit's stalls are rare enough for its hole, and with the display engine's scaler.

Each step is off until its trial has passed, and RetroArch stays the default throughout.

## Repeating it

[tools/a53/ahead/README.md](../tools/a53/ahead/README.md): one script fetches the cores at the build's own revisions,
applies the build's patches and the lab's, builds them, fetches the 950 games at fixed revisions, compares, counts and
makes the kit. Repeated from an empty folder on 2026-12-25 in 20 minutes: all ten cores came out byte for byte as
before, and the comparison gave the table above.
