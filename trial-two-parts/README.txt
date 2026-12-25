bird-boot in two parts, for A from memory only. First round, to find faults early. Not signed, not for a card, in no loader file.
Built from dani/project-thread-277yhg ae2666462 with TWO_PARTS=1 and Brotli, cloud GCC 13.3.
jump-lab-two.bin  the part that would be locked, in the lab form, no U-Boot behind it
START             the part that comes with a build. Goes into the trial's image: trial.py --start FILE (trial.py here; the same on main soon)
START-damaged     one bit changed. The locked part must refuse it. Without a U-Boot it restarts after half a second, count 2
START-hangs       good checksum, first instruction a loop. The 16 s watchdog must end it, count 1
Kernel: ../trial-late/KERNEL-late-halves and KERNEL-late, build 19's plain archive, --append "bird.unfinished=1 bird.archive=late"
START-180000, START-240000  the same START with filler behind it and a new checksum: what each byte and what the lookup cost (12:20 UTC round)
