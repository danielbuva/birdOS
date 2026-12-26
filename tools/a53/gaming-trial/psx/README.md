# Lab patch for the PlayStation emulator

For a freeze that comes only with `pcsx_rearmed_drc_thread=enabled`, in 1 of 4 starts of one game. Nothing here is in a
build. It goes on the source that the recipe prepares for libretro/pcsx_rearmed 228c14e, after
[pcsx-thread.patch](../../../system/pcsx-thread.patch) as of commit 97917f770.

`lab.patch` makes such a run repeat exactly. The emulator waits for its second thread for a number of interpreted blocks drawn
from a seed, instead of for as long as the thread needs:

- `PSX_LAB=seed,from,to`: requests `from` to `to`-1 wait 1 to 32,768 blocks, all others one block. `PSX_LAB=7` alone: all of them.
- `PSX_LAB_LOG=file`: at the first exception that is no interrupt and no system call, the registers, the last 65,536
  notes (1 translated code entered, 2 a request with its number, 3 a block interpreted; address, clock, return address)
  and the 2 MB of memory as `file.ram`.

Find a seed that freezes, then halve `from`..`to` until one request is left. The same seed with that request left out is the good run beside it.
