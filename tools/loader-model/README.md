# Does every start end in a running Linux?

Three models of the loader, checked over every order of events with [Blood](https://github.com/anomalyco/blood)'s
`pkg/verify`. **A side check: no birdOS build or test depends on it, and nothing in Blood ships.** It checks a model
of the code, not the code. The loaders' own checks run the built files ([uboot-fast/check](../../kernel/uboot-fast/check)).

- [starts.blood](starts.blood): from the boot ROM to a running Linux, over as many restarts as it takes. The first stage with
  [`spl:card-session`](../../docs/BOOT_ROM.md#written-splcard-session), [bird-boot](../../kernel/bird-boot/README.md), U-Boot
  behind it, the shared count of unfinished starts, the watchdog and the archive that arrives after the jump.
- [writes.blood](writes.blood): a loader file being written, the power cut anywhere and the write tried again.
- [cores.blood](cores.blood): two cores that unpack the kernel. It follows `pair.c` and `start.S`, which are off.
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

### Writing a loader file

The boot ROM checks the first stage's checksum. **Nothing checks the images behind it** (BL31 and bird-boot), so a good first stage
with half written images runs into them and stays dark until the card is in a reader.

| Way to write | A power cut in the middle |
| --- | --- |
| In the file's order, or the first stage last (until 2026-12-24) | Can leave that mixture |
| **Header zeroed first, written last after reading the rest back** ([bird-uboot-flash.sh](../../firmware/bird-uboot-flash.sh) now, [tested](../../kernel/rocknix/tests/test-uboot-flash.py)) | Never a mixture. Dark, but the ROM finds nothing and waits for USB ([FEL](../../docs/FEL.md), untried). Writing again repairs it and keeps the first backup. Ctrl-C or a lost connection does not stop a write |
| **Proposed: first stage and images a second time at sector 512**, one copy touched only while the other is whole | **Always starts**, old or new |

The second copy needs no new code: the ROM looks there by itself, today's first stage then reads its images 496 sectors further on
(U-Boot's own code, and [the linked replay](../../kernel/uboot-fast/check/spl_session.py) runs it), and it costs no time at a start. It needs
U-Boot behind bird-boot at sector 1024 (since 2026-12-25, for the next file), and at another place (2048) in every second file, so that
the old file's U-Boot is never overwritten. The first such write on A only loses U-Boot for its length. Over `fe50103b`, whose
images cover sector 512, the first write can still leave a dark unit. A new layout is dani's decision.

**Not solved by a second copy:** images that can't be read. The first stage reads them twice and stops, and the ROM doesn't know. A read
error in the first stage itself does lead to the second copy. **Assumed:** a card writes a sector whole or not at all. If one tears,
the ROM may stop before it looks at sector 512, as [BaseOS saw](../../docs/BASEOS_BOOT.md#for-the-loader).

**Two cores** ([pair.c](../../kernel/bird-boot/pair.c), off, in no loader file). Core 1 unpacks what core 0 says
has arrived. If it has not come when core 0 is done, core 0 takes its half. Every order of their single writes and reads (156 states):
**never both on that half, never nobody, never Linux with a piece missing or with core 1 in the loader's code, and core 0 never needs core 1 to go on.**
A core that comes under Linux finds only its page. U-Boot comes only by a restart once a core was asked for. Nine rules left out are each found.
What the caches do is taken from the [table there](../../kernel/bird-boot/README.md), not checked. `held-core.patch` is read, not modelled.
The model takes it that the U-Boot behind it can start the same kernel file. For the halves that needs a U-Boot with
[small-kernel.patch](../../kernel/bird-boot/uboot/small-kernel.patch).

Every safeguard left out is found: the count, the watchdog, U-Boot's checksum, the second read, and each rule for two cores.
A build whose selector lacks `bird.unfinished=1` restarts for ever if Linux hangs only when bird-boot starts it. That is known.

Run it like the [others](../power-model/README.md#run-it). A second on four cores.

## Assumed or left out

- Which steps fail is made up, not measured. How likely a half good session is, nobody knows.
- The ROM always reads the first stage. [A card still sending at a restart](../../kernel/bird-boot/README.md#a-card-that-was-still-sending) has to be tried on A.
- Caches, times, sizes, BL31 and the lamp are not in it. Neither is a card or a U-Boot that is itself damaged.
