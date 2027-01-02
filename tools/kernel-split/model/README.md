# Can the split kernel's waiting rules lock up?

A model of [the changed design](../../../docs/KERNEL_SPLIT.md#the-changed-design), checked over every
order of events with [Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no
birdOS build or test depends on it, and nothing in Blood ships.** It checks the design, not C code.

## Result, 2026-12-24 (host)

**No lock-up in the waiting rules.** Every reachable state of up to 4 CPUs with 2 blocks of late code,
and of 2 CPUs with 3 blocks, with a Linux lock, a stop_machine-like request, a core still starting, a
panic, a card that stops and a wrong block: no CPU runs a block that isn't checked and sealed, two
never unpack at once, and whoever waits for a block or a lock gets through or the unit restarts.
The largest run has 11.1 million states and 66 million steps. All runs took 1.5 minutes and about 4.3 GB of memory.

Controls: Codex's case is found (a waiter with interrupts off, a publisher that calls it), and so are
five planted mistakes, among them publishing under a lock a waiter can hold.

**Two gaps in the failure rules.** The page's only limit is "no arrival within 3 s, or a wrong sum".

1. **A miss inside the unpacker hangs.** The CPU waits for a flag it holds, and the bytes did arrive, so
   the 3 s limit never applies. Only the loader's 16 s watchdog ends it. Cure: the flag holds its
   owner's number and a CPU that finds its own restarts at once. A wait for the flag should also have
   the 3 s limit, for a holder that hangs any other way.
2. **A card that stops while nobody waits is not noticed.** A waiter checks the time, but perhaps there
   is none. The background steps need to check it too. Until then the 16 s watchdog is what ends it.

## Version A as built

[built.blood](built.blood) follows the built code ([kernel-split.patch](../../system/kernel-split.patch) at 9823d5be1) where it differs from the design,
up to the moment when the card's driver begins, in a start whose read brings all of the code. [Code that stays on the card](#the-card-while-code-is-still-on-it) has its own file. Up to 3 cores
with 2 blocks and 2 cores with 3, a card that stops, a damaged piece, and a step that needs missing code (up to a million states each).
**It holds, and both gaps above are closed**: the core that finds its own flag restarts, and the thread that checks has the 3 s limit too.

- Code runs only when it is complete and right, and no restart comes without a fault.
- **There are two kinds of threads now.** The first checks the packed bytes as they arrive. The second, two in the code and one in the model, gives way to everything and puts checked
  blocks in place meanwhile. It takes only what the first has checked. Otherwise it could stand still in the middle of a look at the controller
  while the card's driver begins, which is found when that rule is left out. Nobody waits for it: when it never gets a turn, the drivers
  come all the same, and only the spare memory isn't given back (528,000 states). So it may come as late as it likes.
- **Later blocks are packed against what the first ones brought,** so whoever needs a later one brings the first ones in before it. Unpacking without that wait ends
  in a restart for nothing, which is found.
- **A restart can't be canceled.** Linux's own driver for the watchdog may begin in the last half second and set 16 s. The core that gave up looks again
  and sets the half second anew. Without that the unit goes on with a core lost, which is found. The model lets the driver do this once, as it begins.
- **A failed start must stay counted.** The earlier recipe checked the count every millisecond for the watchdog's half second. A clear can come *after* the last check. The old model prohibited just that reset. Allowing it finds `built-count` in 17 steps even with the checks. The guarded implementation below prevents that clear.
- **The drivers start when the blocks before them are checked, before they are in place.** The archive's own wait has to be over (it can sleep between two looks), and the
  thread takes the card with the flag, so that nobody is in the middle of a look at the controller. Each is found when left out. Then `coming` is 0 and nobody
  reads the loader's list or stops the card any more. That it also asks whether a restart has begun is one look more than needed: whoever restarts keeps the flag, or is the thread itself.
- **After the drivers one restart is left: a step that needs missing code itself.** It would hit a mounted card, and the other cores
  run on for the watchdog's half second, so to the card it is a pulled battery (271ffc345 tries it in the emulator). Only `order.py` rules it out, by keeping all of the step in
  front. Without that fault no restart comes after the drivers (201,000 states).
- **The second thread unpacks without the flag and with interrupts on**, so a core in missing code may bring in the same block meanwhile. That is safe
  because of two rules, each found when left out: it has memory of its own, and with the flag it looks again whether the block is there
  already. Otherwise it would write over code that runs.
- Each run ends: with all code, the drivers and the spare stacks given back, or with a restart.
- The other rules left out are found too: the last piece counting before controller and card say so (the card's driver then comes while the read still ends),
  "was all of it sent" asked after reading instead of before (a restart for nothing), one try only, the message before the timer (harmless as long as somebody looks at the watchdog), drivers at once,
  no limit for the thread that checks, stacks given back without a call to every core.

A core that needs missing code while it waits for some restarts too, and neither thread runs on core 0. Read, not modeled: the held drivers
register in the order of their calls, the stacks may go only because every core is up before the threads start, and
two may write what the blocks were packed against at once, since both write the same. Assumed: checked bytes stay right in memory and
unpack (`split.py` tries that), and a core that waits gets the flag within its 3 s, since whoever has it has interrupts off and does one block.

## Waking the first two workers

With [first-blocks-ready.patch](../../system/first-blocks-ready.patch), each of the first two independent blocks has
one worker and its own completion. The worker can wait for that signal only
if the first check covers its block. Another core can still unpack it on
demand. Whoever checked the block first, the checker walks the entire prefix.

[first_tests.blood](first_tests.blood) follows a successful read with zero,
one or both blocks in that prefix. It allows a demand at any step. Both
workers finish in every order across 326 states and 874 steps. Two changes
each leave a worker asleep forever in eight steps. One loses a signal sent
before the worker waits. The other waits beyond the prefix. The check assumes
Linux's completion semantics and that each runnable worker gets a turn.
It says nothing about how soon a worker runs.

[files-ahead.patch](../../system/files-ahead.patch) gives the thread that reads the card
an ordinary rank instead of a real-time one. The rules here don't depend on that rank.
A core in missing code reads and unpacks it by itself, and whoever holds the flag has
interrupts off until it gives it back. The patch also unpacks the second archive in a
thread of its own. `/init` raises that thread's rank before it waits for it, so other work
can't hold it back for good. This was read beside the model and is not a case in it.

## The card while code is still on it

[card.blood](card.blood) leaves two blocks on the card. Two cores may
need either of them at any step. The driver checks the switch, speaks to
the card and takes the controller. It can make two more requests, including
a write over the code or a reset. The background reader gives up the host
between blocks and between retries. A driver that must read the remaining
code first has its own limit.

The counts below include the split-kernel card guard. The tests also
put back the old scan, the old retry limit and the lost return value, one
at a time. The old scan can lose the disk even if every read succeeds.

With no fault, all 18,837 states are safe. With up to two faults there are
254,360 states. With a card that brings nothing right there are 8,435.
Each change in this table has to produce its own named failure.

| Rule | Without it |
| --- | --- |
| The driver leaves the controller alone until it takes it in one go | A core that the setup needs waits for a card that nobody can read, and the start ends though nothing failed |
| What it asks the card before that, it asks with the flag | Two use the controller |
| The card is selected again before the flag is given back | Who reads then gets nothing, and the start ends though nothing failed |
| The stop command after a failed read is sent in one go | An interrupt beside it that needs code ends the start, with storage mounted |
| A read between CMD55 and its other half mends both | The read takes the place of the driver's command |
| The driver's own request ends first | Two use the controller |
| Then the controller is asked for one more interrupt | The driver never hears that its request is over |
| A reader sends the stop for the driver's thread | That thread's core waits for the code, and the restart hits mounted storage |
| Who writes to the place of that code waits until it is read | The code is gone |
| Before a reset of the card all of it is read | A core that needs it meanwhile waits for 3 s, with storage mounted |

**With the card at 1.8 V** ([card-1v8-split.patch](../../system/card-1v8-split.patch))
a request can hang. The driver has a limit for it, and its thread sets up
the controller again. With no fault there are 18,837 states, with one
102,036, with two 299,376 and with a card that brings nothing right 8,435.

| Rule | Without it |
| --- | --- |
| A reader ends a request that hangs, and doesn't leave that to the limit | The core that would run the limit is the one that waits for the code, and the restart hits mounted storage |
| All missing code is read before the controller is set up | The driver's thread needs some meanwhile, with the same end |
| Nobody reads until the stop command after that is through | Two use the controller. It takes a request that hangs and a failed attempt to read the remaining code before the reset. What the read brings is checked, so no wrong code runs |

**The switch and the reads can fail independently.** One negative
sample need never be followed by an interrupt. Three old paths are enough
to break the rules in [card_tests.blood](card_tests.blood).

| Rule taken away | Shortest failure in the model |
| --- | --- |
| Look again before powering off an absent boot card | The scan ends with no disk in 11 steps |
| Allow a seventh attempt for a block needed now | Six unanswered reads end a start in 20 steps |
| Act on a failed read before a reset or write | The driver goes ahead while code is still missing in 14 steps |

With the rules back in, these are exhaustive state counts for the fast
card. Each row includes all smaller numbers of negative samples and, for
bounded faults, all smaller numbers of faults in any order.

| Negative samples | Faults | Ordinary requests | States |
| ---: | --- | ---: | ---: |
| 1 | One, anywhere | 2 | 102,883 |
| 3 | Two, anywhere | 2 | 305,214 |
| 3 | Six, anywhere | 2 | 3,748,958 |
| 3 | Six missed reads of missing code | 2 | 2,419,560 |
| 4 | Seven missed reads of missing code | 2 | 3,740,396 |
| 4 | No further read of missing code works | 2 | 3,631,101 |

“Anywhere” shares one allowance among the first read, the driver
taking over, ordinary requests and reads of missing code. An ordinary
request can hang. The driver can have to set up the controller again.
A bad first read must still fail verification. After that check,
three negative samples and six faults in any order must leave the
first start working.

The tests check safety and progress. A run can stand still at any step.
Work already due must eventually get a turn. A new request or a new need
for code is optional. Every run reaches a disk with all the code checked
or calls for a restart. An overlapping write can fail. A reset must
wait for the code or ask for a restart.

The proof counts attempts, not elapsed time. It assumes that a working
controller makes progress within the time limits, and that the driver and
everything needed to read a block are already in memory. It leaves out
registers, changes of clock, sleep and power off. The emulated board
checks the actual timeouts and follows the watchdog through the next
start into the whole kernel. That still needs a readable card.

## Which core has the last word

[The RTC change](../../system/split-card-count.patch)
keeps a late clear from undoing a restart. [The small model](count_tests.blood)
expands the restart and clear in [built.blood](built.blood). A writer marks
itself present before asking if a restart has begun. The first core to
restart marks that fact before checking for a writer. Both exchanges are
full barriers. An earlier writer gets its store through to the RTC, reads
back and releases its flag. A later writer gets `EBUSY`.

There are 31 states and 46 transitions. Letting a new writer in, counting
without checking an existing writer or dropping the readback each loses the
count in 8 or 9 steps. A reset is possible immediately after any change
once the timer is armed. One recheck can make the count good again, but
the proof never needs that recheck.

The model assumes working clocks and a working RTC. A single store and
readback in resident code with local interrupts disabled must finish in
under 1 ms. Linux bounds the wait even on broken hardware. The proof
covers the RTC driver, not writes from outside Linux.

## At the limit after the card is mounted

[The shutdown model](close_tests.blood) expands one exit of
[the card model](card.blood). The thread has released the controller
after the 16th failure. PID 1 is listening, owns a deleted file and
may have started a reboot independently. The file still owns space
after a sync. The last close releases that space. Assume that a
shutdown which can finish does so before the deadline and that its
storage operations work. There is a separate step for a stuck
shutdown. A halt in the kernel itself is outside the model.

[The background reader](../../system/split-card-close.patch) can
request an orderly reboot. The notifier forces the whole kernel
after shutdown, even if PID 1 cleared the count. A stalled listener
still has a deadline. All 21 states and 33 transitions pass. Without
the request the old immediate reset can interrupt writable storage
in one step. Skipping the last close can strand space even at a clean
unmount. Omitting the notifier can lose the whole start. Removing the
deadline leaves the stuck case without a way out.

The proof concerns the order of events. A core that cannot proceed
in an exception, a stopped PID 1 and disappearing media make clean
shutdown uncertain. A boot test with a fresh exFAT volume and an
independent walk after recovery checks the actual file and disk
operations. See [how to run it](../../cloud/README.md#the-boot-card-during-the-split-start).

## The early archive in two

[second.blood](second.blood), 2026-12-28: the second early archive lies among the late blocks, `/init` waits for it, makes its files, and storage comes after that.
A card that stops, a damaged piece, an `/init` that hangs and one without memory to unpack (1,061 states).
**It holds.** `/init` gets only bytes that were checked, no restart comes without a fault or with storage mounted, and each start ends: with storage and the packed bytes given back, or with a restart.

| Rule | Without it |
| --- | --- |
| The drivers wait for the archive too, not only for the blocks | The card's driver begins while the loader's read still runs |
| `/init` waits until it is checked | Files are made of whatever is there |
| Its packed bytes go only after `/init` has given it back | The same |
| It can be opened once | Somebody else gives it back, and `/init` finds nothing |
| A look at bytes that aren't there yet is no fault while the read goes on | A restart for nothing |
| `/init` has a limit of 10 s | A start that hangs there stays dark: by then Linux has stopped the loader's watchdog |
| `/init` ends that limit before storage | A restart with storage mounted |

Read, not modeled: that blocks behind the archive are checked after it is a matter of time, not of safety, since a core that needs one brings it in itself.
The loop that unpacks and reads ahead gives the same bytes (`tools/system/check-zstd.sh`). The one call that waits for all late code comes once, whichever of the two is ready last.

## The middle part, unpacked while Linux starts

[middle.blood](middle.blood), 2026-12-28: `START`'s second core unpacks [a part of Linux](../../../docs/KERNEL_SPLIT.md#while-linux-starts) that already runs on the first one. Two pieces, each damaged, the part of another build, a card that stops
and a second core that the firmware refuses, in every order (28 to 137 states each). **It holds with the rules below, all of them in the code.** The first two are for the end of a start: no wrong code runs without them either.

| Rule | Without it |
| --- | --- |
| All of it is in place before the card's driver begins | A damaged piece that nobody has needed is found by the thread at the end, and the restart hits mounted storage. Rare: a start needs every piece, as far as counted |
| The page where the second core tells how far it is stays reserved also when that core was refused | Linux may give the page away and then reads something else there: a restart though nothing was wrong |
| A step counts when the one after it has come | The last words may still be on their way, and a whole piece looks damaged |
| A piece is told only after its sum was compared | Wrong code runs |
| Linux compares the head's sum with its own | Code of another build runs |
| Who waits for a piece has a limit | A card that stops leaves the start hanging |
| The loader's memory goes back only at the end | The second core still uses it |

Read, not modeled: the caches between the two cores and Linux's first steps with its own off, and the same bytes once more for U-Boot.

## Instructions changed before they are there

[edits.blood](edits.blood), 2026-12-28: Linux changes some instructions of late code before that code has arrived. The change is remembered, and goes in when the block does. One word, three changes and the block, in every order (60 states).
**It holds:** the word that runs is always the last one written. Left out, each of these is found: both take the same flag, a change looks again with the flag whether the block has come,
remembered changes go in before the block is sealed, and later ones go Linux's ordinary way.

Read, not modeled: that the list has room for all of them, which `audit-settled.py` counts. The first two blocks are packed against nothing, so no block waits for more than in [version A](#version-a-as-built).

## How progress is judged

Blood lets a run stand still only where no action is possible, so an optional action, such as one more CPU
running into a late page, would count as one that must come and could hide a hang. The progress pass
therefore adds "nothing happens" to every state (`Rules.idle`). The safety pass runs without it, so that a
state with no action still shows. All results above are with it; adding it changed none of them.

## Run it

Two runs of a million states and more need the longer time limit. Blood 0.0.30 (tag `v0.0.30`, early pre-alpha). In a container or throwaway directory, not on a handheld:

```sh
blood pkg lock
blood test --show-output --timeout=600
```

`Expect.Unsafe` and `Expect.Hangs` are runs that have to fail.

## Assumed or left out

- **Memory ordering, caches and TLBs.** Steps happen in program order and every CPU sees them at once.
  [The module test](../publish/publish.c) and a handheld answer that.
- **Time.** "Restarts" is checked, never "within 3 s". The limit is taken to pass only when the card
  has stopped. A step's 1.3 ms is not checked.
- Entry, the exception path, the unpacker, panic and restart are all in front. That list is taken as
  complete, apart from the planted miss inside the unpacker.
- Each block is published as soon as it is unpacked. One sum over the whole late part was not modeled.
- Blocks are unpacked in order. Pages that straddle two blocks, the decoder's history, SError and FIQ,
  DMA and the card driver are not in it.
- "Whoever waits gets through" assumes that a lock is released, interrupts come back on, and a CPU that
  keeps finding the flag free takes it sooner or later.
