Kernel split, version A, for A from memory only, first start with dani beside A. Not a release, not signed, not for a card.

Recipe: main 2026-12-24 (009fd592), late_archive=1 and kernel_split=1, folder_pages, loop_read_only and closed_list off, Linux 7.0.11,
GCC 14.2 on a PC, every function in a section of its own. The release uses 14.4: compare these only with each other.
docs/KERNEL_SPLIT.md, "Version A as built".

KERNEL-control(-plain)   everything in one piece, the same compiled parts
KERNEL-split(-plain)     without 4,501,504 bytes of code that no start ran. Needs late-code behind its early archive
late-code                those, in 35 blocks

-plain is an ordinary zstd file for any of our U-Boots, so for trial.py. The other form is for bird-boot or a U-Boot with small-kernel.

Function names are IN (nameless=0), other than asked: without them all of 18's driver files are refused, USB included. With them
all 5,394 checksums of its 93 driver files fit both kernels. From memory the size plays no part.

Early archive for KERNEL-split, with ARCHIVE the bird-initramfs.cpio.gz of the build that is started:
  python3 tools/kernel-split/split.py --join ARCHIVE late-code JOINED      (pads to a page of 4096, then appends)
  trial.py BOOT PAYLOAD OUT --kernel KERNEL-split-plain --initrd JOINED
  trial.py BOOT PAYLOAD OUT --kernel KERNEL-control-plain
No selector words. Must be in the log: "bird-late: all 35 blocks at ... ms, 0 misses". Any miss is followed by an offset: please send it.
KERNEL-split with an archive that is not joined restarts by itself after half a second.

Passed 2026-12-24 on the emulated board with build 18's card, applications ready and all 93 driver files loaded each time:
  KERNEL-control and KERNEL-split through bird-boot, the split's code arriving while Linux starts
  KERNEL-split-plain through U-Boot, everything there before Linux starts, as on A
needed.py on a recorded start of KERNEL-split: nothing late is run before the first mount. 0 misses in every start.
Can't show there: caches, speed, the real GPU, Wi-Fi, sound, sleep, games.
On A run the module test first (publish-test). A start from memory shows caches, maps and missing code, not a faster menu.
