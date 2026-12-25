Kernel split, seventh trial kernel. For A from memory only. Not a release, not signed, not for a card.

New against ../trial-kernel-split-6:
- woken_wake_function is in front.
- wait-longer.cpio.gz: /opt/bird/bird-wait-tf1 alone, which waits up to 500 ms for the card instead of 50 (b4c033d8b on dani/project-thread-277yhg,
  with the supervisor for review). Built with GCC 14 in the cloud. A later part of an archive replaces the file of the earlier one.

The archive: cat 19's-plain-archive wait-longer.cpio.gz > archive
             tools/kernel-split/split.py --join archive late-code trial-archive
late-code belongs to both kernels here and to no other. It has to come last. For the control use 19's archive with wait-longer.cpio.gz too.

1. plain, five against five of ../trial-kernel-split/KERNEL-control-plain. Before: menu 90 against 92, storage 346 against 310, applications 460 against 420.
2. pair, five starts if there is time. The sixth had one: 91, 345, 460.
Every start has to say "Checking disk(s): /dev/mmcblk0p1" and "fsck.fat skipped". One that says LABEL=BIRD ends the trial: my explanation is wrong then.
Please send all missed addresses again.
