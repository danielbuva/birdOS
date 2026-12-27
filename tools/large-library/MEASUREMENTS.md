# Four library sizes on a Mac

These measurements compare main at `8d7e9b6cf` with `6770bbc68`.
The indexer last changed in `629599386`.
[Run the same checks](README.md#run-the-checks) on an Apple silicon Mac.
This run used macOS 27.2.1, Python 3.14.8 and Apple Clang 21.0.0.

- [Index on one card](#index-on-one-card) and [two cards](#index-on-two-cards)
- [Menu and navigation](#menu-and-navigation)
- [Search and selection](#search-and-selection)
- [Favorites, Recent and collections](#favorites-recent-and-collections)
- [Box art](#box-art)
- [Offline scraper](#offline-scraper)

## Reading the tables

Each arrow goes from before to after. A single number means both results
were the same at the precision shown. Instructions, memory and elapsed
times are medians of nine runs for the index and menu, or seven runs for
the scraper. The two versions took turns going first. The index has a
separate run to count file operations. Menu and scraper file counts
agreed on every run.

The Mac's instruction counter includes work in the kernel, such as page
faults. It does not measure time spent waiting for a card.

Peak memory is the process's highest resident memory use up to that point.
It can include work from a previous step in that process. The tables use
KiB (1,024 bytes) and MiB (1,048,576 bytes).

**Reads / bytes** and **Writes / bytes** give the number of calls that
transferred data and the number of bytes they transferred. Zero means
neither. These are application requests for the generated files. They
do not include read-ahead, buffering, physical sectors or filesystem
bookkeeping. The status file for a second card is in the test folder.
On the handheld that file lives in memory.

## Index on one card

The index and menu use [generated libraries](cards.py). Four games out of
five are in GBA. At 30,000 games one folder has 10,000 files. There is
a path 24 folders deep, a file name almost 250 bytes long and the same
name in two systems. There are names in Japanese, Korean and Arabic and
names with emoji. The two discs and their playlist each have their own row.
Most test files are empty. The counts describe catalog work and small file
comparisons. Reading the contents of a real disc could cost much more.

**Process** measures the whole command with `/usr/bin/time -l`, including
Python startup and imports. **Mac ms** measures elapsed milliseconds around
that command, including the time program. **Peak MiB** is the whole
command's peak. **Inside main** measures a separate run with a counter
around the indexer's `main()` after loading the code. Both instruction
columns are in millions. Each scan starts a fresh process. The Mac's
filesystem cache stays in use across runs.

The first scan starts with eight favorites. The second scan changes nothing.
Then only the time of the large folder changes. The fourth scan follows a
rename of one game outside Favorites. The last follows eight renamed
favorites whose files all have the same size.

| Step | Games | Mac ms | Process (M) | Peak MiB | Inside main (M) |
| --- | ---: | ---: | ---: | ---: | ---: |
| First scan | 100 | 83.60 → 81.83 | 744.9 → 715.0 | 34.41 → 34.52 | 124.2 → 110.2 |
| First scan | 1,000 | 116.00 → 97.64 | 1,169.6 → 911.1 | 36.94 → 36.06 | 541.8 → 298.9 |
| First scan | 10,000 | 414.65 → 237.32 | 5,409.8 → 2,833.9 | 65.17 → 53.30 | 4,778.5 → 2,245.0 |
| First scan | 30,000 | 1,096.22 → 553.34 | 14,881.3 → 7,227.2 | 126.02 → 88.56 | 14,415.2 → 6,778.7 |
| Unchanged | 100 | 77.28 → 74.70 | 671.5 → 651.4 | 33.83 → 33.62 | 50.5 → 49.3 |
| Unchanged | 1,000 | 77.73 → 75.95 | 672.7 → 652.7 | 34.05 → 33.56 | 51.7 → 50.5 |
| Unchanged | 10,000 | 80.11 → 77.26 | 687.0 → 667.1 | 35.59 → 35.45 | 66.3 → 64.5 |
| Unchanged | 30,000 | 81.80 → 79.47 | 721.3 → 701.5 | 39.20 → 39.03 | 99.2 → 96.4 |
| Folder time | 100 | 78.38 → 75.39 | 676.3 → 655.8 | 34.16 → 33.67 | 55.0 → 53.9 |
| Folder time | 1,000 | 78.70 → 76.63 | 686.3 → 667.0 | 34.14 → 33.81 | 65.9 → 64.6 |
| Folder time | 10,000 | 87.50 → 84.51 | 802.0 → 781.4 | 37.64 → 37.53 | 181.1 → 179.1 |
| Folder time | 30,000 | 99.69 → 97.52 | 965.6 → 944.6 | 44.94 → 44.14 | 344.1 → 340.8 |
| One rename | 100 | 82.08 → 77.88 | 727.7 → 680.8 | 34.30 → 33.84 | 106.5 → 79.0 |
| One rename | 1,000 | 108.46 → 87.84 | 1,100.5 → 819.8 | 37.23 → 35.53 | 472.1 → 216.7 |
| One rename | 10,000 | 358.53 → 178.35 | 4,739.8 → 2,175.1 | 65.41 → 53.36 | 4,112.8 → 1,562.6 |
| One rename | 30,000 | 917.25 → 380.14 | 12,838.9 → 5,182.2 | 125.33 → 89.59 | 12,200.4 → 4,567.8 |
| Eight renames | 100 | 92.60 → 80.41 | 835.7 → 707.3 | 34.38 → 34.03 | 214.3 → 104.8 |
| Eight renames | 1,000 | 144.88 → 96.93 | 1,542.7 → 932.9 | 37.20 → 35.62 | 913.9 → 330.0 |
| Eight renames | 10,000 | 687.15 → 260.60 | 8,577.4 → 3,212.2 | 65.78 → 53.33 | 7,950.3 → 2,602.8 |
| Eight renames | 30,000 | 1,903.73 → 617.18 | 24,130.1 → 8,186.9 | 127.09 → 89.66 | 23,508.2 → 7,576.7 |

As a check on small libraries, a separate test ran the command directly
on 100 games, timing each process from outside Python. Across 45 pairs
on this Mac, the branch finished sooner in 43 first scans and 43 unchanged
scans. The median paired differences were 2.1 and 2.9 ms in its favor.

A separate pass counts Python file operations on the generated cards.
**Folders** counts calls to `scandir`. **Opens** includes open attempts.
**Stat** counts calls to `os.stat`, including failed lookups. **Empty**
counts reads that returned no bytes, including checks of the empty Game
Boy files. A report includes its elapsed time, so a change in the number
of digits can change a byte count.

| Step | Games | Folders | Opens | Stat | Empty | Reads / bytes | Writes / bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First scan | 100 | 43 | 46 | 149 | 16 | 9 / 392 | 6 / 26,739 |
| First scan | 1,000 | 43 | 226 | 329 | 196 | 9 / 392 | 6 / 215,656 |
| First scan | 10,000 | 51 | 2,026 | 2,137 | 1,996 | 9 / 392 | 6 / 2,113,307 → 6 / 2,113,306 |
| First scan | 30,000 | 81 | 6,026 | 6,167 | 5,996 | 9 / 392 | 6 / 6,341,022 |
| Unchanged | 100 | 11 | 9 | 132 | 0 | 5 / 7,612 | 0 |
| Unchanged | 1,000 | 11 | 9 | 132 | 0 | 5 / 27,649 | 0 |
| Unchanged | 10,000 | 11 | 9 | 140 | 0 | 5 / 230,060 → 5 / 230,059 | 0 |
| Unchanged | 30,000 | 11 | 9 | 170 | 0 | 5 / 674,563 | 0 |
| Folder time | 100 | 12 | 11 | 132 | 0 | 5 / 7,612 | 1 / 5,816 |
| Folder time | 1,000 | 12 | 11 | 132 | 0 | 5 / 27,649 | 1 / 25,851 |
| Folder time | 10,000 | 12 | 11 | 140 | 0 | 5 / 230,060 → 5 / 230,059 | 1 / 228,260 |
| Folder time | 30,000 | 12 | 11 | 170 | 0 | 5 / 674,563 | 1 / 672,763 |
| One rename | 100 | 12 | 17 | 150 | 0 | 5 / 8,704 | 4 / 24,339 |
| One rename | 1,000 | 12 | 17 | 330 | 0 | 5 / 42,419 | 4 / 199,576 |
| One rename | 10,000 | 12 | 17 | 2,138 | 0 | 5 / 381,628 | 4 / 1,960,427 → 4 / 1,960,426 |
| One rename | 30,000 | 12 | 17 | 6,168 | 0 | 5 / 1,130,131 | 4 / 5,884,142 |
| Eight renames | 100 | 12 | 279 → 55 | 952 → 252 | 0 | 262 / 10,088 → 38 / 9,192 | 15 / 26,735 |
| Eight renames | 1,000 | 12 | 279 → 55 | 8,332 → 1,332 | 0 | 262 / 43,803 → 38 / 42,907 | 15 / 201,972 |
| Eight renames | 10,000 | 12 | 279 → 55 | 82,140 → 12,140 | 0 | 262 / 383,012 → 38 / 382,116 | 15 / 1,962,823 → 15 / 1,962,822 |
| Eight renames | 30,000 | 12 | 279 → 55 | 246,170 → 36,170 | 0 | 262 / 1,131,515 → 38 / 1,130,619 | 15 / 5,886,538 |

The rename search checks each file once for the whole batch. At 30,000
games that saves 210,000 calls to `stat`. All eight renames still require
updates to Favorites and the index files. A catalog change still writes a
complete catalog and inventory. An unchanged scan reads the folder cache.

## Index on two cards

The first card has the GBA games. The second has the remaining games
and one exact copy of a small GBA file. The test uses directories and
links under a temporary folder. It leaves the files in place with
`--no-normalize`. It attaches the second card, scans again, changes the
time of the largest first-card folder, removes the second card and
reattaches it. The total shown is the count with both cards attached.

| Step | Games | Mac ms | Process (M) | Peak MiB | Inside main (M) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Attach | 100 | 84.22 → 82.81 | 742.3 → 716.0 | 34.30 → 34.52 | 121.0 → 110.5 |
| Attach | 1,000 | 113.82 → 97.44 | 1,140.8 → 913.8 | 36.92 → 36.12 | 511.3 → 301.8 |
| Attach | 10,000 | 396.69 → 242.05 | 5,099.3 → 2,879.4 | 63.05 → 53.47 | 4,481.6 → 2,270.5 |
| Attach | 30,000 | 1,032.45 → 563.43 | 14,030.7 → 7,370.7 | 121.95 → 92.36 | 13,602.4 → 6,909.1 |
| Unchanged | 100 | 77.89 → 75.54 | 671.3 → 652.1 | 34.14 → 33.56 | 50.0 → 49.1 |
| Unchanged | 1,000 | 79.14 → 75.42 | 676.4 → 655.3 | 34.16 → 33.84 | 54.6 → 53.6 |
| Unchanged | 10,000 | 82.89 → 79.52 | 725.4 → 704.8 | 36.14 → 35.88 | 104.3 → 102.3 |
| Unchanged | 30,000 | 91.17 → 87.69 | 838.7 → 817.3 | 40.55 → 40.22 | 217.1 → 212.8 |
| Folder time | 100 | 81.14 → 75.74 | 717.3 → 660.2 | 34.22 → 33.89 | 95.7 → 57.8 |
| Folder time | 1,000 | 106.94 → 80.30 | 1,068.3 → 710.8 | 36.36 → 34.28 | 439.3 → 108.6 |
| Folder time | 10,000 | 341.29 → 119.18 | 4,522.7 → 1,227.9 | 56.05 → 38.69 | 3,888.1 → 618.9 |
| Folder time | 30,000 | 863.41 → 194.52 | 12,115.1 → 2,274.4 | 100.25 → 49.78 | 11,485.4 → 1,661.1 |
| Remove | 100 | 81.39 → 77.59 | 713.3 → 672.2 | 34.09 → 33.64 | 92.1 → 69.6 |
| Remove | 1,000 | 101.12 → 82.85 | 994.0 → 761.7 | 35.97 → 34.70 | 364.0 → 160.1 |
| Remove | 10,000 | 285.80 → 143.39 | 3,739.2 → 1,683.4 | 53.47 → 43.58 | 3,107.0 → 1,073.4 |
| Remove | 30,000 | 710.82 → 275.78 | 9,884.8 → 3,733.1 | 94.69 → 64.89 | 9,227.0 → 3,122.1 |
| Reinsert | 100 | 82.54 → 78.45 | 726.7 → 684.7 | 34.25 → 33.89 | 105.8 → 81.6 |
| Reinsert | 1,000 | 107.82 → 88.63 | 1,071.9 → 823.7 | 37.00 → 35.45 | 443.1 → 221.2 |
| Reinsert | 10,000 | 339.53 → 185.93 | 4,473.7 → 2,246.7 | 63.25 → 53.59 | 3,838.3 → 1,635.0 |
| Reinsert | 30,000 | 866.80 → 397.73 | 12,067.9 → 5,408.4 | 120.97 → 92.88 | 11,406.5 → 4,794.0 |

| Step | Games | Folders | Opens | Stat | Empty | Reads / bytes | Writes / bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Attach | 100 | 44 | 40 | 146 | 16 | 17 / 446 → 3 / 390 | 6 / 26,420 → 6 / 26,512 |
| Attach | 1,000 | 44 | 220 | 326 | 196 | 17 / 449 → 3 / 393 | 6 / 220,739 → 6 / 220,831 |
| Attach | 10,000 | 52 | 2,020 | 2,134 | 1,996 | 17 / 452 → 3 / 396 | 6 / 2,172,347 → 6 / 2,172,438 |
| Attach | 30,000 | 82 | 6,020 | 6,164 | 5,996 | 17 / 452 → 3 / 396 | 6 / 6,519,942 → 6 / 6,520,034 |
| Unchanged | 100 | 15 | 9 | 129 → 131 | 0 | 4 / 6,573 → 4 / 6,665 | 0 |
| Unchanged | 1,000 | 15 | 9 | 129 → 131 | 0 | 4 / 26,613 → 4 / 26,705 | 0 |
| Unchanged | 10,000 | 18 | 9 | 137 → 139 | 0 | 4 / 228,982 → 4 / 229,074 | 0 |
| Unchanged | 30,000 | 26 | 9 | 167 → 169 | 0 | 4 / 673,365 → 4 / 673,457 | 0 |
| Folder time | 100 | 16 | 12 | 149 → 148 | 0 | 5 / 8,007 → 5 / 8,099 | 1 / 6,054 → 1 / 6,146 |
| Folder time | 1,000 | 16 | 12 | 329 → 328 | 0 | 5 / 43,527 → 5 / 43,619 | 1 / 26,090 → 1 / 26,182 |
| Folder time | 10,000 | 19 | 12 | 2,137 → 2,136 | 0 | 5 / 400,696 → 5 / 400,788 | 1 / 228,455 → 1 / 228,547 |
| Folder time | 30,000 | 27 | 12 | 6,167 → 6,166 | 0 | 5 / 1,189,079 → 5 / 1,189,171 | 1 / 672,838 → 1 / 672,930 |
| Remove | 100 | 8 | 16 | 122 | 0 | 3 / 7,616 → 3 / 7,708 | 4 / 20,823 |
| Remove | 1,000 | 8 | 16 | 122 | 0 | 3 / 43,132 → 3 / 43,224 | 4 / 165,280 → 4 / 165,279 |
| Remove | 10,000 | 8 | 16 | 127 | 0 | 3 / 400,297 → 3 / 400,389 | 4 / 1,618,172 → 4 / 1,618,171 |
| Remove | 30,000 | 8 | 16 | 149 | 0 | 3 / 1,188,680 → 3 / 1,188,772 | 4 / 4,857,464 |
| Reinsert | 100 | 15 | 21 | 148 | 0 | 20 / 7,318 → 6 / 7,262 | 5 / 24,986 → 5 / 25,078 |
| Reinsert | 1,000 | 15 | 21 | 328 | 0 | 20 / 39,596 → 6 / 39,540 | 5 / 203,825 → 5 / 203,916 |
| Reinsert | 10,000 | 18 | 21 | 2,136 | 0 | 20 / 364,249 → 6 / 364,193 | 5 / 2,000,633 → 5 / 2,000,724 |
| Reinsert | 30,000 | 26 | 21 | 6,166 | 0 | 20 / 1,080,328 → 6 / 1,080,272 | 5 / 6,004,228 → 5 / 6,004,320 |

The second card's folders are listed each time. With one matching game,
the unchanged scan checks two more files and reads 92 more bytes of cache.
A file on either card could have changed in place. A short file needs one
read to supply all eight samples. After a folder time changes, the indexer
still checks for changed Game Boy and Game Boy Color cartridges. It can
skip rebuilding the rest of the catalog.

Another test put 4,096 matching games on each card. One file near the end
of the second list changed without a change to its size or its folder time.
The indexer checked 8,190 unchanged files once each and both files in the
affected pair twice. It read samples from only those two files. A direct
comparison of all the bytes and a forced rebuild agreed on all 4,097 rows.

A separate check alternated both versions on the same files at each size.
One extra game and one duplicate came from the second card. Both versions
read the same catalog and inventory. After an in-place edit made the two
copies different, the branch listed both and main read the result. Favorites
kept the same bytes.

## Menu and navigation

The launcher's production code is identical in both revisions. The
compiled test programs also have identical machine code in `__text`.
Small differences in the counts do not establish a speed change.
At each size, the menu's two generated catalogs matched the indexer's
file byte for byte.

The test draws into memory and calls the menu's navigation functions.
It draws Home before storage is ready, loads the catalog and checks it
again. **Counter alone** shows the cost of taking a measurement.
The first list is the GBA list. The letter jumps go back and forth across
the first group of titles. The 32 random picks must each choose another
game in the same system.

| Step | Games | Instructions | Peak KiB | Opens | Reads / bytes | Writes / bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Counter alone | 100 | 12,356 → 12,359 | 1,760 → 1,744 | 0 | 0 | 0 |
| Counter alone | 1,000 | 12,381 | 1,760 → 1,744 | 0 | 0 | 0 |
| Counter alone | 10,000 | 12,306 → 12,331 | 1,760 → 1,744 | 0 | 0 | 0 |
| Counter alone | 30,000 | 12,331 → 12,312 | 1,760 → 1,744 | 0 | 0 | 0 |
| Home | 100 | 845,032 → 842,099 | 3,104 → 3,088 | 0 | 0 | 0 |
| Home | 1,000 | 845,616 → 847,169 | 3,104 → 3,088 | 0 | 0 | 0 |
| Home | 10,000 | 841,019 → 846,373 | 3,104 → 3,088 | 0 | 0 | 0 |
| Home | 30,000 | 841,970 → 847,763 | 3,104 → 3,088 | 0 | 0 | 0 |
| Load catalog | 100 | 199,549 → 199,423 | 3,152 → 3,136 | 1 | 2 / 7,847 | 0 |
| Load catalog | 1,000 | 256,312 → 255,857 | 3,216 → 3,200 | 1 | 2 / 72,757 | 0 |
| Load catalog | 10,000 | 822,535 → 828,962 | 3,856 → 3,840 | 1 | 2 / 725,077 | 0 |
| Load catalog | 30,000 | 2,148,406 → 2,125,178 | 5,280 → 5,264 | 1 | 2 / 2,182,683 | 0 |
| Same catalog | 100 | 180,336 → 193,145 | 3,184 | 1 | 1 / 128 | 0 |
| Same catalog | 1,000 | 180,659 → 193,509 | 3,248 | 1 | 1 / 128 | 0 |
| Same catalog | 10,000 | 180,804 → 193,714 | 3,888 | 1 | 1 / 128 | 0 |
| Same catalog | 30,000 | 180,871 → 193,702 | 5,312 | 1 | 1 / 128 | 0 |
| First list | 100 | 424,574 → 424,529 | 3,200 | 0 | 0 | 0 |
| First list | 1,000 | 424,579 → 424,554 | 3,264 | 0 | 0 | 0 |
| First list | 10,000 | 424,524 → 424,540 | 3,904 | 0 | 0 | 0 |
| First list | 30,000 | 424,579 → 424,524 | 5,328 | 0 | 0 | 0 |
| 16 redraws | 100 | 6,599,184 → 6,599,189 | 3,200 | 0 | 0 | 0 |
| 16 redraws | 1,000 | 6,599,209 → 6,599,189 | 3,264 | 0 | 0 | 0 |
| 16 redraws | 10,000 | 6,599,139 → 6,599,164 | 3,904 | 0 | 0 | 0 |
| 16 redraws | 30,000 | 6,599,164 → 6,599,159 | 5,328 | 0 | 0 | 0 |
| 36 steps | 100 | 3,242,948 → 3,242,952 | 3,200 | 0 | 0 | 0 |
| 36 steps | 1,000 | 3,242,973 → 3,243,003 | 3,264 | 0 | 0 | 0 |
| 36 steps | 10,000 | 3,242,922 → 3,242,928 | 3,904 | 0 | 0 | 0 |
| 36 steps | 30,000 | 3,242,928 | 5,328 | 0 | 0 | 0 |
| 64 letter jumps | 100 | 19,420,071 → 19,420,051 | 3,200 | 0 | 0 | 0 |
| 64 letter jumps | 1,000 | 19,349,337 | 3,264 | 0 | 0 | 0 |
| 64 letter jumps | 10,000 | 19,279,890 → 19,279,891 | 3,904 | 0 | 0 | 0 |
| 64 letter jumps | 30,000 | 19,632,435 → 19,639,902 | 5,328 | 0 | 0 | 0 |
| 32 random picks | 100 | 8,740,883 | 3,200 | 0 | 0 | 0 |
| 32 random picks | 1,000 | 9,027,347 | 3,264 | 0 | 0 | 0 |
| 32 random picks | 10,000 | 8,971,228 | 3,904 | 0 | 0 | 0 |
| 32 random picks | 30,000 | 8,324,465 → 8,324,485 | 5,328 | 0 | 0 | 0 |

## Search and selection

These counts include typing the full query, one character at a time.
AMBER has up to 10,000 hits. TRAIL 00 checks two words. TWIN matches
games in two systems. NEEDLE appears after 235 characters. ZZZ has no
matches. A new search still has to consider every eligible game.

The menu keeps the original file paths. A name with no characters left
after conversion to ASCII shows as `UNTITLED`. Four files share that
label here. The test inserts a fifth above the selected result in Search
and then removes it in the game list. Both times the highlight must
follow the same path. The replacement counts include reading the new
catalog and reloading Favorites and Recent.

| Step | Games | Instructions | Peak KiB | Opens | Reads / bytes | Writes / bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AMBER | 100 | 95,993 → 96,000 | 3,216 | 0 | 0 | 0 |
| AMBER | 1,000 | 731,875 → 731,800 | 3,280 | 0 | 0 | 0 |
| AMBER | 10,000 | 7,126,328 → 7,126,222 | 3,936 | 0 | 0 | 0 |
| AMBER | 30,000 | 21,039,106 → 21,035,911 | 5,392 | 0 | 0 | 0 |
| TRAIL 00 | 100 | 155,966 → 155,967 | 3,216 | 0 | 0 | 0 |
| TRAIL 00 | 1,000 | 1,259,303 → 1,259,328 | 3,280 | 0 | 0 | 0 |
| TRAIL 00 | 10,000 | 12,519,541 | 3,936 | 0 | 0 | 0 |
| TRAIL 00 | 30,000 | 30,131,024 → 30,131,000 | 5,392 | 0 | 0 | 0 |
| TWIN | 100 | 75,015 | 3,216 | 0 | 0 | 0 |
| TWIN | 1,000 | 541,149 | 3,280 | 0 | 0 | 0 |
| TWIN | 10,000 | 5,235,937 → 5,235,887 | 3,936 | 0 | 0 | 0 |
| TWIN | 30,000 | 15,043,642 → 15,043,643 | 5,392 | 0 | 0 | 0 |
| NEEDLE | 100 | 95,846 → 95,870 | 3,216 | 0 | 0 | 0 |
| NEEDLE | 1,000 | 467,364 → 467,340 | 3,280 | 0 | 0 | 0 |
| NEEDLE | 10,000 | 4,250,337 → 4,250,357 | 3,936 | 0 | 0 | 0 |
| NEEDLE | 30,000 | 13,172,236 | 5,392 | 0 | 0 | 0 |
| ZZZ | 100 | 49,617 → 49,642 | 3,216 | 0 | 0 | 0 |
| ZZZ | 1,000 | 389,958 | 3,280 | 0 | 0 | 0 |
| ZZZ | 10,000 | 3,826,313 → 3,826,288 | 3,936 | 0 | 0 | 0 |
| ZZZ | 30,000 | 11,341,625 → 11,341,765 | 5,392 | 0 | 0 | 0 |
| Replace in Search | 100 | 1,110,134 → 1,110,112 | 4,816 | 4 | 4 / 9,763 | 0 |
| Replace in Search | 1,000 | 1,671,496 → 1,671,245 | 4,976 | 4 | 4 / 74,611 | 0 |
| Replace in Search | 10,000 | 5,741,593 → 5,743,591 | 6,496 | 4 | 4 / 726,931 | 0 |
| Replace in Search | 30,000 | 14,702,170 → 14,548,928 | 9,872 | 4 | 4 / 2,184,537 | 0 |
| Replace in list | 100 | 1,005,301 → 1,005,278 | 4,816 | 4 | 4 / 9,717 | 0 |
| Replace in list | 1,000 | 1,201,321 → 1,201,193 | 4,976 | 4 | 4 / 74,565 | 0 |
| Replace in list | 10,000 | 1,558,176 → 1,557,400 | 6,496 | 4 | 4 / 726,885 | 0 |
| Replace in list | 30,000 | 2,227,108 → 2,226,752 | 9,872 | 4 | 4 / 2,184,491 | 0 |

## Favorites, Recent and collections

The test loads nine favorites and saves a tenth. It writes the temporary
file and checks the order of synchronization and replacement. The file
swap, directory sync and release of memory pages are simulated. A separate
check gives the new file three writable bytes. The menu requests removal
of the partial file and restores the star and the highlight. The original
file stays intact.

Recent has 36 entries. The collection and Finished each have an address
for every game. The menu displays up to 512 entries in each collection.
Membership can stop at the first hit. A hit at the end takes the whole file.

The second scrolling test checks the Finished marks on screen. Kids
mode uses individual favorites and a favorite system. It checks 24
random picks and a search for the three disc and playlist entries.

| Step | Games | Instructions | Peak KiB | Opens | Reads / bytes | Writes / bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Load Favorites | 100 | 199,409 → 199,372 | 3,232 | 1 | 1 / 364 | 0 |
| Load Favorites | 1,000 | 210,579 → 210,610 | 3,296 | 1 | 1 / 364 | 0 |
| Load Favorites | 10,000 | 231,722 → 231,694 | 3,952 | 1 | 1 / 364 | 0 |
| Load Favorites | 30,000 | 265,456 → 265,525 | 5,408 | 1 | 1 / 364 | 0 |
| Save Favorites | 100 | 452,301 → 451,550 | 3,232 | 2 | 0 | 1 / 401 |
| Save Favorites | 1,000 | 487,553 → 494,850 | 3,296 | 2 | 0 | 1 / 404 |
| Save Favorites | 10,000 | 483,638 → 482,005 | 3,952 | 2 | 0 | 1 / 404 |
| Save Favorites | 30,000 | 489,256 → 471,777 | 5,408 | 2 | 0 | 1 / 404 |
| Load Recent | 100 | 354,191 → 354,395 | 3,232 | 2 | 1 / 1,506 | 0 |
| Load Recent | 1,000 | 509,412 → 509,385 | 3,296 | 2 | 1 / 1,444 | 0 |
| Load Recent | 10,000 | 540,824 → 540,817 | 3,952 | 2 | 1 / 1,444 | 0 |
| Load Recent | 30,000 | 553,985 → 554,159 | 5,408 | 2 | 1 / 1,444 | 0 |
| Open collection | 100 | 494,384 → 494,371 | 3,232 | 1 | 10 / 4,728 | 0 |
| Open collection | 1,000 | 2,907,386 → 2,907,363 | 3,296 | 1 | 44 / 22,528 | 0 |
| Open collection | 10,000 | 3,140,141 → 3,140,047 | 3,952 | 1 | 41 / 20,992 | 0 |
| Open collection | 30,000 | 3,329,810 → 3,329,613 | 5,408 | 1 | 41 / 20,992 | 0 |
| First member | 100 | 166,772 → 166,792 | 3,232 | 1 | 1 / 512 | 0 |
| First member | 1,000 | 167,070 → 167,050 | 3,296 | 1 | 1 / 512 | 0 |
| First member | 10,000 | 167,246 → 167,260 | 3,952 | 1 | 1 / 512 | 0 |
| First member | 30,000 | 167,254 → 167,243 | 5,408 | 1 | 1 / 512 | 0 |
| Last member | 100 | 251,170 → 251,173 | 3,232 | 1 | 10 / 4,728 | 0 |
| Last member | 1,000 | 978,843 → 978,790 | 3,296 | 1 | 88 / 44,923 | 0 |
| Last member | 10,000 | 8,341,578 → 8,341,624 | 3,952 | 1 | 876 / 448,483 | 0 |
| Last member | 30,000 | 24,904,709 → 24,909,975 | 5,408 | 1 | 2,655 / 1,359,286 | 0 |
| Load Finished | 100 | 469,710 → 469,719 | 3,232 | 1 | 10 / 4,728 | 0 |
| Load Finished | 1,000 | 2,369,870 → 2,369,867 | 3,296 | 1 | 46 / 23,552 | 0 |
| Load Finished | 10,000 | 2,827,615 → 2,827,640 | 3,952 | 1 | 45 / 23,040 | 0 |
| Load Finished | 30,000 | 3,072,950 → 3,072,737 | 5,408 | 1 | 45 / 23,040 | 0 |
| 36 steps with marks | 100 | 3,337,683 → 3,337,663 | 3,232 | 0 | 0 | 0 |
| 36 steps with marks | 1,000 | 3,337,688 | 3,296 | 0 | 0 | 0 |
| 36 steps with marks | 10,000 | 3,337,663 | 3,952 | 0 | 0 | 0 |
| 36 steps with marks | 30,000 | 3,337,668 → 3,337,663 | 5,408 | 0 | 0 | 0 |
| 24 Kids picks | 100 | 7,225,597 | 3,232 | 0 | 0 | 0 |
| 24 Kids picks | 1,000 | 7,576,032 → 7,576,007 | 3,296 | 0 | 0 | 0 |
| 24 Kids picks | 10,000 | 7,575,714 | 3,952 | 0 | 0 | 0 |
| 24 Kids picks | 30,000 | 7,462,251 → 7,462,276 | 5,408 | 0 | 0 | 0 |
| Kids search | 100 | 27,758 → 27,733 | 3,232 | 0 | 0 | 0 |
| Kids search | 1,000 | 28,007 → 27,957 | 3,296 | 0 | 0 | 0 |
| Kids search | 10,000 | 28,177 → 28,202 | 3,952 | 0 | 0 | 0 |
| Kids search | 30,000 | 28,877 | 5,408 | 0 | 0 | 0 |

## Box art

The mixed list shows nine covers drawn from two systems. The details
test checks six games. On the first GBA cover, the menu reads and
checks the whole table for that system. At 30,000 games the table has
24,000 rows. The last cover uses the same table. A missing picture and a
short read must both leave the menu without a selected picture.

| Step | Games | Instructions | Peak KiB | Opens | Reads / bytes | Writes / bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nine mixed covers | 100 | 1,089,420 → 1,089,237 | 3,328 | 6 | 13 / 776 | 0 |
| Nine mixed covers | 1,000 | 1,107,756 → 1,107,807 | 3,408 | 6 | 13 / 6,536 | 0 |
| Nine mixed covers | 10,000 | 1,181,772 → 1,181,509 | 4,112 | 6 | 13 / 64,136 | 0 |
| Nine mixed covers | 30,000 | 1,352,361 → 1,352,432 | 5,696 | 6 | 13 / 192,136 | 0 |
| Six details pages | 100 | 3,920,239 → 3,925,690 | 4,816 | 18 | 22 / 4,608 | 0 |
| Six details pages | 1,000 | 3,931,657 → 3,934,931 | 4,896 | 18 | 22 / 16,128 | 0 |
| Six details pages | 10,000 | 4,066,808 → 4,069,165 | 5,664 | 18 | 22 / 131,328 | 0 |
| Six details pages | 30,000 | 4,363,369 → 4,358,878 | 7,376 | 18 | 22 / 387,328 | 0 |
| First cover | 100 | 344,912 → 344,911 | 4,816 | 3 | 4 / 3,136 | 0 |
| First cover | 1,000 | 378,260 → 378,330 | 4,912 | 3 | 4 / 26,176 | 0 |
| First cover | 10,000 | 637,187 → 636,878 | 5,792 | 3 | 4 / 256,576 | 0 |
| First cover | 30,000 | 1,584,583 → 1,590,118 | 7,744 | 3 | 4 / 768,576 | 0 |
| Last cover | 100 | 23,828 | 4,816 | 0 | 2 / 544 | 0 |
| Last cover | 1,000 | 24,144 → 24,094 | 4,912 | 0 | 2 / 544 | 0 |
| Last cover | 10,000 | 24,102 → 24,127 | 5,792 | 0 | 2 / 544 | 0 |
| Last cover | 30,000 | 24,138 | 7,744 | 0 | 2 / 544 | 0 |

## Offline scraper

Both scraper test programs were identical byte for byte. The test runs
the planner, picture maker and writer on one thread. Each size has one
system. All sizes use the same 30,000-title reference index. Its 810,161
bytes are mapped before counting and are separate from the read totals.
Planning includes the catalog, Favorites and Recent. The test checks every
request without sending it.

Each good local picture is an 8 by 8 PNG of a distinct color. Every tenth
file is broken. At 30,000 games the test checks 27,000 covers and their
thumbnails, plus 3,000 missing pictures. The writes include the table
and compressed blocks at their offsets in the picture file. The number
of bytes written can be smaller than the length of that file. The test
checks the missing list after import and on reopening. Similar-name
queries swap two words and give half the games a number outside the
reference index.

| Step | Games | Instructions | Peak KiB | Reads / bytes | Writes / bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plan requests | 100 | 3,362,841 → 3,352,864 | 5,888 | 3 / 9,652 | 0 |
| Plan requests | 1,000 | 20,393,106 → 20,395,932 | 6,192 | 3 / 80,302 | 0 |
| Plan requests | 10,000 | 190,940,879 → 191,036,409 | 8,720 → 8,704 | 3 / 786,802 | 0 |
| Plan requests | 30,000 | 604,416,701 → 604,339,288 | 13,984 → 14,000 | 3 / 2,356,802 | 0 |
| Make covers | 100 | 30,010,495 → 29,933,155 | 6,384 → 6,400 | 103 / 16,332 | 91 / 6,832 |
| Make covers | 1,000 | 283,322,320 → 284,328,479 | 6,880 | 1,003 / 147,102 | 901 / 68,032 |
| Make covers | 10,000 | 3,214,747,728 → 3,214,342,904 | 10,320 | 10,003 / 1,462,201 | 9,001 / 680,032 |
| Make covers | 30,000 | 12,172,434,378 → 11,582,868,601 | 17,760 | 30,003 / 4,386,826 | 27,001 / 2,040,032 |
| Missing after import | 100 | 7,507 → 7,483 | 6,400 → 6,416 | 0 | 0 |
| Missing after import | 1,000 | 18,552 | 6,896 | 0 | 0 |
| Missing after import | 10,000 | 129,974 → 129,999 | 10,336 | 0 | 0 |
| Missing after import | 30,000 | 389,819 → 375,988 | 17,808 → 17,776 | 0 | 0 |
| Reopen | 100 | 3,854,981 → 3,852,079 | 5,744 | 4 / 12,884 | 0 |
| Reopen | 1,000 | 27,351,751 → 27,345,832 | 6,048 → 6,032 | 4 / 112,334 | 0 |
| Reopen | 10,000 | 267,520,313 → 267,579,163 | 8,192 → 8,176 | 4 / 1,106,834 | 0 |
| Reopen | 30,000 | 813,540,729 → 813,564,934 | 13,504 → 14,016 | 4 / 3,316,834 | 0 |
| Missing on reopen | 100 | 21,887 → 21,903 | 5,776 | 0 | 0 |
| Missing on reopen | 1,000 | 229,279 | 6,080 → 6,064 | 0 | 0 |
| Missing on reopen | 10,000 | 2,961,544 → 2,952,170 | 8,240 | 0 | 0 |
| Missing on reopen | 30,000 | 9,804,146 → 9,803,642 | 13,552 → 14,048 | 0 | 0 |
| Similar names | 100 | 150,226,582 → 150,180,833 | 9,920 | 0 | 0 |
| Similar names | 1,000 | 161,563,937 → 161,577,313 | 9,936 | 0 | 0 |
| Similar names | 10,000 | 275,743,843 → 275,760,165 | 10,048 | 0 | 0 |
| Similar names | 30,000 | 546,115,254 → 546,085,387 | 10,272 → 10,288 | 0 | 0 |

Requests, import, reopening and the similar-name check each run in a
fresh process. Each missing list shares the preceding process and stops
counting when the list is ready to draw. At 30,000 games the paired
instruction differences for making covers ranged from −13.1% to +4.3%.
Their median was +0.4%. The two separate medians in the table do not
show a reliable speed change.
