Trial kernels for A, from memory only. Not a release, not signed, not for a card.
Recipe: main 2026-12-24 late (20fdb0e2 or later: three card reads fewer and drivers side by side are built in), Linux 7.0.11, GCC 14.2 on a PC.
Compare these two only with each other.
KERNEL-control  main as it is (the same bytes as KERNEL-three-reads)
KERNEL-unpack   zstd_registers=1, copy_ahead=1: SYSTEM unpacks with fewer cycles, pages are copied and cleared with earlier reads
Same config and symbol checksums, so build 18's driver files load with both.
Passed: three complete starts on the emulated board, the same kernel messages as the control, but for one warning at "refcount_t: underflow"
from sunxi_pmx_free. That is an old race in the pin driver which drivers side by side can meet, not from these two switches. It is harmless
(the pins' supply stays on). If a dmesg on A ever shows it, say so and go on.
On A: as K and R. One watched start each, then ten each, alternated. Menu, storage, applications ready, shell takes over. Then for each kernel
three first starts of one Game Boy and one Nintendo 64 game after a fresh start (time to first picture or first sound), if the usual test path can do it.
