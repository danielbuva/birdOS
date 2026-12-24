Trial kernels for A, from memory only, first start with dani beside A. Not a release, not signed, not for a card.

Recipe: main 2026-12-24 (d4211422 and the closed_list switch), Linux 7.0.11, GCC 14.2 on a PC. The release uses 14.4,
so compare these two only with each other.

KERNEL-control      main as it is
KERNEL-three-reads  folder_pages=1, loop_read_only=1, closed_list=1 (tools/system/kernel.sh)
                    128 KB less for each folder of the data partition, BIRD's whole FAT and ext4's empty list not read.
                    docs/SD_CARD.md, docs/STORAGE.md

Both have the watchdog's driver last (b4628c74), which build 19 has not. Build 18's driver files load with both; its checksums are those of 19's (trial-kernel-19).

Passed 2026-12-24 on the emulated board: complete starts with build 18's card, at least three each, all arrive, same kernel messages.
The ext4 list is no longer read there. The other two savings can't show on that card (4 KB clusters, no bird.sqfs). They were
counted in a test Linux.

On A: build 19's early archive as in the last trial, WITHOUT folder-first and WITHOUT usefree. Eight starts each, alternated, after one
start of each that doesn't count. Expected (estimate): applications at 300 to 325 ms instead of 375.
Then: restart in the ordinary way, and check that /storage and the data partition are clean.
