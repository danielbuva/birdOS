# Does every start end in a running Linux?

Models of the loader, checked over every order of events with [Blood](https://github.com/anomalyco/blood)'s
`pkg/verify`. **A side check: no birdOS build or test depends on it, and nothing in Blood ships.** It checks a model
of the code, not the code. The loaders' own checks run the built files ([uboot-fast/check](../../kernel/uboot-fast/check)).

- [starts.blood](starts.blood): from the boot ROM to a running Linux, over as many restarts as it takes. The first stage with
  [`spl:card-session`](../../docs/BOOT_ROM.md#written-splcard-session), [bird-boot](../../kernel/bird-boot/README.md), U-Boot
  behind it, the shared count of unfinished starts, the watchdog and the archive that arrives after the jump.
- [split.blood](split.blood): the loader that is to be [locked](../../docs/LOADER_LOCK.md), [before it is written](#the-loader-that-is-to-be-locked-2026-12-25).
- [lock-host.c](lock-host.c): the locked part's real `lock.c` on a PC, one start from every situation. The host test [chain.c](../../kernel/bird-boot/check/chain.c) plays start after start with it and needs no Blood.
- [fault_tests.blood](fault_tests.blood): 25 kinds of fault, each alone and with every other, and six of a broken clock chip or watchdog. [Result](#every-fault-alone-and-in-pairs).
- [candidate_tests.blood](candidate_tests.blood), [inputs.blood](inputs.blood) and [install.blood](install.blood): one test for each [finding](#findings-2026-12-26) of a second reading, and controls beside them.
- [writes.blood](writes.blood): a loader file being written, the power cut anywhere and the write tried again.
  [write-cuts.py](write-cuts.py) does the same to the [real script](#the-real-script).
- [cores.blood](cores.blood): two cores that unpack the kernel. It follows `pair.c` and `start.S`, which are off.
  With `MIDDLE` (off) the second core goes on unpacking under Linux: [its own model](../kernel-split/model/README.md#the-middle-part-unpacked-while-linux-starts).
- [forms.blood](forms.blood): which of a build's [two kernels](#which-of-the-two-kernels) `START` takes, over whole chains of starts. [forms.py](forms.py) asks the real code the same.
- [bytes.blood](bytes.blood): one core that unpacks what has arrived (`unpack.c`), with a mark in front that counts before the first byte is there.
  The subtraction that went below zero then, and started U-Boot (fixed 2026-12-24), is found in one step.

## Result, 2026-12-24 (on paper, no handheld and no loader file)

One thing broken for good, the same at every start, and one failure on top of it that happens once. Everything today's start
needs works. **The loader on A always gets to Linux**, in at most a few restarts. Of the pieces that are off:

| Found | State |
| --- | --- |
| The ROM's card session is taken again at every restart. If it is good enough for the first stage's read but for none after it, U-Boot can't be read either, and after three starts the light only blinks. Today's set-up would have worked | Done in the patch (8452c2c6): **no session while the count of unfinished starts is not zero**. With it the model holds |
| Late archive: bird-boot finds something odd after the archive's read began (a damaged kernel) and reads U-Boot while the controller still sends. That read fails, costs a restart, and U-Boot then starts without its watchdog | Done in bird-boot: treated like a broken read, a restart at once. With it the model holds |
| A first stage that hangs in the session stays dark at every start, as nothing watches it | Done in the patch, 2026-12-25: the stage writes a word of its own into the count's place and starts the 16 s watchdog before it asks the card. The start after a hang sees the word and takes the set-up from CMD0. **With it the model holds**, also for a hang at the stage's own read and with the late archive. bird-boot writes its count over the word, so on a unit whose session always hangs every start takes 16 s longer. Without the watchdog, or with nobody asking for the word, it is found |

## The loader that is to be locked, 2026-12-25

**A design on paper. Its [decisions are written](#does-the-code-follow-it) since 10:49 UTC, off and on a branch.** One update from an old build to a new one, over as many starts as it takes: the locked part, each build's `START`, the count,
the trial word, both selectors, an update or a selector cut anywhere, and the wake from the deeper sleep. The new build's `START` can be missing, damaged, refused,
give up or hang, its Linux can hang (always, or only behind `START`), its kernel can be damaged. The old one's `START` can break later. On top come one failure of any
step and two power cuts, which may empty the clock chip's words. **Rule:** every start ends in a running build, and nothing goes on with wrong memory.

**It holds, in at most 2.2 million states, with these rules** and the [limits below](#findings-2026-12-26). Each one left out is found:

| Rule | Without it |
| --- | --- |
| **`extlinux.conf` names the old build until the new one has started once.** The trial reads a second selector. The new build then writes `extlinux.conf` | See below |
| The trial word is used up before the new build is read | It is tried for ever |
| `extlinux.conf` can't be read: the locked part reads the second selector. **Before `extlinux.conf` is written, the second one names the build that runs now**, not the one to come | U-Boot reads the same broken file and gives up. With the build to come in both: going back to a build from before the split, and a cut in that write. It has no `START`, so nothing starts |
| A build started from the second selector counts as one that U-Boot can't start, whatever its head says | An unfinished start goes to U-Boot, which reads the broken `extlinux.conf` |
| `START`'s head says if U-Boot can't start this kernel. Then an unfinished start tries `START` again | One failed read ends in the blinking light |
| Every start raises the count and only a build that runs clears it, also behind U-Boot. At 5 the light blinks, and the count is cleared first, so the next switch-on starts over | Cleared never: every later start stops at once. No stop, or a U-Boot that clears it before Linux: a build that can't start restarts for ever |
| **After an unfinished start another build may stand in for a `START` that is no good, but only one that has run,** named by a selector of its own | See [below](#a-spare-build) |
| First stage under the watchdog from the start, up to three starts in a row that end in it | Once is too few: switched off in there, then one hang, and it stays dark |
| It is also watched when the count is not 0 | One hang after an unfinished start stays dark |
| Its own word never goes over a count. **Best in a place of its own**, the wake's word, which is cleared before | A `START` that hangs is tried for ever. In the count's place a start with a count can't be counted, so memory that never comes up restarts twice a second for ever |
| Memory or a rail that fails is counted too, and the fourth start in a row blinks at once and clears the word | It restarts for ever, or stays dark |
| The clock chip keeps no word: nothing is watched, nothing restarts by itself, and a build that U-Boot can't start is tried by `START` all the same | Such a build never starts |
| Wake: its word is cleared before anything is read, and the watchdog runs until Linux has it | A wake program that hangs is dark, or tried for ever |
| Wake: the program clears the first stage's own word | After a few sleeps the first stage is not watched |
| Wake: it checks RAM and that the card is unchanged. Otherwise an ordinary start | Linux goes on with wrong memory, or writes old folders over a card that a computer has changed: saves can be damaged |

#### A spare build

One build that has run, named by `/extlinux/spare.conf`. The updater writes it, and without it all is as before. **The model holds with these rules,** also with a spare that hangs or gives up:

| Rule | Without it |
| --- | --- |
| The spare has a selector of its own | `trial.conf` can name a build that was never tried (power cut before the trial's word, or the word lost) or that failed its try. If its Linux hangs, nothing restarts it: the watchdog stays on only in a try |
| It starts for a chosen `START` that is no good, or at the count 3, whatever is wrong | A person who switches off once during a start gets another build. Without the 3: a build that never starts, beside a good spare |
| Before the count 3, only if the selector says `bird.start=1`, or none names a kernel | A build from before the split has no `START` and would never start again |
| The count 4 is written, and holds, before it starts. At 4 it is U-Boot's turn, at 5 the light | A spare that hangs is started for ever |

**Nothing starts any more, the spare neither** (it hangs, its Linux hangs or restarts, it gives up, or it can't be read; `START` damaged, U-Boot no way out): every round ends in the blinking light after 8 starts at most,
one failure included. The next switch-on begins again at the top.

The blinking light counts as the end of a chain. Nothing uses the spare twice before that or before a build runs.

**A second copy of the loader:** a first stage that can't read its own images may take the other copy's only if they are its own file's, so it carries their checksum.
Between the two writes the copies differ, and with "any whole ones" it can start another file's images.

The thread for the loader's safety took this order, with its loader part written in 2cdb5043 ([its design](../../docs/LOADER_SAFETY.md)). Read against the model: the same, and the second row is in its design since.

**The other order, `extlinux.conf` = new and `previous.conf` = old,** ends dark if the new build hangs and then one start of the old one fails: U-Boot only knows
`extlinux.conf`. It holds if the locked part then stays with `previous.conf`, the old build puts itself back before it clears the words, and arming comes before switching.
Even so **it can't hold when the words are lost** (an empty or pulled battery): nothing knows of `previous.conf` any more.

### Against the final candidate

`da698e31`, built from 3d9a134b7, on no card. 2026-12-25: every row of [where each failure ends](../../docs/LOADER_PATHS.md#where-each-failure-ends) read against the model, `lock.c` and the first stage's patches.
**No row ends elsewhere than in the model.** A later reading found what neither says: [Findings](#findings-2026-12-26).

| Row of the map | Here |
| --- | --- |
| Boot ROM: one copy or both without a first stage | `writes`, and the [real script](#the-real-script) |
| First stage: a session that hangs, images from the other copy, three starts in a row that end in it or BL31, no word in the clock chip | `split`, `starts` and `writes` |
| Locked part: all rows | `split`, as it was then. [steps.py](steps.py) runs this `lock.c`: 0 of 11.9 million runs differ |
| BL31 found no power chip | Read only: one restart. The next start has a count and goes on without asking for the chip |
| `START`: gives up, restarts, hangs, its Linux hangs | `split`. The second core is in `cores` |
| Switched off in order before Linux has said that it runs (`bird-init` clears the count, since 539b21993) | `split`, at any start, also in a try and with the spare. The trial's word stays, so a try that was switched off counts as failed |
| U-Boot at the count 0, 1 and 2 | `split`. From 2 on it isn't watched, so what hangs there stays dark until a person switches off and on |
| The opening for the deeper sleep | `split`, with a wake program that isn't written. One difference: a bad program goes on into an ordinary start here, and restarts first in the model |

**The file's own numbers,** counted from its bytes: both copies are the same to the byte and end before sectors 512 and 1024, both checksums that the ROM asks for are right, so are those of BL31 and
the locked part that the first stage carries for the other copy, and U-Boot's in the locked part. The writer knows it as a locked part.

**Not shown by any of this:** wrong bytes in BL31 or the locked part (nobody looks, only the order of the writes keeps them out), a first stage that is whole and wrong, and all that only a handheld can say.

### Findings, 2026-12-26

A second reading of `da698e31`, against the source, by somebody who had not written the model. It splits the steps finer: the first stage's word, the
trial's, the count and the deferred count are written one after the other, a selector's *odd*, *edited* and *can't be read* differ, U-Boot counts before it sets the watchdog, and Linux clears the count
before it settles the selectors. `step.c` and `lock.c` still answer as described: 10,752 answers and 11.9 million whole runs, none differ.

**Repaired since, 2026-12-26, on a branch with the [new rule](../../docs/LOADER_LOCK.md#how-a-chain-of-failed-starts-ends), in no loader file:** 01, 02, 03 but for a count that is lost at every restart, 04 in one core, 06, 07,
and 11 where the hardware works. The tests named "repaired" run each with its repair and without it, and without it the fault is back. 08, 09 and 10 are finer than the model: read only. The tests named "finding" show what is left.
They pass while it is so. The table is about `da698e31`.

| # | What happens | What it takes | Verdict |
| --- | --- | --- | --- |
| 01 | A build whose Linux panics or hangs before the watchdog driver restarts for ever. `START` counts 1, U-Boot clears it right before the same Linux. The spare never gets a turn. `START` needn't be damaged, as was written here before | One | **Code**, locked part |
| 06 | `extlinux.conf` can't be read: neither the second selector nor the spare is asked, and U-Boot reads the same file. Only a file that is missing or odd leads on | One bad place on the card | **Code**, locked part |
| 07 | A whole `START` says that its kernel is damaged: U-Boot, which can't start it either, then the light. The spare isn't asked. The same with a person's own selector and a U-Boot that fails | One damaged kernel file | **Code**, locked part |
| 02 | A hang between the locked part's last write of the count and U-Boot's first comes back for ever | The jump itself hangs each time | Code, unlikely |
| 04 | No count and `START` says broken: U-Boot is read all the same, with a controller in an unknown state. The same with the second core, which is off | Clock chip and `START` | Code, two faults |
| 05 | `extlinux.conf` gone, and the second selector names a build that failed its try, or whose word was lost: it starts, unwatched | Two faults | Code. **Not a fault:** that this build is then written into `extlinux.conf`, as it runs by then |
| 08 | The slow reader takes the end of a read for good though an error came with it, and never looks at the card's answer. Checksums cover `START` and U-Boot, not folders and selectors | An error at the last words | Code, small |
| 09 | The DMA reader asks for less than the first stage's: a descriptor's error, an error while it stops | The same | Code, small. **Too strict:** a read that ends late but whole, and the missing receive interrupt |
| 10 | The first stage asks for the checksum only of the other copy | Wrong bytes that the card calls right | By design, open |
| 11 | Dark until a person switches off and on: the first stage's fourth start in a row, U-Boot from the count 2 on. Also with a clock chip or watchdog that doesn't work | Three failures, or broken hardware | By design: nothing could end a loop there |
| 03 | A clock chip that loses the words, or a bit of them: a read that hangs comes back for ever | Broken hardware | Can't be helped without another memory. The marks could be read back |
| 12 | Kernel, archive and tree of a selector can name different builds | A person's edit | Not the writer's: it writes the whole file. `START` could ask |
| 13 | 1 GB of memory: a try is used up without the new build | Another unit | `START` can be replaced. One built for 1 GB runs there, and only there ([other handhelds](../../devices/README.md)) |
| 15 | A data line that stays high passes for an awake screen | Unproven | Not in the locked part |
| 16 | With `trial-watchdog.patch`, which is off, a word that says *tried* and no second selector, or the same one: nobody stops the watchdog. Without it, a try that hangs after the driver has started stays dark | The switch | To settle before it is turned on |
| 17, 18 | Writing: from or to `fe50103b` a moment without any loader. Between two loaders the one U-Boot fits only one of them | One power cut | Known, [below](#the-real-script) |
| 19 | The zero over the header is not read back | A write that the card lost | Script, small |
| 20 | A backup with a broken U-Boot, or a file cut short, passes for whole | An earlier cut, a wrong file | Script, small |

Two more came out when the new description was run:

- **After going back to an older build the spare named that same build** (`spare, before d90d8a0dd`), so with 01 it restarted for ever. Repaired: going back removes the spare and names the build that
  runs, if `extlinux.conf` names it too. Together with the write in `promote()`, where the old build is still the selected one, the spare is always a build that has run: every order of updating, going back and keeping, with
  failures and power cuts, 493,591 states (`spare, always one that ran`). After keeping a build there is no other one, so no spare. Not in it: a card whose loader has no fallback
  and gets it later.
- **The spare that ran is the chosen build from then on** (`stay_on` in [offline.py](../../kernel/rocknix/provision/offline.py), the tests named "staying"). The next switch-on needs one start,
  where it was four each time. A power cut anywhere in it leaves a build that starts: 1.0 million states with every kind of bad `START`. The order counts: the spare removed first, and a cut leaves none.
  Not in it: a card whose `trial.conf` is missing altogether. Then nobody asks, and the spare stays the spare.
- **The third failure in a row could be U-Boot's own last try,** which had no watchdog. It has one now (`limit, U-Boot's last try unwatched`).

### Every fault, alone and in pairs

2026-12-26, for one, two or three starts or for good, with a spare and without, with no second selector, the same one or a new build's try: 6,720 chains.

- **All end in a build that runs or at the locked part's light,** after at most 14 starts, and never at the light beside a whole spare that nobody tried. After a fault that lasts one or two starts a build always runs.
- **One gap was left, always two faults that last** (46 chains, closed the same day, `spare_after_marks`): U-Boot hangs before its first write, or its read never ends, and `START` doesn't start its build.
  Five such starts ended at the light. Now they set the count to 3 and restart once if it was below, so the spare has its turn.
- **A broken clock chip or watchdog:** a Linux that restarts by itself comes back for ever, because nobody can count. What hangs stays dark until a person switches off and on. Neither can be helped in the locked part.

### Against the map of `43ded73e`

Every row of [where each failure ends](../../docs/LOADER_PATHS.md#where-each-failure-ends), 2026-12-25. `starts` is today's bird-boot, `split` the one to come.

| Row of the map | Here |
| --- | --- |
| Session refused, hangs, DMA fails, images not read twice, selector or kernel unknown, card stops, U-Boot not read, Linux hangs, no `bird.unfinished=1`, late archive never comes | Was in `starts` |
| Damaged kernel, "no picture" | Was in `split` for a new build: the old one starts. For the only build on the card nothing in the loader helps |
| Second core never comes, or late | Was in `cores` |
| Memory or a rail fails and restarts without end | **Was missing**, now in `split` |
| First stage, BL31 and the read of U-Boot unwatched when the count is not 0 | **Was missing**: `starts` took them as working. Now in `split` |
| The clock chip's word can't be written | **Was missing**, now in `split` |
| Images from a second copy | **Was missing**, now in `writes` |
| An exception, BL31's endless loop | The same as a hang there |
| Wrong bytes in BL31 or bird-boot | Not in it, and nobody looks. Only the order of the writes keeps them out |
| No power chip found, the screen's chip silent | Not in it: neither changes who starts next, apart from one restart |

In the model and not in the map, as it isn't in this file: both selectors, the trial, `START`, the wake. **One case to settle in the code:** a selector that a person has changed is U-Boot's today.
"Can't be read" may only mean missing, without a `LINUX` line or longer than the 4 KB that are read, or another selector would start without a word.

### Does the code follow it?

The model is written by hand, so a proof here says nothing about a loader file until these are done:

1. **Path by path against the [map](../../docs/LOADER_WEB.md) of the exact file:** each branch that ends in a restart, U-Boot, another selector or a stop has its step here, or a reason why not.
2. **The locked part run on a computer.** [steps.py](steps.py) first asks `step.c` for every count, result and kind of build: 10,752 answers, none differ.
   Then `lock.c` runs whole, from its first instruction to where it gives the machine away ([lock-host.c](lock-host.c)): every pair of selectors, trial word, count, kind of
   both builds, read that fails, a damaged selector or a person's, a `START` damaged in five ways, a clock chip that keeps nothing, and words that take no change.
   Where it ends, the words it leaves and the watchdog have to be the model's. Faults put into the C on purpose, one at a time, are found, but for two that change nothing.
   It is C compiled for a PC: card driver, caches and registers are stand-ins, and the first stage isn't in it, only read against the model.

   | Commit, on a branch | Result, 2026-12-25 |
   | --- | --- |
   | 37ae4b6f0 | A selector that names no kernel wasn't passed over for the other one. Mended |
   | c2d2fb9dc | None ends elsewhere |
   | ae2666462 | A person's own `extlinux.conf` was passed over after an unfinished start, and its spare build came from `trial.conf`. Both mended |
   | 19f01c78c | 11.9 million runs, 29,696 end elsewhere for one reason: at the count 3 a `START` that is no good doesn't lead to the [spare build](#a-spare-build). With `unfinished < SPARED` in `step_spare()` none do |
   | db629e847 | That line is in. 0 of 11.9 million runs differ |
   | 487da0ee5 | A program error in the locked part's own read is counted, and leads to U-Boot after two starts. **A read of the spare that never ends still came back for ever,** as the read before it took the mark away. Mended in 76b4c0971 |
   | 76b4c0971, on main | 0 differ. In the model a read that never ends (a `START`, the spare, U-Boot) comes to a build, U-Boot or the light after at most 12 starts, with one failure and two power cuts on top |
   | d827193ca, a branch | The new rule for a chain that fails. 0 of 14.3 million runs differ, now with the count 5 and the marks compared. At most 14 starts, with one failure and two power cuts on top |
3. **Each kind of start on the emulated board,** with the built file: the words and the fault put in, and who starts and which words are left compared with the model.
   [check-bird-boot.py](../cloud/check-bird-boot.py) has a part of these cases for today's bird-boot.
4. **Updates as in [replay.py](../update-model/replay.py):** the real updater ended before each write, the folders compared.

Only a handheld shows whether the words survive a power-off, whether a card that hangs lets go at a restart, and what RAM does in a sleep.

### Assumed

- First stage, BL31, locked part and U-Boot are whole and work, apart from the one failure. Nothing starts without them.
- The old build ran on this handheld. Its kernel and archive are not damaged. A build whose `START` and kernel are both damaged needs L2+R2 or a reader.
- A checksum finds every damaged `START`. A file is there whole before a selector names it, which the [update model](../update-model/README.md) covers.
- A write of a selector leaves the old text, the new text or none. FAT's own tables stay whole.
- Linux keeps the loader's watchdog going until it says that it runs. **Today its driver stops it**, so a Linux that hangs later stays dark until somebody switches it off and on.
- Linux says that it runs only when it does. A build that starts and is bad later is for a person to send back.
- The game was saved before the deeper sleep, because a wake that fails loses what was in RAM. BL31's planned sleep is not in it.

## Which of the two kernels

2026-12-29. A build can have a fast kernel beside the whole one, and [the clock chip's word](../../kernel/bird-boot/README.md#the-word) says which `START` takes. `forms.blood` runs whole chains of starts
on handhelds where some of the kernels can't run, with starts that are cut off, other builds, a new build's two tries and a word that is lost. `forms.py` asks `form_take()` and `clear_unfinished()` for
every state, name, battery and end of a start, and the updater what it writes before a second try: 66 words, none differ.

- **Every start that fails is followed by one that runs,** as long as U-Boot can start the whole kernel. More fail in a row only when they are cut off.
- **A kernel that can't run on a handheld is given up soon:** two failed starts without 1.8 V, three if the split kernel never runs, four if only U-Boot's start works. Each other build
  adds one at most.
- **One start that is cut off never costs the fast kernel.** Two in a row do, at 1.8 V for good, at 3.3 V for ten starts.
- **A second try that failed gives the old build its own word back,** after one start with the whole kernel.
- **Switching off in order during the fast try** before applications are ready opens the try again for this build.
  Two cut starts can no longer leave it on the whole kernel for good. Three can. With this rule left out
  (`try_again: false`), two cuts and an orderly stop suffice.

Left out: "under way" not written first, another build that begins anew, and an old word that isn't given back are each found.

## Writing a loader file

The boot ROM checks the first stage's checksum. **Nothing checks the images behind it** (BL31 and bird-boot), so a good first stage
with half written images runs into them and stays dark until the card is in a reader.

| Way to write | A power cut in the middle |
| --- | --- |
| In the file's order, or the first stage last (until 2026-12-24) | Can leave that mixture |
| **Header zeroed first, written last after reading the rest back** ([bird-uboot-flash.sh](../../firmware/bird-uboot-flash.sh) now, [tested](../../kernel/rocknix/tests/test-uboot-flash.py)) | Never a mixture. Dark, but the ROM finds nothing and waits for USB ([FEL](../../docs/FEL.md), untried). Writing again repairs it and keeps the first backup. Ctrl-C or a lost connection does not stop a write |
| **First stage and images a second time at sector 512**, one copy touched only while the other is whole. Written (2026-12-25: `package.py copy`, and the order in [bird-uboot-flash.sh](../../firmware/bird-uboot-flash.sh), [tested](../../kernel/rocknix/tests/test-uboot-flash.py) on a file with a cut in every write, also of a second try). On no card, and the owner decides | **Always starts**, old or new |

### The real script

`python3 -B write-cuts.py` runs `write_area()` itself on a card of ten sectors. A cut leaves any part of what was written between two flushes, and from every card that comes
out each file is written again: the same, another new one, or the way back. It goes on until no new card comes out, so there is no limit on the cuts. 2026-12-25, 4,700 writes:

The writer of that day had two faults, both repaired since:

| Found | Needs |
| --- | --- |
| **On the way back to a loader without a copy that lies across sector 512** (`fe50103b`), the copy's header stays while its images are written over. A cut there starts a mixture | One cut |
| **The copy is half written, then the way back to a loader without one.** The script takes a copy with a header for a whole one and clears the front, which was the only whole one | Two cuts, with another file in between |

Now a half copy has no header, and the way back begins with the card's own whole front at sector 512. In 2,800 writes none of these cards starts a mixture, and none is dark unless `fe50103b` is the old file or the new one.
That holds for the files tested here. From one loader without a second copy to another (`1c9d2aa6`, `43ded73e`, `cd6db788`), or over a way back that was cut short, there is the
usual dark moment. Going through a file with a copy avoids it. `fe50103b` has only one place, so a moment
without any loader stays. U-Boot can be missing behind a first stage that starts, until the write is done.
**Not covered:** a header sector that tears (`--torn` shows it), and the backup. A second try saves the card as the first one left it, so its newest backup may have
a broken U-Boot behind a good first stage. The first whole backup is the way back, and the writer names it.

**A wrong or short file, or a backup like that** (since 2026-12-26): [bird-uboot-check.py](../../firmware/bird-uboot-check.py) compares the
checksums of the first stage, BL31, bird-boot and U-Boot, the second copy and the length, before a write and before a restore
([tested](../../kernel/rocknix/tests/test-uboot-check.py)). `1c9d2aa6` and `fe50103b` are known by their digest. Another loader from before
bird-boot has no checksum of its images, and the writer says so. **A write that the card drops without a word:** the zeroed
header is read back like everything else, so the writer stops at the first one.

The second copy needs no new code: the ROM looks there by itself, a first stage without fixed places then reads its images 496 sectors further on
(U-Boot's own code, and [the linked replay](../../kernel/uboot-fast/check/spl_session.py) runs it), and it costs no time at a start. It needs
U-Boot behind bird-boot at sector 1024 (since 2026-12-25, for the next file), and at another place (2048) in every second file, so that
the old file's U-Boot is never overwritten. The first such write on A only loses U-Boot for its length. Over `fe50103b`, whose
images cover sector 512, the first write can still leave a dark unit. A new layout is the owner's decision.

**Not solved by a second copy:** images that can't be read. The first stage reads them twice and stops, and the ROM doesn't know. A read
error in the first stage itself does lead to the second copy. **Assumed:** a card writes a sector whole or not at all. If one tears,
the ROM may stop before it looks at sector 512, as [BaseOS's author saw](https://github.com/pvaibhav/BaseOS/blob/9ec61bc/experiments/h700-boot-speed/HANDOFF.md).

**Four cores** ([frames.c](../../kernel/bird-boot/frames.c), off) is read, not modeled: each helper has the two cores' rules with a page of its own, and a frame belongs to who raised the counter.

**Two cores** ([pair.c](../../kernel/bird-boot/pair.c), off, in no loader file). Core 1 unpacks what core 0 says
has arrived. If it has not come when core 0 is done, core 0 takes its half. Every order of their single writes and reads (156 states):
**never both on that half, never nobody, never Linux with a piece missing or with core 1 in the loader's code, and core 0 never needs core 1 to go on.**
A core that comes under Linux finds only its page. U-Boot comes only by a restart once a core was asked for. Nine rules left out are each found.
What the caches do is taken from the [table there](../../kernel/bird-boot/README.md), not checked. `held-core.patch` is read, not modeled.
The model takes it that the U-Boot behind it can start the same kernel file. For the halves that needs a U-Boot with
[small-kernel.patch](../../kernel/bird-boot/uboot/small-kernel.patch).

Every safeguard left out is found: the count, the watchdog, U-Boot's checksum, the second read, and each rule for two cores.
A build whose selector lacks `bird.unfinished=1` restarts for ever if Linux hangs only when bird-boot starts it. That is known.

Run it like the [others](../power-model/README.md#run-it). A few minutes on four cores.

## Assumed or left out

- **The one try for a new build** ([LOADER_SAFETY](../../docs/LOADER_SAFETY.md)) is in `split.blood`, not in `starts.blood`. In today's program in one piece no build arms it, and
  without the word and a `trial.conf` it starts as before (read, 2026-12-25). There a `trial.conf` that stands in for a missing `extlinux.conf` is lost after an unfinished start,
  which U-Boot takes: only the locked part has the rule against it.
- Which steps fail is made up, not measured. How likely a half good session is, nobody knows.
- The ROM always reads the first stage. [A card still sending at a restart](../../kernel/bird-boot/README.md#a-card-that-was-still-sending) was tried on A: read three times of three, with one card.
- Caches, times, sizes, BL31 and the lamp are not in it. Neither is a card or a U-Boot that is itself damaged.
