The same trial as ../parts with Brotli's faster loop in bird-boot (main 4dfb152c). Kernels and U-Boot: ../parts.
Started build 18 with ../parts/KERNEL-pair in the emulator.
1. jump-stress-200-loop.bin with ../parts/KERNEL-pair: must say rounds 200, wrong 0, wrong 0, alone 0. The Image's sum (4th word)
   must be 2446324075308257707 as before. The wait after the last byte should fall from about 34-36 ms to nearly 0.
2. ../parts/jump-lab.bin against jump-lab-loop.bin, both with ../parts/KERNEL-pair, in turn, eight each, the same steps as last time.
   Expected: about 5 ms sooner, nothing left to unpack after the archive.
