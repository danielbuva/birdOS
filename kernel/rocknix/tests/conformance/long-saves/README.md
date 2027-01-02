# Original normal long-running save witness (BF1, host)

Run the independent external checker:

```sh
python3 -B kernel/rocknix/tests/test-conformance-long-saves.py
```

For a longer externally checked run, append `--rounds 120 --part-delay-ms 25`
to the checker command.

Run the same standalone diagnostic longer in a **new disposable directory**
(on an ordinary writable filesystem, not a real save directory):

```sh
python3 -B kernel/rocknix/tests/conformance/long-saves/probe.py /tmp/bird-original-save-run --rounds 1200 --part-delay-ms 25
```

That standalone invocation intentionally retains the four original data files
and the last PGM position graphic for inspection. It refuses to use an existing
directory. The default 120 positions and 25-ms pause in each of four parts
produce around 12 seconds of intentional delay, excluding file operations.
Rounds, delay and total intentional delay are bounded.

The four independently addressed 4 KiB fictional slots start at position zero.
At position p > 0, slot (p - 1) modulo four updates in four completed 1024-byte
parts, then flushes the file, atomically renames it within the directory and
syncs the directory. Other files stay at their completed versions. Every byte
at offset i of a slot s written at position p is

```
(31*p + 17*s + 19*i + 7*floor(i/256)) mod 256.
```

The public output after each completed update is a JSON line containing the
position and SHA-256 of the four files in ascending slot order. A 400×60
monochrome PGM draws the hex position and full 64-digit digest, using the
original 5×7 font (one 2×2 square per bit). Step mode provides a stable snapshot:
one `next` acknowledgement per completed position, including the last.

The independent checker derives each slot's last scheduled position,
constructs bytes by a modular recurrence, compares every file, independently
recomputes the digest, decodes the actual graphic, checks its entire background
and verifies that no temporary file remains at any normal completed position.
The check uses the font specification as shared authored data, not the probe's
drawing or data-generating code. It neither compares private functions nor
depends on timing or native instructions.

Public API descriptions: Linux [write](https://man7.org/linux/man-pages/man2/write.2.html),
[rename](https://man7.org/linux/man-pages/man2/rename.2.html),
[fsync](https://man7.org/linux/man-pages/man2/fsync.2.html);
[PGM file format](https://netpbm.sourceforge.net/doc/pgm.html).

Ordinary host verification only. It does not establish interrupted-write
durability, actual SD behavior, real emulator correctness, or hardware timing.
No simulated cuts, corrupted files, or real saves are tested.
