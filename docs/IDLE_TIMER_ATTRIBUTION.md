# Idle timer attribution (analysis and controlled guest)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Scope: D12, birdOS main 71bbf6f (relevant source unchanged through
8208acb). No new installed change, no device, Mac, or power control.
Compare existing [idle measurements](IDLE_POWER.md), isolated
[play trace](../tools/cloud/README.md#play-trace-guest), and read-only
[thread/IRQ snapshot review](https://github.com/danielbuva/birdOS/blob/dot/idle-attribution/tools/cloud/idle-attribution.py).
These measure different quantities: scheduler wake, timer callback,
IRQ handler, context switch and energy are not interchangeable.

## Source: actual owner and rate

- Independent `bird-init.c:arm_timer` arms only the earliest pending
  readiness/restart/stop deadline, or zero; event loop waits indefinitely
  when settled. The random seed's delayed write and coldplug are
  one-shot boot work, not a permanent poll. Existing trust, recovery
  and application-ready ownership unchanged.
- `bird-init.h` still launches the shipped supervisor script. Its
  `start_library_index` waits 8 s once, then checks for content session
  markers every 5 s while busy. `bird-library-index.py:ContentGate.wait`
  also sleeps 1 s between marker checks when indexing has begun and
  a game starts. These are bounded to pending indexing, not permanent
  game or menu wake rates. Native and fallback launchers already
  create/remove the marker; no changes to that lifecycle.
- `bird-dev.c:watch` blocks without timeout once udevd stops.
  With udevd active it has a 30 s quiet deadline; an accessory keeps
  it active when required. Battery and benign backlight changes are
  ignored after receiving the netlink event (not zero wakeups).
  No socket filter, hotplug or fallback changes proposed without
  actual matching trace.
- The launcher has a one-shot dim deadline; only long-name scroll
  needs regular redraw. Storage/power/favorites retries are conditional
  fallback, not proof of steady-state work. Standby has a timed policy;
  its 5 s play-on lock check is for screen-off audio whose app may
  unlock without generating an event. Keep that safety fallback.
- Existing installed stick-pause comparison found no meaningful
  voltage benefit despite reduced switches. Do not repeat it or
  sacrifice first input latency. Charge/thermal/audio/radio timers
  have their own correctness and power owners.

## Kernel drivers: source holds

Linux7.0.11, read-only driver inspection (not H700 execution).
Root-hub polling is conditional: `drivers/usb/core/hcd.c:765`
uses a 250 ms period, but OHCI `ohci-hub.c:347–430,523–525`
already changes polling when interrupt/autostop behavior permits.
No blanket USB hotplug or accessibility cut. DRM poll init
(`sun4i_drv.c:110`) does not prove steady 10 s connector polling:
`drm_probe_helper.c:257–284,756–851` checks eligible connectors.
Leave vblank off-delay/first-flip/timestamp behavior intact.
Panfrost devfreq `panfrost_devfreq.c:87–91,236–255` already
suspends periodic governor work on runtime suspend; keep real
game governor and thermal behavior. Thermal data-ready IRQ and
zone polling (`sun8i_thermal.c:192–205`) serve thermal trip
correctness; do not remove either based on interrupt counts.
MMC recurring rescan only for polling-required card-detect cases
(`drivers/mmc/core/host.c:313–332`, `core.c:2334`); keep
TF2/hotplug/recovery. GPIO debounce is edge-triggered, not general
background polling. Connected RTW88 watchdog and Bluetooth link
behavior stay. No additional independently justified driver-rate cut.

## Controlled actual guest trace (verified)

Exact pinned Linux7.0.11 archive, **guest-only** config
`tools/cloud/idle-timer-guest.config`, resolved config SHA
63ee5efb35185bedbc8457d85edd0ab21eabe1a6f409a14c581ed28b912e7c02;
GCC14.2 ARM64 Image SHA
3881c59aecb7534bedd7f93ee480b5ab0b4a66201935ade41c9f585dfb72b3df.
QEMU10.0.13 TCG 4 Cortex-A53s, timer/IRQ/sched tracepoints in that
disposable kernel only. `check-idle-timer-guest.py IMAGE --kernel-sha256 HASH`
compiles actual current bird-init arm_timer and authored workers.
A 2s idle and two 6s controlled light-frame windows, trace off before
worker releases. Polling represents the source's pending 1s/5s checks;
inotify gate represents a possible event wait. This is a fixture,
not the real launcher, supervisor, emulator or physical H700 workload.

Two independent corrected guest runs:

| window | trace ring entries (run1/run2) | deadline wakes | frame wakes | index 1s / 5s / event wakes |
|---|---:|---:|---:|---:|
| idle | 40/62 | 0 | 0 | 0/0/0 |
| light poll | 1951/1945 | 0 | 360/360 | 6/1/0 each run |
| light event | 1891/1876 | 0 | 360/360 | 0/0/0 each run |

Both ring inventories complete (entries==written==parsed).
First attempt incorrectly retained cumulative trace records and was
rejected by the frame-workload bound. Corrected trace clear with
O_TRUNC, then two complete runs. Offline parser also rejects old
cumulative trace. Real callbacks in first corrected run: idle
arch_timer IRQ15, tick_nohz_handler7; light poll timerfd_tmrproc360/
hrtimer_wakeup8 vs event360/1; arch_timer770 vs749. These are
guest counts, not attributed energy or per-frame latency; scheduler
housekeeping varies. The event worker naturally completed when its
marker disappeared after trace off. No raw pointer-bearing trace or
generated binary committed.

**Proposed, needs owner review:** replace only pending index waits
with a directory watch, registration before authoritative glob
recheck, full rescan after queue overflow, preserve cancellation
and fallback on unsupported watch, stale markers, multiple concurrent
owners and existing pause semantics. No new resident service, no
change to launch path or scope ownership. An event is only a hint;
never infer the directory is clear without the same check. Keep
standby's separate unlock-without-event fallback. The fixture removes
seven modeled periodic wakes over six seconds and keeps 360 frame
wakes in each arm; it does not establish real device benefit or
latency equivalence. Owner acceptance: exact marker replacement/
creation/removal and queue overflow races, existing indexing integrity,
boot/app-first-picture/ongoing frame/audio comparison, no competing
card reads. On A, matched static short-title menu after settling
and ordinary light-game windows, existing play-trace plus read-only
IRQ snapshots and optional controlled trace, record radios/accessories,
clock/thermal/display state. Investigate any recurring callback first
and retain accessibility, input, recovery and peripherals. No actual
device access performed.
