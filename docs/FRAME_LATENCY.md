# Frame latency

From a button press to light on the panel, on each of the three ways a
picture reaches the screen: what each step costs, what changed, and what is
left. Started 2026-12-22. Labels as in [GAMING_STACK](GAMING_STACK.md):
**source** was read, **measured** has a device number behind it,
**model** is arithmetic on a model panel and **unknown** needs a unit.

The panel runs 60.0006 Hz: one refresh is 16.67 ms (813 x 533 at 26 MHz).
Scanout of a refresh takes that long too, so the last line lights up to
16.7 ms after the first. That part is the same on every path below and only
a faster mode ([120 Hz or a matched rate](DISPLAY_REFRESH_PROPOSAL.md))
shortens it.

## Shared front: contact to the reader

| Step | Cost | State |
| --- | --- | --- |
| Contact to interrupt | 0.03 to 0.06 ms (estimate) | Keep, it rejects noise |
| Pad driver, press | 0.30 ms guest median, was 7.88 | Installed since 2026-12-21 ([input latency](INPUT_LATENCY.md)) |
| Sticks | 4.93 ms guest median, was 8.53 | Installed |
| Reader wakes | One wakeup; a game that reads once a frame waits 0 to 16.7 ms for its next read | Frame delay is the lever, see below |

## Menu: launcher straight to the framebuffer

Injected press to pixels written: 3.2 ms median, 3.4 ms p95 at rest (measured
on C, n=40), plus scanout. No compositor, no frame loop. Nothing here is
worth trimming before the game paths.

## RetroArch on direct KMS

