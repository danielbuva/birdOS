Kernel split, second trial kernel, for A from memory only. Not a release, not signed, not for a card.

Same tree and recipe as ../trial-kernel-split, one file changed: arch/arm64/mm/bird-late.c. The thread unpacks and checks each
block in memory of its own with interrupts on. Only the copy into place, the cache work and the page entries have them off.
Compare with the KERNEL-control-plain that is already there: nothing else differs.
late-code belongs to this kernel only. The first folder's late-code makes it restart by itself after half a second, and the other way round.

  python3 tools/kernel-split/split.py --join ARCHIVE late-code JOINED
  trial.py BOOT PAYLOAD OUT --kernel KERNEL-split-plain --initrd JOINED

Must be in the log: "bird-late: all 35 blocks at ... ms, 0 misses".
Expected: the menu as early as with the control, or a millisecond or two later (three other cores are busy for about 60 ms).
Storage stays up to about 20 ms later IN THIS FORM, because the card's driver waits for all blocks and here none of that hides behind the card's read.
