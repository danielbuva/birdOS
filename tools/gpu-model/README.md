# The Vulkan driver and the graphics chip

A model of how PanVK (Mesa 26.3.3, the coming Vulkan add-on's driver, not on `main` yet) hands work to the Mali-G31, checked over every
order of events with [Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test
depends on it, and nothing in Blood ships.** Written by hand from the source. The handover was compared with [a real chip](#the-handover-on-a-real-chip).

- [handover.blood](handover.blood): one recording given to the chip three times. The processor clears the job headers and
  puts the tiler's descriptors back, flushes its cache and submits. The chip reads a header, works, writes "done" into it.
- [events.blood](events.blood): set, wait and reset. In this driver an event is a kernel fence, handled at the submit.
- [indices.blood](indices.blood): when a draw's indices may be looked through for the lowest and highest, and how long the
  OpenGL driver may remember the answer.
- [chain.blood](chain.blood): the jobs inside one batch, some of which complete the draws after them.
- [pixels.blood](pixels.blood): one pixel under three draws of every kind, and when a draw may test and change its depth or stencil.

## Result, 2026-12-26 (host, on no handheld)

"In flight" means that a program submits a recording again before its last run has ended, which Vulkan allows with
`SIMULTANEOUS_USE`. Upstream's driver never looks at that flag for this chip.

| The recording holds | Upstream, in flight | With patch 0040 | With a wait before the clearing | Submitted again only after its end |
| --- | --- | --- | --- | --- |
| Events alone | **Fault** | Holds | Holds | Holds |
| Compute jobs | **Fault** | **Fault** | Holds | Holds |
| A picture | **Fault** | **Fault** | Holds | Holds |

- **The last fault of the Khronos tests** (`none_set_reset`) is reached in 14 steps: the processor clears the header for the
  second run, the chip then ends the first and writes "done", and starts the second with "done" in its header.
  The queue's order doesn't hide it, because it orders the chip's jobs and not the processor's writes.
- **Real jobs have the same fault, and pictures a worse one.** The tiler's descriptors are put back while the first picture
  still fills or reads its tiles. Then that picture can be wrong, with or without a fault line.
- **A repair for all three:** wait for the queue's last fence before the clearing, only for recordings made with
  `SIMULTANEOUS_USE`. All others pay nothing. A program that does use it loses the overlap, so for events alone
  0040 stays the better one. Written as patch 0041, which waits once for each submit of such a recording. That is enough:
  every job waits for the one before it, so the queue's last fence covers the whole last run.
- A wait *after* the clearing isn't enough. So as a trial on the chip it tells this fault from one in the caches.
- Set, wait and reset in the queue's order are right, also repeated: a wait always finds a fence, and "set" is never told early.
- **"Reset" is told early:** the event reads as reset as soon as the command is submitted, while the work before it still runs.
  A program that takes "reset" as "that work is over" is misled. Upstream too. No program that does this is known.
- A batch that waits for an event which the program sets only after the submit is refused by the kernel, and a release build
  of the driver ignores that. A comment in the driver says that Vulkan forbids this. Not checked in the specification.

Needed, each found when taken out: the flush after the clearing, each submit waiting for the queue's last fence (all pictures
of a program share one tiler heap), and the job holding the memory of a header of its own.

### The handover on a real chip

Mali-G31 of an RG34XX-SP (A, 2026-12-27), a recording sent again while it still runs, 20 runs of each. "Fault line" is the kernel's `DATA_INVALID_FAULT`.

| The recording holds | Upstream | With patches 0040 and 0041 | Wait before the clearing | Wait after the clearing |
| --- | --- | --- | --- | --- |
| Events alone | Right, fault line in 19 | Right, no line | Right, no line | Right, fault line in 20 |
| Compute jobs | **Wrong** and a fault line in 20 | Right, no line | Right, no line | **Wrong** and a fault line in 20 |
| A picture | **Wrong** and a fault line in 20 | Right, no line | Right, no line | Right, no line |

- **The model's order is confirmed:** the wait has to come before the clearing. Without cached mappings upstream's result is the same, so the
  processor's cache isn't the cause.
- **In one place the chip was kinder than the model:** a picture with the late wait. The model finds a fault there when the clearing falls into the
  short time in which the first run still fills its tiles. The 20 runs never showed it. Whether that is luck of timing or a mistake in the model
  isn't known, so the late wait still counts as wrong.

### One pixel's depth and stencil

Draws without a fragment program (a clear in the middle of a picture) were marked "strong early" in Mesa 24.0.9, which doesn't wait for
the draws before them. An earlier draw whose program decides late then puts its older value on top.
[Our repair](../../docs/MESA_REPAIRS.md) (2) marks them "force early".

| Strong early for | Result, over 46,656 triples of draws |
| --- | --- |
| No draw (the repair) | Right |
| Every draw without a program | **An older depth or stencil stays**, in 3 steps |
| Only those whose test always passes | **The same.** Such a draw asks for nothing, but its value has to come last |
| Only those that neither test nor write | Right, and there is nothing to gain |

That "strong early" doesn't wait is Mesa's own later text, seen on no chip yet.

### Indices

| Looked through by | Written before the recording | Written before the submit, or between two | Written by the chip before the draw |
| --- | --- | --- | --- |
| The processor at the recording (`cpu_index`, patch 0036, off) | Right | **Old range** | **Old range** |
| The processor at each submit | Right | Right | **Old range** |
| The chip in the draw's own chain (upstream) | Right | Right | Right |

- So a switch for all programs has to stay with the chip. Looking at the submit is right only where the driver knows that
  nothing on the chip writes the buffer.
- **`cpu_index` can also crash a program:** it keeps the memory's address when the index buffer is bound. A program that
  unmaps the memory before the draw, which Vulkan allows, has it read there. It should look the address up at the draw.
- **OpenGL (Mesa 24.0.9, [mesa-index.patch](../system/mesa-index.patch)):** ranges remembered in bytes are right for everything the
  processor writes, also partly. Remembered in indices, as before the patch, an old range is reached in three steps.
- **Left open there, and in Mesa 26.3.3:** indices written by a shader or by transform feedback don't make the driver forget. No game
  that does this is known. It holds if binding such a buffer for writing by the chip forgets its ranges.

### The jobs inside one batch

Some jobs write into the draws after them: they look for the index range and complete the draw (`chain.blood`).

- One job shared by many draws (patch 0038) is right, also for a draw that is added to it later, behind other work. The chip
  gets a batch only when its recording has ended, so it never sees the shared job half written.
- What protects the draws is that the chip reads no further than such a job until it has ended ("suppress prefetch").
  Without that it draws from a job it read too early, whatever the draw waits for. With it, even a draw that waits for
  nothing is right, and so is the second shared job, which doesn't wait for the heap to be set back.
- A job that copies descriptors has no such stop. Upstream only the first draw of a batch waits for it: a later one can start
  before its descriptors are there. Patch 0037 cures that.

Read in the source, not modeled: every draw has descriptors and constants of its own, and a second run writes the same values
again, so one job may complete many draws at once.

### Old depth, loaded again: measured on the chip, not modeled

A pass that goes on with a picture first loads the depth the last pass left, in every tile (`ALWAYS`) or only where something is drawn (`INTERSECT`).
By the driver's reading both are right. On a real Mali-G31 (B, 2026-12-26, random scenes drawn in one pass and in several, compared bit for bit):

| Driver | Loads with | One load after the clear | Two and more |
| --- | --- | --- | --- |
| OpenGL, Mesa 24.0.9 | `INTERSECT` | Right, 240 scenes | **Old depth gone in some tiles**, 16 of 24 kinds of framebuffer |
| OpenGL, Mesa 24.0.9 | `ALWAYS` (our repair) | Right | Right, 2,400 scenes |
| Vulkan, 26.3.3 | `INTERSECT` | Right | Right, 640 scenes |

- So for OpenGL a model has to take "a tile that a loading pass has written can be loaded again with `INTERSECT`" as **false**. For Vulkan it held.
  A pass doesn't go wrong by itself: it leaves a depth that the next load can't use.
- Not the cause, each tried alone without changing one pixel: loaded pixels counted as clean, clean pixels not written back, color and depth in the other order.
- What the two drivers do differently isn't known, so there is nothing to explore yet. A model that only repeats the table would prove nothing.

## What it leaves out

- Wrong contents of a job, shaders, page faults, the chip's own caches, a fault and the restart after it.
- What is in descriptor tables. That "suppress prefetch" does what its name says is taken from the driver's use of it.
- More than one recording between two runs of the same one, and other programs on the chip. The kernel gives each
  program its own memory.
- That the kernel already puts the next job into the slot's second register while one runs. The chip still
  starts it only after the first has ended.

## Run it

Blood 0.0.21, in a copy or a throwaway directory. A few seconds:

```sh
blood test --show-output
```