| Setting | Press to the next queued flip, median | State |
| --- | --- | --- |
| Inherited: video thread, three images | 39 to 41 ms (measured on B) | Most cores |
| Unthreaded only | 41.6 to 43.3 ms on GB and SNES (measured on B) | No gain, as [the source audit](RETROARCH_LATENCY.md) expected |
| Unthreaded, two images | 24 to 26 ms (measured on B) | In source for Gambatte, Snes9x, Genesis Plus GX, Nestopia, Beetle PCE Fast, Gearsystem ([decision](GAMING_STACK.md#retroarch-frame-queue-on-b)) |
| And automatic frame delay, capped at 1 ms | 1 to 2 ms more, inside the spread | Off |

The two-image saving came from the image count, not from dropping the thread:
unthreaded with three images was no faster.

mGBA, PCSX-ReARMed and PicoDrive kept the old queue after losing frames;
the other cores are not measured yet. The slow Dreamcast and N64 pictures
belong to the gaming thread, and GBA's 59.7275 Hz launch to another thread.

### Where the remaining 25 ms goes (model, matches B)

With two images RetroArch queues a flip and waits for it. The loop then reads
the pad at once, runs the core and queues the next flip, which shows at the
next refresh. So a press waits for the next read (0 to 16.7 ms) and then one
whole refresh: 16.7 to 33.4 ms plus the core's few ms. B measured 17.4 to 32.8
ms, median 26.5, on GB. A Game Boy frame costs about 2.5 ms even at 480 MHz,
so about 13 ms of that refresh is idle time between reading the pad and the
flip.

Frame delay moves the read into that idle time. The B trial set
`video_frame_delay = "1"`, and below 20 the value is milliseconds, also as the
cap of automatic mode ([source](RETROARCH_LATENCY.md)). It moved the read by at
most 1 ms, which is the 1 to 2 ms seen. A delay of D ms should take D ms off
every press, as long as the core still finishes before the refresh.

### Proposed trial: a real frame delay on light cores

Not in source: no device number backs it yet. On B, as the earlier queue test,
with the CPU at the lowest clock any mode uses for these cores:

1. Gambatte, Nestopia and Gearsystem on two images, three settings:
   delay 0, `video_frame_delay = "10"` with `video_frame_delay_auto = "true"`
   (automatic, capped at 10 ms), and the same with a cap of 12. Two launches
   and 40 injected presses each.
2. Expect the median to fall by close to the cap, about 26 to 16 ms at 10.
3. Reject a cap if p99 frame time passes 16.7 ms, a flip is missed in normal
   play, the 0.7 s busy burst leaves a late flip that delay 0 does not, or
   sound underruns. Check that automatic mode settles at the cap in normal
   play and backs off under the burst.
4. If it passes, the managed session sets it for those three cores the way it
   sets the queue: `bird-session.h` writes both keys for every core, the cap
   for the listed ones and 0 and off for the rest, and `check-session.c` checks
   both. Then Snes9x, Genesis Plus GX and Beetle PCE Fast with their heavy
   scenes, whose frame cost is not measured.

## Kiosk: games under bird-kiosk

PPSSPP, DraStic, OpenBOR, MPV and every port draw into
[bird-kiosk](../kernel/rocknix/stock-root/bird-kiosk.c), which puts their
buffer on the panel.

**Before (source).** The kiosk followed wlroots' tinywl example: when a page
flip ended it committed the scene at once, then sent frame-done. An SDL game
with vsync waits for frame-done and then hands over its next buffer, so the
buffer arrived just after a commit. It waited for the next flip to end, was
committed then, and reached the panel at the refresh after that. Hand-over to
the start of scanout was therefore one wait for the next flip plus one
refresh: up to **33.3 ms** for a game that hands over right after frame-done.
The simple structure was why it existed: it can never commit while a flip is
pending and needs no timing.

**After (source, host).** A finished flip still sends frame-done at once, so
games get the whole refresh to draw. The commit now waits until 3 ms before
the next predicted refresh, taken from the last presentation time
([bird-kiosk-pace.h](../kernel/rocknix/stock-root/bird-kiosk-pace.h)). A
buffer that arrives before then is on the panel at that refresh. Client
commits during the wait join that commit instead of starting another frame,
as Sway does with `max_render_time`. A buffer that misses the deadline is
committed as soon as it arrives, so it is never later than before.

| Step for a game at 60 pictures a second | Before | After |
| --- | --- | --- |
| Press to the game's next read | 0 to 16.7 ms | Same |
| Game draws | its own time | Same |
| Hand-over to start of scanout, drawn within about 12.7 ms of frame-done | 16.7 to 33.3 ms (model) | at most 16.7 ms (model) |
| Hand-over to start of scanout, drawn later | 16.7 to 33.3 ms | Same or one refresh less |
| Scanout | 0 to 16.7 ms | Same |

So the kiosk path loses **one refresh, 16.7 ms**, for every game that draws in
time. The model replays both policies for every hand-over time in 0.1 ms steps
([check-kiosk-pace.c](../kernel/rocknix/tests/check-kiosk-pace.c)): no buffer
is shown later, and every buffer before the deadline is shown one refresh
sooner. None of this is measured on a unit yet.

**Costs and risks.**

- One more kiosk wakeup per shown frame while pictures flow (the timer). None
  when the screen is still.
- If the kiosk wakes too late to commit before the refresh, that refresh
  repeats the old picture once. Load on the CPU makes that more likely: the
  kiosk runs at normal priority (source, [bird-run.h](../tools/system/bird-run.h)).
  The device checks below look for exactly this.
- The 3 ms lead covers the timer's rounding to whole milliseconds, the
  wakeup, a GPU composite when the volume or brightness bar is up, and the
  atomic commit. It is provisional until measured.

This is not an option in the configurator: no user loses anything by it. For
the device comparison only, `BIRD_KIOSK_COMMIT_LEAD_MS` set on a kiosk
started by hand picks another lead, and `0` restores commit-at-once. The
launch path passes a fixed environment and never sets it.

## Device checks

On B, in a disposable trial like the [RetroArch frame queue](GAMING_STACK.md#retroarch-frame-queue-on-b),
with a build that has this kiosk. Keep the CPU at 1416 MHz.

1. Build the lab client with the kiosk sysroot and the ROCKNIX libraries,
   as [test-bird-kiosk.sh](../kernel/rocknix/tests/test-bird-kiosk.sh) builds
   its smoke client, from `tools/a53/kiosk-latency.c` plus the sysroot's
   `gen/xdg-shell-protocol.c`. It never goes into SYSTEM.
2. Start `bird-kiosk` by hand with the launch environment from `kiosk_start`
   in bird-run.h, once with `BIRD_KIOSK_COMMIT_LEAD_MS=0` and once without.
   Under each, run `kiosk-latency --frames 1200` with `--work 0`, `8`, `12`
   and `15`, alternating old and new. It prints one JSON line.
   - Expect `commit_to_presented_ms` p50 near 33 minus the work before and
     near 16.4 minus the work after, for work up to 12.
   - Reject if `refreshes_without_new_frame` or `discarded` rise against
     lead 0 at the same work.
3. Repeat step 2 with four `nice -n 0` busy loops. If repeats appear, try
   leads 4 and 5, and give the kiosk real-time priority 1 like the menu (a
   bird-run.h change for whoever owns it). Keep the smallest lead that adds
   no repeats.
4. Raise the volume bar during a run: the kiosk then composites with the GPU.
   No added repeats.
5. One PPSSPP, one DraStic and one OpenBOR game, old kiosk against new, with
   the 240 fps camera of [input latency](INPUT_LATENCY.md#needs-c) item 7.
   Check that sound and game speed don't change.
6. Leave a game and return to the menu: no hang, the menu comes back.

`--input /dev/input/eventN` adds press to presented for the injected south
button, as the RetroArch trials injected it.

## What is left, in order

1. Install this kiosk and run the checks above.
2. RetroArch: the [frame delay trial](#proposed-trial-a-real-frame-delay-on-light-cores),
   then the same queue test for the cores not yet measured. The
   [plane driver](PLANE_DISPLAY.md) removes the GPU's share of each frame, which
   leaves room for a longer delay. It is an experiment that waits for B.
3. Kiosk priority, if step 3 above shows late commits.
4. SDL under the kiosk: re-measure the [double-buffer trial](KIOSK_SDL.md)
   against the new kiosk. SDL's default order (wait for frame-done, then hand
   over) is the case this change helps most.
5. Scanout: a 120 Hz or matched mode halves or aligns the last step, if a
   person confirms the panel takes it.
