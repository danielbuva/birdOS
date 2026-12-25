All kernel gains together (main 1f841f1c7's switches: small_parts, three card reads, zstd-registers, copy-ahead, power_chip_first, packet_numbers,
early_records, exfat-new-file, exfat-deleted-name) and once more with records_beside. zstd, for build 18, trial.py --kernel as usual. From memory only.
1. KERNEL-saves-before (trial-kernel-saves), KERNEL-all, KERNEL-all-beside in turn, eight starts each: jump to menu, menu, storage, apps, free memory.
2. KERNEL-all-beside twelve more starts. In every start of KERNEL-all-beside run memory.py on the unit once the menu is up (menu open, about 10 s, no file written)
   and keep its line. Wanted: 0 wrong in all twenty, and nothing new in dmesg after it.
3. In the last start of KERNEL-all: a standby and wake-up, three times, the way the wake check over USB does it (docs/IDLE_POWER.md). power_chip_first changes the order
   in which the power chip's bus sleeps.
Both passed a complete start in the emulator.
4. KERNEL-all-halves: KERNEL-all-beside with held_core, in two halves, through loader-next/parts-3/jump-lab-piece.bin. Ten starts, memory.py in each: 4 CPUs, 0 wrong,
   first instruction to menu with and without the hand-over's 15 to 20 ms. It is what A will start with the new loader and the build after 20.
