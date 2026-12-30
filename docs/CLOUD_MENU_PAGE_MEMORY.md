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
