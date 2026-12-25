# Second round of the loader in two parts, on A, from memory

BOOT is the installed build's boot folder (the one A selects). P is jump-lab-two.bin. All paths from the repo, trial.py is the one here
(copy it over kernel/uboot-fast/jump/trial.py of a clean checkout). `W="--way-back uboot-43.bin"`, `S='--append bird.start=1'`.
Everything has passed in the emulator. Nothing here needs a hand, and nothing is written but the trial's own file.

1. Ten ordinary starts: in turn `trial.py BOOT P out/before-N --start START-before --initrd BOOT/bird-initramfs.cpio.gz --sample --minutes .5` and `--start START`.
2. `trial.py BOOT P out/own $W $S --start START`: START starts A's own build, Linux takes the watchdog.
3. `... $W $S --start START-damaged --ends uboot`: U-Boot starts it.
4. `... $W $S --start START-hangs --ends restart`: nothing for 16 s, then A's own loader starts its own build.
5. Last: `... $W $S --start START-damaged --spare START --ends spare`: the spare starts it. The start after it is an ordinary restart.
Stop at the first thing that is not as written.
