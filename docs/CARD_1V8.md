# The memory card at 1.8 V

**Start with [Before Linux](#before-linux) for the current implementation.**
Build 38 introduced switching in `START`. Since build 45 a new card defaults
to Standard (3.3 V). Choosing Fast requests 1.8 V. An update preserves the
existing [speed choice](#two-start-files) when the build offers both.
A request for Fast does not guarantee that the card can run at that speed.

The sections before [Before Linux](#before-linux) describe an earlier
experiment in which Linux switches after the menu appears. The current `card_1v8=1`
setting in [kernel.sh](../tools/system/kernel.sh) includes the driver and,
with `card_kept=1`, the handoff from `START`. The driver exposes
`/sys/block/mmcblk0/signal_1v8`, but birdOS does not request a second
switch from userspace.

At standard speed the card runs at 50 MHz and gives [24 MB/s](SD_CARD.md#the-bus-is-at-its-limit). The faster speeds of the SD standard need 1.8 V on
the card's lines: SDR50 at 100 MHz and SDR104, here at no more than 150 MHz. In theory that is 50 and 75 MB/s. What a card really gives,
nobody knows before a handheld has run it. birdOS starts at 3.3 V as always, and Linux would switch once the menu is up.

## The one rule

**The board cannot cut the card's power.** A card that went to 1.8 V stays there until the handheld is off, whatever Linux, a restart or a
crash does. So every way out ends in the same place: 50 MHz, today's speed, and the request that failed done again. The pins stay at 1.8 V with a card that is there, and go to
3.3 V with every other card and before every sleep, power off and restart. Nothing relies on a second try at a fast speed.

## What the chip does

| What | Where | How sure |
| --- | --- | --- |
| Port F's supply | `0x0300b350` bit 0: 1 is 3.3 V, 0 is 1.8 V | In Allwinner's own 4.9 and 5.4 kernels for this chip (`PIO_POW_CTL_REG`, `pf_power_source_switch`) |
| What port F stands | `0x0300b340` bit 5: 1 is 1.8 V | The same kernels, and Linux's own pin driver writes it |
| What port F measures | `0x0300b348` bit 5 | Named in the 4.9 kernel (`GPIO_POW_MODE_VAL`) and used nowhere there. We require it to say 1.8 V, or go back |
| Command 11 | An ordinary command. The controller has a bit for the switch (28 of the command register), and we leave it off: with it the chip watches the lines itself and may say "command done" once more, 1 to 2 ms later. The next command then ends with an old answer. Clock changes pass over the first data line, which the card holds low (bit 31 of `CLKCR`) | Our own programs without Linux do it this way |
| Where answers are read | Phase in `NTSR` bits 5:4 and 9:8, delay in `SAMP_DL` bits 5:0 | The vendor's driver. How long one step of the delay is, is written nowhere |
| How data leaves above 50 MHz | `DRV_DL`: commands half a clock early, data a quarter. A read waits until a whole block fits (`THLD`) | The vendor's driver |

The vendor's device trees have 1.8 V switched off for this slot, so its code is no proof that it works on a board like ours.

## How it works

**The pins** ([card-1v8.patch](../tools/system/card-1v8.patch), in the pin driver). One function writes both registers under the driver's own lock. The pins
never stand less than they get: down, the supply first, 2 ms, then the pins; up, the other way round. The vendor writes them in the opposite
order going down. The pin driver writes `0x0300b340` too, from a regulator that knows nothing of this. For port F it now keeps the switch's choice, and for other
ports it leaves the bit alone, as before.

**The switch**, on writing `sdr50` or `sdr104`:

1. Everything waiting to be written is written (`sync`).
2. In the card's own queue, so that no request is under way and none starts: the card's cache is flushed, the card has to be idle, and 64 sectors are read at 3.3 V.
3. Command 0, the question for 1.8 V, command 11, clock off, pins, clock on, the new speed. A card that is there already, after a restart, is
   found by the speeds it offers, and only the pins and the clock change.
4. The reading point ([card-1v8-tuning.patch](../tools/system/card-1v8-tuning.patch)), see [below](#the-reading-point).
5. The 64 sectors are read four times and compared.

Reading the file gives the speed now and the reason for the last change, such as `sdr104 150000000 ready` or `off 50000000 tuning`.

**The way back.** At 1.8 V the first error of any kind ends it: a bad checksum, no answer, or no interrupt within 5 s (Linux has no such limit at 3.3 V and would wait forever).
The card finishes what it is storing at a slow clock, the controller restarts, the card is set up at 50 MHz, and the whole
request is done again with all its usual tries. The fast speeds then stay off until the next start. If the card does not answer, Linux keeps trying for 10 s.

The pins stay at 1.8 V on this way, because the card does. At 3.3 V they would read a card that drives 1.8 V close to the level where a one begins. If the card
does not answer, every second try has the pins at 3.3 V: a card that restarted by itself is there again. A card that never got as far as 1.8 V is the other way
round, 3.3 V first and every fourth try at 1.8 V.

| Case | What happens |
| --- | --- |
| The card can't do 1.8 V | It says so before anything changes |
| Sleep, power off, restart | Back to 3.3 V first. After waking somebody has to ask again |
| Crash, watchdog | The card stays at 1.8 V, the pins do not. The next start begins at 3.3 V pins, as every start, until somebody writes `follow` or a speed |
| The card's driver restarts the card after an error at 50 MHz | The same way back, with both voltages of the pins. Also if this Linux never asked for 1.8 V but the card's own list says that it is there |
| A card with a cache of its own (A2) | The cache is off while at 1.8 V: the way back resets the card, and what the card had accepted and not yet stored could be lost |

## The reading point

Above 50 MHz the card's answers are read at a chosen point of the clock: a phase and a delay of up to 64 steps. **Nothing about it is ever remembered,** because it moves with the card, the handheld, the voltage and the warmth.
`START` and Linux go by the same rule at every switch:

1. **One fixed point for every card:** phase 0 at 100 MHz, phase 1 at 150, the middle delay (32). The card is heard at delay 8, at 56 and then at 32, and the point is taken if that goes well at all three. Linux asks with command 19, 16 times each.
   `START` asks it once at each side, which ends the matter early for a card that isn't heard there at all. Then it reads 64 KB of the kernel at that side, and the next 64 KB at the other. The rest of the kernel is the test of the point itself.
2. **A card that doesn't fit:** Linux searches all three phases with 16 delays each. The longest run that works wins, at least 4 long. Of phases that are equally good, the one farthest from a bad point is taken, and its middle and both neighbors then have to work 16 times each.
   After each point that fails the controller is reset: it can go on waiting for the block it could not read, and then no clock change ends. `START` has no time for a search. It leaves the card at 1.8 V with 50 MHz and notes that this card isn't asked again.

| What if | What happens |
| --- | --- |
| Another card is put in | It is asked at the same three places at its own start. There is no old value that could be wrong for it. The note in the clock chip belongs to one card's number |
| The point no longer fits: warmth, age, another handheld | The two outer places fail before the middle does. At the next switch Linux searches, `START` stays at 50 MHz |
| It stops fitting while a game runs | The first bad checksum ends the fast speed: 50 MHz, the same request again |

Why not a file with each card's point: it would have to know the card and the handheld, it can only be read once the card is mounted, and it needs the same test before use. The fixed point needs none of that. It only helps cards that fit it, and how many do is a [question for handhelds](#what-only-a-handheld-can-answer).

## Before Linux

**In every build since 38. From build 45 on the card's owner chooses, and the usual choice is 3.3 V.** With build 44 two development handhelds run their cards at 1.8 V and 150 MHz; the third stays at 3.3 V because of the note
about its card (2026-12-29). `CARD18=1` puts [faster.c](../kernel/bird-boot/faster.c) into `START`, the part of `bird-boot` that comes with each build. So this needs no new loader.
A start file then asks for it with `bird.card18=100` or `=150`. The switch comes right before the kernel, whose place on the card is looked up first.

- **Never after a start that didn't end,** and only when the first stage has told the card's address.
- **A card that a restart left at 1.8 V** says so in its list of speeds. It needs only the pins, one command and the clock.
- **Any other card has to begin anew,** because it takes command 11 only right after a reset. That is the price: a reset at 400 kHz, the card's own waiting and 5 ms without a clock.
- **The chip has to say itself that it measures 1.8 V** (`0x0300b348`) before the clock comes back.
- **No pause that nobody asks for.** The clock is off for 5.1 ms, counted from its end to its beginning, with the pins' own 2 ms inside. After command 11 `START` looks at once whether the lines are low, and after command 0 it asks on without waiting. The 1 ms after the clock is back stays, as the standard and Linux have it. The emulated card hears nothing in that second millisecond. Commands 2 and 3, the first at 1.8 V, get up to four tries, as in Linux.
- **One fixed [reading point](#the-reading-point),** tested to both sides with the kernel's own first 128 KB. Each 512 bytes have a checksum on each of the four lines, so this is about 130 times the clocks of the eight answers a side
  that stood here before, and those took 8 ms on one of our cards, 0.35 ms each. Each side is a read of its own. The card has stopped and is ready before the point moves.
- **A part that doesn't come whole** ends the fast speed: the read is stopped, the card gets 50 MHz at 1.8 V, without a restart, and the part is read again there. Nothing of it is kept. A read that fails later is a restart.
- **A note in the clock chip** (`0x07000120`) with 26 bits of the card's number: "trying" before the switch, nothing again when the kernel has come whole. A start that finds "trying" makes it "never", and this card is not asked again. Another card is.
  Nothing clears "never" yet: [the known limit](#known-limit-a-power-cut-during-the-switch).
- **A card that the boot ROM can't read at 1.8 V** would leave the screen dark after every restart until Power is held for 10 seconds, and nothing would know why. So Linux writes "restarts" into the same note
  before a restart that it orders, if the card is at 1.8 V ([card-1v8-restart.patch](../tools/system/card-1v8-restart.patch)). `START` finds the card at 1.8 V if all went well, and the note goes as usual. If it finds 3.3 V, the
  power was off in between: "never". A power off, or a restart at 3.3 V, clears an old "restarts". A crash or the watchdog leaves no note, so a card that can't come back is dark once more after each of those.
- **After a failure** the watchdog restarts the handheld and U-Boot starts the same build with 3.3 V pins. A card that holds its lines low until its power goes stays dark until Power is held for 10 seconds.
- **Linux goes on with the card at 1.8 V** if its recipe has `card_kept` and `card_1v8` both ([card-1v8-start.patch](../tools/system/card-1v8-start.patch)), so the switch is paid once and storage and applications get the speed too.
  `START` tells the card's new address and clock. Linux asks the card who it is, keeps the pins, sets the same mode again and tests the reading point. From then on the first error leads back to 50 MHz, as after its own switch.
  Anything unexpected before that gets the full way: a reset of the card, 3.3 V pins and 50 MHz, as after a restart.
- **Without `card_kept`, and with a card that got 50 MHz,** Linux begins with that full way at once, and `START` leaves none of the late code for Linux to read.
- **The end of the early archive still arrives at 1.8 V** while Linux starts, so the pin driver looks what the pins have before the first regulator changes them.

Linux finds all of it under `/chosen`: in `bird,card-mhz` the card's clock and, over 50 MHz, what the controller stands at (`NTSR`, `DRV_DL`, `SAMP_DL`, `THLD`), in `bird,card-ticks` the counter after each step of the switch,
in `bird,card-switch` the microseconds inside command 11 (its answer, lines low, clock off, 1.8 V, clock on, lines free), and in `bird,card-again` the tries that were needed on top.

A second word, `0x07000124`, says how far the switch got when a start ended in it: the step (`at()` in faster.c), the card's lines and the controller's last news. It is 0 again when the kernel has come whole.

**Both words stay taken** as long as a build switches the card at its start, and each start reads and writes them. The trials of [deep sleep](DEEP_SLEEP.md) were made with the same two,
so before a handheld gets both, deep sleep needs other words. What a trial left there can't be taken for a note about the card: it is a register's address or a count, and a note begins with `0x5`.
But a sleep clears both, so it would also forget a "never". The last four, `0x07000130` to `0x0700013c`, are shared the same way with the [late code's](KERNEL_SPLIT.md) last line before a crash.

**Turning it on is one line,** `card_1v8=1` in [kernel.sh](../tools/system/kernel.sh), in a build that has `card_kept=1`. [start.sh](../tools/system/start.sh) then makes `START` with `CARD18=1`,
and [card.py](../tools/system/card.py) gives a build whose `START` knows the word [two start files](#two-start-files). So a `START` that switches never comes with a Linux that can't go on.

### Two start files

A build carries both speeds as two signed start files that differ in one word of the same length: `extlinux/extlinux.conf` says `bird.card18=off`, `update/fast.conf` says `bird.card18=150`.
`START` knows only 100 and 150, so "off" costs no check. With a revised screen's tree there would be a second pair.

- **The word on the card is the only record of the choice.** Updates, going back, themes, the rescue and the spare all write the signed file with the same word (`start_file` and `start_in` in [offline.py](../kernel/rocknix/provision/offline.py)).
- **A card without a readable start file, or a build with one speed, gets the usual file.** A card of build 38 or 44 says 150 and so stays fast after an update.
- **The page writes three bytes** over a new card, from `fast` in card.json: one place for the card itself and one for each theme's first start.
- **Over USB:** `bird-update.py card-fast` or `card-usual`, then a restart. No power off is needed in either direction: six of six restarts from fast to usual came up at 3.3 V on one handheld.

### Known limit: a power cut during the switch

"Trying" stands in the clock chip from just before the switch until the kernel has come whole, some 40 ms (E). If the power goes in that time, held Power for example, the next start can't tell that from a card
that fell silent. It writes "never", and **this card stays at 50 MHz in this handheld,** which is what it does today. Nothing is lost but speed. Another card is asked, and this card is asked in another handheld.

A way out, not built: **one more try after an update.**

- When a new build has come up well and is accepted, the running system looks at the word. "Never" becomes "once more". No other moment clears it, so nobody waits for a failing start more than once.
- A `START` that finds "once more" tries the switch, and writes "trying, the second time" before it. If that ends well the word is 0 again.
- If the second try fails too, it is "never" for good, and no update touches it.
- A power off alone is no reason to ask again. The word can't say whether the card was at fault, and a card that holds its lines low would leave the handheld dark after every power off, until Power is held for 10 seconds.
- It needs one more bit of state, taken from the 26 of the card's number, in faster.c and in card-1v8-start.patch both.

### At a start, by Linux itself

With the same [patch](../tools/system/card-1v8-start.patch) and `bird.linux18=100` or `=150` on the kernel's line, Linux makes the switch while it sets the card up, before anybody reads a partition. `START` isn't involved.
It asks the card's number in the session that the boot ROM opened, goes by the same note in the clock chip, and resets the card once. A failure gets the ordinary set-up at 3.3 V, without a restart.

**It is a measuring step and the smaller risk, not a second way to keep.** The kernel still arrives at 50 MHz, and it can't serve the [split kernel](#the-split-kernel). If `START`'s switch works on handhelds, this word goes.

### The split kernel

Written and tested in the emulator, off: [card-1v8-split.patch](../tools/system/card-1v8-split.patch), with `card_1v8`, `card_kept` and `kernel_split`. With the [split](KERNEL_SPLIT.md) `START` reads only the front of Linux, and Linux reads its late code itself,
through one small function, from any core and at any moment, also while the card's driver sets the card up.

- **Only `START` can make the switch.** For Linux the card would hear nothing for a while, and whoever needs late code in that time waits. That can be the switch itself. So `bird.linux18` does nothing in a split kernel.
- **The late reads use the controller as `START` left it.** After a read that failed, the function resets the controller, writes `START`'s timing again and goes on at a quarter of the clock (25 or 37.5 MHz) until the driver has the card. The voltage stays.
- **The driver takes the card over without a reset** and without a test of the reading point: `START` tried it a moment ago. Its first test comes with the next change of speed.
- **Before anything that leaves the card deaf, all late code is read:** the way back, `follow`, a switch asked for in use, and a controller that has to be set up anew. If that can't be done, the card stays as it is.
- **A controller that hangs in a request while somebody needs code** gets no second wait: after 1 s that request ends as failed, the late read goes on, and the driver does its request again.
- **A card that restarts by itself** while late code is on it can't be read any more. The handheld restarts and U-Boot starts the build.

The switch costs the same as with a whole kernel, and less of it comes back before the menu, because less is read there. Late code, storage and applications come at the higher speed. What the menu gains or loses only a handheld can tell.

### An experiment for later

The switch could run beside the training of the memory, which only waits. The menu would gain all of the switch's time. It would sit in the first stage, so in the locked part of the loader, beside the step that must never change. The owner put it off on 2026-12-28. It is in no build and nothing of it is written.

### Tested

With `CARD18=1` in [check-bird-boot.py](../tools/cloud/check-bird-boot.py): both speeds, another reading point, a restart, a start from memory, a card that can't, a kernel in pieces, every failure of the switch, a chip that measures 3.3 V, damaged, silent and endless reads, and the three
states of the note. `CARD18=kept`, with a kernel that has all four patches, adds Linux going on at both speeds, bad reads, silence and a lost reading point right then, and the switch by Linux with its failures and notes. 52 cases together. Without `CARD18` both parts of bird-boot are byte for byte as before.
With `SPLIT` as well, every case of the split's own late reads runs again at both speeds: code needed before, while and after the driver sets the card up, on one core and on all, damaged, silent and late reads, sleep, power off, a card that can't be read. On top come bad checksums, silence
and a controller that hangs from the 4th, 5th, 8th, 12th and 20th transfer on, a controller that never comes back while late code is left (one restart, then U-Boot), a card that restarts by itself, and starts from memory. 65 cases.
A driver's write at the slower clock right after a failed late read: seen in three of five starts, nothing wrong in them.
With Linux's lock checker in (`locks` in [debug-kernel](../tools/cloud/debug-kernel/README.md)) nine starts where Linux goes on with `START`'s card, with bad reads and silence among them, had nothing reported. That Linux has the split's patches and nothing late, because the checker needs names that the split leaves out. So the late reads themselves ran without it.
The same Linux passes the 77 cases of its own switch too, with nothing reported.
**Not tested:** any time.

## A restart with the card still at 1.8 V

Only a power cut brings the card back, and a restart is none. So the next start always begins with 3.3 V pins and a card that signals at 1.8 V:

- **The boot ROM** reads it first, with its own code and 3.3 V pins. Nobody can change that. So a card that the ROM can't read this way never gets the switch, whatever the loader and Linux could do.
- **Our loader** reads it the same way, right after the ROM. It needs no change: every block has the card's checksum, the kernel has a checksum of its own, and a bad read ends in the
  safe way through U-Boot, which checks as well. Moving the pins in the loader would help only the part after the ROM.
- **Linux** can repair it. Write `follow` to `signal_1v8`: if the card is at 1.8 V, the pins go there too, at 50 MHz. If it isn't, nothing changes. The card is at 1.8 V when its list of speeds
  has the fast ones **and** it doesn't offer the switch any more. Whoever turns this on has to write a speed or `follow` at every start, so the mismatch lasts from the ROM to that moment.

What each kind of card has to show before it gets the switch: 50 ordinary restarts in a row from 1.8 V, each with everything read right.
A restart through the power chip, which cuts the card's supply as well, would end the question. It costs the time of a start from off and touches the power chip, so it isn't planned.

## What stays unsafe

- **After a sleep, a restart or a crash the card still signals at 1.8 V** and the pins read it at 3.3 V. The standard asks for a power cut there, which the board can't do.
  Each kind of card has to show that it is read well that way before it gets the switch.
- **A card that falls silent in the middle of command 11** can stay silent until the power goes. What was not yet stored is then lost. That is why the switch
  writes everything first, and why it belongs right after the menu and never in a game.
- **Wrong data with a right checksum** is not noticed, as at 3.3 V. The search and the comparison are there to never come near it.

## Tested, in the emulator only

2026-12-27, Linux 7.0.11 from `kernel.sh` with `card_1v8=1`. The board is [h700-card-1v8.patch](../tools/cloud/h700-card-1v8.patch): a card, pins and a controller that behave as the
SD standard and the vendor's kernel say. **It proves that the program does what is meant, not that a real card agrees**, and its times mean nothing for a handheld.
Every case reads, writes and saves files on exFAT while the card is switched. Afterward every byte that was reported as stored is compared in the guest and once more in the card's file
outside it, and `fsck.exfat` checks the partition.

| Planted | Both speeds end at |
| --- | --- |
| Nothing. A card left at 1.8 V. The controller says "command done" twice for command 11 | SDR50, SDR104 |
| `follow` with a card at 1.8 V, also after a restart, a sleep and an error | 1.8 V pins, 50 MHz |
| `follow` with a card at 3.3 V, also one with a wrong list of speeds | 3.3 V, 50 MHz |
| 300 ms of quiet, in which the controller is switched off. Sleep. `off` and again. Restart. A crash | SDR50, SDR104 |
| Pins of other ports are taken. The card's driver goes, another one takes a pin of port F, the card comes back | SDR50, SDR104 |
| A card without 1.8 V | 3.3 V, 50 MHz |
| A card with DDR50 only: it says so only once it is at 1.8 V | 1.8 V pins, 50 MHz |
| Command 11: no answer, an answer and then nothing, no interrupt, lines that stay low, a card that misses its next three resets | 3.3 V, 50 MHz |
| The supply's switch does nothing. The value register does not confirm it | 3.3 V, 50 MHz |
| No point where the card can be read, a window that is too narrow | 1.8 V pins, 50 MHz |
| In use, under load: bad checksums on reads, on writes, silence, a controller that never ends, a reading window that moves | 1.8 V pins, 50 MHz, the request done again |
| In use: a card that restarts by itself, and so is at 3.3 V again | 3.3 V, 50 MHz, the request done again |
| The same, and the card restarts by itself some time after the way back | 3.3 V, 50 MHz, the request done again |
| A card at 1.8 V that this Linux didn't put there (a restart, a sleep, a switch taken for refused), and 3.3 V pins stop reaching it | 1.8 V pins, 50 MHz, the request done again |
| Bad checksums with a card that hears nothing at 3.3 V | 1.8 V pins, 50 MHz |

77 of 77 cases pass (2026-12-28). An earlier version, before the pins stayed at 1.8 V on the way back and before command 11 became an ordinary command, passed its 60 once more with Linux's bug checkers in (`asan` in [debug-kernel](../tools/cloud/debug-kernel/README.md): memory, lock order, sleeping, timers, DMA), which had nothing to say. This version passed its 77 with all of them but the memory checker (`locks`), also without a report. With the switch on and nobody asking, the pins never move, also with a card left at 1.8 V.

[check-boot-order.py](../tools/cloud/check-boot-order.py) and [check-card-refuses.py](../tools/cloud/check-card-refuses.py) pass as well. A kernel with [card-kept.patch](../tools/system/card-kept.patch) as well runs in the cases of [Before Linux](#before-linux).

**The check finds faults.** Each of these kernels was broken on purpose, and its case failed:

| Broken | What the check said |
| --- | --- |
| The pin driver may undo the switch | the pin driver undid the card's switch |
| Pins before supply on the way down | 3.3 V on pins that stand 1.8 |
| The failed write counts as done | wrong data in the guest and in the card's file |
| No way back | reads fail, data can't be read |
| The controller's own switch bit, and an old "command done" left standing | the card is refused (-2) and runs at 50 MHz |
| No 5 ms with the clock off | the clock came back before 5 ms |
| Timing not set again after a quiet moment | an error, and back at 3.3 V |
| No time limit for answers | never ends |
| Any reading point will do | SDR104 at a window that is too narrow |
| Fast timing left on after the way back | still set at an ordinary speed |

Again:

```sh
# QEMU 8.2.2 with both patches (tools/cloud/README.md), a kernel with card_1v8=1
patch -p1 < tools/cloud/h700-qemu.patch && patch -p1 < tools/cloud/h700-card-1v8.patch
JOBS=3 LOG=logs python3 tools/cloud/check-card-1v8.py QEMU IMAGE sun50i-h700-bird-rg-sp.dtb           # about 8 minutes
python3 tools/cloud/check-card-1v8.py QEMU IMAGE sun50i-h700-bird-rg-sp.dtb "sdr50 bad writes"       # one case
```

**Not tested:** our loader and the boot ROM with a card at 1.8 V, a card with a cache of its own (the emulated one has none), pulling the card at 1.8 V,
the second slot at the same time, power use, and any speed.

## What only a handheld can answer

In this order. The first two can each end the idea.

1. **Does a card at 1.8 V start again?** After `sdr50`: restart, a watchdog restart, and power off and on. If the boot ROM can't read it at 3.3 V, the handheld stays dark until its power goes. Only with a card whose data exists elsewhere.
2. **Is the way back sound?** `sdr50`, then `off` at once, then read and compare a gigabyte at 50 MHz with 1.8 V pins.
3. Does `0x0300b348` bit 5 say 1.8 V after the switch? If not, Linux always goes back (`refused`).
4. Does the controller answer command 11, with which interrupt bit, and do the busy bits show the lines low?
5. How fast does the supply fall? The patch waits 2 ms, a guess. A meter on the slot shows it.
6. The reading window: the line `100 MHz: ffe0 3fff 001f, phase 1 delay 28` in the log. How wide is it on each handheld, with each card, cold and after an hour of a game?
   How long is one delay step? Fewer than 4 of 16 points means that this speed is not for this handheld.
7. Is phase 180° for commands and 90° for data right for writing at 100 and 150 MHz on this board?
8. Hours of reading and writing with checksums, at each speed, in a warm handheld, with an empty battery and with the charger in. One error in a night is too many.
9. What does it give: MB/s, a large game's first start, and the time the switch itself takes. In the emulator all of that is meaningless.
10. Does the card draw more at 1.8 V, when idle and when reading? It keeps its limit of 200 mA.

## Before it goes in a build

- Someone has to write to the file after the menu is up, and again after waking. The place is one more row in [bird-init.h](../tools/system/bird-init.h) after `rocknix-autostart` and before
  `bird-readahead`. It is not there on purpose: no unit gets an electrical experiment by itself.
- **At a start it comes before the first write.** The driver stores everything first and lets no request through while it switches. What programs write in that moment waits in memory and would be lost
  with a card that never answers again. At a start nothing has been played yet, so nothing of value waits. After waking that isn't so: a game's save must be on the card first, or the
  handheld stays at 50 MHz until the next start.
- **A card that fell silent is never asked again.** That can't be noted afterward, because the card is gone. So the row writes the card's serial number to a file on the card first, stores it, switches,
  and removes it when the driver says `ready`. A start that finds the number of its own card there leaves the card at 3.3 V for good. Any error later in use writes the same note, from the reason in
  `signal_1v8`. Not written yet, because nobody asks for the switch yet.
- Then it is a choice: a switch in the configurator, hidden until the ten questions have answers.
- The reading point may never be [remembered](#the-reading-point).
