# A test kernel that says where Linux waits on A

Linux 7.0.11 with main's switches of 2026-12-26 plus `early_marks=1 boot_waits=1 early_spans=1 quiet_retry=1`
(branch dani/project-thread-9shscc, commit 1f54ff48). Never for a build: it notes every wait of the start's own
thread and writes about 400 lines to the log after /init. It has run in the emulated handheld up to /init, every
built-in device keeps its number, and into an old card's start until bird-init loads modules. It has not been on a handheld.

What is wanted from A: three ordinary starts from memory of this kernel, no other change, and after each
`dmesg > waits-N.txt` before the log wraps (within a minute of the menu), and `cat /proc/cmdline`.
Three starts of the installed kernel next to them, same way, if there is time.

What it settles:
- the wait for the power chip (4 to 6 ms), for USB and the speed control before the buttons (about 5 ms), the GPU's 2 to 5 ms
- whether `quiet_retry` gives the 5.9 ms at "legacy console [ttyS0]" to "ttyS1" (7.2 ms on every log so far)

Built in the cloud with GCC 14.2 for AArch64, own config (`config`), without signing. If a start from memory needs a
kernel from the ordinary recipe, set the four switches there instead.

`Image.zst` is the same kernel packed as the recipe packs the card's KERNEL (added 11:20 UTC). Its modules' checksums are those of the installed build's kernel, see `../boot-kit/crc.py`.
