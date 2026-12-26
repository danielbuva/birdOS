# Does every start end in a running Linux?

**No.** A healthy primary and a working spare can still leave the RG34XX-SP
restarting. If Linux resets early on both routes, START leaves one unfinished
start. U-Boot then clears that evidence just before jumping to the same Linux.
The next attempt begins with zero again. The spare stays idle.

These are hand-written [Blood](https://github.com/anomalyco/blood) models using
`pkg/verify` and small decision tests. They run off the device. Nothing here
ships in birdOS. A successful Linux jump, a working menu and a lit panel are
three different observations.

**The revised checks have not been run.** Blood and Go were unavailable during
this comparison. The `candidate` tests state requirements that the source is
expected to violate. A failing check is intentional evidence to investigate.
The old state counts and zero-difference results predate these changes.

## The loader that is to be locked, 2026-12-25

### Against the final candidate

The original record here identifies `da698e313fec` as built from `3d9a134b7`.
`76b4c0971` is the last change to `lock.c` in that checkout. The relevant
bird-boot and U-Boot sources agree at both revisions and `260f0fda0`. This is
a source comparison. The linked binary and its individual build choices were
unavailable for an independent match. No installation is implied.

Keep four pieces separate.

* The raw candidate includes SPL, BL31, the locked reader and one U-Boot
  rescue. Two front packages share that rescue. [The layout](../../kernel/bird-boot/package.py)
  and [the reader](../../kernel/bird-boot/lock.c) agree on that distinction.
* START is a separate card file. The candidate checkout's system recipe had
  START off. The later recipe supplies it alongside KERNEL. Its ordinary
  Linux configuration stops the watchdog at probe. The late archive,
  trial-watchdog patch and second panel are off in that recipe.
* The later [updater](../../kernel/rocknix/provision/offline.py) excludes this
  candidate from admission and has no fallback loaders enabled. A direct switch
  and a trial with an arm callback have different orders. The trial experiments
  assume that callback or seed the corresponding words and files explicitly.
* The proposed wake program and the alternative update order are design
  experiments. Only the opening for the wake program is in SPL.

### Reading a trace

[split.blood](split.blood) tracks the primary (`extlinux.conf`), second
(`trial.conf`) and spare (`spare.conf`). `which` is a slot number, even when
two files name the same build. `before` is the low nibble saved for this
attempt. `count` and `reading` are the low and high nibbles currently in C.
The byte is `16 × reading + count`. S is `begun` or a wake request, T is
`trial`, W is the effective watchdog. `will_watch` records U-Boot's decision.
The model distinguishes a retained byte from an ignored incoming byte.

| Step | What survives a restart |
| --- | --- |
| SPL charges S on MMC1 | Three watched attempts are possible. A fourth clears S and skips the arm. A refused store can skip the first arm. Assume W off at reset. A permanent stall here can be silent. The session also requires a fresh stage, no wake and a zero physical low byte of C. |
| Opening | A rejected read or a return continues the same SPL. The wake request has already been consumed. A hang with W active returns to ROM. RAM and card validation on resume are assumptions about a future program. |
| Locked entry | A confirmed armed → tried or tried → failed ignores incoming C locally. Clearing S and charging C are separate steps. A refused first charge restarts a live trial. Otherwise W goes off and only an alone START may be called. The caller then ignores even BROKEN. |
| Selector and START | Layout errors can precede slot assignment. Only ODD flips the selector once. BROKEN and EDITED stay on that path. EDITED maps to ODD only for `step_read`. A START failure after selection retains the selector's promise. A missing tiny tree fails the first counted attempt. |
| Unfinished read | Add one unchecked read mark before the ordinary read, shared with the spare. Two saved marks skip to rescue. With a zero low nibble the initial charge already replaced C. At five current marks the rescue reader clears C and blinks. |
| U-Boot read | Add a mark, read and verify the rescue, strip marks, then attempt the deferred write. A failed verification uses the current low nibble. A successful copy can hang before U-Boot charges its own attempt. |
| U-Boot proper | Clamp the whole byte to 3, charge at most 3, arm only below 2 with confirmed write. Only the primary is read. A command failure can restart or blink with C retained. A hang with W off stays dark. A jump clears C before Linux. |
| Linux | A panic can reset independently of W. A hang before probe uses the incoming W. The ordinary probe stops W. The optional patch starts it for T = tried. A successful readiness clear of C and selector settlement can be separated by a cut. |

#### A spare build

A spare lookup needs a promise or a final ODD selector result. It is considered
for ODD below count 4, or at 3 for BROKEN or an alone START. A live trial
skips it. The reader checks the spare START and the store of 4. It does not
establish that the spare ran before. A failed lookup restores the **entire**
pending step. A spare START returning ODD strips a pending U-Boot write.
An ordinary START returning ODD gets no new spare lookup.

The later writer can save the old plain selector before promotion if it carries
both required words. Failure to save it need not prevent promotion. Acceptance
drops the spare before retiring builds. The second selector can contain a
pending build, a failed build or a mirror. If the first is gone the reader may
use any of them. Linux may then promote the running second even with no trial.

#### Update and power cuts

The broad `Split` experiment stages one new release, publishes the second
selector and arms T. After a successful trial the writer may keep the old
selector as spare, publish the first and clear T. When the primary runs with
different records it can clear T and mirror first over second. The shell can
skip settlement for absent or equal content before the watchdog stop request.
`direct_install` instead mirrors an existing second before and after selecting
a new first. A missing second stays absent. Reverting and accepting are
distinct actions. See [handheld.py](../../kernel/rocknix/provision/handheld.py)
and [supervisor.sh](../../kernel/rocknix/stock-root/supervisor.sh).

Cuts can retain or lose words. A torn first, second or spare is represented by
a missing file, with separate word-loss choices. Before and after states
cover unchanged or fully published files. Focused tests also inject frozen
words, a stuck mark bit, a lost count on every reset, a missing selector
and a late watchdog stop. Arbitrary corrupted text, every FAT exchange and
every possible RTC bit pattern are outside the graph.

### What to run and expect

From this directory on a host with the required tools, run the controls
first, then inspect the requirements separately. These commands were **not run**
for this revision.

```sh
blood test --show-output -k control
blood test --show-output -k candidate
blood test --show-output -k split
blood test --show-output
python3 -B steps.py
```

| Group | Expected observation |
| --- | --- |
| `control` | Successful assertions for nearby working cases, including the 0x50 and 0x51 distinction, rejected wake, alternate CRC, aliasing primary and direct switch. |
| `candidate 01–07` | Restart bound, BROKEN reuse, unarmed selection or promotion, blink with alternatives available. The optional pair test checks `uboot-core`. |
| `candidate 08–10` | Assertions fail on accepted controller status or different bytes in a full primary image read. |
| `candidate 11–16` | Dark waits, mixed release, lost trial or mirror stop, high panel line and unclaimed trial watchdog. Case 14 is a control only. No LPDDR3 electrical fault has been established. |
| `candidate 17–20` | A missing boot location pair, mismatched rescue, dropped invalidation and inadequate backup or input validation. |
| Broad and historical tests | Re-evaluate witnesses. The wider cut and hang choices can invalidate earlier proofs. A state limit gives no verdict. No current state count is known. |
| `answers` and `where` via `steps.py` | Intended to agree on the projected C cases. Any difference needs inspection. They do not test post-handoff behavior. |

[checks.blood](checks.blood) prints `VIOLATED` and a trace for a graph
counterexample. A final argument of `false` requires a proof, so these
candidate violations **fail**. Older experiments with `true` require a
counterexample and pass when they get one. The small tests in
[inputs.blood](inputs.blood) and [install.blood](install.blood) use direct
assertions. A compiler error, resource limit or missing tool says nothing
about a requirement. The whole suite is expected to be red.

[Candidate tests](candidate_tests.blood) with `focus` follow one seeded
chain without extra cuts or glitches. `loops` means the configured start
bound was exceeded. Establish an infinite loop by checking that the same
persistent inputs and machine state recur. The broad experiment normally
allows one transient fault, two cuts and nine consecutive starts. Some
tests change those bounds or allow a manual power cycle. Its old-build
filter deliberately covers a narrower set than the focused cases.

### Does the code follow it?

[steps.py](steps.py) compares seven decision projections from [step.c](../../kernel/bird-boot/step.c).
Blood emits counts 0 through 4. The C comparison extends 4 to 255. These
are arguments to the pure decisions. Physical marked bytes are split
before those calls. [lock-host.c](lock-host.c) then runs the locked C
caller on a host with x86-64 START stubs, simulated registers, files,
CRC and terminal exits. `where_to` reports the destination, count, T and W.
The adapter normalizes missing or edited text, tree and promise cases,
frozen T and read sites. The host stops at `go`, a stub entry, reset or
blink. [lock-crash.c](lock-crash.c) separately interrupts reads. Neither
executes SPL, the rescue command, real DMA or Linux.

The earlier comparison recorded 11.9 million projected runs with zero
differences at `76b4c0971`. That historical figure cannot certify this
revision. The original work found the count-3 spare case in `19f01c78c`,
changed it in `db629e847` and retained the read mark across the spare
in `76b4c0971`. Keep those regressions covered.

[marks.txt](marks.txt) covers the pieces listed by [model-marks.py](../model-marks.py).
It omits important inputs including stage and duplicate-image patches,
the ordinary DMA loop, FAT, panel, Linux trial probe and selector writers.
Marks have been left alone. Revisit the source, run the checks and replays,
and inspect the counterexamples before recording new marks.

### Against the map of `43ded73e`

[starts.blood](starts.blood) keeps the earlier one-program session and late
archive experiments, including the proposal to reuse C for a session word.
Those experiments assume a working U-Boot/Linux path and limit permanent
faults. The split candidate uses S. [bytes.blood](bytes.blood) reduces the
decoder to piece availability, exact completion and failure.
[cores.blood](cores.blood) explores the optional pair handoff assuming visible,
ordered shared words. Its counted and uncounted returns differ. The usual
card recipe does not enable that experiment.

## Writing a loader file

[install.blood](install.blood) follows [the writer](../../firmware/bird-uboot-flash.sh)
for the reviewed full-window layouts. The front starts at physical sector
16, duplicate at 512 and shared rescue at 1024. Each emitted window is
a possible cut, including a mixed multi-sector range. The tests cover both
directions across a spanning U-Boot-only file, an older bird-boot and
different dual generations. They also cover a retry with only a high copy,
an acknowledged but missing front zero, and restoring an interrupted window.
A readable header, full-length backup and matching readback do not establish
a complete rescue.

[writes.blood](writes.blood) retains the alternative layout and ordering
experiments. Its default puts a second rescue elsewhere. That is a proposal.
The `other_uboot: false` case exposes the shared-rescue problem. ROM fallback
and sector atomicity are assumptions in these experiments.

### The real script

[write-cuts.py](write-cuts.py) explores the shell writer on a reduced
ten-sector fixture, including changes of target on retries. It treats a
missing rescue separately from a mixed boot and can explore torn sectors.
It does not validate backups. The grouped Blood windows also omit actual
card persistence, physical flush order and the boot ROM's response to
arbitrary bytes. A file replay cannot establish those outcomes.

## Assumed or left out

Neither model executes the upstream ROM, BL31, Linux, a panel or a card.
The inputs represent program-visible results. They group equivalent parser,
cache, transfer, power and file operations. The spare promotion and mirror
paths model published selector records, assuming successful staging and
ordinary file comparisons unless a fault is supplied. No proof covers
arbitrary media contents, electrical behavior, held reset lines, clock
accuracy, cache coherence, elapsed time or the physical screen. A board
measurement and a linked-image check remain separate evidence.
