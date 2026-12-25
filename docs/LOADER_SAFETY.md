# The locked loader: what keeps a handheld starting

The safety around the [loader that is to be locked](LOADER_LOCK.md). dani, 2026-12-25: a loader change may need a reflash.
**State:** the loader's part of the fallback is written and passes on the emulated board. It is in no loader file, no build arms it,
and nothing here has run on a unit. It is part of the [split](LOADER_LOCK.md#bird-boot-in-two-parts), as written. The updater's part and Linux's part are not.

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
| Sector 16 torn in the middle | Others saw the ROM [stop there](BASEOS_BOOT.md#for-the-loader). Not tried by us |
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
| A panic | `panic=5` | Restarts | Yes |
| A hang in Linux or before the menu | New build's kernel | Its watchdog driver stops the loader's watchdog today. For a start with the word at `BTR2` it has to leave it running, with a limit until the build says it is up (`WATCHDOG_OPEN_TIMEOUT`). Needed, not an extra: without it a Linux that hangs stays dark until the person switches off and on | No |
| A good start | New build | Writes `trial.conf`'s text into `extlinux.conf`, then clears the word, stops the watchdog. Before the menu can open Updates, or Updates does it first | No |
| The next start after a try that did not get that far | Locked bird-boot | `extlinux.conf`, so the old build | **Yes** |
| Saying so | Old build | The word is not zero and it is not the build `trial.conf` names: tells the person, clears the word | No |

The old build needs to know nothing for this: it starts by the ordinary way. The loader writes nothing to the card, and no step
deletes a build or a save. An ordinary start pays one register read.

After the split, a `START` of the new build that is missing, damaged or refused during the try restarts the handheld, and the old build starts with its own `START`. Never U-Boot, which would start the old build without it.

### The rest of the card's writers

| Writer | Rule |
| --- | --- |
| Outside an update | `trial.conf` and `extlinux.conf` say the same. Whoever writes the selector (going back, a theme, L2+R2) first makes `trial.conf` name the build that **runs now**, then writes `extlinux.conf`, then makes `trial.conf` the same. Naming the build to come first could leave only a build the loader cannot start: after a cut in a going back to a build from before the split, the loader would read a `trial.conf` naming a build without `START` |
| "Keep this version", any delete | Only when the word is zero and `extlinux.conf` names the running build |
| A theme while an update waits | Refused. A theme's start archive stays while either selector names it |
| A screen choice kept in the selector ([UNIT_SETUP](UNIT_SETUP.md)) | `trial.conf` carries it, as the updater keeps it today |
| A loader without the fallback | Never gets `trial.conf` alone: it would not read it. Today's switch of `extlinux.conf` |
| An older updater, or USB from an older checkout | Switches `extlinux.conf` as today, without a try. A stale `trial.conf` is put right by the next build at its first start |

### Lost words and cuts

| When | Next start |
| --- | --- |
| A cut before the word is written | Old build. `trial.conf` is left over and unused, and the old build can say the update did not start |
| The word is lost (the clock lost power) | Old build |
| The person switches off during the new build's first start | Old build, which says so. The update can be installed again |
| A cut while the new build writes `extlinux.conf` | Its write replaces the file whole. If it is empty all the same, the loader reads `trial.conf` |

Settings in `/storage` have to stay readable one build back, as going back needs today.

**Not covered:** a start where both builds fail (the loader then behaves as today), and a build that says it is up and is broken
anyway. L2+R2 stays the way a person goes back.

## Sleep

dani, 2026-12-25: both kinds of [deep sleep](LOADER_LOCK.md#deep-sleep-what-it-really-costs) stay possible, off until proven.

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
