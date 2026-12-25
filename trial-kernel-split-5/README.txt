Kernel split, fifth trial kernel: the rehearsal again, with everything in front that the recorder found on A before 200 ms. For A from
memory only. Not a release, not signed, not for a card.

KERNEL-split-rehearse-plain   zstd, for an ordinary trial from memory
KERNEL-split-rehearse-pair    the same kernel as two Brotli halves (held_core is in), for a start through bird-boot from memory
late-code                     for both of them, and for no other kernel

Archive and late code count as arrived at the card's speed, as in ../trial-kernel-split-3.
1. plain, five against five of ../trial-kernel-split/KERNEL-control-plain: Linux's clock. Expected (estimate): menu about 97 to 100 against 92, 0 misses,
   storage and applications about 50 ms later than the control.
2. pair, one start, then five: that core 1 and missing code get on together on real caches. In the log: "smp: Brought up 1 node, 4 CPUs" and
   "bird-late: all 35 blocks ..., 0 misses".
Passed: one complete start of the pair on the emulated board, 0 misses.

2026-12-25, 04:15 UTC: KERNEL-split-rehearse-pair replaced. Same kernel and late-code, cut anew so that both cores finish together
(pair.py, LEAD). One complete emulated start: 4 CPUs, 0 misses.
