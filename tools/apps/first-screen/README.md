# Compare the first pictures

This is a fixed 720 × 480 reference fixture for the RG34XX-SP. For timing on
either physical panel use the [app timing tools](../timing/README.md).

Run this on an ordinary 64-bit Linux test machine with a short path to a
temporary directory. The programs run as your user. Use two trusted revisions
in a checkout, with Python 3.10 or later, GCC, libc and Linux headers, tar,
strace and Valgrind with its headers. No card, display, player, network
connection or system build is needed. The three programs build one at a time.

For example, compare one Radio commit with its parent from the repository root.
Replace `REV` with the commit name.

```sh
./run-host-tests.sh first-screen
for visit in first saved; do
    python3 -B tools/apps/first-screen/check.py --git REV^ REV --case "$visit" \
        --runs 3 --idle 3 --json "/tmp/radio-$visit.json" radio
done
```

Use `tv` or `warbler-deck` for the other two. Leave out the app name to run
all three. Use two commit names to cover a series. The tool exports just the
source files it needs to temporary folders, without switching branches. To
test two existing source trees, replace `--git OLD NEW` with
`--before OLD_DIR --after NEW_DIR`. Add `--panels DIR` for PNGs or `--quick`
to skip strace and Callgrind. Each run still needs the Valgrind headers.

The first visit has no history. The saved visit has a last station and a
directory of 200 stations, a last channel and a list of 1,000 channels, or
an album of 20 silent WAV files and the last track. The test creates the
files, the panel and a button pipe. An offline reply and a local socket
stand in for the connection check and the player. The saved visit checks
that the player took a connection. After the idle count, it presses buttons
to reach the station list, channel list or equalizer and checks each picture.
Back must still work. The apps' own host tests cover actual playback.

## Where the counts stop

The tool puts two markers in a temporary copy of the app kit. It checks
the insertion points against the source in each tree. The apps use their
usual drawing code. Only the test process and its children use the setting
that disables transparent huge pages. Otherwise the address of a large
array can change resident memory by about 2 MiB between identical runs.

* **P** comes just after the first `kit_show` publishes the picture and
  calls the app's display callback.
* **I** comes just before the first kit poll with a nonzero timeout after
  that picture. This includes work after drawing, such as opening the
  player socket. A poll inside a Help screen can accept buttons before
  playback is ready. Neither marker tells when the panel lights up.

The test reads all 720 × 480 pixels while the program waits at each marker.
It compares all four bytes per pixel across both trees and repeated runs,
including the traced and counted runs. A difference reports the first
coordinate and how many pixels changed. A blank or incomplete picture, a
startup dialog, a missing marker or a timeout fails the comparison. The
native run also compares the settled screen. The JSON keeps the hashes,
individual samples and medians. The older and newer builds take turns
going first. A difference within the spread of identical builds is weak
evidence of a change.

## What the numbers mean

| JSON field | What it counts |
| --- | --- |
| `ir` | Callgrind instructions in the screen process, including startup libraries. The second count adds both intervals. The first marker's wait is outside the count. |
| `reads`, `bytes` | Successful, nonempty `read`, `readv` and `pread64` calls on paths in the screen thread and the bytes they returned. This excludes mapped page faults and pipes. |
| `dirs`, `opens`, `maps` | Nonempty directory reads, attempts to open a path with `openat`, and successful `mmap` calls including anonymous memory. |
| `spawns`, `other_reads` | Successful direct forks or clones and positive path reads by other traced threads and children by the marker. Helper counts depend on scheduling. |
| `hwm`, `rss`, `dirty`, `pss`, `virtual` | Peak resident memory so far, current resident memory, private dirty memory, proportional share and address space in KiB, for the screen process alone. A virtual reservation can be much larger than the pages used. |
| `wakes` at P and I | Kernel wake count for the screen thread. I includes the wake after the first marker. Scheduling and the test player affect it. |
| `idle` | After 0.6 seconds to settle, the tool counts kernel wakes, voluntary switches and CPU microseconds across the same threads and helpers for the whole interval. `shows` counts panel updates during that interval. `settle` counts updates in the preceding 0.6 seconds. |

The test checks that three known sleeps increase the Linux scheduler's
wake counter. Without working scheduler statistics it prints a skip and
omits wake counts. Switches remain a separate number. Use a test kernel
with scheduler statistics enabled for a complete run.

The numbers describe work on this host. They exclude the launcher and
the real player's memory, network, sound and video startup. Instruction
counts cannot say how long a handheld takes or how much data a card reads.

The directory mode also supports individual earlier kit tests listed in
`fixtures.py`. Their build dependencies vary. Terminal needs
`--sources DIR` with the app's copies of `libvterm` and `spleen`.
Achievements needs its `rcheevos` and `chdr` sources there. Files and
Playtime use `musl-gcc`. The clock's idle second can change, so only its
first two pictures are compared. The Game Menu also checks the display
rectangle. Terminal waits for its prompt and Scraper waits for the empty
library result at the second marker.
