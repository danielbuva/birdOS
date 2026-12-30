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
