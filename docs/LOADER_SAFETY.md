# The locked loader: what keeps a handheld starting

The safety around the [loader that is to be locked](LOADER_LOCK.md). Decided 2026-12-25: a loader change may need a reflash.
**State:** on since build 41. Installed on all three development handhelds with build 44 (2026-12-29). The loader's part is in both loader files that builds from 26 on accept
(`FALLBACK_LOADERS` in [offline.py](../kernel/rocknix/provision/offline.py)), and `trial_watchdog=1` in [kernel.sh](../tools/system/kernel.sh)
is Linux's part. All of it passes on the emulated board with stand-in builds. On the handhelds each new build came up in its one try and was selected;
a build that hangs has not been tried on one yet.
The loader's part is in the [split](LOADER_LOCK.md#bird-boot-in-two-parts).

## Can a spare copy make loader updates safe?

**Only against a power cut. What makes later changes safe is not needing to write the loader at all.**

With [the split](LOADER_LOCK.md#bird-boot-in-two-parts), what is likely to change is a file of each build on BIRD. A normal
update replaces it like the kernel, checked, signed and switched by the selector. It never writes the raw area.

A second copy of the loader at sector 512 protects a deliberate write of the locked part
([why](../tools/loader-model/README.md#writing-a-loader-file)): the boot ROM looks there when sector 16 is bad, so with one
copy written at a time a cut leaves the old or the new loader. What stays unsafe:

| Case | What happens |
| --- | --- |
| A new first stage with a good checksum that hangs | The ROM takes it every time and never looks at sector 512. A watchdog only restarts into it. Card in a reader |
| A new BL31 or locked part that is wrong behind a good first stage | The first stage does not check them. Card in a reader |
| Sector 16 torn in the middle | BaseOS's author saw the ROM [stop there](https://github.com/pvaibhav/BaseOS/blob/9ec61bc/experiments/h700-boot-speed/HANDOFF.md). Not tried by us |
| A read error behind the first stage | The ROM does not know. It does not try the copy |
| The first such write over `fe50103b` | Its images cover sector 512, so one cut there can still leave a dark unit |

**Recommendation** (changed 2026-12-25, when the boot and audit threads wrote `spl:second-copy`): no normal update writes the
raw area, ever. **The final file carries the locked part** (first stage, BL31, bird-boot) **a second time at sector 512** from
the start. With F8 a bad sector under the first copy then no longer leaves a dark unit, and a start reads nothing more. It
doesn't protect against a first stage that hangs. Before, this said to write no copy and keep the sectors free.

[bird-uboot-flash.sh](../firmware/bird-uboot-flash.sh) writes in this order (tested with a cut in every write, on a file): U-Boot at 1024, the copy at 512, zeros in sector 16, the rest of the front, sector 16 last. Over a loader
whose own U-Boot lies across sector 512 (`1c9d2aa6` on A) only an ordinary start works until that write ends, and over
`fe50103b` a short window stays dark in any order (the first write in the table above).

## A new build that hangs

**The card's lasting record always names a build that has run.** During an update `extlinux.conf` keeps naming the old build and
`trial.conf` names the new one. The clock-chip word only ever asks for one try. So a lost word, a hang, a power cut or a try
nobody finished all end in the old build. (The order was turned around on 2026-12-25 after a model of the split found three ways
the first one could end dark.)

### The chain

| Step | Who | What | Written |
| --- | --- | --- | --- |
| Arm | New build's updater | Only if the card's loader has the fallback. Writes `trial.conf` and syncs, **then** writes `BTR1` to RTC word `0x0700011c`, then restarts. `extlinux.conf` is not touched | No |
| One try | Locked bird-boot | [`trial_step()`](../kernel/bird-boot/README.md#a-new-build-that-hangs) marks the word tried before anything of the new build runs | **Yes** |
| A hang before Linux | Watchdog, 16 s | Armed by the loader | Yes |
| A panic | `panic=20`, 5 s once bird-init runs | Before Linux's watchdog driver starts, the loader's 16 s watchdog restarts. After that Linux does | Proposed, untested on a handheld |
| A hang in Linux or before the menu | New build's kernel | Its watchdog driver stops the loader's watchdog today. For a start with the word at `BTR2` it has to leave it running, with a limit until the build says it is up (`WATCHDOG_OPEN_TIMEOUT`). Needed, not an extra: without it a Linux that hangs stays dark until the person switches off and on | No |
| A good start | New build | Writes `trial.conf`'s text into `extlinux.conf`, then clears the word, stops the watchdog. Before the menu can open Updates, or Updates does it first | No |
| The next start after a try that did not get that far | Locked bird-boot | `extlinux.conf`, so the old build | **Yes** |
| Saying so | Old build | At start it makes `trial.conf` the same again and clears the word. Then [the note](#saying-so-and-staying) | No |

The old build needs to know nothing for this: it starts by the ordinary way. The loader writes nothing to the card, and no step
deletes a build or a save. An ordinary start pays one register read.

After the split, a `START` of the new build that is missing, damaged or refused during the try restarts the handheld, and the old build starts with its own `START`. Never U-Boot, which would start the old build without it.

### The rest of the card's writers

| Writer | Rule |
| --- | --- |
| Outside an update | `trial.conf` and `extlinux.conf` say the same. Whoever writes the selector (going back, a theme, L2+R2) first makes `trial.conf` name the build that **runs now**, then writes `extlinux.conf`, then makes `trial.conf` the same. Naming the build to come first could leave only a build the loader cannot start: after a cut in a going back to a build from before the split, the loader would read a `trial.conf` naming a build without `START` |
| "Keep this version", any delete | Only when the word is zero and `extlinux.conf` names the running build |
| A spare build (`spare.conf`, [LOADER_LOCK](LOADER_LOCK.md)) | Promotion writes the selector that ran there, only for a build whose selector says `bird.start=1` and `bird.unfinished=1`, and adds `bird.spare=1` there. Going back writes the build that runs then, or removes the file if that isn't the one the selector names. "Keep" deletes it before the first file of a build goes. An older updater or L2+R2 may leave one naming a deleted build, and the loader then behaves as without it |
| A theme while an update waits | Refused. A theme's start archive stays while either selector names it |
| A screen choice kept in the selector ([UNIT_SETUP](UNIT_SETUP.md)) | `trial.conf` carries it, as the updater keeps it today |
| A loader without the fallback | Never gets `trial.conf` alone: it would not read it. Today's switch of `extlinux.conf` |
| An older updater, USB from an older checkout, or L2+R2's repair | Writes `extlinux.conf` only. A stale `trial.conf` is put right at the next start |

### Saying so, and staying

The handheld repairs itself, and says so once: **"The other version did not start. This one runs instead."**

- **After a new build's failed try** the old build is selected already. The note is all that is left.
- **A second try of the same build** takes its whole kernel, not the fast one (the clock chip's fourth word,
  [bird-boot](../kernel/bird-boot/README.md)). The updater writes `50` or `51` there before it arms, and nothing before a first try.
  So a fault of the fast kernel alone costs one failed try, and the update still arrives. `Bird/state/update-failed-tries` holds the build
  and how often it failed. After two the note only tells and offers no **A**. A person can still install the file again.
- **After the loader started its spare** (three unfinished starts, or a `START` that is bad) Linux sees `bird.spare=1` on its
  command line. Once the menu has drawn, the updater selects the build that runs: `extlinux.conf` and `trial.conf` name it, and
  `spare.conf` goes last. So the next switch-on brings it too, and Updates works. No build is deleted. The loader writes nothing.
  A cut anywhere leaves a build that has run, named by the selector or by the spare.
- **The note** shows when the menu first hands the screen over (not for power off or restart), or when Updates opens.
  **A** tries the other build again, the way an update chooses it: one try, and the one that runs now becomes its spare once
  it has started. If the other one is older, it is going back as always. **B**, or no answer, stays. It is asked once.
- **It is the older build that shows this**, so the spare itself needs this code.
- **A start with nothing to say** reads nothing more: the supervisor compares the two selectors as before, and looks for the
  note file when the menu hands the screen over.

Three starts that a person cut short look the same to the loader. Then this stays on the older build too, and one press of A
in the note brings the newer one back.

### Turning it on

1. Done for 41: `FALLBACK_LOADERS` names the loader files on our cards.
2. Done for 41: `trial_watchdog=1`. The watchdog then waits 90 s for the build to say that it runs.
3. The supervisor reads both, and a unit shows a try that starts and one that hangs.
4. The power cuts and the try run so far use small stand-in builds. Still owed before it is on: two real builds, and a unit.

The build says that it runs as soon as a menu has drawn, once, and before anything that menu chose: a person may stay in it,
or in a game, far longer than the watchdog waits. [check-trial-guest.py](../tools/cloud/check-trial-guest.py) shows it on the
emulated board with its watchdog (2026-12-25, **guest**): left at its menu, or in a game from there, the build is still on
after 150 s. One that hangs, or whose menus never draw, is ended, and the old build is still selected. A first menu that
crashes after the supervisor saw it has counted by then.

If that step fails on the card, it isn't tried again in that start. Where it failed while promoting, it has stopped the
watchdog, so nothing restarts in use and the next start is the old build. Where it didn't get that far (the updater itself
can't start or can't read the word), the watchdog restarts the handheld into the old build, mid-game if one is open. Either
way the old build stays selected.

With a theme chosen, the new build's very first start shows our menu; the theme is back from the next one.

### A build's START

No build has one yet. From the first that does, both signed start files say `bird.start=1` in `APPEND`, and signing and
installing refuse a build where the word and the file don't come together, where the file's head or sum is wrong, or that
needs a newer locked part than the updater knows (`START_VERSION` in [offline.py](../kernel/rocknix/provision/offline.py)).
Before the first such build, `check-update-guest.py` from the signed build 20 is owed, on the Mac.

### Lost words and cuts

| When | Next start |
| --- | --- |
| A cut before the word is written | Old build. `trial.conf` is left over and unused, and the old build can say the update did not start |
| The word is lost (the clock lost power) | Old build |
| The person switches off during the new build's first start | Old build, which says so. The update can be installed again |
| A cut while the new build writes `extlinux.conf` | Its write replaces the file whole. If it is empty all the same, the loader reads `trial.conf` |

**With the card in a reader** (`build-repair`, `build-revert`, `build-accept` on a computer) only the card is changed: the
word is reached on the handheld alone, by the board's name. A limit: a try still `ARMED` in that handheld's clock, which takes
a switch-off in the instant between the restart and the loader, then counts the next start as a try although both files say
the same. Nothing ends it, so that one start restarts once after about 100 s. Ending it would cost a register read at every start.

Staying with the spare and trying again have their own cases (`try-spare`, `try-spare-again`).

**Every cut was tried** in the emulator with small builds (2026-12-25, `try-` cases of
[check-update-writes.py](../tools/cloud/check-update-writes.py)): 135,000 cuts, one after each card write of installing, the try that
starts, one that failed, installing again, keeping, going back, taking the try back, L2+R2 and the same with a theme. After
each one `extlinux.conf` named a whole build that had run, `trial.conf` a whole one and `spare.conf` one that had run, and the owner's
next steps, with the word lost, armed or failed, ended with the update kept and every save there. With the fallback off, as
builds have it, 108,000 cuts of an ordinary update passed too.

Settings in `/storage` have to stay readable one build back, as going back needs today.

**Not covered:** a start where both builds fail (the loader then behaves as today), and a build that says it is up and is broken
anyway. L2+R2 stays the way a person goes back.

## Sleep

Decided 2026-12-25: both kinds of [deep sleep](LOADER_LOCK.md#deep-sleep-what-it-really-costs) stay possible, off until proven.

| Rule | How |
| --- | --- |
| A wake is not an unfinished start and not a new build's one try | RAM asleep: the wake does not pass the loader. Deeper: the first stage takes the wake path before bird-boot runs and touches neither `0x07000118` nor `0x0700011c` |
| A failed wake ends in an ordinary start | Deeper: the first stage clears its wake word before it reads anything and runs under the watchdog. RAM asleep: the stub's watchdog. A hang later in Linux's resume needs a watchdog across resume, a kernel change still to make |
| No sleep in the middle of an update | Linux refuses deep sleep while the trial word is not zero or an update is unfinished |

A failed wake loses what was not saved. That is the sleep's own risk and no loader rule removes it.

## What a later build may ask of the loader

"Update" means an ordinary update can bring it, given the split.

| Need | Allowed by the locked loader? |
| --- | --- |
| Another kernel packing, a bigger kernel, the kernel split, the late archive | Update. U-Boot's way (zstd, two halves) stays as locked |
| Another memory layout | Update. The locked part holds only `START` at `0x4a100000` and U-Boot |
| A second screen, another panel | Update: `START` wakes it, or leaves it to Linux |
| 1 GB or 512 MB | Update, if the first stage finds the size and the locked part does not check it. Untried: no such unit |
| Another memory type, another power chip | No. First stage and BL31: a new card image for such units |
| Start from the charger, a start picture, repair when the kernel is broken | Update |
| Deep sleep, RAM asleep | Update, if BL31 can suspend at the lock (F6) |
| Deeper sleep | Only with [the opening in the first stage](LOADER_LOCK.md) at the lock |
| More parts and packs, more apps | Linux only |
| Another file system or partition place for BIRD, a new selector form | No. The locked part reads FAT32 on the first partition and the selector's `LINUX` line |
| Signatures checked at start | No, unless decided before the lock |

## Still to prove

- The fallback on a unit, with two real builds.
- A damaged, missing, old and hanging `START`, with the split.
- The first stage's watchdog at every start, at most three times in a row, so that a single bad read does not give up and a broken card does not restart for ever.
