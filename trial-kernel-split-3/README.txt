Kernel split, third trial kernel: a rehearsal of the real start. For A from memory only. Not a release, not signed, not for a card.

Same tree and recipe as ../trial-kernel-split-2, two things changed:
- uart_get_divisor (0x86fd00 there, missed in 3 of 5 starts) is in front now, at 0x38a380.
- BIRD_LATE_REHEARSE: early archive and late code lie in memory whole, but count as arrived at the card's speed (23,800 bytes a
  millisecond, 8 ms of them before Linux). Archive, late code and the card's driver wait for them as they would after a loader's read.
late-code belongs to this kernel only.

  python3 tools/kernel-split/split.py --join ARCHIVE late-code JOINED
  trial.py BOOT PAYLOAD OUT --kernel KERNEL-split-rehearse-plain --initrd JOINED

Five starts against five of ../trial-kernel-split/KERNEL-control-plain. In the log: "bird-late: all 35 blocks at ... ms, N misses".
The last block should come near 110 to 120 ms. Every miss names an offset; look it up in System.map-split.
Expected (estimate): menu 95 to 105 against 91 ms. Storage and applications about 50 ms later than the control BY LINUX'S CLOCK: a start
through the loader begins about 95 ms sooner than with the kernel in one piece, which this trial cannot show.
Passed: one complete start on the emulated board, 0 misses, no driver file refused.
