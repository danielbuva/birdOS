# Q1: ordinary plain-menu page changes

**Verified / host, not hardware.** Run
`python3 kernel/rocknix/tests/test-menu-page-memory.py` on Linux with
Clang and glibc mallinfo2. It uses the existing film adapter and actual
plain launcher `go_to_menu_page`, setting read and interactive
renderer. It traverses Home, Settings, Screen & Sound, Step Size,
Controls, Game shortcuts, Games, Battery, Appearance and System.
Each ordinary reachable page must really open and draw. A disposable
original card has two valid settings; no game, app action, service,
physical input, power change or actual user data is used.

After 1,000 warm-up transitions, the next 10,000 page transitions
were sampled every 1,000. On this cloud process:

| Sample | Open descriptors (incl. sampler) | glibc used heap bytes | RSS KiB |
| --- | ---: | ---: | ---: |
| Warm-up | 4 | 2,176 | 2,180 |
| 1,000 | 4 | 6,288 | 2,240 |
| 2,000–10,000 (every sample) | 4 | 6,288 | 2,240 |

The first reporting buffer can account for the small initial heap
increase; the later nine samples stayed flat. The test bounds live
heap growth to 16 KiB and requires unchanged descriptor count and
exact original settings bytes. RSS is reported rather than gated,
because resident pages depend on the host. There is no observed
continued growth on this particular path; this is not a leak proof
for every view, app, theme, kernel, or game. All render timing and
memory claims are host-only. No product implementation changed.

## Q2: Files, Photos, Notes and Terminal

**Verified / host render routes only.**
`python3 kernel/rocknix/tests/test-app-render-memory.py` runs four
independent ordinary render/return loops, each 1,000 warm-up plus
10,000 measured iterations. Files draws three original list entries and
two breadcrumbs with a fixed free-space stand-in. Photos alternates
the real grid/viewer with twelve original in-memory color swatches.
Notes enters and backs out of three generated notes with different
lengths, using the actual read-note renderer. Terminal alternates
real help panels for keyboard, non-keyboard and retained-history
states; the fixture uses only its source help function, not the
shell or a terminal emulator instance.

Every descriptor sample remained at four (including the sampler).
The first reporting buffer increased live heap by 4,112 bytes in each
instance. From sample 1,000 through 10,000 every subsequent value
was identical within each host process:

| Route | Used heap bytes | RSS KiB |
| --- | ---: | ---: |
| Files | 8,256 | 2,328 |
| Photos | 237,072 | 2,492 |
| Notes | 6,288 | 2,292 |
| Terminal help | 6,288 | 2,248 |

The Photos number includes the twelve swatches, which are released
when the fixture ends. The shared sampler was factored out of Q1;
its 10,000-transition test passed again. This does not measure
directory scanning, decoding, shell lifecycle, PTY, writes, background
workers or hardware; those are separate paths. No app code changed.

## Q3: Clock/Calendar, Calculator, Picture, Screen and Battery

**Verified / host render routes only.**
`python3 kernel/rocknix/tests/test-app-settings-memory.py` reuses
the shared Q2 harness. In each of five processes it executes 1,000
warm-up and 10,000 measured iterations. The Clock/Calendar process
alternates real clock-face and month draws at fixed fictional UTC time,
both clock formats and week starts, with no scheduled alarm and a
QUIT-only callback. Calculator draws varied original expression
lengths and key selections. Picture alternates system and option
lists with generated settings. Screen cycles visible choice values
without touching registers. Battery draws the three ordinary pages
from original synthetic marks and usage, no journal or gauge.

Each sample retains four descriptors including the sampler. From
sample 1,000 through 10,000 the measured live heap and RSS are flat
in each host process:

| Route | Used heap bytes | RSS KiB |
| --- | ---: | ---: |
| Clock/Calendar | 7,552 | 2,404 |
| Calculator | 6,288 | 2,252 |
| Picture | 6,288 | 2,284 |
| Screen | 6,288 | 2,256 |
| Battery | 6,288 | 2,260 |

Live heap increases by 4,112 bytes on first reporting and no further.
These are 50,000 measured draws/returns, not a full app lifecycle
test or evidence about hardware power, timing, alarm scheduling,
journal scans, writes or actual user settings. No product changes.

## Q4: Radio, TV, Moonlight, Browser and Guide

**Verified / host display only.**
`python3 kernel/rocknix/tests/test-app-media-display-memory.py`
runs five more independent 1,000 warm-up + 10,000 measured iterations.
The present main's Radio home, TV watch-title, Moonlight pairing
picture, Browser controls and Guide phone-instruction drawing blocks
are isolated from their owning apps. Their original drawing statements
and helpers run against an in-memory canvas; fictional station/title,
PIN and example.invalid URL text are used. Moonlight also opens and
returns from its actual help renderer. No URL is visited, encoded
QR is only a local picture, and a player, webview, stream or pairing
process is never started.

All samples remain at four descriptors including the sampler, and
live heap for each process is 6,288 bytes after the initial reporting
buffer. Resident memory is stable within each host run:

| Route | RSS KiB (every sample 1,000–10,000) |
| --- | ---: |
| Radio | 2,264 |
| TV | 2,232 |
| Moonlight | 2,300 |
| Browser | 2,268 |
| Guide | 2,284 |

This contributes 50,000 measured ordinary display iterations. TV is
only the watch-title picture; the others cover the routes described,
not network discovery or the provider process lifecycle. No timing
claim about a real handheld. No product implementation changed.

## Q5: other tools display routes

**Verified / host display only.**
`python3 kernel/rocknix/tests/test-app-tools-display-memory.py`
performs 7 x 10,000 iterations after their separate 1,000 warm-ups:
Scraper ordinary progress text, Patches original detail display,
Shortcuts actual default list, Free Games original two-shelf list,
Achievements help, File Sharing original progress display, and
Remote Access's **off screen only**. When a current source block is
nested in an operational function, only its ordinary drawing
statements are compiled, using local fictional inputs.
There is no actual scraping, patching, download, sign-in, server,
credential generation, transfer, networking, or device interaction.

| Route | Used heap bytes | RSS KiB |
| --- | ---: | ---: |
| Scraper | 6,288 | 2,252 |
| Patches | 6,288 | 2,288 |
| Shortcuts | 6,288 | 2,256 |
| Free Games | 6,288 | 2,256 |
| Achievements | 6,288 | 2,268 |
| File Sharing | 6,288 | 2,244 |
| Remote Access off | 6,288 | 2,248 |

Every process retains four descriptors (incl. sampler); after the
first reporting buffer, the table's values remained identical at
each 1,000-iteration sample.

**Separate Python protocol check, not a renderer or sync engine:**
`python3 -B kernel/rocknix/tests/test-sync-display-memory.py` uses
the real `sync_screen.Screen.show` serialization and the Backup and
Syncthing title constants without instantiating or running either app.
A discard sink checks each of 22,000 messages (including 2,000
warm-up) byte for byte. No child, filesystem state, account, backup,
engine or daemon is opened. Both retain four sampled fds. The Python
traced heap (including sampler/reporting allocations) stays bounded:
Backup 23,044 B warm -> 23,099 B final; Syncthing 1,808 -> 4,317 B,
less than the 32 KiB gate. Resident memory ends at 17,312/17,320 KiB;
these are Python host process totals, not C/handheld memory or leak
proof. Full worker/app/process lifecycles remain separate, and are
not claimed by this display-only result.
