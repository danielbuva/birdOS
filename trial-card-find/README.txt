Finding the card sooner. Trial kernels for A from memory only. Not a release, not signed, not for a card. All are ordinary zstd files, any bird-boot reads them.

KERNEL-times        ordinary kernel, no split. Only new: the log lists every question to TF1's card, "bird-card: CMD41 at ... us, took ..."
KERNEL-find         the same with tools/system/card-find.patch: shorter pauses, no search for a network card in TF1
KERNEL-split-find   the split's rehearsal (as trial-kernel-split-7) with card-find.patch and the list
late-code           for KERNEL-split-find only

Archive for all: 19's plain one and ../trial-kernel-split-7/wait-longer.cpio.gz. For KERNEL-split-find then late-code behind it with split.py --join.

1. KERNEL-times and KERNEL-find in turn, three each. Compare "initialized" of 4020000.mmc with "mmc0: new high speed SDHC card" (46 ms before), and storage.
2. KERNEL-split-find, five. Before: menu 90, storage 346, applications 450 to 460.
Please send all bird-card lines of one start of each, and the count of CMD41 in every start. More than two CMD41 means the card said "busy".
Also: is the second card slot and Wi-Fi as before, and does a menu row that reads the card still work. If mmc0 reports any error, stop.
Seen so far only in the emulator: complete starts of all three.
