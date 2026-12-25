Kernel split, fourth trial kernel: a recorder, not a speed trial. For A from memory only. Not a release, not signed, not for a card.

All late code is there, but each page of it stays closed until its first use, which is written down with the time. Ten seconds
after the late thread the log gets every use at once. So one start shows everything A needs that the emulated board doesn't.
Leave its times alone: every first use costs an exception.
late-code belongs to this kernel only.

  python3 tools/kernel-split/split.py --join ARCHIVE late-code JOINED
  trial.py BOOT PAYLOAD OUT --kernel KERNEL-split-record-plain --initrd JOINED

Two starts, each left alone for 20 seconds, then the kernel's log. Wanted: all lines with "bird-late" ("N uses", "use 0x... at ... us").
Better still, in the second start open a game after the menu: what it needs also counts, as it must not wait for blocks either.
Passed: one complete start on the emulated board, 36 uses, none before 1.4 s of its slow clock.
