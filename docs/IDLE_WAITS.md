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
| Guide | Unsaved reading position flush, active guide fetching display | Retain persistence and progress; saved reading wait indefinite |
| Photos | Slideshow, one information timeout; ordinary view afterwards indefinite | Retain explicitly requested slideshow |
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
