# Q7: idle deadlines and wake-up work

**Verified / source analysis and host test, not handheld power.**
`python3 kernel/rocknix/tests/test-idle-wait-inventory.py` checks 51
exact source references in native app/kit files: finite/dynamic
`kit_wait`, `kit_wait_press`, Clock `page_wait`, timerfd creation/arming
and GLib timeout additions (indefinite-only simple calls are excluded).
`--print` emits the current review list; this is a source inventory,
not proof every timer runs on an idle screen.

## Actual quiet kit gate

`python3 -B kernel/rocknix/tests/test-kit-idle-poll.py` runs the
actual kit against the existing host mock panel and pad. It wraps
only poll to record timeout arguments, draws an original page,
and asks for an indefinite event wait. The real shared dim deadline
is shortened to 300 ms in this disposable fixture. The app requests
two polls: the dim deadline then an indefinite wait. Once dimmed,
no new poll call is made during the next 650 ms, and Back exits
normally. This tests shared dim/wait behavior on host only.
Calculator, Notes, Shortcuts and Free Games first-picture tests
also exercise their normal event-driven initial listing paths.

## AD: Guide progress, not a polling timer

**Host verified, original synthetic child only.** The downloader registered
a pipe with a null ready callback, so the kit did not include it in the
wait set. A 150 ms deadline repeatedly checked the pipe, even when no
progress had been produced. Register the existing kit callback and wait
indefinitely instead. Once posted, unwatch the pipe while checking the
input queue and existing standby gate (zero-duration check), then read
the same progress lines and retain the existing child result handling.

The [ordinary Guide progress gate](../kernel/rocknix/tests/test-guide-progress-idle.py)
runs the actual Guide and kit with a fake panel and a local authored child,
not a download service. Across 720x480, 640x480 and 720x720, fifteen
650 ms quiet windows have no new calls to the app's poll wrapper; split
line, exact quarter/half bars, simulated standby (no repaint until the
marker is removed), normal completion and original output all match.
Three existing Guide/text and game-menu first-picture suites also pass
in both matched ARM64 user and full-system guest lanes (six total), with
unchanged ceilings and expected rasters. The child is paced by the fixture; these are not physical power or
user-facing network latency measurements. The 600 ms unsaved-position
deadline is untouched.

## AD4/AD5: Battery passive pages are genuinely quiet

**Host verified, no physical battery.** The
[ordinary Battery gate](../kernel/rocknix/tests/test-battery-idle-poll.py)
runs the actual app with original authored 25-point battery history and
two game intervals; fake gauge and panel, no actual system nodes. Both
game rows are present in the real report. Across all three screen sizes,
twelve 650 ms quiet observations on Last 24 Hours and Games show no
additional app poll or gauge/journal open, with identical rasters.
Changing only the test gauge during the day graph doesn't wake it;
moving down/up restores the exact games raster. Returning to NOW opens
capacity and status once each, no journal reread, and matches a fresh
app's changed gauge picture. The existing 60-second live gauge deadline
and both original journal byte strings are preserved. No production
code changed; no physical wake, energy or battery-life claim.

## AD4/AD5: paused Timer and stopped Stopwatch

**Host verified.** The [ordinary Clock gate](../kernel/rocknix/tests/test-clock-passive-idle.py)
runs the actual Clock with a fictional paused timer and stopped stopwatch
with two laps. No alarm is scheduled. Three screen sizes each observe
three 650 ms quiet windows, no new app polls, no timerfd creation, and
exact return to the paused Timer raster after navigating to Stopwatch.
The original settings, stopwatch and fake wakealarm bytes are unchanged;
the fake sound output is never created. Running timers, scheduled alarms
and physical sleep are intentionally outside this test. No production
code or power policy changes.

## Review of finite/dynamic waits

| Source group | Why it can wake | Decision |
| --- | --- | --- |
| Battery | 60 s only while the live gauge page is visible; graph/game pages wait indefinitely | Retain truthful live value; no wake for other pages |
| Clock, Timer, Stopwatch | Visible seconds/countdown, running stopwatch cadence, scheduled alarm deadline, message | Retain visible time and alarms; stopped timer/stopwatch wait indefinitely |
| Calendar | Checks date once a minute, including inactive month browsing | Needs-owner-review: schedule a reliable next local-date change only if clock/timezone changes and alarms remain observable |
| Screen apply | Absolute timerfd with cancel-on-set when scheduled night colors are enabled | Retain explicit scheduled color change |
| Shared kit | Held repeat, next dim deadline, explicit app request, watched events; after dim can wait indefinitely | Test above; preserve standby/light/input behavior |
| Files | One delay before a job progress screen, subsequently waits for events | Retain; ordinary list is event-driven |
| In-game menu/switcher | One late double-press deadline, movement animation and warm period | Retain semantics and animation; no boot or lifecycle change |
| Guide | Unsaved reading position flush, nonblocking input/standby check once child progress is ready | Keep persistence and progress; quiet download and saved reading wait indefinitely |
| Photos | Slideshow, one information timeout; ordinary view afterward indefinite | Retain explicitly requested slideshow |
| Patches | Nonblocking input check during an active scan | Keep responsiveness; no scan or file job exercised |
| Radio/TV | Player timeout, status, playback/meter, standby detection while watching | Provider-owned activity; no media/network test |
| Moonlight | Active pairing/job wait, one-second timeout while awaiting an answer, stream handoff | Provider-owned; no actual pairing/network test |
| Browser | Toast, scroll/pointer glide, settled display, field activation, held-input repeat, requested timeout | Event/animation-related; actual webview not exercised |
| Notes/Scraper | Active form/worker/progress or bounded retry; ordinary Notes display indefinite | Preserve completion/error handling; no worker/network activity tested |
| Shortcuts | Explicit change prompt deadline; normal list indefinite | Retain only that prompt delay |
| Warbler Deck | 50 ms when moving/spectrum settling/title marquee/message; 1 s dark-panel poll | Needs-owner-review: event source for light/wake could remove dark poll, but must prove actual panel notification. Do not remove visible animation or change music behavior |
| Welcome | Fade/character/intro transitions | Owner animation; no theme change |
| Shared lock | Short wait during its own explicit UI | No change to control/access behavior |

**Boundaries.** No claim that every upstream app, device driver or
external service is idle. No timer was removed on speculation.
Calendar and Warbler dark-panel paths need reliable event contracts
and matched device behavior (time correction, wake and visual
readiness) first; no new loader, panel or startup work. The source
inventory preserves the exact sites so additions are visible.
