# Large libraries

These tests make their own games, lists and pictures in temporary folders.
They run the indexer, the menu and the offline parts of the scraper on a
computer. [The full tables](MEASUREMENTS.md) give the instruction counts,
memory use, reads and writes for each step.

## What the Mac measured

These are the figures of the `codex/huge-library-2` branch, taken before its
merge. The branch's two changes to games matched by file name are not in this
count, and what review changed was not measured again on a Mac.

The arrows go from main at `8d7e9b6cf` to `6770bbc68`. M means millions
of instructions for the whole index command. Peak memory is for the first
scan. The two-card column changes only the time of one folder.

| Games | First scan (M) | Peak MiB | Unchanged (M) | Two cards, folder time (M) | Eight renames (M) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 100 | 744.9 → 715.0 | 34.4 → 34.5 | 671.5 → 651.4 | 717.3 → 660.2 | 835.7 → 707.3 |
| 1,000 | 1,169.6 → 911.1 | 36.9 → 36.1 | 672.7 → 652.7 | 1,068.3 → 710.8 | 1,542.7 → 932.9 |
| 10,000 | 5,409.8 → 2,833.9 | 65.2 → 53.3 | 687.0 → 667.1 | 4,522.7 → 1,227.9 | 8,577.4 → 3,212.2 |
| 30,000 | 14,881.3 → 7,227.2 | 126.0 → 88.6 | 721.3 → 701.5 | 12,115.1 → 2,274.4 | 24,130.1 → 8,186.9 |

At 30,000 games, the first scan on this Mac took 553 ms, down from
1,096 ms. Following eight renames took 617 ms, down from 1,904 ms.
An unchanged scan wrote nothing at any size. At 100 games, all ten
index tests had lower median times. Peak memory for the first scan
rose by 0.11 MiB on one card and 0.22 MiB on two.

The menu and scraper use the same production code at both commits.
Their measurements show how the cost changes with library size.
Once the catalog was loaded, drawing the first list, scrolling and
jumping by letter took no file reads or writes in the navigation test.
The first cover still needs the picture table for its system.

## What changed

The indexer works out each folder's path once. It adds a file name only
when it needs the path. If a system has fewer games on the second card,
only names from that card need a comparison with the first. A rename
search or a retry can use the same folder lists.

The first scan sorts and encodes the whole catalog. If only a folder time
changes, the indexer can keep the catalog. On two cards, it checks files that
can affect which games show up, including the track named by a disc list.
If a pair changes, it can reuse the checks it just made on the others.
[How the index works](../../docs/LIBRARY_INDEX.md) covers the cases that
need a new comparison.

For a batch of renames the indexer checks each candidate once. It finishes
editing each player's lists before it replaces the catalog. If another file
could also match, it leaves the address alone.

## Run the checks

The counters need an Apple silicon Mac and Clang. The scraper needs
the headers and libraries for curl, PNG, JPEG and zlib. The tests here
used Python 3.14.8. Run from the repository root with the comparison
commit available in Git. The commands run one test program at a time.
Each prints the path to its generated cards. The menu and scraper keep
the individual measurements in `trials.csv` there.

```sh
python3 -B tools/large-library/oracle.py
out=$(mktemp -d)
python3 -B tools/large-library/index.py --whole-process --rounds 9 > "$out/process.jsonl"
python3 -B tools/large-library/index.py --rounds 9 > "$out/main.jsonl"
python3 -B tools/large-library/menu.py --samples 9 > "$out/menu.csv"
python3 -B tools/large-library/scraper.py --runs 7 > "$out/scraper.csv"
```

The default sizes are 100, 1,000, 10,000 and 30,000. Use `--sizes 100`
for a short measurement. The default comparison starts at
`8d7e9b6cfe4d7089bf4aee9988cad87adbcd2e19`. To change it, pass
`--before COMMIT` to the index test or `--base COMMIT` to the other two.
The index test also accepts `--after COMMIT`. Each test normally compares
with the files in the current checkout.

The Mac's temporary volume treated `Leaf.txt` and `leaf.txt` as one
file. A test that requires both spellings in the same folder needs a
case-sensitive filesystem.

## What the tests check

- [The simple comparison](oracle.py) walks small random libraries on two
  cards. It compares whole files, reads the game and media addresses from
  the catalog and follows each listed file by its bytes. It checks Favorites,
  every launch in Recent and collections for two players. Each of 24 pairs
  gets an initial scan, an unchanged scan, same-size replacements, a batch
  of renames and a forced rebuild.
- [The index test](index.py) checks the catalog identity, every address,
  the order of the inventory and the exact bytes of both files against
  the other version. It also checks that the right favorites move and
  unchanged scans write nothing.
- [The menu test](menu.py) runs the [launcher code](menu.c) with a memory
  framebuffer. It checks every path lookup, search results, selection
  after the catalog changes, random picks, the text of a Favorites edit,
  the result of a failed edit with three bytes free, Recent order,
  collection membership and the pixels of Finished marks and covers.
  It opens each version's catalog in the other reader and checks a v1
  catalog without the flag for sorted first letters.
- [The scraper test](scraper.py) runs the [planner, picture maker and
  writer](scraper.c) in sequence. It checks the priority and identity of
  every planned request, the order of the missing pictures and the colors
  of every compressed cover and thumbnail. It compares both output files
  byte for byte. It downloads nothing.

The host tests in [kernel/rocknix/tests](../../kernel/rocknix/tests)
also compare search with a full string search, letter jumps with a walk
from every row and Kids picks with every allowed game. They exercise torn
picture tables, short reads and failures when a list or a picture cannot
fit. The [offline scraper test](../../kernel/rocknix/tests/test-scraper-library.py)
checks similar names against a full search of the picture index.
