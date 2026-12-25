Kernel split, sixth trial kernel: the rehearsal again, but the split costs Linux less. For A from memory only. Not a release, not signed, not for a card.

New against ../trial-kernel-split-5:
- The thread that unpacks late code runs only when a core has nothing else to do.
- Before that it checks the packed bytes as they arrive. The card's driver starts once all are checked, not once all are unpacked.
- sun8i_irq_thread, of_reserved_mem_device_release and everything else on the six early pages of A's recorder is in front.

KERNEL-split-rehearse-plain   zstd, for an ordinary trial from memory
KERNEL-split-rehearse-pair    the same kernel as two Brotli halves, for a start through bird-boot from memory
late-code                     for both of them, and for no other kernel. Late code of the older trials does not fit.

1. plain, five against five of ../trial-kernel-split/KERNEL-control-plain. Before: menu 102 against 92, storage 349 against 307, applications 460 against 410.
2. pair, one start is enough.
In the log: "bird-late: all 35 blocks there at X ms, in place at Y, Z misses". X is when the card's driver may start. Misses between X and Y are
possible now and cost about 2 ms each. Please send all missed addresses.
Passed: all 18 emulated fault cases, and one complete emulated start of the pair with 0 misses.
