# How long does it take to open an app?

For a paired Linux comparison with generated inputs, see [first pictures](../first-screen/README.md). It checks every pixel, the first blocking input wait and process costs.

Time a copy of the app through its real menu row. The kit puts its first
timestamps in memory. It reports them only after it has drawn and is about
to wait for input. This keeps file operations and the reader out of the
opening. The ordinary kit has no timing code.

1. Make a temporary copy of the source tree. From the original tree run
   `python3 -B tools/apps/timing/mark.py /path/to/copy/apps/kit/bird-kit.c`.
   Build the [app package](../app.py) from the copy.
2. On a development handheld, check power and space and
   [cover saves and settings](../../a53/gaming-trial/shadow.sh). Keep the
   app packages, app files and any test media in temporary mounts in RAM.
   Use a menu with just the test rows. Make a FIFO named
   `/run/bird-lab/app-time` and copy `press.py` to the same folder.
3. Select the row and check it on screen. For example, run
   `python3 -B press.py calculator` to get the digest of the center of
   the menu. Pass it back with `--row DIGEST`. The script opens the app,
   moves the cursor or changes the page and leaves with B. It checks the
   selected row on return. Stop if the menu or the data changes.
4. Use `--shots DIR` once in RAM to check the opening and the reply as
   raw, gzip-compressed panel pictures. Each is the visible page, with four
   bytes per pixel and no padding. Each result includes its width and
   height in pixels. Taking pictures adds a screen read before the
   press. Take timings separately with `-n 10`. Keep the first mount
   separate and alternate the order of the two packages under test.
5. Close the app and unmount the test packages and data before taking the
   covers off. Check the comparison with the card.

Each line gives milliseconds from the A event on the pad to the first C
constructor in the probe, entry and return of `kit_open`, first and last
`kit_show` before a blocking wait, that wait, the next press, its delivery
and the first redraw after it. A loading screen can come well before the
wait. Check the pictures and the action when adding an app. A periodic
redraw by itself proves nothing about a press.

`response` starts at the second press. `menu` starts at B and ends at the
launcher's ready file, limited by the clock resolution of its timestamp.
The process's proportional share of memory (`pss`) is in KiB after the
answer. These measurements stop in software. Panel scanout, button travel,
sound and SD reads of packages held in RAM are outside them.
