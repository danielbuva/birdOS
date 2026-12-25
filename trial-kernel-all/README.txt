All kernel gains together (main 1f841f1c7's switches: small_parts, three card reads, zstd-registers, copy-ahead, power_chip_first, packet_numbers,
early_records, exfat-new-file, exfat-deleted-name) and once more with records_beside. zstd, for build 18, trial.py --kernel as usual. From memory only.
1. KERNEL-saves-before (trial-kernel-saves), KERNEL-all, KERNEL-all-beside in turn, eight starts each: jump to menu, menu, storage, apps, free memory.
2. KERNEL-all-beside twelve more starts. In every start of KERNEL-all-beside run memory.py on the unit once the menu is up (menu open, about 10 s, no file written)
   and keep its line. Wanted: 0 wrong in all twenty, and nothing new in dmesg after it.
3. In the last start of KERNEL-all: a standby and wake-up, three times, the way the wake check over USB does it (docs/IDLE_POWER.md). power_chip_first changes the order
   in which the power chip's bus sleeps.
Both passed a complete start in the emulator.
