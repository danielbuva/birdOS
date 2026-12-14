> Historical snapshot at 742fd91. For current priorities and stage numbers see the [active roadmap](../../ROADMAP.md).

# birdOS RG34XX-SP optimization roadmap

This is the governing constitution for the active stock-root implementation.
The [human promotion record](../../ACTIVE_PATH.md) binds clean source
`557eb377fdc3b881fb8bf6221879875d834eac6c`, immutable release
`v6.23-20260831-011812`, deploy manifest
`0083e85cfb803d72a79cb94e51265a38cf7d8fdc29c780303f47baf849de3fcb`,
device contract
`1664a3778abcd3687865a82fd28bba5b468f6c3c7e9a46bf90f7c3acb1e08162`
and catalogue
`9795aae6baddc292f5d9954a444656e303db305c639284f16eb10288c41f1f93`.
The previous accepted release `v6.23-20260830-233244` is in the private
archive. Stage 12 hardware results below are candidate measurements.

The historical version narrative remains in
[`docs/history/LEGACY_ROADMAP.md`](../../docs/history/LEGACY_ROADMAP.md). It explains
how birdOS arrived here but does not define current work.

## Minimal by default across birdOS

Build for the RG34XX-SP from the capabilities users need. Apply the same
test to upstream and birdOS code. What requires this component, when must
it run, and can we serve that need with less work? Review each path as it
comes up for development. Keep this work within the priorities below.

| Layer | Questions to investigate |
|---|---|
| Firmware, U-Boot and Linux | Which probes, drivers, boot policies and diagnostics are needed on supported units or during recovery? |
| ROCKNIX, services and updates | Which processes, libraries, scripts and waits have a real consumer? Can we assign one owner or defer work safely? |
| Launcher and apps | Can fixed data be generated at build time? Which scans, copies, conversions and backend choices survive in the shipped path? |
| RetroArch and every supported core | Which frontend duties duplicate birdOS? Where do H700-specific execution paths improve real workloads? |
| Build and tuning tools | Can we reuse existing checks, remove obsolete steps and keep development overhead off the device? |

Trace dependencies through normal use, optional features, upgrades and
failure paths. Prefer excluding unused components at build time. Specialize
or replace shared code when the benefit warrants maintaining the difference.
Track upstream security fixes, licensing and reproducibility. Validate
behavior and data integrity, then report measured latency, memory, storage
and energy effects separately. Avoid trading away functionality for size.

## Immutable priority and promotion policy

Optimize in this lexicographic order:

1. Latency everywhere, as one tier: power-to-visible genuinely usable menu,
   shutdown request to power off, content launch to first content frame, content
   exit to interactive Bird menu, and button-to-photon menu navigation.
2. Memory and storage efficiency.
3. Calibrated battery energy and unnecessary wakeups.

Operator decision 2026-12-10: the goal is the fastest OS. Memory now ranks
above battery, and neither may cost latency. Kernel and U-Boot work are no
longer ranked last by layer: Stage 12 shows most power-to-usable time is spent
before Linux starts, so pre-kernel work is ordered by measured gain like any
other latency work. Its risk is handled by the existing exact-restore
installers, not by deferral.

Each promotion cycle names one target. At the operator's direction it may batch
as many independently reviewable changes as practical, provided every active
path, baseline, delta, assertion, host test and rollback boundary remains
explicit. The batch promotes or rejects as a whole on hardware, while its
components remain independently revertible in source. It may promote only when
its target improves beyond a margin frozen from A/A variation and instrument
resolution, every higher-priority metric is non-inferior, and accepted behavior
remains intact. Cosmetic continuity may not delay honest usability at all.
Neutral correctness, measurement, rollback and readiness infrastructure may
promote with no measurable regression.

Latency and residency (memory and battery) require an explicit fixed-consumer
balance,
not a universal warm or cold policy. Hardcode and keep a process or prepared
resource warm when device measurements show a material launch/close benefit
inside the fixed RG34XX-SP application closure. Quiesce or start it on demand
when calibrated idle-energy savings are material and every boot and interaction
metric remains within its frozen non-inferiority margin. Near-instant launch
and return is the direction of travel, but not permission to keep unrelated
work resident without an energy result. Memory and storage savings never
justify a latency regression. Battery savings never justify a latency or
memory regression.

The tie-break is temporal: interaction latency wins during an active user-
requested transition; battery efficiency wins between transitions. A transition
begins when Bird accepts the action and ends only when the requested UI/content
owns responsive input, or when Bird has regained responsive input after close.
Correctness-critical teardown stays in that interval; unrelated persistence,
diagnostics and cleanup move asynchronously afterward. In inactivity, converge
quickly to the lowest practical power state with no pending action, polling or
unjustified hardware/process residency. This is neither an all-warm nor an all-
cold policy: retain only small measured state whose common-transition benefit
justifies its usage frequency, idle energy and memory cost.

Every implementation summary reports in this order: current stage, a short
reason the previous implementation existed, what changed, lexicographic
priority effects, boot-log timing, tests, hardware verification and next work.

Use randomized or ABBA paired acquisition in controlled charge, temperature,
brightness, card and content-state blocks. Use 20 boots for screening, at least
60 for promotion, at least 100 events per UI scenario and repeated cold/warm
provider runs. Treat p95 and maxima as descriptive unless the sample supports a
tail claim. Ordinary promotion runs permit no missed milestone, duplicate
launch, ownership loss or unexpected timeout/recovery activation. New recovery
mechanisms require separate fault injection.

Host dynamic instructions, syscalls and synthetic framebuffer bytes are host
metrics, not RG34XX-SP latency claims. Hardware timing uses both external power
origin and kernel-relative `CLOCK_BOOTTIME`. Input acquisition distinguishes
electrical-edge-to-photons, evdev-to-photons and launcher-read-to-framebuffer
barrier. Energy is measured at the battery path or a calibrated inline shunt.

## Readiness contract

Record separately:

1. External power origin.
2. Kernel start.
3. Framebuffer node available.
4. `first_pixel_commit`.
5. Panel ready.
6. Input registration.
7. Input node creation.
8. Validated input descriptor open: `input_ready`.
9. `usable_frame_ready`.
10. Storage ready.
11. Application contract ready.
12. Provider/content ready.

`usable_frame_ready` means a successful visible commit, panel readiness and a
validated open input descriptor. `/run/bird/bird-first-frame-ready` publishes
that meaning. Publishing readiness must not force a
second framebuffer write. Before input works, display only noninteractive
background/header pixels.

Until the kernel exposes truthful readiness, use the hardware-characterized
predicate: backlight interface ready, selected brightness sequence complete,
framebuffer commit complete, and observed vblank or the conservative proven
interval elapsed. Never publish readiness before visible photons.

## Stage 0 — Authority, provenance and successor gate

Authority is intentionally divided:

- `ACTIVE_PATH.md`: active implementation and deployment.
- `DEVICE_PROFILE.md`: human product and one-user policy.
- `bird-device-contract.tsv`: fixed hardware and one-user invariants.
- generated `bird-device-contract.h`: compiled subset.
- generated catalog sources: catalog revision, counts and data.
- `deploy-manifest.tsv`: release files, immutable inputs, modes, sizes and hashes.
- out-of-tree card-instance evidence: replaceable card/filesystem identity.
- promotion record: accepted source/release/digest binding.

The digest graph is one-way. The deploy manifest records the device-contract
file/digest and catalog digest. The device contract never contains the final
manifest digest. A promotion record binds clean source SHA, immutable release
ID, manifest digest, device-contract digest, catalog digest and sealed host and
hardware evidence.

Before every build or acquisition, freeze local/origin/public SHA, complete
tracked diff, untracked path inventory, submodules, pinned inputs, tool
versions/executable hashes, exact flags, mode, environment, commands and raw
samples. Acquire under an output-root `measurements-live` directory outside the
repository. Seal it with a canonical inventory only after acquisition ends.
Importing sealed evidence into `measurements/` establishes a new source identity
for all later work and never affects a runtime image.

For every successor to the current accepted binding:

1. Publish a clean commit and verify local, origin and public identity.
2. Build all pinned inputs under a fresh immutable release ID.
3. Build release/profile final-root and early-initramfs launchers.
4. Run the complete host suite and transactional fault-injection tests.
5. Deploy while the accepted canonical base remains intact through candidate
   staging, verification and activation.
6. Complete the RG34XX-SP behavior and measurement gate.
7. Seal the evidence and create the exact promotion record.
8. Only then update authority documents to name the successor as accepted.

If any physical gate fails, retain the preceding accepted source/release tuple
as the externally archived behavior reference and return the card to the host
for verified selector restoration or redeployment.

### Fast-workflow stabilization policy — 2026-08-08

The mutable `dev-current` path is now exercised rather than extended. After the
bounded catalog-metadata and cleanup-readiness corrections, freeze new recovery
states and safety machinery. Use `--changed` for ordinary candidates and
`--all-local` for the complete local gate; record actual duration, selected
groups, unnecessary rebuilds, output clarity, rollback/cleanup friction and
real failures. Harden further only for observed recurring friction or a direct
production/data-loss risk. Rare recoverable residue remains documented unless
it occurs. The human promotion binding remains authoritative, but the fast
workflow gains no mandatory promotion-record enforcement or state-schema
expansion during stabilization.

The first real `--all-local` gate took 716.01 seconds and then rejected its
actual output before card mutation: 37,617,684 bytes were required and
30,601,728 were available. A proposed 128-to-138 MiB migration stopped before
unmount or raw write when its privileged pre-write temporary could not be read
by the following unprivileged comparison. The card remained unchanged and that
migration path is retired.

Keep p1 at 128 MiB. Prototype deployments verify retired releases locally
and redirect previous before reclaiming them. The running release and SYSTEM
survive device handoff. Only an explicit `--archive-releases` creates a
remote backup. Git records source history.

## Stage 1 — Low-risk release-path cleanup

Promote independently: zero pre-usable release logging; trace/recovery-only
diagnostics; deferred power netlink, battery reads and battery rendering;
removal of the valid-resume startup rewrite; removal of normal LED inspection
and `dmesg | tail`; bounded Favorites retries; no same-view A-button full
redraw; no redundant marquee clearing; production extlinux with no serial
console A/B against diagnostics; and identical-payload gzip `-9`, gzip `-1`
and LZ4 experiments. Report image size, card-read/decompression timing and
power-to-usable results. Do not replace the early shell in this stage.

### Stage 1 decision record — 2026-08-01

The gzip A/B was screened on the RG34XX-SP with the same normalized early
overlay payload. gzip `-9` produced a 613,865-byte initramfs; gzip `-1`
produced 681,658 bytes. Cold stopwatch samples for gzip `-1` were 2.7–2.9 s,
which was non-inferior to the preceding 2.7–2.8 s gzip `-9` samples but did
not exceed the frozen improvement margin. gzip `-1` is therefore not
promoted. The canonical build and the next candidate use gzip `-9` again;
the validated level switch remains available for later controlled tests.

The production no-serial-console candidate is `v6.23-no-serial-328db9e`.
It removes only `console=ttyS0,115200` from the active extlinux entry. The
previous selector and fixed fallback retain the serial console for diagnostics
and recovery. The RG34XX-SP behavior screen passed, and three consecutive cold
stopwatch boots measured 2.7 s. This is a favorable screening result with no
observed regression, but it is not yet a promotion-grade tail or latency claim.
No kernel or launcher change is included in this experiment.

## Stage 2 — Race-free event-driven discovery

Install the `/dev/input` watch before discovery, try the fixed hint once,
validate name, full input ID and capabilities, then perform one recovery scan.
Afterward inspect only creation events; rescan on overflow, ambiguity,
reconnect or explicit recovery. Apply the same watch-before-scan pattern to
`/dev/fb0`, validating geometry, stride, format and mapping. Controls use the
same input contract. Eliminate repeated 1 ms failed-open scans, preserve input
priority and block ordinary idle in `ppoll`.

Hardware-verify application-return retained-frame reuse. Cold bootloader-frame
reuse remains disabled.

### Stage 2 launcher-input candidate — 2026-08-01

The accepted audio diversion boundary is release
`v6.23-audio-defer-a078861`: the complete physical behavior check passed,
headphone exclusion remains correct and crack/pop work remains deferred.

The first discovery candidate changes only launcher input startup and
reconnect. The prior missing-device loop performed a preferred-first scan of
all 32 `event*` candidates, slept 1 ms and repeated until the five-second
deadline. The candidate installs an inotify watch before its preferred probe,
performs one recovery scan, then blocks in `ppoll` and validates only a newly
created numbered event node. Queue overflow is the only ordinary reason for a
second complete scan. If inotify itself is unavailable, the bounded prior
polling behavior remains as a recovery fallback.

The focused host edge fixture records 32 initial failed opens, one blocking
poll, no nanosleep and one open of the created node; the prior design could
repeat the 32-open scan after every 1 ms sleep. This is a structural host
syscall result, not a device boot-latency claim. Full H700 input-ID/capability
validation, fixed-controls discovery and framebuffer discovery remain separate
Stage 2 candidates after this one passes hardware.

Hardware follow-up on release `v6.23-input-watch-c141573` passed the complete
functional screen. The watch-before-scan launcher path is retained; no boot,
input, content or return regression was observed. This is behavioral
acceptance, not a promotion-grade timing claim.

The second launcher-input candidate validates the exact H700 identity after
the name match: bus `0019`, vendor `484b`, product `14df`, version `0100`, plus
the complete event, key, absolute-axis and force-feedback bitmaps. Repeated
retained hardware snapshots exposed and correct one Stage 0 authority error:
the full force-feedback bitmap is `107030000 0`, not the truncated `10000 0`.
The TSV now stores key and force-feedback capabilities as canonical
little-endian 64-bit word arrays, and its generated header supplies those
arrays directly to the freestanding launcher without parsing.

An H700 name match with an ioctl failure or any identity/capability mismatch is
closed and the bounded scan continues. The legacy `muOS-Keys` recovery mapping
is unchanged. The ready H700 path adds five fixed ioctls after the existing
name ioctl; hardware must show boot non-inferiority before promotion.

Hardware follow-up on release `v6.23-input-contract-4fd18d0` passed the complete
functional screen. Exact launcher input validation is retained. No ordinary
behavior regression was observed.

The retained device records now separate the earlier visible-but-not-input-ready
frame from honest usability. Forty older boots reached their later input-ready
frame at a descriptive median 1,504 ms after kernel start. Ninety-four later
boots reached a visible, input-ready frame at a descriptive median 1,229 ms, a
275 ms kernel-relative improvement. The user's external stopwatch observations
also moved from approximately 2.8 seconds toward consistent 2.7-second boots.
These are RG34XX-SP measurements and support an observed boot improvement; they
are not a randomized or environmentally paired promotion distribution.

The third Stage 2 candidate changes only the post-menu fixed-controls worker.
It installs and retains a `/dev/input` creation watch before its initial scan,
stops that scan as soon as power, volume, lid and the exact H700 gamepad are
open, and thereafter opens only a newly created numbered node. Reconnect and
queue overflow permit one complete recovery scan. If inotify is unavailable,
the prior bounded 250 ms scan remains as the recovery fallback.

On the measured RG34XX-SP event layout, ordinary initial discovery drops from
32 event-node opens to five. With any source missing, the prior path woke four
times per second and could issue 128 failed opens per second; the watched path
blocks without a discovery timer. This is principally a priority 3 battery and
wakeup candidate. It may reduce priority 2 scheduler/filesystem contention
during reconnect, does not enter the priority 1 usable-menu path, and adds one
resident descriptor plus a small amount of code rather than targeting priority
4 memory.

The first physical follow-up for that controls candidate found rapid repeated
power and lid suspend requests could be ignored until ROCKNIX resume cleanup
finished. The retained provider brings CPU1--CPU3 online at the start of resume,
but only then restores governors, unfreezes processes, turns the panel on,
releases input grabs, restores the remaining devices and globally kills the old
suspend helpers. A visible panel is therefore not evidence that the transaction
has completed.

Release `v6.23-suspend-queue-ec0ea60` tried to retain this input in separately
invoked shell wrappers. The physical gate rejected it: the cooldown remained
and one suspend cycle ended in an abrupt reboot rather than an orderly Bird
shutdown or restart. Anonymous shell scheduling could not establish ownership
before another helper was dispatched, so that mechanism was removed rather
than promoted.

The first successor, release `v6.23-suspend-coordinator-7c332d5`, moved pending-
intent ownership into the persistent fixed-controls process on CPU0. Its device
trace proved lid resume reached wrapper completion in 92--167 ms, ruling out
the ten-second failure bound as the ordinary cooldown. It also exposed the
remaining defect: no power resume entered the coordinator. Every power edge was
dispatched as a new helper because the hot path still asked ROCKNIX's transient
power flag whether the edge meant suspend or resume. Rapid series consequently
contained only `dispatched` records and no `queued` or `complete` record. The
physical gate rejected that candidate as a cooldown fix.

Read-only inspection after that rejection found the lower-level split owner.
The live writable ROCKNIX image contained `system.suspendmode=mem`,
`AllowSuspend=yes` and no logind lid override. The retained H700 fake-suspend
provider exits immediately in that mode, while logind can independently request
the H700 real suspend path that upstream itself labels broken. File timestamps
showed the H700 policy writer at 14:38:28 and the later generic
`009-sleepmode` rewrite to `mem` at 14:38:29. Bird controls had already started
at 5.308 seconds, while compatibility autostart did not begin until 9.397
seconds, so even a correct late writer could not protect a quick post-menu
suspend. The next candidate therefore installed `off`, `AllowSuspend=no` and
power/suspend/lid `ignore` policy during initramfs root preparation, before
systemd, removed competing sleep/logind `*.conf` drop-ins, and suppressed both
late policy writers. The policy files are generated from the device contract;
accepted files are compared and not rewritten on later ordinary boots.

Release `v6.23-suspend-policy-92abfe8` was deliberately policy-only. Root preparation
canonicalizes exactly one copy of each fixed `system.suspendmode=off`, fake-
suspend, timed-shutdown and core-parking key; installs generated sleep/logind
drop-ins; removes competing drop-ins; and suppresses both late writers. It does
not modify the rejected coordinator, provider, wrapper, controls binary or
their writable execution paths. This isolates whether the observed cooldown
and reboot came from split real/fake-suspend ownership. It is a correctness
candidate pending physical proof and makes no boot, interaction, battery or
memory claim.

The returned physical gate rejected that release: both lid and power became
no-ops. Read-only ext4 evidence proved root preparation installed the candidate
at 17:52:41, then retained common/001 `chksysconfig` found a missing
`retroarch.cfg` and ran its broad `rsync -a /usr/config/ /storage/.config` at
17:52:48. That copied the stock `AllowSuspend=yes` file and a stock
`system.cfg` with no `system.suspendmode`. With both later writers suppressed,
the fake-suspend provider treated the absent key as hardware suspend enabled
and exited successfully before doing work, while logind correctly ignored the
same events. The corrective candidate seeds only missing RetroArch prerequisites
before PID 1 and replaces common/009 with a fixed post-recovery verifier. It
reasserts `off` and the generated sleep policy after any retained recovery but
performs only comparisons in the accepted steady state. H700/030 remains
suppressed. This is a correctness fix pending a new physical suspend gate, not
a performance claim. Its ordinary path removes the returned-card recovery
trigger; fail-closed handling for a separately fault-injected common/001
recovery failure remains a later retained-userspace hardening candidate.

The RG34XX-SP gate accepted release
`v6.23-suspend-recovery-103ce3b` (manifest
`8f779e033385c51d2ebe441c21c637bb00920e7192b93fe4a79277a3924174a0`)
for continued roadmap work. Menu, content and shutdown behavior passed, and
power/lid suspend became substantially more reliable, consistent and
predictable. The returned trace proves ordinary provider resume completion and
the coordinator's queued/cancelled-intent paths. One deliberately rapid power
sequence still reached the existing ten-second completion timeout; that and
the remaining physical quirks are accepted-for-now and explicitly deferred.

This repair did not change launcher dispatch, rendering or input: the early
launcher is byte-identical. In the returned sample, honest first usability was
recorded at approximately 1.22 seconds after kernel start and root preparation
ran later, at approximately 3.87 seconds. That ordering is evidence for the
sample, not an architectural post-usable guarantee: pinned init starts root
preparation concurrently after launcher dispatch and has no explicit
usable-frame barrier before continuing. The fixed verifier runs later in
retained common autostart.

The accepted steady state adds no writes, resident process, timer or idle
wakeup. Raw release payload excluding the manifest grew by 3,688 bytes; cpio
block rounding kept the uncompressed early archive at 2,072,064 bytes and the
gzip archive changed from 615,064 to 615,052 bytes. That compressed-size
variation is release-identity noise, not an optimization claim. Transient peak
memory and RG34XX-SP timing and energy remain unmeasured. The remaining suspend
quirks are accepted for now and are not a gate on the next bounded candidate.

### Stage 2 framebuffer discovery and retained-return result — 2026-08-01

The bounded framebuffer candidate changes only how the launcher waits for the fixed
`/dev/fb0` node. It installs a `/dev` inotify watch before the first exact
`fb0` probe, accepts only `fb0` create or move events, and performs one exact
reprobe after queue overflow. The previous bounded 1 ms polling loop remains
only when inotify cannot be installed. Framebuffer geometry, stride, format,
mapping validation, framebuffer ownership and all render paths are unchanged.

When `fb0` registers late, this removes repeated failed opens and 1 ms sleeps
from the power-to-usable path. When `fb0` is already present, it adds inotify
setup and close work to the prior single-open path. It therefore targets
priority 1 only for delayed framebuffer registration and adds no ordinary-idle
polling.

The returned card selected
`v6.23-framebuffer-watch-84a2435`; its previous selector remained
`v6.23-suspend-recovery-103ce3b`. The selected release's canonical manifest
digest is
`4e056a6f6d9a03525b79db5504f260499f1f8748000984b295b31f132239fd83`,
and deployment verification covered all 54 of 54 manifest-owned files. Two
returned cold-boot records reported launcher-start/input-ready/usable-frame
milestones of 1221/1221/1224 ms and 1222/1223/1227 ms after kernel start. The
immediately preceding release's three usable-frame samples were 1226, 1229 and
1227 ms. These small unpaired sets establish functional non-regression only;
they do not support a boot-time improvement claim.

No framebuffer wait, ioctl, mapping or format error appeared. The returned
boots do not carry an explicit counter proving whether the inotify wait branch
ran, so late-registration branch activation remains host-tested but
uninstrumented on hardware. The complete functional screen passed.

Application return also exercised retained-frame reuse on this exact release.
The replacement launcher started at 32033 ms, reopened the exact H700 input at
32034 ms and published its usable frame at 32091 ms. It recorded
`render=recovery`, restored the saved snapshot, found zero
header/content/footer region mismatches, observed a stable unused X byte and
produced exact matching expected and actual bound hashes. The user verified
the returned menu and content behavior. This completes Stage 2 behaviorally;
it is not a promotion-grade interaction-latency distribution.

One lid-suspend attempt on the returned release ended in a reboot. Its retained
suspend evidence ends before a matching completion record, but that does not
prove whether the reboot originated in Bird's coordinator, the retained
provider, the kernel or a separate power path. The cause is unproven and the
remaining suspend quirk stays explicitly deferred rather than gating Stage 3.

## Stage 3 — Bootstrap progression

### 3A — Minimal shell

Retain pinned `/init` and its `start`, `root-ready` and `handoff` hooks plus the
filesystem/FIFO contract. Keep only endpoint setup, H700 module load, brightness
preparation, launcher start/PID, storage-root notification/acknowledgement and
ownership verification. Move all other logging and diagnostics after usability.

After Stage 2, A/B fully deferred preparation against low-priority concurrent
release/root/storage/application preparation after launcher dispatch. Test
release verification, storage, noncritical module, audio and provider work
separately. Concurrency promotes only if boot and UI interaction remain
non-inferior, failed probes/contention do not increase and content readiness
improves.

#### Stage 3A normal-success shell subtraction — pending host and physical gates

The first Stage 3A candidate changes diagnostics and shell mechanics only. On
the current normal-success path, the early hook spawns BusyBox `cat` to read the
fixed backlight maximum, writes two brightness-diagnostic records before launcher
dispatch, then spawns three BusyBox `cut` children for concurrent/later uptime
records and four BusyBox `cat` children to inspect the two LEDs at root-ready
and handoff. The
candidate replaces the fixed maximum read with a shell builtin `read`, removes
the two pre-launch success writes and removes those seven later success-only
children. LED inspection moves to failure evidence only.

The candidate must preserve the exact backlight writes and 50 ms strike,
endpoint creation, H700 module load, launcher start and PID publication,
storage notification and acknowledgement wait, ownership verification,
timeouts, launcher retirement and all failure records. It does not reorder
launcher, module or brightness work and does not introduce a trace-mode branch
or helper into the critical path.

Its priority-1 target is the removal of one pre-launch child process, two
pre-launch diagnostic writes and one root-ready uptime child that can execute
concurrently with launcher startup. Removing the remaining six later transient
children may reduce root-handoff CPU, I/O and transient memory/energy and may
help later application readiness; it does not target menu interaction and adds
no resident task, timer or ordinary idle wakeup. Launcher code, framebuffer
byte traffic and steady memory are unchanged. No boot, content, energy or
memory improvement is claimed until the host and RG34XX-SP gates measure it.

Returned hardware evidence for `v6.23-early-shell-24a364c` recorded
launcher/input/usable milestones of 1217/1218/1229 ms and 1211/1212/1225 ms,
with storage anchored at 3685 and 3739 ms. Menu, launch, return and shutdown
behavior passed, but a movie pause press also selected the next audio track.
The active and previous releases carry byte-identical MPV input policy, so that
content-control defect is not attributed to the early-shell subtraction. It
nevertheless blocks combined-candidate acceptance.

The first bounded correction made `GAMEPAD_ACTION_RIGHT` harmless and moved
audio-track selection to `GAMEPAD_ACTION_UP`. Hardware disproved the assumption
that this was independent: west retained its original time-details behavior but
also changed tracks, south paused correctly, and east both paused and changed
tracks. A second policy-only move cannot establish one-command ownership.

Active-path inspection found the cause: retained `start_mplayer.sh` starts the
raw-evdev `mpv_sense` service and also enables MPV's SDL gamepad reader. Both
consume the H700 event stream, and the shell service additionally forks
`evtest`, `udevadm`, `echo` and `socat` work. The deployed Stage 4 candidate
therefore uses one media-lifetime freestanding process to validate the fixed
input contract and send MPV JSON IPC directly. The player wrapper starts
neither `mpv_sense` nor SDL/default input handling, but preserves the provider's
`set_kill set "mpv"` fake-suspend freeze contract and clears it on return.
Ordinary media idle blocks in `ppoll`; an IPC retry timer exists only before
the MPV socket is available or while reconnecting. Evdev overflow is discarded
through `SYN_REPORT` and held modifiers are resynchronized from the device.
IPC reconnect clears unsent commands so a stale action cannot reach a new
connection.

The candidate restores the complete documented regular and one-handed control
set: face actions, short/long seeks, chapters, playlists, subtitles and
shoulder+Select audio-track cycling. Select+Start emits no media command and
remains owned by the global exit worker. Menu+D-pad contrast and saturation
steps of exactly one point per press are explicit Bird extensions. This
final-root media path adds no boot or menu-idle work. Its priority-2 target is
one command per physical edge without per-press process creation; its secondary
priority-3/4 targets are fewer
media-session tasks, wakeups and resident bytes. No device latency, energy or
memory improvement is claimed before measurement.

Clean source `f866fe7dbeaec3e3ee0d3937296968c804b77665` is deployed for
this physical gate as immutable release `v6.23-mpv-single-input-f866fe7` with
canonical manifest
`475e786077d54d7247dbd11d463fcb8b8bd1377c7315e5913644f58bdb9fe017`.
All 56 manifest-owned files verified, and
`v6.23-mpv-controls-659594b` remains the previous selector. The final-root
helper adds no launcher or early-initramfs executable. Its 6,424-byte file and
8,288-byte text/data/BSS footprint are host binary measurements only. The
launcher is byte-identical to the previous release, so boot timing remains a
hardware non-inferiority check rather than a claimed improvement.

The physical gate rejects that exact tuple for content-control completeness.
The one-point contrast/saturation extensions worked, but bumper taps no longer
changed MPV-local volume and direct audio-language cycling was absent. Physical
B reached the configured `frame-step` action; MPV pauses and advances one frame
when it receives that command during playback, explaining the apparent rapid
play/pause. Trigger chapter commands remain silent on content without chapters.
Host `ffprobe` found zero chapters in both tested files; the next physical gate
uses `Angel's Egg.mkv` or `The Godfather.mp4`, which contain seven and 23 chapter
records respectively.

The next bounded correction keeps one raw input owner and adds no boot work.
Physical X cycles audio instead of mute. A bare L1/R1 press resolves on release
to MPV-local volume -/+2; using that bumper with another control suppresses the
volume action and retains the one-handed layer. Menu+L1/R1 changes MPV-local
video brightness by one point. L2/R2 retain chapter navigation and the
shoulder-modified trigger path retains playlist navigation.

The correction is deployed for physical gating as clean source
`813226d4c1b0fe9715bdae3f37d44485e4ad815f`, immutable release
`v6.23-mpv-complete-controls-813226d` and canonical manifest
`05f20822324d62be334a290f9567d341efc6f08243c14ab88adda43073d975a6`.
All 56 manifest-owned files verified and the rejected
`v6.23-mpv-single-input-f866fe7` tuple remains the previous selector. The
launcher is byte-identical. The final-root helper grows by 280 file bytes and
six loadable-section bytes; it adds no boot executable, menu task, timer or
wakeup. Physical controls, media suspend, launch, exit and return remain the
gate before promotion.

Boot ID `347650ca` passes that physical control gate, so the exact tuple is the
accepted Stage 4 MPV-control checkpoint. The returned early log recorded
launcher start/input/usable-frame at 1218/1219/1222 ms and storage at 3945 ms.
One earlier candidate sample recorded 1223 ms input and 1232 ms usability; this
unpaired result is non-regression evidence, not a boot-time improvement claim.

The same run provides the next content-interaction baseline: request at
7.558 s, content-session start at 10.09 s, application contract at 12.21 s,
Sway readiness at 14.04 s and provider dispatch at 14.29 s. Provider return at
73.98 s was followed by replacement-launcher start at 74.324 s and matched
retained-frame usability at 74.377 s. Optimize one attributable interval at a
time and retain physical photon measurement as the promotion metric.

### 3B — Persistent freestanding coordinator

`start` launches one long-lived coordinator. It owns a private
`SOCK_SEQPACKET` launcher socketpair; launcher FD 3 is the fixed endpoint and FD
4 is closed. Transient later hooks use a root-owned mode-0600 control socket
with peer credential validation. The coordinator forwards versioned commands,
returns matching results and lives through acknowledged handoff.

The fixed 32-byte protocol includes magic, version, size, event, status,
sequence and `CLOCK_BOOTTIME`. Commands receive ACK/NACK with the same sequence;
completed duplicates return cached results; stale/malformed/truncated messages
are rejected; EOF, peer death, full buffers, `EINTR`, `EAGAIN` and timeout have
fixed semantics; unused ends close immediately; readiness is never dropped.

Pinned init still owns release selection, `prepare_sysroot`, mounts, recovery
and `switch_root`. Prove the same launcher PID and framebuffer/input ownership,
one storage anchor, one cancellable pending intent, no duplicate launch and
correct supervisor adoption.

### 3C — Standalone bootstrap/PID 1

Develop only as a separate extlinux candidate with the accepted initramfs still
bootable. It mounts `/dev`, `/proc`, `/sys` and `/run`, reproduces 3B transitions,
validates the release, owns the launcher protocol, handles PID 1 signals and
reaping, moves special filesystems and execs one fixed continuation. A fatal
failure preserves pixels but disables interaction. It cannot become default
until its own host-recoverable extlinux candidate and card-return procedure pass
without relying on an on-card superseded production release.

## Stage 4 — Retained userspace and content interaction

Run immutable final-root programs directly from versioned `/flash/bird`; keep
the early launcher in initramfs and mutable state under `/storage`. Evaluate one
at a time: fixed coordinator/module/firmware layouts, exact internal audio,
generic quantum work, warm versus on-demand PipeWire, narrowed udev, on-demand
seatd, logind removal after suspend proof, volatile journald before removal,
trace-only diagnostics and PortMaster-only networking. HDMI and Bluetooth
retention/removal remains an explicit later product decision and is not
authorized in current candidates.

Measure A edge through launcher request, supervisor acceptance, provider exec,
usable provider state and first accepted input, plus provider exit through
restored Bird interaction. Cover RetroArch, PPSSPP, DraStic, OpenBOR/native
Ports, MPV audio/video, KOReader and PortMaster.

### Stage 4 audio-restore decision — 2026-08-01

Application-contract publication no longer restores audio: the menu has no
audio consumer, and the same restore already exists at the content-service
boundary. This removes an unnecessary post-menu gain, mute and route operation
while preserving silent-route recovery before a provider can emit audio.

The first candidate, source `1e58c93` and release
`v6.23-audio-pop-1e58c93`, is rejected. On the RG34XX-SP every recorded launch
reached `services-start`, returned status 1 before provider execution, and
cleaned up; some observed attempts required a forced reset. The candidate's
fail-closed mixer inspection therefore violated the content contract, and its
unconditional restore writes did not eliminate the audible transient.

The successor restore is a state reconciliation. It reads jack, speaker,
current sink volume and mute, writes no value that already matches, and changes
only the independent ALSA speaker switch when boot-with-headphones requires it.
It deliberately does not wake the suspended PCM sink with a PulseAudio mute
before that switch. Numeric volume and route mute are written only when their
saved and live values differ. Inspection or correction failures are recorded
in the content log but cannot block a game, reader or other provider. Volume
buttons retain their existing path. This remains a hardware candidate until
cold boots with and without headphones and repeated game/media launches prove
launch recovery, routing correctness and absence of the transient.

Hardware follow-up on release `v6.23-audio-reconcile-e400bb4` restored content
launching but rejected both remaining audio claims. Its logs recorded
`jack=unknown`, because the H616 jack is the proven ALSA `CARD` control while
the helper implicitly queried the `MIXER` interface. The same records proved
that Bird changed no route, volume or mute value, yet the suspended sink still
cracked when the provider opened it. Headphones produced two transients and the
still-enabled speaker reproduced audio simultaneously.

The next bounded candidate pins the full jack identifier
`iface=CARD,name='Headphone Jack'`. For audio-bearing content kinds 1–6 only,
it corrects the independent speaker switch first, then requests one explicit
PipeWire sink resume while muted and unmutes before provider exec. The intent is
to hide the codec power transition without keeping audio awake during menu idle
or adding work to reader and PortMaster sessions. The sequence is nonfatal and
must be rejected if it does not remove the transients, restore headphone-only
output, or remain interaction-non-inferior on the RG34XX-SP.

Hardware follow-up on release `v6.23-audio-prewake-eba3438` accepts only the
fixed route correction. The first content launch observed the exact CARD jack
as on and the independent speaker switch as on, changed that switch off, and
later launches observed it already off. Physical testing confirmed that audio
then used the headphones alone. The muted prewake sequence reported `ready` on
every observed launch but did not remove the speaker transient or the two
headphone transients. It is rejected and removed: its three extra `pactl`
operations have no accepted benefit and must not remain in the content path.

Crack/pop elimination is now deliberately deferred within Stage 4. A future
bounded candidate must attribute the transition among H616 codec power, the
analog amplifier/path, PipeWire suspension and UCM policy before changing
residency or timing. The accepted path remains nonfatal state reconciliation at
the provider boundary; it does not keep audio awake while the menu is idle.

### Stage 4 direct-flash launcher candidate — 2026-08-02

The first immutable-execution candidate moves only replacement launcher exec,
not early ownership. Clean source
`12b8ff6906eebe86eac9431d690769fcc94db1c1` is deployed as immutable release
`v6.23-flash-launcher-12b8ff6` with canonical manifest
`44ce41ac87cea8f84a36ea1934c28b2d9ed3821d76bf8b864d2bc484ecececd5`.
All 56 manifest-owned files verified, and the physically accepted
`v6.23-mpv-complete-controls-813226d` release is the previous selector.

The initramfs launcher and its ownership/handoff contract are byte-identical.
The supervisor executes a necessary replacement from
`/flash/bird/bird-launcher`; root preparation no longer copies, chmods or
verifies the 597,336-byte launcher under writable storage. Including the
17-byte supervisor shrink, the per-boot copy payload falls from 817,170 to
219,817 bytes (73.1 percent), with one fewer `cp` process, one fewer mode
operand and one fewer destination capability check. Release and profile
final-root/early launcher variants compile; the release launchers remain
byte-identical to the accepted checkpoint.

This targets final-root preparation and content return. It does not change
launcher rendering, input, early-initramfs execution, resident tasks or idle
timers. Hardware boot non-inferiority, launch/return behavior, content timing,
transient memory and energy remain the gate; no RG34XX-SP latency or battery
improvement is claimed yet. If accepted, move the next final-root executable to
the immutable release as a separate candidate rather than widening this one.

The direct-flash candidate passed the RG34XX-SP functional gate. Boot ID
`a4886df4` recorded launcher start/input/usable-frame at 1220/1221/1224 ms,
only +2 ms in each unpaired observation versus the accepted MPV checkpoint;
this is non-regression evidence, not a boot improvement. An early game request
also exposed the next priority-two interval: launcher exit at 3.996 s left its
last pixels visible without input until provider start at 14.50 s. Optimize
that attributed 10.5-second content-readiness gap one boundary at a time.

The next correctness/instrumentation candidate is clean source
`e2c46b278c19974c2983aadc1249bcce9353f709`, immutable release
`v6.23-emergency-recovery-e2c46b2` and canonical manifest
`cfe5864bd9a21805d14b625bc17945dd14eb38a5206593f22072ffcf1e640f91`.
Menu+Select+Start captures bounded volatile diagnostics to persistent storage,
syncs them, cancels pending foreground state, exits only the managed foreground
tree, validates any inherited launcher by exact executable identity and asks
the existing supervisor to restore the menu. It adds no ordinary boot work,
resident process, idle timer or wakeup. Fixed controls add 256 file bytes with
unchanged BSS; the immutable emergency-only helper adds 6,254 release bytes.
The physical gate is logged recovery plus unchanged ordinary launch, exit,
brightness, volume and suspend behavior. This candidate does not block later
content-readiness investigation if the reported early-selection fault remains
intermittent.

Boot ID `bf45b45b` accepts the recovery mechanism and turns the intermittent
freeze into attributable evidence. The chord persisted 178,213 bytes, completed
foreground cleanup and restored a retained-frame usable menu in about 656 ms;
the same game then launched and returned normally. Initial
launcher/input/usable-frame milestones were 1217/1218/1221 ms.

The fault was a final-root systemd cycle, not a provider crash. The retained
image enables powerstate from multi-user, Bird made it wait for essway, essway
waits through graphical/seatd/multi-user, and systemd deleted the initial
`essway.service` job at 5.268 s. The early launcher subsequently exited on a
valid request with nobody available to dispatch it.

The next bounded Stage 4 correctness candidate removes only
`After=essway.service` from powerstate. Source
`895e6a7ae557df3b202e6ac7b78234441b705c0e`, release
`v6.23-ui-order-895e6a7` and manifest
`fdf3e466ef85682c4b6de977ff8484c5bb9b24eddf953f4f6981eb206aa6e149`
are deployed with the accepted recovery release as previous. The unit shrinks
15 bytes; launcher and power-worker binaries are identical. No early-initramfs
executable, boot task, timer, idle wakeup, framebuffer traffic or resident
memory changes. The hardware gate requires both services active, no ordering
cycle, repeated cold first-game launches and unchanged boot/UI behavior before
the next content-latency subtraction.

That gate passes. Six returned boots recorded usable-frame times of 1229, 1225,
1222, 1222, 1224 and 1218 ms, with a descriptive median of 1223 ms. Both
`essway.service` and `powerstate.service` were active in every captured
final-root snapshot; no ordering-cycle/job-deletion event remained. Repeated
first-game launch, normal provider return, shutdown and a second logged
emergency restart passed. This is boot non-regression evidence, not a new
distribution claim.

The next independently bounded Stage 4 candidate executes the immutable
content dispatcher directly as `/flash/bird/run-content.sh`. Clean source
`0b438f52b767e3c8ec008c1a5e7c342c0d503643` is deployed as
`v6.23-flash-runner-0b438f5`, manifest
`2ca0ba49a33e0a62f9abbe73419696a32943af70fbc266659ad59bd08cf75ec6`,
with all 57 manifest-owned files verified and the accepted ordering checkpoint
as previous. Root preparation no longer copies, chmods or verifies a writable
dispatcher duplicate. The copy set falls from 18 files/220,067 source bytes to
17 files/154,715 bytes: one fewer `cp` child, one fewer mode operand, one fewer
destination check and 65,352 fewer source and destination bytes per boot. The
65,346-byte dispatcher and both launcher variants are byte-identical; no
framebuffer, input, task, timer or resident-memory behavior changes. Boot and
content timing, energy and the complete launch/return gate remain physical
measurements rather than claims.

That gate passes. Three surviving usable-frame records are 1224, 1232 and
1239 ms, a descriptive median of 1232 ms versus 1223 ms for the preceding six
boots. The early launcher is byte-identical and the external stopwatch remained
about 2.7 seconds, so the sparse observations establish non-regression only.
Content launch/return, media, emergency recovery and shutdown remained
functional.

One suspend stress boot reset during an in-flight power resume. Four cycles had
completed; the persistent trace then recorded power dispatch at 29.623 and
30.566 seconds without a subsequent resume-complete marker. No shutdown,
panic/Oops, pstore or PMIC reset cause survived, and the following boot passed
repeated cycles. With no attributable failing layer, a cooldown or provider
change would be speculative; the quirk remains deferred for finer phase/reset
instrumentation and does not block Stage 4.

The next independently bounded candidate starts the generated supervisor as
`/flash/bird/supervisor.sh` and removes only its writable duplicate. Clean
source `f06686ab0cf80676733de800809c39765aadfc6e` is deployed as
`v6.23-flash-supervisor-f06686a`, manifest
`e69a5c90fae8479161819b5797984d03e9d8a15e0c96f23a75c4647c6582bb37`,
with all 57 manifest files verified and the accepted dispatcher checkpoint as
previous. Preparation falls from 17 files/154,715 bytes to 16 files/136,973
bytes: one fewer `cp`, mode operand and destination check, plus 17,742 fewer
source and destination bytes. Launcher, input, framebuffer, provider, suspend,
audio, resident tasks, timers and memory are unchanged. That physical gate
passes. The direct supervisor, both services, game/media launch and return,
emergency restart and shutdown remained functional. Valid usable-frame records
were 1232 and 1221 ms after kernel start and the external stopwatch remained
near 2.7 seconds. This establishes non-regression only.

Audio-only MPV suspend remains a separate non-blocking defect. One run ended
inside resume without a completion marker or surviving reset cause. The next
run completed suspend/resume but audibly repeated about one second; PipeWire
logged output and MPV XRUNs at resume. A movie completed the same retained
fake-suspend path correctly. The provider currently stops MPV while leaving the
PipeWire graph alive, then resumes MPV before unmuting. Do not add a blind pause
toggle or apply an audio-only workaround to movies. A future isolated candidate
must use acknowledged MPV IPC, preserve prior pause state, fit the intended
background-music policy and follow finer resume/reset instrumentation.

The next independently bounded candidate executes
`/flash/bird/first-frame-prep.sh` directly from `essway.service` and removes its
writable duplicate. Preparation falls from 16 files/136,973 bytes to 15
files/136,162 bytes: one fewer `cp`, mode operand and destination check, plus
811 fewer source-read and destination-write bytes. This is a post-usable-frame
storage-efficiency candidate; no boot improvement is claimed. Its hardware gate
is boot non-inferiority, read-only brightness evidence, quick launch/return,
emergency restart and shutdown.

Clean source `094be8be0555c4ab51f2968b21f13993b63de96f` is deployed as
`v6.23-flash-firstframe-094be8b`, manifest
`c90a4b6b5b21fd5cedabdb58f0756ec8ceb810adf18c39efae017becde8dff20`,
with all 57 files verified and the accepted supervisor checkpoint as previous.
Release launchers are byte-identical at 597,336/600,600 bytes; profile launchers
remain 658,408/669,992 bytes. The 615,256-byte overlay is five compressed bytes
larger with an unchanged early launcher. The inactive dispatcher release was
archived and independently verified on GitHub before card reclamation.

That RG34XX-SP gate passes. Five valid usable-readiness records are 1229, 1221,
1221, 1229 and 1226 ms after kernel start, a descriptive median of 1226 ms and
non-regression from the accepted supervisor checkpoint. The external stopwatch
remained near 2.7 seconds. The immutable pre-start completed in about 10 ms
without a brightness write. Game, music, reader, movie, retained-frame return,
emergency UI restart and durable shutdown passed without a failed unit or
ownership loss. One shutdown requested before storage readiness exercised the
unchanged bounded final-root wait and completed normally.

The next independently bounded candidate executes the post-autostart diagnostic
as `/flash/bird/capture-boot-state.sh`. It removes only the writable copy, chmod
operand and destination check for that 4,831-byte single-consumer script.
Preparation falls from 15 files/136,162 bytes to 14 files/131,331 bytes, with
4,831 fewer source-read and destination-write bytes. It does not alter the
launcher, provider, input, controls, suspend, audio, task, timer or memory paths,
and cannot improve the first usable frame because the work is already
post-usable. The hardware gate is boot non-inferiority, a fresh complete
post-autostart snapshot, content return and shutdown.

Clean source `9c4250ee50afd37c720a25b7cf109a64bd1a1303` is deployed as
`v6.23-flash-snapshot-9c4250e`, manifest
`4d854a95edbea36e0e23e26ce7fa76c6a559b790ffcf30e0a852c98d0f877b93`,
with all 57 files verified and the accepted first-frame-preparation checkpoint
as previous. Release launchers and their ELF sections remain byte-identical at
597,336/600,600 bytes; profile launchers remain 658,408/669,992 bytes. The
615,256-byte overlay is unchanged in size but changed in content as expected
from the initramfs copy-list subtraction. The inactive supervisor release was
archived and independently verified on GitHub before card reclamation. The
RG34XX-SP gate passes on boot `02d6aba1`: input 1222 ms, usable frame 1229 ms
and storage 3713 ms. The usable result remains inside the prior 1221--1229 ms
range. The complete 47,325-byte/786-line snapshot executed from immutable
`/flash`, reported zero failed units and no pending jobs, and game, music,
movie, PortMaster/network cleanup, suspend/resume, launcher return and durable
shutdown passed.

The next aggressive Stage 4 batch removes the complete remaining immutable
runtime-publication layer. That layer existed to give the first stock-root
integration one conventional writable execution namespace, normalize modes
that FAT could not carry and reject partial destination installation. Every
consumer now names the manifest-verified, session-stable `/flash/bird` release:
PID waiter, controls, power, exit, shutdown, PortMaster preparation/verifier/
manifest, storage, network, suspend, volume and OSD. The only retained copy is
the mutable 260-byte ROCKNIX memory policy.

Preparation falls from 14 files/131,331 bytes to 1 file/260 bytes: 13 fewer
`cp` invocations, 131,071 fewer source-read and destination-write bytes, no
executable chmod transaction and 13 fewer destination checks. It changes no
launcher/render/task/timer behavior and is post-usable, so boot improvement is
not claimed. Each consumer has its own path assertion and host coverage; the
combined hardware gate exercises controls, normal/forced content cleanup,
providers, PortMaster Wi-Fi teardown, suspend, quick/changed shutdown and
rollback.

Clean source `61c51dd798af47330af604e2884553f2e0275e68` is deployed as
`v6.23-flash-toolset-61c51dd`, manifest
`d806243beeb5edbffadc36ac1f83fb9306407935d1084e24d23aa11a2881a8a9`,
with all 57 files verified and the accepted boot-snapshot checkpoint as
previous. Release and profile launchers and their ELF sections are unchanged at
597,336/600,600 and 658,408/669,992 bytes. Fixed controls lose 40 `.rodata`
bytes with unchanged code/data/BSS. The manifest-owned release is 1,869 bytes
smaller, the mount hook is 1,692 bytes smaller and the compressed overlay is
two bytes smaller at 615,254. The inactive first-frame release was archived and
independently verified on GitHub before card reclamation. The broad RG34XX-SP
gate passes. Boot `b116d112` records direct input at 1218 ms, usable frame at
1226 ms and storage readiness at 3723 ms; its pre-storage game selection
remained exactly one pending intent and dispatched at readiness. Both managed
game sessions returned 0, retained-frame restoration matched, shutdown
completed its durable checkpoint and the operator reported the full behavior
matrix passing. The usable time remains within the accepted 1221--1229 ms
range, so this is non-regression rather than a boot improvement.

### Stage 4 requested-diagnostics/content-shell candidate — 2026-08-02

The ordinary post-autostart snapshot existed to capture the broad retained
ROCKNIX state after autostart without delaying the usable frame. Boot
`b116d112` nevertheless showed its 46,984-byte/782-line probe forest starting
at 12.17 s, overlapping the first content contract at 12.10 s and preceding
content services at 13.94 s. The runner and supervisor also retained
conventional external parsers for readable, exact state validation, while
`systemd-run` applied default environment expansion to both content command
boundaries.

The next batch gates the broad snapshot behind persistent request marker
`/storage/bird-data/MUOS/Bird/boot-diagnostics.request`; ordinary boots retain the
narrow readiness, supervisor, content, emergency and shutdown records.
Requested captures publish atomically under their own boot ID before updating
the latest copy. Both `systemd-run` boundaries preserve literal arguments with
`--expand-environment=no`, fixing the observed guard-variable corruption and
protecting provider paths containing `$`.

Built-in parsing changes the following structural counts without changing the
launcher or provider contract:

- external `/proc/uptime` parser sites across runner/supervisor: 39 to 0;
- main runner process-stat parsing: two `cat` and three `awk` sites removed;
- per-launch path validation: `wc`, `tr` and `grep` removed;
- scope metadata validation: three `sed | head` pipelines removed per pass;
- PortMaster owner logging: four `cat` substitutions removed;
- tiny supervisor state/boot/handoff reads: seven external commands removed.

The exact-line replacement rejects truncated, extended and multi-line records.
Provider returns gain accurate post-return classifications for success,
ordinary exits and Linux signal-derived statuses. The proven completed D-Bus
barrier remains separate from audio startup; the unsafe one-transaction variant
was rejected during review rather than sent to hardware.

Clean source `e87e4910459b953b7a1f2ebd19a0efee35fe9e57` is deployed as
`v6.23-content-shell-e87e491`, manifest
`28e2372b36cef01c5f49b584c8896b00ce6969299a30eebb1d40a367d960c70c`,
with the accepted toolset checkpoint as previous. All 57 files, selectors and
the `.complete` digest verified. Launcher/profile pairs remain
597,336/600,600 and 658,408/669,992 bytes with identical sections and profile
metrics. Explicit shell validation grows the manifest-owned release by 2,703
bytes; gzip output falls three bytes to 615,251. The older snapshot was
published and independently verified in the private GitHub archive before card
reclamation.

This candidate changes no framebuffer bytes, launcher syscalls, timer, resident
task, HDMI or Bluetooth path. First-usable timing therefore has no host-side
improvement claim. Its RG34XX-SP gate covers ordinary no-snapshot boot, one
deliberately armed boot-ID snapshot, absence of expansion warnings, immediate
and pre-storage launch, normal and forced return classification, providers,
controls, suspend, shutdown and boot/UI non-inferiority.

The returned gate passed. Boots `d86b5a36` and `ce9da31c` recorded direct input
at 1223/1219 ms and usable readiness at 1229/1222 ms, ordinary snapshot absence,
correct 0/143/137 exit classification, matched recovery and durable shutdown.
This accepts the exact content-shell release as the next candidate's rollback;
1222 ms is a best sample, not a distribution-level boot claim.

### Stage 4 fixed-autostart/journal candidate — 2026-08-02

The generic coordinator existed to preserve the full ROCKNIX product matrix
while the fixed-device closure was being proven. It still scanned platform and
common directories, launched 26 no-op shells, forked approximately 45 timestamp
helpers and depended on 31 per-script bind substitutions. Journald was already
effectively volatile, but empty flush and catalog-update jobs still ran after
the menu.

The fixed coordinator calls the 14 retained duties in exact pinned order,
continues after individual failures, preserves optional custom hooks and
publishes application readiness only through validating `999-export`. Fixed
producers execute from `/flash/bird`; retained stock producers execute from
exact SYSTEM paths. No-op launches and autostart binds are removed. Journald
remains available under an explicit volatile 2 MiB policy; only empty flush and
catalog jobs are masked.

Clean source `133834108ee66a6ad965c44441b6e09690eb8369` is deployed as
`v6.23-fixed-autostart-1338341`, manifest
`2c9553b94c7fffd25dff2f45b764c342c134ca6564ed3f9ae9a040ca0149d198`,
with accepted `v6.23-content-shell-e87e491` as previous. All 57 files verified.
Release/profile final-root and early-initramfs builds pass; launcher binaries,
sections, framebuffer metrics and host dynamic-instruction metrics are
unchanged. The mount hook shrinks 2,719 bytes and the manifest-owned release
shrinks 1,789 bytes; gzip grows seven bytes to 615,258. The expected gain is
post-frame application/content readiness and lower late CPU/I/O. Boot and UI
must remain non-inferior. HDMI, Bluetooth, udev, seatd, logind and warm audio
are unchanged.

The returned gate passed all functions. Boot-scoped usable samples are 1223,
1226, 1228, 1229, 1229 and 1235 ms, versus accepted 1222--1229 ms; this is
non-regression, not a faster first-menu claim. A 1567 ms stale catalog/runtime
record is excluded from the release-scoped evidence. Final-root supervisor
entry improved from 9.65--9.69 s to 9.25--9.53 s.

### Stage 4 fixed-session/idle-wakeup candidate — 2026-08-03

ROCKNIX retained logind for generic lid, power and login-session ownership.
Bird's fixed controls now own lid/power, fake suspend has no login1 consumer,
and content explicitly joins seatd before Sway. The general tmpfiles-clean timer
targets roots which are fresh tmpfs here, and UTMP accounting writes only the
same volatile `/var` without any Bird login session.

Clean source `46dd1704e3453dd3f3fcbb55ea96488716deb840` independently masks
logind, the 15-minute/daily tmpfiles timer and both UTMP one-shots. It preserves
seatd, udev, journald, audio, networking, HDMI and Bluetooth. Release
`v6.23-fixed-session-46dd170`, manifest
`00ba951842afc78f2f27a34f952f790e7cc32eab385db4f902cc0e9c0d7df7cd`,
is deployed with accepted fixed-autostart as previous. All 57 files verify;
release/profile final-root and early-initramfs builds pass. Launcher binaries,
sections, framebuffer metrics and compressed overlay are unchanged. Explicit
assertions add 530 manifest bytes. The target is one fewer resident task, one
fewer scheduled wake source and two fewer volatile accounting jobs. Device PSS,
wakeups and energy remain unclaimed until measured.

The returned RG34XX-SP gate passed all tested functionality. Three boot-scoped
samples reached direct input at 1219, 1221 and 1219 ms and usable readiness at
1222, 1223 and 1222 ms. Those samples accept the exact fixed-session tuple as
rollback and show no first-menu regression; they are not a promoted tail or
energy claim.

### Stage 4 fixed post-frame housekeeping candidate — 2026-08-03

The generic hooks existed because ROCKNIX supports mutable layouts and multiple
devices. In birdOS's fixed steady state, logging nevertheless removed and
recreated the same valid RetroArch log symlink, Pico-8 touched an existing
sentinel, and storage preparation still verified writable logind policy after
logind itself had been physically accepted as absent.

Clean source `91b2f58ed696dfcd547b1ffd52fcb5ceb3ad3602` introduces two small
idempotent fixed hooks and removes only the dead logind-policy publication and
drop-in scan. It preserves failure repair: missing or stale log links are
replaced and missing Pico-8 state is created. Release
`v6.23-fixed-housekeeping-91b2f58`, manifest
`41edbb038356df9cbf1086d451a6731ba3b2bc3c7ad71c9d0754d6b76ee9100f`,
is deployed with physically accepted fixed-session as previous; all 58 files
and `.complete` verify. Release/profile launchers, ELF behavior and framebuffer
metrics are unchanged. The accepted-state structural delta is three fewer
filesystem-mutating applet launches plus one fewer `cmp`, one fewer `stat` and
no logind drop-in scan. Manifest-owned bytes grow 403. This is post-usable work:
boot-log timing should remain non-inferior, while application readiness and
late I/O are the device targets.

The returned gate passed all tested functionality. One preserved clean boot
reached input at 1216 ms and usable readiness at 1220 ms, supporting
first-menu non-regression but not a distribution claim. Suspend stress produced
one incomplete lid-resume event group followed by a new boot sequence; later
cycles passed and no durable kernel cause survived. Because this candidate did
not touch suspend, the event remains an explicitly deferred intermittent issue.

### Stage 4 fixed application profiles candidate — 2026-08-03

Generic controller/setup generation existed for arbitrary hardware and mutable
ROCKNIX installations. The accepted H700 path nevertheless invoked runtime XML
selection, two UUID generators, `control-gen`, 100 per-input `awk` operations
and a persistent controller-profile rewrite. It also rewrote valid sorted
settings, cloud state, cache/UI/panel profile links and the unused
EmulationStation `start.games` condition on every boot.

Clean source `b87dcc2a5c7f7ef0fc8c4737eebf51ac60b2dd87` derives the fixed profile
from the pinned H700 XML under a host test, publishes it transactionally only
when bytes differ, retains `chksysconfig` and malformed-settings repair, and
makes UI/panel/export publication idempotent. Application readiness validates
the controller profile. Release `v6.23-fixed-profiles-b87dcc2`, manifest
`c9dbc12ff1ca1ef98d7436824321db922905dce45afcac50617db18e1ffe0564`,
is deployed with accepted fixed-housekeeping as previous; all 61 files verify.
Both launchers are byte-identical and the release overlay shrinks three bytes;
manifest-owned bytes grow 3,513. The target is earlier application readiness
and fewer persistent writes, with boot/UI required to remain non-inferior.

The returned hardware gate passed the complete tested matrix. Direct input was
available at 1216/1218 ms, usable readiness at 1222/1221 ms and supervisor start
at 9.28/9.26 s. These are non-regression samples, not a distribution-level boot
improvement. Fixed profiles are the accepted rollback for the next candidate.

The next larger-but-separable Stage 4 batch replaces generic performance,
overclock, turbo and rumble wrappers with fixed RG34XX-SP policy scripts. This
subtracts discovery and profile loading only: adjustable 1--4/all CPU cores,
captured CPU/GPU governors, the bounded 648 MHz H700 GPU option, CPU turbo and
the built-in PWM vibrator remain product features. Independent host fault
injection and rollback boundaries are required for each policy. HDMI,
Bluetooth and audio are unchanged.

Clean public source `01e8119ac9953f87442f1627bfd2032485cf9aa5` is deployed as
`v6.23-fixed-performance-01e8119`, manifest
`70bfa8c408e1f939c3a678ba506ca65e3a5aebdbf33eaa2e5ca370ae2734cc6a`,
with accepted fixed-profiles as rollback. All 65 files verify. The launcher is
byte-identical, `bird-autostart` shrinks 172 bytes, explicit policy payloads
total 4,544 bytes, manifest-owned bytes grow 5,239 and the compressed release
overlay shrinks four bytes. The full 30-executable host matrix and the catalog,
provider and Stage-0 Python checks pass. This remains post-usable work: device
boot/UI must be non-inferior, while CPU/core, GPU/overclock, turbo and rumble
behavior require the physical gate. Production remains no-serial and the
diagnostic entry retains serial.

The returned RG34XX-SP gate passed every tested function. One preserved boot
recorded launcher start at 1218 ms, input at 1219 ms and usable readiness at
1222 ms, accepting fixed-performance as the next rollback without claiming a
faster distribution.

The observed `12 Angry Men` file starts AAC 125.125 ms before its H.264 stream.
No Bird/MPV audio-delay option is active. MPV's reported A/V clock stayed close
to zero but the seek-heavy 1200x720 session dropped video frames, so no global
sync correction is authorized from this single-file result.

The next separable Stage 4 batch moves seatd from graphical-boot residency to
an explicit Sway/content lease and stops udevd after coldplug while retaining
its control/kernel activation sockets. Seatd startup must not regress content
interaction; udev must reactivate on a later event. Each manager has an
independent host-test and rollback boundary. Menu boot code, providers, HDMI,
Bluetooth and the kernel are unchanged.

Clean public source `d2e064928727a0580f4c07085d2b8eb46be0a4ee`, release
`v6.23-fixed-managers-d2e0649` and manifest
`0c13e8d8a35042b3853b8debf1f1be05e78df4e7682e3a48cfeca53cf6a09463`
are deployed with accepted fixed-performance as rollback. All 67 files verify;
both launcher modes compile and the release launcher/615,254-byte overlay are
unchanged. Manifest-owned bytes grow 2,316. The target is up to two fewer
menu-idle managers, but PSS, wakeups, energy and content-start non-inferiority
require the RG34XX-SP gate. Production remains no-serial; diagnostics retain
serial.

The fixed-manager hardware cycle passed functionality and kept one recorded
boot at 1220 ms launcher/input and 1223 ms usable readiness, non-inferior to the
1218/1219/1222 ms fixed-performance reference. On-demand seatd does not pass
the lexicographic content-interaction gate: stable session-to-Sway-ready median
rose from 470 ms to 490 ms. Session-to-provider median rose from about 630 ms
to 710 ms for the combined manager candidate, so that larger delta is not yet
assigned to either component. Restore warm seatd and retain only udev-idle as
the next A/B. The roughly 1,556 KiB observed seatd RSS is accepted rather than
trading about 20 ms of first-content readiness for a lower-priority memory
saving. Production remains no-serial; diagnostic and fallback entries retain
serial.

The isolated implementation is public source
`7d74bf668e3a38a9ae1cd1ceb15d81babf191592`, release
`v6.23-udev-isolation-7d74bf6`, manifest
`c5fbebc38faa9a469d5c6363dc47811ef0983e973e30908648c09872b8fdbe6f`.
All 66 files verify; both launcher modes compile, the release launcher is
byte-identical and manifest-owned bytes shrink 1,459 from fixed-managers.
Fixed-managers remains the functional on-card rollback and fixed-performance is
sealed in the private GitHub archive. The next device cycle attributes udev
alone: verify hotplug reactivation and compare Sway/provider timing while boot
must remain inside the accepted range.

The returned isolated cycle recorded 1215/1216/1219 ms for launcher, input and
usable readiness, a fast single sample without a distribution claim. Warm
seatd restored stable session-to-Sway-ready median to 470 ms. The total
session-to-provider boundary remained 690--730 ms instead of roughly 630 ms,
and the extra 60--70 ms is in the services interval where Sway/providers
reactivate udevd. Reject udev-idle under the lexicographic interaction gate and
restore fixed-autostart v2. Stage 4 manager closure therefore retains warm
seatd, udevd, PipeWire and bounded volatile journald; logind remains removed
and networking remains PortMaster-only. HDMI and Bluetooth remain unchanged
until their explicit product decision. After the warm-manager restoration
passes physically, proceed to Stage 5 measurement and one attributable idle-
cost candidate at a time.

The warm-manager restoration is clean source
`72d7fe6058dcd21d8c95545871c0acffc3d3dce6`, release
`v6.23-warm-managers-72d7fe6`, manifest
`8b81f34ab5f84e4c1faafee2ee13357de08a26af704f2a8a26e6ac8107f1b545`.
All 65 files verify and both launcher variants are byte-identical to the prior
candidate. Manifest-owned bytes shrink 875 and the compressed overlay remains
615,256 bytes. Udev-isolation is the on-card rollback; fixed-managers is sealed
in the private GitHub archive. This cycle is the Stage 4 closure gate before
Stage 5 measurement, not a new boot-speed claim.

## Stage 5 — Battery, suspend and memory closure

Measure calibrated energy, wakeups, IRQs and CPU residency for short-label menu
idle, marquee idle, paused game, audio/video, Wi-Fi acquisition/transaction/
cleanup, lid suspend, resume and external power. Resume also records latency,
energy and exact brightness restoration. Audit every timer, retry, manager,
audio wake, network cleanup, storage access and input poll. Retain the capacity
timer until a proven event source replaces it.

Measure PSS/USS at usable frame, storage readiness, application readiness,
content idle and post-return. Reduce memory only where boot, interaction and
battery remain non-inferior.

The first Stage 5 infrastructure candidate extends only the explicitly armed
post-autostart diagnostic. `capture-stage5-state.sh` emits a versioned labelled
raw snapshot of scheduler totals, per-process PSS/USS, wakeup sources, IRQs,
softirqs, CPU-idle counters and available battery counters. It has no ordinary-
boot caller and introduces no periodic sampling timer. Two labelled snapshots
may be differenced inside a controlled state block, but the sampler's own work
means those counters remain structural evidence rather than calibrated energy.
Battery promotion still requires an inline shunt or battery-path measurement.

Clean source `3ce316d17574e8487ab846975c404f82f3366e56`, release
`v6.23-stage5-metrics-3ce316d`, manifest
`aba835ad6dd467ff553df81ec64db6542ea4f13e87903fe3268e89bfe3083289`
is deployed with warm-managers as the accepted on-card rollback. All 66 files
verify and both launcher modes are byte-identical. The sampler adds 3,036
manifest-owned bytes and no ordinary task, timer, syscall or wakeup because the
request marker is unarmed. Production remains no-serial and diagnostic/fallback
entries retain serial.

The request-only sampler passed its broad RG34XX-SP gate with
launcher/input/usable readiness at 1218/1219/1223 ms and unchanged stopwatch
timing. Clean source `2ca82cdf5fd3d173644b756797ae8f0421f4a87d`, release
`v6.23-stage5-idle-2ca82cd`, manifest
`c44f2639aaa714d46ef264d26f3627ed7598699d85c4aaadb7e7abfe88af09c1`
adds a one-shot controlled menu-idle window. It settles five seconds, records
start counters, leaves fifteen seconds untouched, records end counters and
disarms only after atomic log publication. All 66 files verify; launchers are
unchanged, manifest bytes grow 566, and ordinary boots remain sampler-free.

The broad physical gate passed, but the first requested window produced no
sample because the host marker was written to BIRD-DATA `.config` while the
unit checked the separate ROCKNIX `/storage/.config` filesystem. Reject that
measurement as nonexistent. Move both request paths to the already-mounted,
host-visible `/storage/bird-data/MUOS/Bird` authority and assert that exact path
in the builder and unit-ordering tests. This is neutral instrumentation; it
does not authorize a battery, wakeup or memory claim.

Clean source `97dd6ffc55b2c1f86650bf1a7bb95cd10d1ff9e0`, release
`v6.23-stage5-trigger-97dd6ff`, manifest
`505ac5d6674d81f18aff22723117dd2d48fafdffb443d3d961de6229bf2a6af5`
implements the corrected host-visible trigger with stage5-idle as rollback.
All 66 files verify; launchers are unchanged and manifest bytes grow by 31.
The next boot is measurement-only until the one-shot window publishes.

Boot `62fc769f` satisfied the one-shot publication contract and passed the broad
hardware gate. Its 15.04-second screening delta was 0.43 percent aggregate CPU
busy, about 1,469 context switches/s and 1,030 IRQs/s. `arch_timer` contributed
about 486.5/s and `5070000.adc` exactly 300/s. Do not promote from these numbers:
the start sampler's remaining reads occurred inside the interval and PSS/USS
aborted on a disappearing PID. Replace the all-files awk with race-tolerant
per-PID shell reads. Add paired per-process `schedstat`/context-switch counters,
and order the minimal global scheduler timestamp last at start and first at end.
Only a repeated corrected sample may select the next idle-cost candidate.

Clean source `9945f9d4f43013a0f09df7ea51a7a23dc1812b04`, release
`v6.23-stage5-counters-9945f9d`, manifest
`f65def91471288ea1aa7fb310ccfbb07fdc18414bf8d85d692d39fbe2814b704`
implements that correction with stage5-trigger as rollback. All 67 files
verify. The launchers are unchanged; the new counter endpoint and race-tolerant
sampler changes grow the manifest-owned inventory by 3,371 bytes and the
compressed overlay by one byte to 615,258. Start captures structural state
before its global boundary; end captures the global boundary before structural
state. Per-process scheduler and context-switch records permit an attributable
userspace follow-up. Ordinary boots remain sampler-free.

This is a measurement-only physical gate. Leave the first boot untouched for
about 50 seconds and require complete versioned start/end blocks, valid PSS/USS
records and one-shot disarm before selecting an optimization. Production is
still the no-serial entry; serial remains available only in diagnostic and
fallback entries. No timing, wakeup, energy or memory improvement is claimed
before the corrected device sample returns.

The corrected return passed broad hardware behavior. Its 15-second window
measured 0.45 percent aggregate CPU busy and about 1,484 context switches/s.
Launcher and powerstate each used less than 0.5 ms; warm audio and seatd used no
runtime. Udevd used 53.3 ms, but stopping it is already rejected by the higher-
priority content-launch gate. The remaining dominant work is kernel worker,
ADC and timer activity. Treat that only as a hypothesis until a longer settled
window repeats it; no energy claim follows from scheduler counters.

Clean source `56d58d404817f90588e61e0faa58beb0e7547f66`, release
`v6.23-stage5-settled-56d58d4`, manifest
`8e0988258c445c4c743f9afe8ae042a86d3bf144aa8a6c78456070641c343ebc`
moves the one-shot window into its own conditioned service. It waits 30 seconds,
measures 60 seconds, publishes atomically and disarms. Broad diagnostics no
longer run in that acquisition. Global CPU/IRQ/softirq counters are adjacent at
both boundaries. All 69 files verify; ordinary boots add no process or timer.
The next physical gate is one untouched two-minute menu-idle boot plus the broad
functional matrix.

Reject `v6.23-stage5-settled-56d58d4`: its newly named service had no existing
unit-file bind target in the immutable stock root. Root preparation stopped, so
only the early launcher remained and all final-root actions were unavailable.
No measurement was acquired. This is a path-contract failure, not a launcher,
input or timing result.

Clean source `d0c6e4edb02753f3f006ad2513976ce25b87cbfa`, release
`v6.23-stage5-slot-d0c6e4e`, manifest
`bcf8e4575878ba81f8ffd854037436e2876a859148f959d167fe1c1981c8df95`
reuses the proven stock report-statistics service slot and dispatches the broad
or Stage 5 request there. Host coverage now proves every unit bind target exists
in the pinned root. Keep measurement unarmed until the complete recovery gate
passes; stage5-counters is the known-good rollback.

The repaired slot passed physically at 1223/1224/1226 ms launcher/input/usable
readiness. Pending launch, all tested content, controls, suspend, emergency
recovery and shutdown passed. Re-arm only the standalone 30-second-settle,
60-second menu-idle window on the same release; no rebuild is needed.

The clean short-label menu-idle window passed on boot `71d6d1b1` after the
30-second settle. Over 60 seconds it measured 0.289 percent aggregate CPU busy,
1,454.5 context switches/s and 949.9 interrupts/s. Launcher and all retained
resident managers except `bird-powerstate` recorded zero runtime; powerstate
used 0.868 ms and eight slices. ADC and architecture-timer rates were 300.1/s
and 464.2/s, with kernel workers dominating runtime. Launcher PSS/USS was
1,776/1,772 KiB. Treat the instantaneous 437 mA battery-current field as context,
not energy. Preserve the higher-priority warm-audio and udev decisions; next
measure marquee idle with identical binaries and acquisition boundaries.

The marquee sample passed on boot `cb7daf5b` with unchanged 1217/1218/1226 ms
boot milestones. Scrolling cost the launcher 30.1 ms and 277 slices in 60
seconds, or 0.050 percent of one core and 4.62 slices/s. Aggregate busy moved
from 0.289 to 0.318 percent while the fixed ADC rate remained 300.1/s. Keep the
current marquee behavior. Extend only the explicit one-shot sampler to label
`game-paused`, `audio-playback`, `video-playback` and
`external-power-menu-idle`; ordinary boot remains condition-gated and unchanged.

Clean source `e8cd4ef2b5546bd158454bccaf0db951298a3237`, release
`v6.23-stage5-states-e8cd4ef`, manifest
`9e62d8ffabe2d2091a5b832aca4f53b77e90c1a3cd450c247efc02774c299a18`
is deployed unarmed. All 69 files verify; stage5-slot remains the on-card
rollback. Stage5-counters was sealed in the private GitHub archive before card
reclamation. Launchers are unchanged and the overlay is 615,249 bytes. Require
the broad behavior gate before arming the first paused-game window.

The unarmed hardware gate passed with 1219/1220/1222 ms
launcher/input/usable readiness and broad behavior intact. Keep the binaries
fixed and acquire the paused-game window next.

The RetroArch paused-menu window passed on boot `24facdce`. Its main thread
recorded 53.59 CPU-seconds and the Sway main thread 5.55 CPU-seconds over 60
seconds; aggregate four-core busy was 28.58 percent. Audio-manager main threads
recorded zero runtime. RetroArch PSS/USS was 204,267/194,748 KiB. This
identifies continuous menu presentation as a real paused-state battery
candidate, but changing its cadence must preserve active menu responsiveness.

The ordinary MP3 playback window passed on boot `a91f03d0`. The MPV main thread
recorded 1.95 CPU-seconds over 60 seconds, while the retained PipeWire,
PulseAudio and WirePlumber main threads recorded none and held 18,682 KiB PSS.
Aggregate four-core busy was 3.40 percent. Treat the warm audio stack as a measured
memory/residency candidate only after provider compatibility and launch latency
are compared.

The ordinary video window passed on boot `35f2c9f5`, with unchanged 1226 ms
usable readiness. Aggregate four-core busy was 63.32 percent, equivalent to 2.53
cores, and MPV PSS/USS was 120,127/116,508 KiB. The per-process sampler was then
found to represent only each process's main thread. Counter ABI v2 now records
every task/TID outside the global measurement boundary. Repeat representative
content windows with v2 before selecting a content battery candidate.

The ABI-v2 repeat attributed 167.83 CPU-seconds to MPV's complete thread group
over 60 seconds; aggregate load was 2.91 cores. The fixed 1080p H.264 source
fell back from `--hwdec=auto-safe` and used `wlshm`, so hardware decoding remains
unproven. Its session also wrote 320,566 bytes and 5,852 lines, dominated by
terminal progress. First remove that release-mode status stream while retaining
warnings/errors and trace-mode output; measure before considering decoder or
kernel work.

The quiet-MPV paired screening window passed on boot `0f8278ee`. The identical
movie log fell 99.58 percent, from 320,566 to 1,349 bytes. MPV thread-group
runtime fell from 167.83 to 130.28 CPU-seconds and aggregate load from 2.91 to
2.28 equivalent cores, with no warning/error or behavior failure. Usable
readiness moved only from 1226 to 1229 ms on the byte-identical launcher. Keep
this as strong screening evidence rather than a calibrated energy claim, and
complete the external-power idle matrix next.

The external-power idle window passed on boot `e353f4cd`. USB/charging state
remained true, all retained userspace managers recorded zero runtime, aggregate
busy was 0.302 percent and the capacity timer was absent. Usable readiness was
1222 ms on unchanged binaries. This closes the structural external-power row.

Post-logind shutdown logs consistently show the high-level `systemctl poweroff`
verb failing through the masked logind interface. Bird now submits
`poweroff.target`/`reboot.target` directly with the same bounded, non-forced
systemd client. Physically verify ordered shutdown and reboot before accepting
this interaction/reliability candidate.

The release `v6.23-stage5-shutdown-d221dfd` physical gate passed reboot, quick
shutdown and post-content shutdown. The quick path acknowledged dispatch in
about 140 ms; the post-content path entered the target before the client could
write its final record. Ordered config checkpoints completed, no logind failure
returned and usable readiness remained 1221 ms. That checkpoint began Stage 6
with a complete active `/run/muos` namespace inventory before the atomic
migration described below.

## Stage 6 — Canonical namespace and hermetic image

Atomically migrate `/run/muos` to `/run/bird`, legacy state to Bird state,
catalog paths to `/storage/roms`, and normalized BIOS/Ports/media/persistence
paths. Supply one migration tool, rollback, interruption recovery and mixed-
state rejection; do not perform piecemeal compatibility removal.

The accepted namespace-v1 transaction boundary is recorded in
`kernel/rocknix/canonical-namespace-v1.tsv`. The old layout existed because
Bird initially overlaid the retained ROCKNIX/muOS card and needed the accepted
fallback to read its original paths. Namespace v1 creates a fresh active
`/storage/bird-data/Bird` tree rather than copying the 985 MB historical
`MUOS/Bird` tree. It copies and seals only favorites/recent state and the BIOS
library, retains every legacy fallback byte, and can resume after interruption
between the Bird-state and BIOS same-volume publication renames. Runtime
activation remained one separately promotable candidate until the transaction,
provider repair and full RG34XX-SP behavior gate passed.

`/storage/bird-data/MUOS/runtime` remains an explicit pinned external boot
input until the hermetic-image boundary; it is not relabelled as canonical
Bird state. The active catalog roots become `/storage/roms` and
`/storage/media`, Ports remain under `/storage/roms/ports`, and the runtime
namespace converges on `/run/bird`. A populated canonical destination without
a matching transaction state is mixed state and must fail closed.

The accepted namespace-v1 activation removes active `/run/muos` use,
emits catalog and request paths directly under `/storage/roms` and
`/storage/media`, stores mutable Bird state under
`/storage/bird-data/Bird`, publishes media as one fixed bind and removes the
nested legacy BIOS bind. The launcher retains `/storage` itself at the
root-ready edge, so the same PID can cross final-root handoff and reach both
canonical libraries without a path translation. Deployment and the boot hook
reject an absent or mixed migration marker. This is correctness/subtraction
infrastructure, not a claimed hardware latency or energy improvement.

The first physical screen accepted canonical mounts, direct content browsing,
Ports, media, books, PortMaster, networking and fresh favorites persistence,
but rejected the activation candidate because every emulator provider returned
immediately. Device logs showed readable `/storage/roms` requests and no
`runemu.sh` start. The remaining fixed tuple map was case-sensitively matching
the retired `*/ROMS/*` namespace. The bounded repair changes that in-process
map to exact `/storage/roms/*` paths and host-tests every supported provider;
it adds no boot, idle, mount or filesystem work. Historical favorites recovery
is waived by product decision while new canonical favorites remain required to
persist. The exact-path repair then passed RetroArch, Flycast, PPSSPP, DraStic,
OpenBOR, Ports, media, books, PortMaster, networking, persistence and the broad
hardware matrix in immutable release `v6.23-20260808-214626`, source
`af83ca945815676d6dabc030ad568c1e5fbb62d2`. Namespace v1 is accepted. This
functional gate makes no new boot-time or energy claim.

Stage 6 is therefore split cleanly: the canonical namespace and its provider
repair are accepted, while the hermetic complete image remains pending. p1 stays
at 128 MiB. Its one canonical-base plus mutable-development-slot policy is a
deployment lifecycle decision, not the deterministic-image build and not a
Stage 6 performance result.

The first post-namespace `dev-current` storage fast path passed the broad
RG34XX-SP behavior gate. It removes the accepted-state ROM remount and three
diagnostic children while retaining the complete wrong-layer and noexec repair
path. One observed boot recorded input at 1217 ms, usable frame at 1229 ms and
storage readiness at 3703 ms; treat those as descriptive, not a promoted
latency distribution. The next independent storage refinement removed the
remaining accepted-state directory-creation process and second mount-table
scan, then passed the broad behavior gate. Its returned boot logged input at
1219 ms, usable frame at 1239 ms and storage at 3744 ms, with a sub-three-second
stopwatch result; those remain descriptive samples. The following candidate
removed nine unchanged fixed-platform comparison/timing children and four
fixed-Sway children using shell reads, while retaining all volatile contract
publication and mismatch repair. It is included in the later accepted
`v6.23-20260810-080340` broad hardware gate; current logs show fixed-platform
9.10--9.11 seconds and fixed-Sway at 10.99 seconds.

The accepted bounded application-readiness candidate changed only `999-export`.
That final validator previously launched twenty-one avoidable accepted-boot helper
processes: fixed-profile `cmp` calls, repeated `wc`/`grep` checks, one extra
`readlink`, `cut`, and unconditional ready-file/directory setup. Strict shell
utilities were originally used because they made the last trust boundary
simple to audit and diagnose while its independent producer contracts were
still evolving; that correctness-first choice preceded the now-fixed contract.
Strict shell
reads now compare the same newline-terminated producer and persistent files,
reject truncated or trailing data, and preserve all repair, symlink, atomic
marker and fail-closed behavior. The normal fresh-boot path retains only the
necessary `readlink`, marker `chmod`, and atomic `mv`. This runs after the
honest usable menu and targets queued-launch/application readiness only. Its
combined broad gate passed games, media, PortMaster and shutdown. Boot
`25e66c8c` recorded the visible input-ready menu at 1222 ms and storage at
3405 ms, with the stopwatch still below three seconds.

Its first device gate found a separate PortMaster failure: the provider's
generic frontend assumes `/tmp/battery.percent` or the power-supply capacity
attribute is synchronously readable, while the Bird-native power replacement
had not retained the former cache contract. Two AXP717 capacity reads returned
`ETIMEDOUT`, producing an uncaught provider exception and then a launcher
`--` display. The focused repair publishes Bird's already acquired last-valid
capacity before PortMaster starts and makes content return prefer that cache;
direct cold-boot and power-event reads remain authoritative when available.
Provider bytes remain immutable. Two device launches logged the published 51%
cache, no timeout traceback, successful Bird return and the retained 51%
display.

Real workflow use also showed Port software writing nested save/config files; development
catalog fingerprints now ignore those generator-invisible runtime files so
they do not rebuild the launcher or early initramfs.

Build the complete image with a digest-pinned container or immutable toolchain,
fixed partition/filesystem identities, deterministic mkfs seeds/options,
timestamps, owners, modes, ordering and sparse handling. Require two clean
builds in separate output roots and a separate-host reproduction where
feasible, yielding byte-identical output or a formally defined excluded-region
list. Include a verified host restore/reimage procedure; an on-card A/B selector
is not an acceptance requirement.

The first hermetic boundary is now proven without changing the device image.
`build-stock-root-hermetic-system.sh --parity` uses a digest-pinned arm64 Debian
base, a dated immutable package snapshot and byte-pinned SquashFS/Python tools.
It extracts the shipping SYSTEM twice in independent containers, records every
node's type, mode, uid/gid, timestamp, content, link target, hardlink topology
and xattrs, repacks with fixed zstd/block/time options, and requires both output
images to be byte-identical and both effective trees to match the shipping
tree. The full 54,510-node gate passed: shipping digest
`6e2112fc9dc81d5fee944f2534346a8f20674f40e23a0a85bb795218d31eadac`,
deterministic repack digest
`769edbb4522ae031129e5a07712b5529a7ec238735762c2d3d7ddb288e7e37ab`,
and inventory digest
`0714f306f480e40849efa722505d8ae9ddc2921ebf2629130be579629725f86f`.
The repack is 4,583,424 bytes larger, so it is not silently substituted yet.
The bounded physical candidate uses that exact no-content-change repack before
any Bird override is baked into SYSTEM. Deployment stages it under the new
release ID on BIRD-DATA and verifies the manifest-bound size and digest before
selector activation. The active SYSTEM is never overwritten in place. After a
successful activation and verified release rotation, the superseded
release-scoped SYSTEM is removed; the legacy shared muOS SYSTEM is retired only
after the one-time transition commits. Its complete RG34XX-SP behavior and
boot-parity gate remains pending.

The no-content-change physical gate passed in release
`v6.23-20260810-032646`, source
`faca047b626c7cb13bb2414663742514d257c538`, manifest
`a9bfc96764b3e621ef52ec57989ce29ee52715ff8a5bf78525fb333458f7a85d`.

The next mask subtraction passed in release `v6.23-20260810-051204`, source
`bee2f26f6c53798c1e6455d6f2d66c2cd083e58b`, manifest
`b14b7a2552ede731712b0b9dbd1a25ebdc0d46c820a75bedab48cc8a36081a22`.
The broad behavior matrix and sub-three-second stopwatch gate passed. Five
recent logs recorded input-ready 1218--1226 ms and usable-frame 1221--1236 ms;
these remain descriptive parity samples. The image contains the sixteen
accepted masks, with HDMI/Bluetooth-adjacent policy still reversible.

The following independently measurable image subtraction bakes fourteen accepted
fixed service/config files into that SYSTEM and removes their pre-systemd bind
mounts. Two independent builds are byte-identical, the exact combined delta is
sixteen masks plus fourteen files, output digest
`214ae075864fbe848f0fc6c31d4bec68778a111efb2ed1de78366446348d2af4`,
and image size remains 1,211,060,224 bytes. No service policy changes. It passed
the broad physical gate in release `v6.23-20260810-080340`, source
`e039e1dfd84f4196e4c9c7c0ad798cde948ce305`, manifest
`6e59560198455dd68e3124f9aea3bb46bf749a46607d7a57541fd0941b3cc505`.
The stopwatch remained below three seconds; two boots logged input ready at
1219 ms, usable frame at 1225/1232 ms and storage receipt at 3384/3404 ms.

The next bounded post-menu subtraction makes two accepted directories
repair-only and replaces `wc` plus two `grep` namespace readers with strict
shell built-ins. It removes five child processes while preserving missing-state
repair and fail-closed namespace ordering/cardinality checks.
The first development build exposed a sourced-hook descriptor collision: the
new reader closed FD 3, already owned by the upstream init as `SILENT_OUT`, and
therefore prevented final-root preparation after the early menu appeared. No
new persistent boot log survived. Preserving FD 3 with a private FD 9 did not
clear the device failure, so the next correction removes borrowed descriptors
entirely and uses the already proven redirected BusyBox read loop. The host
test still requires FD 3 to remain writable. For this development gate, the
fatal storage boundary also writes directly to p6 and converts a later launcher
exit into a logged three-second forced-poweroff countdown. Only this corrected
build is eligible for the physical gate.

Because the descriptor-free build still hung without reaching its failure
return, the next diagnostic build starts a separate unconditional 30-second
early-initramfs watchdog before storage work. It records countdown plus final
mount/process/kernel evidence directly on p6, syncs and forces poweroff even if
the main init shell is stuck. Temporary storage-stage markers localize the hang.
This watchdog is not a promotion candidate and must be removed after diagnosis.

The watchdog proved the stop occurs earlier than the storage hook: post-flash
failed at 2.19 seconds because it derived the SYSTEM directory from
`dev-current` instead of the recorded immutable production base. The corrected
fast workflow specializes those authorities separately and rejects a dev
release whose post-flash hook does not name its exact base SYSTEM.

The corrected build then passed the broad RG34XX-SP gate. Logs prove that the
selected supervisor was `dev-current`, input became ready at 1220 ms, the
usable frame at 1223 ms and storage at 3467 ms; games, Ports, music, books,
movies, PortMaster, Favorites, suspend and shutdown all completed. The
diagnostic watchdog wrote only its 29- and 28-second ticks before successful
`switch_root` retired the extra initramfs process, which is why no forced
shutdown occurred. That is expected on a healthy boot. The follow-up removed
the unconditional watchdog and eleven temporary storage-stage writes while the
base-SYSTEM correction and five-child post-menu subtraction remained;
the storage-failure-only logged three-second shutdown remains because it adds
no normal-path work and covers the observed failure mode.

The diagnostic-free follow-up also passed the broad hardware gate. Its boot
logged input readiness at 1219 ms, usable-frame readiness at 1225 ms and
storage readiness at 3408 ms. This physically accepts the base-SYSTEM
correction and five-child subtraction without the watchdog or stage writes;
the timings remain descriptive samples rather than a promoted distribution.

## Stage 7 — Fixed-fallback boot-contract subtraction (complete)

The earlier U-Boot A/B and on-card recovery lane is retired by operator choice.
This one-device development workflow returns an unbootable card to the host and
restores or redeploys from verified canonical bytes. It does not spend p1 space
on superseded immutable releases or block userspace, standalone-bootstrap, or
source-kernel experiments on a new bootloader recovery state machine.

The v5.4 fallback kernel, root fallback DTB, fallback selector, automatic
selector mutation, boot-attempt journal, forced retry reboot and supervisor
restart loop are removed together. Manifest verification persists a diagnostic
and stops. Repair or redeploy from the host using verified inputs.

## Stage 8 — Source-kernel parity lane

Parity builds may begin after Stage 0 in a digest-pinned environment but cannot
redefine the active baseline early. Rebuild the behavior-equivalent unmodified
ROCKNIX kernel/modules/DTB, boot the accepted current userspace, retain exact
config/tool/patch provenance, pass the full hardware/application matrix and
compare boot, interaction, power, size and memory. Promote that source-built
baseline before optimizing the kernel.

The first current-userspace candidate is now host-qualified. The initial
28,239,880-byte packaging omitted the shipping kernel's embedded ROCKNIX
initramfs; Bird's external initramfs is only an overlay, so the device rebooted
before storage or persistent logging. No Bird userspace or replacement module
ran. The corrected gate rejects that incomplete composition. Two isolated
digest-pinned builds produced identical 30,926,856-byte Images containing the
exact 7,474,688-byte official embedded initramfs, complete module
archives, joypad modules, configurations, symbol versions and patch records.
The 49,010-byte RG34XX-SP DTB is byte-identical to shipping. Two further
isolated SYSTEM repacks replaced exactly 99 nodes beneath the Linux 7.0.11
module tree while preserving every other accepted userspace node; both SYSTEM
images are byte-identical and retain the accepted 1,211,060,224-byte size.
This closes the host gate only. The source kernel is not the source-built
baseline until the complete physical matrix and metric comparison pass.

The corrected package subsequently reached the early Bird menu while every
launch and system-control action remained pending. A temporary early-initramfs
watchdog captured the exact stop: release verification still hardcoded the
fourteen-input stock manifest, while source parity intentionally adds a unique
fifteenth `source-kernel-parity.tsv` authority record. The parser now verifies
the complete named stock set and permits only that optional authority; unknown,
missing and duplicate inputs remain fatal. The watchdog was removed after this
evidence was acquired.

The corrected handoff then passed on clean `dev-current` source
`741a997955e3463149b340e56e10d905b2d0ec98`. The broad hardware/application
matrix was functional across games, Ports, media, reader, PortMaster, controls,
suspend and shutdown. Two source-kernel boots recorded input/usable readiness
at 1219/1222 ms and 1230/1232 ms, inside the accepted stock range; storage
anchored at 3475/3430 ms. Retained stock evidence contains the same two DRM
property warnings. Functional and boot screening therefore pass.

The condition-gated 30-second-settled, 60-second short-label menu-idle window
then passed structural parity. D-pad activity at 3.7/4.5 seconds was before the
settle boundary. Source versus accepted stock measured 0.285/0.289 percent
aggregate busy, 1462.6/1454.5 context switches per second, 957.6/949.9 total
interrupts per second, 474.3/464.2 arch-timer interrupts per second and an
identical 300.1 ADC interrupts per second. Launcher, supervisor and warm audio
services accumulated zero runtime; powerstate was 0.876 ms/eight slices versus
0.868 ms/eight. Launcher PSS/USS was 1832/1824 KiB versus 1776/1772 KiB; the
warm audio stack was 20,600 KiB versus 20,898 KiB and seatd was identical at
263 KiB. The instantaneous 418-to-421 mA battery readings are context only, not
calibrated energy. This closes Stage 8 dev-current structural screening. Run
the all-local host gate, build the canonical immutable source-kernel release,
and give that exact release its final physical gate before promotion.

## Stage 9 — Fixed-device kernel optimization

Stage 8 is accepted in immutable release `v6.23-20260811-011242`. The broad
device gate passed and the accepted boot logged input/usable at 1233/1235 ms,
storage at 3452 ms and a sub-three-second stopwatch result. Stage 9 may now
change one attributable fixed-device kernel group at a time.

The kernel owns panel initialization and cold brightness. Test standard DRM,
vblank and backlight readiness before adding a clean read-only driver
attribute. A/B direct cold brightness against the wake strike; keep the strike
only for proven off-to-on/resume transitions and restore exact requested
brightness. Prevent blanking, flashing and generic high brightness. Define
firmware-frame adoption experimentally but leave it disabled until Stage 10
provides the producer.

The upper bi-colour LED is split across boot authorities. Linux's accepted DTB
already declares green/power on and red/status off; the observed red-from-power
interval is selected by U-Boot before Linux executes. Do not add a later Linux
write to disguise it or delay the usable menu. Stage 10 must switch the fixed
U-Boot status GPIO from PI11 red to PI12 green and measure power-key acceptance
to green assertion and power-to-usable together, minimizing both without
lengthening either.

Measure live H700 polling and electrical topology. Use IRQ-backed GPIO input
where possible and minimal polling only where necessary while preserving exact
identity, capabilities, SDL GUID, rumble, reconnect and provider behavior.

The first bounded Stage 9 input candidate links the exact pinned
`rocknix-singleadc-joypad` driver into the Image. This removes the early
initramfs `insmod` and duplicate module payload without changing driver source,
DTB, identity or capabilities. Its reproducible host authority is
`source-kernel-builtin-input.tsv`; promotion still requires input-registration,
usable-menu, reconnect, rumble, suspend/resume and complete provider testing on
the RG34XX-SP. Host construction is byte-reproducible across two kernel builds
and two SYSTEM repacks. The kernel Image remains 30,926,856 bytes; omitting the
duplicate early module reduced the gzip-9 external overlay from the accepted
615,201 bytes to 603,518 bytes (11,683 bytes).

That candidate passed its complete RG34XX-SP behavior gate as immutable release
`v6.23-20260811-030650`. The following button-only experiment in immutable
release `v6.23-20260811-034244` stopped the four-axis ADC sampling while leaving
the advertised ABS bitmap intact. It is rejected: physical testing established
that RG34XX-SP has working left and right analog sticks. Future input work must
preserve `ABS_X`, `ABS_Y`, `ABS_RX`, `ABS_RY`, their live sampling, dead zones,
reconnect behavior and provider mappings.
Corrective release `v6.23-20260811-050010` restored that accepted input path.
Release `v6.23-20260811-071550` then stored one
`gpio_get_value_cansleep()` result per button and used it for both error
handling and state reporting instead of reading the same GPIO twice. All four
stick ADC reads remained intact, the broad hardware gate passed, and stopwatch
timing stayed below three seconds. Release `v6.23-20260811-093148` retained every
sample but emitted one combined axes-and-buttons input frame per polling cycle;
its broad hardware gate passed with normal sub-three-second stopwatch timing.
Release `v6.23-20260811-100937` kept that sampling cadence and published only
when Linux's input core accepted a changed button or axis value. Its broad
hardware gate passed with normal sub-three-second stopwatch timing. Release
`v6.23-20260811-220044` then added the fixed H700 PIO non-sleeping GPIO path
for digital buttons and removed the earlier of two input-device open frames.
Its broad physical gate passed, retaining the exact DTB, all four stick samples,
the 10 ms cadence, one input identity, rumble and reconnect.

Stage 9 release `v6.23-20260811-234132` moves all 17 digital controls, including
L3/R3, to GPIO edge interrupts with independent 5 ms debounce. The four analog
stick axes remain ADC-polled every 10 ms. The complete input, rumble, auxiliary
control and broad behavior gate passed, including an Input Test result of
29/29. Latency and energy remain unmeasured and are not inferred from this
functional acceptance.

The previous cold path reused the proven off-to-on resume strike because Linux
backlight takeover had not yet been shown to illuminate the panel reliably
without it. The final Stage 9 panel candidate instead stores the rounded
ten-percent cold-start level (raw 250 of 2499) before clearing Linux's inherited
backlight blank. It does not replay the 50 ms resume strike, wait or restore on
cold boot; the separate suspend/resume path retains that proven strike and exact
saved-level restoration. Returned RG34XX-SP boots reached a visible Bird menu
without a black interval or flash. The diagnostic pair was descriptively about
50--55 ms earlier than the preceding strike boots; this is physical evidence
for removing that cold delay, not a broader latency distribution. Canonical
release `v6.23-20260814-201218` includes this path and passed its separate broad
RG34XX-SP gate, completing the Stage 9 production-acceptance boundary.

Subtract drivers, modules, probes, buses, protocols and subsystems one
attributable group at a time only after complete consumer closure. Neutral
kernel measurement/readiness infrastructure may promote without regression;
performance changes require a measured boot, interaction, power, wakeup,
memory or size benefit.

## Stage 10 — U-Boot performance and inherited frame

Stage 10 is complete. Environment-nowhere,
direct-extlinux, no-heap-clear, fast-init and in-place handoff are physically
accepted, and canonical release `v6.23-20260814-201218` satisfies the clean
full-release prerequisite. The raw-kernel bootstage measurement and paired LZ4
host preparation are complete, and the corrected uninstrumented LZ4 runtime
has passed its broad development-device gate. The remaining large boundaries
are the inherited-frame producer and reuse experiment. The simple-parser,
fixed-read-path and fixed-command-closure successors have passed their
broad hardware gates. Why before: fixed-read-path retained generic U-Boot
commands so its hardware result attributed only storage closure. Why change:
the repeat-identical fixed-command-closure candidate retains the complete
`sysboot`/extlinux/`booti` boot chain and removes 66,056 more combined bytes.
The exact authority, corruption, installer transaction and workflow gates
passed before installation, and the returned device passed the broad functional
screen. Three completed cold boots recorded usable-frame, input-ready and
storage-ready medians of 1185, 1174 and 3427 ms. Those results and the unchanged
stopwatch timing do not establish a speed improvement over fixed-read-path;
they accept the smaller fixed command closure without making a latency claim.
The detailed diagnostic logs remained usable.

The inherited-frame consumer remains guarded but cannot yet be activated by
the accepted producer. Why before: proprietary firmware owned an early
boot-resource splash, making exact frame reuse appear to be an asset/contract
change. Why change direction: the accepted mainline H700 U-Boot is built with
video disabled, its pinned Sunxi video choices exclude the H616/H700
generation, and the current card has no proprietary boot-resource partition.
A producer now means porting the H700 display engine, TCON, fixed RGB panel,
GPIO/PWM sequencing and Linux handoff. Stage 10 defers that high-risk driver
project and retains the verified fallback. The bounded successor instead packs
only the nine fixed wallpaper regions the launcher reads, removing 529,552 raw
bytes without changing framebuffer traffic or the visual contract. Immutable
candidate `v6.23-20260830-201239` is built and installed from clean commit
`56ae92d94243f5759b7dee0a7d2d433701815bf7`; its manifest is
`43beaab6860e9eea76fe534c113e8f47b8fd03ffde9b6f3eb1eded863ee83734`.
The raw/compressed early overlays fell from 2,039,296/604,882 bytes to
1,509,888/588,520 bytes. Its returned broad RG34XX-SP gate passed. Five
usable-frame samples had a 1188 ms median and input-ready had a 1176 ms median,
neither faster than the preceding 1185/1174 ms medians. Two completed storage
samples had a 3359.5 ms midpoint, nominally 67.5 ms below the preceding 3427 ms
median but insufficient to claim a gain. U-Boot is outside Linux
`CLOCK_BOOTTIME`, so its improvements are intentionally invisible to these
logged frame/storage values. The slightly faster stopwatch impression remains
compatible with, but does not prove, a pre-kernel improvement.

The first Stage 10 candidate has passed its complete non-deploying host gate.
The four-pass build produced two byte-identical baselines that each reproduce
the 621,049-byte shipping DDR4 U-Boot at SHA-256
`42c01f4524b45cba7c239cd940fc4e71eed7545901da201f27fed2193b7fdf45`
and two byte-identical constant-green candidates at SHA-256
`080ae5fde3476addb5aa74f03a021aa4fbaa5deccb0964227c0fc91fe657b584`.
The candidate changes exactly one byte at combined-artifact offset 488836 for
the build-config selection from GPIO 267/PI11 red to GPIO 268/PI12 green while
keeping the same assertion point and constant-on policy. The reviewed U-Boot
payload SHA-256 is
`c60605e6a533404d5eb66549e4905152c42ff937de8cc922a1b8b8b7eac3ff56`;
the exact resulting 16 MiB prefix SHA-256 is
`fe363dd09e40ccef994912c01ed1c77d3285485299a40ce7ae7fc74431b5a998`.
Independent artifact, installer and exact-baseline-recovery host audits passed.
The first real write then exposed an unmodeled macOS constraint: the 621,049-byte
logical artifact did not fill its final raw-device sector, so `gdd` returned
`EINVAL`, and Disk Arbitration remounted the card before cleanup could reopen
it. No boot was attempted. The installer now writes a 621,056-byte aligned
sector span whose final seven bytes come unchanged from the verified prefix,
forces a fresh whole-disk unmount before recovery, and models rejection of the
old write in its host gate. The explicit baseline repair preceded the corrected
green install. The returned card passed broad functionality but did not pass
the intended constant-green gate: it still showed the same initial red interval
before green. The first config changes only the full-U-Boot green GPIO and does
not initialize a red-off entry or run the LED framework in SPL. A successor
source gate passes for U-Boot's existing SPL hook with PI12/green on and
PI11/red off in the same status-LED initialization. It remains unpromoted and
undeployed with the green-at-power work deferred. One non-deploying feasibility
build keeps the fixed 40,960-byte SPL region valid with 3,685 trailing zero
bytes; it consumes 392 bytes of former
SPL reserve and grows full U-Boot by 24 bytes. A second isolated build is
byte-identical at combined SHA-256
`ac55433c1b39363b6665d3de0bb949f25ee067a7863ac149fc07b885e14b5c82`
and SPL SHA-256
`c9e0982fb0aaced7ef658bd8c89a822009e9e3b1bb570720ba8ac4e6e125c8a0`.
The repeat builds, exact component/difference authority and separately pinned
aligned 16 MiB prefix now pass. The bounded installer has a distinct
`--install-early-green` action, writes the successor as 1,214 complete sectors,
and restores either the exact prior green prefix or the independently retained
shipping prefix on failure. This is the earliest supported software owner in
the inspectable mainline chain. StockOS and muOS nevertheless establish green
earlier through an unavailable boot-chain implementation. After more than
twelve hours without reproducing it, green-at-power work is deferred unless
another boot task reveals the missing owner.

The launcher can turn the green LED off once the interactive
first-frame contract has been published, using one best-effort write in its
existing post-marker startup work; it is deferred with green-start work.
Why the environment behavior existed before: generic U-Boot supports a
persistent environment so users and board integrations can change boot
settings without rebuilding it. birdOS deliberately owns one immutable boot
policy and the card has no `uboot.env`. The exact Kconfig transform replacing
that always-missing FAT-backed environment with compiled defaults has two
byte-identical builds. The 620,745-byte combined candidate is
`970b5c485b0468e60c894ed39a0fbf786a3633d92e852a1f4005091b40d887e7`;
its deterministic 16 MiB prefix is
`eceb7bcf3f8831b7a7cbb90859ea47bdf67c0cf87650a17977e225c4a43a54f2`.
It is based directly on the physically identified shipping baseline and
contains no LED change.
SPL and control DTB remain exact. MMC, FAT filesystem access, extlinux and the
compiled boot variables remain; only the guaranteed missing `uboot.env`
load/save backend is removed.

The environment subtraction then passed the broad RG34XX-SP functional gate;
the stopwatch remained below three seconds. This accepts the removal of the
unused backend, but does not establish a timing improvement.

Why the next work existed before: upstream U-Boot's generic distro command is
designed to discover bootable partitions and support removable-media and
network targets. birdOS has one fixed card layout and one fixed extlinux path.
The direct-extlinux candidate retains MMC initialization and the shipping
extlinux parser, but executes `mmc dev 0; sysboot mmc 0:1 any ${scriptaddr}
/extlinux/extlinux.conf` directly. Failure stops instead of trying FEL, PXE or
DHCP, matching birdOS's host-repair policy. Two isolated builds are
byte-identical at combined SHA-256
`cd99dd9edaad868e460b256729c2e0f5a20a606a2a33e4015d93c42159da1191`;
the exact resulting 16 MiB prefix SHA-256 is
`f81187878bbe491dabaf1a4f5fda051d4edabbcb476681d1323d73557e3072ff`.
Its installer transaction and no-op host gates pass. The RG34XX-SP then passed
the complete functional matrix at about 2.6 seconds by the user's stopwatch.
Three recent
interactive-frame records were 1189, 1179 and 1176 ms, versus 1189, 1186 and
1185 ms immediately before; that small descriptive shift is not a calibrated
U-Boot timing claim. This physically accepts the direct-extlinux boundary.

Why the previous implementation existed: generic sunxi U-Boot reserves a
64.125 MiB malloc arena and initializes all of it to zero so ordinary
`malloc()` callers encounter clean memory across many boards and use cases. The
accepted config executes that 67,239,936-byte write before MMC and kernel
loading. U-Boot's own Kconfig calls
the operation slow and recommends disabling it for arenas larger than a few
MiB. The accepted intermediate boundary removes only full-U-Boot heap clearing,
retains the same arena size and explicitly preserves SPL's existing policy. Two
isolated builds are byte-identical at 620,745 bytes and SHA-256
`38ace6d738fed727fdd2274b510c3e18105b2c71f7b1d908dece357e31d1365c`;
their exact 16 MiB prefix SHA-256 is
`ea1afbf3186945e562aa0844d7ab6d1b027be9cfafe225a0e4c0745ffc50b305`.
The 579,785-byte FIT is
`991d29c7201afceea7e18e5bc03707c8308306ba2cf67f16a1d48f95c2d14a7b`,
and its 500,936-byte full-U-Boot payload is
`d1ad2598283dac0913c5d49c5d3ccec7b21f9b14226038561c7334afff48fba4`.
The resolved config changes only `CONFIG_SYS_MALLOC_CLEAR_ON_INIT`, while SPL,
TF-A, the control DTB, heap size, environment and boot command remain exact.
The authority is reviewed; independent reconstruction and the bounded
install/no-op/failure-restore host gate pass. Its physical installation
completed the exact full-prefix readback and supplied the required predecessor
for the successful fast-init transaction. The returned broad behavior gate
passed. This physically accepts the removed 67,239,936-byte write as an
intermediate transaction boundary, not as a separately measured timing gain.

The launcher-off handoff is authorized only when creation of the exact
first-frame readiness marker succeeds; a publication failure deliberately
leaves green on. The host installer also passes an explicit exact-baseline
restore gate that repairs an interrupted partial bootloader write without
adding any on-card fallback or recovery state. The independently retained
intermediate boundary removes the full-U-Boot heap clear. Why the removed
generic behavior existed before: U-Boot keeps an autoboot interruption window,
filesystem and boot-target discovery, an explicit MMC-selection command,
network targets and boot-standard support for interactive and variable-media
systems. birdOS has
one fixed FAT partition and no boot-time network or bootflow search. The
reviewed fast-init boundary therefore selects FAT directly, removes the
unneeded `mmc dev` wrapper and UART abort check, sets the boot delay to `-2`,
and builds neither the network stack nor bootstd. The architecture-selected
preboot facility remains with an empty compiled hook. Its exact resolved GCC
config delta is 42 symbols. Two builds reproduce the same 556,977-byte combined
artifact at SHA-256
`4afc68bd2a7fdaacc212683a1a268380c07775d18cf12025285778221e986081`;
the 516,017-byte FIT is
`d827586fefa78cc12dba89b3912f1a428b5218415c62dc8308c24a252a0eaea9`,
the 437,168-byte full-U-Boot payload is
`9d557ccc6efb40b4e4f3daeea648f51ae313d6bec9c342d41abf4b8fdefbeb89`,
and the resulting 16 MiB prefix is
`172ca1a500603ea371a17bee1b6a7632ba17e4991a400f57cee0b2231e75bdeb`.
This is 63,768 bytes (10.27 percent) smaller than the reviewed no-heap-clear
boundary; SPL, TF-A and the control DTB remain byte-identical. The retained
duplicate-build and component authorities passed the combined physical gate:
the no-heap-clear transaction installed and verified first, then the fast-init
installer reread and matched its complete pinned 16 MiB prefix before remount.
Three subsequent boots reached the direct launcher and the returned broad
functional matrix passed. A fresh current raw reread is unavailable because the
host sudo lease expired; the acceptance boundary is the install-time exact
verification plus those post-install boots. Fast-init became the physically
accepted predecessor for the next boundary. The user did not report a new
stopwatch result for this return, so the size reduction and removed work are not
claimed as a hardware timing improvement. Green-at-power work remains deferred unless
another boot task reveals its earlier owner.

Why the previous behavior existed: generic U-Boot relocates the initramfs and
device tree so variable boards, load addresses and payload sizes receive new
safely allocated handoff ranges. Why change it: birdOS has one fixed RG34XX-SP
layout. The accepted extlinux path already loads the exact 603,487-byte
initramfs at `0x4ff00000` and the exact 49,010-byte DTB at `0x4fa00000`; its 12,288-byte
padding and all later fixed buffers are proven non-overlapping. The reviewed,
physically accepted in-place-handoff boundary adds the exact board
environment values `initrd_high=ffffffffffffffff` and
`fdt_high=ffffffffffffffff`, preserving LMB reservation while avoiding the
second moves. The only resolved config delta from accepted fast-init is
`CONFIG_ENV_SOURCE_FILE=""` to `"bird-rg34xx-sp-handoff"`. The transformed
defconfig is
`0254301f87e2222f04c67a34e5351bce16ebaac712bd96cc096f76027d9ded13`;
the 55-byte environment is
`335b569a6f63acab13d20bccb843b5d6d979b7141ede3a5a5a2647b59ec132ce`.
Two isolated builds reproduce the 556,977-byte combined artifact at
`7423ffeda197645b6b774c83fcebcbefef47bd7eaa6f087c71ab339750af4e91`,
516,017-byte FIT at
`c11d9b780c4c78940590ee17965550aa3eca7e7d0d04fdb37b4c9869b2418bf4`,
437,168-byte full U-Boot at
`cff9a9ca1bd7db20a3a136fec655d7120481afa8a837930266a9962ab2dec578`,
47,408-byte resolved config at
`77f2bee66adc542e3475594c4727933607f76c2adf72e6428e0e57cadb6de762`
and exact 16 MiB prefix at
`c168640be0e3b0fc3899853d71aabc0c3b3e65fdf230b19782ff40ff19f001dd`.
The SPL (`0bef5378bc25e4597512fc302f90fa6afe994e3eff09a7a6d16fc3e95b95f26c`),
BL31 (`431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673`)
and control DTB
(`ba3a4f905c893dcc19bd8020990c485576f8911cef97555f04843e3423d4c589`)
are byte-identical to fast-init. The removed 603,487-byte initramfs move plus
61,298-byte padded-DTB move models 664,785 fewer copied bytes; this is not a
hardware timing claim. Its bounded installer completed the exact post-write
authority check, and two returned RG34XX-SP hardware cycles passed the broad
functional matrix. Canonical release `v6.23-20260814-201218`, built from clean
commit `5373c644b9c91ac21a17e145375747a8196a3337` with manifest digest
`904c8da42a6ec84ccf4b291205999c3b0e25900f4bec7bb3f9e0cfefb29164dd`,
then passed the complete returned behavior gate. Its four usable-frame records
are 1174, 1175, 1176 and 1177 ms, a midpoint median reported as about 1176 ms;
input-ready median is 1170 ms. The three completed asynchronous storage records
have a 3514 ms median, with one short boot shutting down before storage became
ready; that three-sample result is noise-scale. The 2.8--2.9-second stopwatch
result likewise establishes no measurable improvement. In-place handoff is the
active physically accepted
U-Boot boundary.

After userspace and kernel stability, split PMIC, SPL/DRAM, TF-A, U-Boot,
storage, decompression and kernel-entry time. Hardcode the board, target and
paths; remove unused menus, discovery, USB/network paths, protocols and probes;
then optimize fixed loading and handoff. Add frame production last and enable
kernel adoption only in the joint experiment. Promote only when no blank,
clear, flash or input delay occurs and total power-to-usable or continuity
improves without higher-priority regression.

Why before: the retained ROCKNIX fake-suspend
provider owns the accepted audio, input, governor, core-parking and LED
transaction; Bird restores the fixed panel, while the `O_DSYNC` rare-edge trace
keeps the blocking input loop free of periodic work. Why change: no suspend
behavior is changed now because canonical boot `96df160e` recorded suspend at
311.471 seconds and resume dispatch at 312.632 seconds but no resume-complete,
timeout, orderly shutdown,
panic, Oops, pstore or reset cause. The next canonical boot completed three
power/lid cycles with wake-edge-to-complete times of 726--768 ms. The
intermittent reset is nonblocking for Stage 10 and remains deferred for focused
provider/PMIC and reset-surviving diagnostics.

Why the previous measurement boundary existed: source inspection treated
generic bootm's `bootm_load_os` mark as the kernel-load boundary. The accepted
device trace proved that `booti` performs `BOOTM_STATE_LOADOS` itself and never
emits that mark. Why change it: the capture contract now requires the actually
emitted `boot_jump_linux` mark. Together with `bootm_start`, it bounds booti
setup/decompression and the remaining handoff without custom timing. The
measurement boundary preserves the
accepted in-place environment and enables bootstage records in the handoff DT
without serial reporting, an interactive command or SPL timing. Its post-frame
capture accepts evidence only when `board_init_f`, `board_init_r`, `main_loop`,
`bootm_start`, `boot_jump_linux` and `start_kernel` each occur once as strictly
increasing marks; missing, duplicate, non-mark and out-of-order records fail
closed. It never enters first-frame work, and `start_kernel` is handoff-start
before U-Boot's final cleanup. Why the first two-pass builder stopped:
`SPL_BOOTSTAGE=n` disabled recording, but raw `CONFIG_BOOTSTAGE` still enlarged
SPL global data and shifted `cyclic_list`, changing the generated SPL. Why
change it: the host-reviewed measurement-only artifact packages the exact
accepted 40,960-byte SPL, retains the A/B-identical different generated SPL as
explicitly unused evidence, and changes only full-U-Boot data in the FIT. The
561,073-byte combined image is
`0b22418db35ee591870ccd652d4aaa3d0a50bd216e600f7b8ca0c4052e2e8e83`;
the reconstructed 16 MiB prefix is
`c1dadb6b43782ac25b8be6ea168cbad7c2e435da49207210213be68701f7f94b`.
Both passes are byte-identical; the 4,096-byte host size increase is not a
timing claim. The artifact remains barred as a production successor. Why change
the former no-write boundary: a separately pinned
`temporary-measurement-only` installer accepts only the exact in-place prefix
and canonical `v6.23-20260814-201218`, requires capture to be armed, and has a
direct exact in-place restore. Its sector-tail, forced-unmount and injected
failure-recovery gates pass. Three returned traces preserved the actual emitted
records. Their median phase times were 602,524 us from reset to `board_init_f`,
304,745 us to `board_init_r`, 76,759 us to `main_loop`, 1,419,998 us from
`main_loop` to `bootm_start`, and 224,968 us from `bootm_start` to
`boot_jump_linux`. Seven coarse stopwatch samples had a 2.78-second median and
all behavior passed. This prioritizes the LZ4 functional gate without making
a calibrated total-boot claim. Why the raw Image existed: it is the
physically accepted simplest handoff and avoids both a U-Boot decompression
stage and its temporary output buffer. Why consider changing it: the fixed
kernel becomes a 17,565,707-byte LZ4 frame, 13,361,149 bytes (43.2024 percent)
smaller than the raw Image, so the device can determine whether fewer payload
bytes to load outweigh decompression. The separate host-ready, full-release-only frame
is at
`a7321d2a79b18e81f114aefd9bb7509ba70d5e56b562a345ea5ca66dbf11262a`.
It is not deployable until paired U-Boot authority constrains
`kernel_comp_size` to `0x10c080b`, keeping the damaged-frame expansion guard
below the fixed DTB buffer. These are host byte counts, not a device timing
claim. Two fresh isolated linked U-Boot passes now reproduce a 556,977-byte
diagnostic pair at
`9f3d96da4126a6654187a3cddb9b0c038b251882aee9938e0b258d0bac94f35b`.
The 437,168-byte full-U-Boot payload is
`35cd4f8d50568f7bdae89fe01ce851b80276c4a44c18138de553872456523f9e`;
its config, SPL and control DTB remain exact accepted bytes. Only four bytes in
the compiled `kernel_comp_size` value change, the FIT difference remains inside
`/images/uboot:data`, and the guard ends 19,378,066 bytes before the DTB. The
derived 16 MiB prefix is
`2e6680950a885cef607a9642c0133a8794d7407c7879ccb0fe9c153b6be45f56`.
This is now reviewed production-successor authority. The bounded installer
accepts only exact in-place U-Boot and retains a direct exact restore action.

Why the two authorities remained separate: the uninstrumented linked proof
isolated the four-byte LZ4 bound, while the accepted bootstage artifact retained
the exact timing path. Why change: independently applying the proven
equal-length delta to both reviewed bootstage passes produces one 561,073-byte
paired measurement image at
`d386f00ee8b0db002f5de3206d4af522a33a0f26960efe0561b29e01dbf2a083`.
The full-U-Boot payload is
`57232f25c04da2fb8bac08f4c5f5be6af6d1da069b32e0bb50baaebff4219fe3`;
the exact-prefix result is
`cf13ad801ffc3a2c1b1e65879f72a683cebe29e476c7dfde7d0c136eeb54d2ee`.
Accepted SPL, config and control DT bytes remain exact and FIT scope remains
U-Boot data only. Focused gates and all 79 workflow cases pass. This
instrumented combination remains historical and nondeployable. Next gate:
install the reviewed uninstrumented pair, construct the clean immutable LZ4
release, and run the broad device functional gate.

Decision after the returned trace: retire the measurement branch rather than
perform another formal instrumented A/B. Why before: bootstage was the smallest
way to determine whether fixed loading or later handoff dominated. Why change:
the 1,419,998 us median load interval already identifies the useful target, and
the external stopwatch is reaction-limited. Remove the capture helper from the
next canonical runtime, restore exact uninstrumented in-place U-Boot, and judge
the uninstrumented LZ4 pair by exact host authority plus the complete RG34XX-SP
functional screen. Do not promote bootstage instrumentation into production.

The first immutable uninstrumented LZ4 gate reached the menu but did not acquire
usable storage, leaving launch and orderly shutdown unavailable. No durable
failure evidence survived, so changing storage ordering would be speculative.
Why before: the retained `storage-failed` branch armed shutdown only after the
launcher exited. Why change: reintroduce the proven 30-second initramfs
watchdog placement before the launcher, but make it safe for permanent use by
disarming only on the verified storage-anchor acknowledgement. A timeout now
captures mounts, partitions, readiness, processes, mount-storage evidence,
early-launcher output and dmesg before a synchronized three-second forced
poweroff. Prefer p6 for the per-boot record and fall back to a bounded top-level
BIRD diagnostic when p6 itself is unavailable. Do not infer an LZ4 timing race
until this evidence names the failing boundary.

The watchdog named strict release verification rather than an LZ4 timing race:
the exact valid LZ4 source-kernel provenance was not in the optional-input
allowlist. The corrected verifier admits only that unique authority in addition
to the stock set. Clean `dev-current` source `f22e2b8` then passed release
verification, reached a usable frame at 1.178 seconds, anchored storage at
3.388 seconds, disarmed the watchdog and passed the broad charged-device
functional gate. A later abrupt cutoff had no Bird shutdown/suspend record and
was confirmed as a depleted test device, not a boot regression.

Why the next generic path existed: sunxi implies U-Boot's distro defaults,
which retain the hush shell, editing, completion, tracing and long help for
interactive multi-command systems. Why change: Bird's uninterruptible boot
policy executes one fixed `sysboot` command, and U-Boot's simple parser still
provides its required variable expansion and extlinux handoff. Two isolated
host-only feasibility links are byte-identical while retaining MMC, FAT,
PXE/extlinux parsing, raw initramfs, LZ4 and `booti`; SPL and the control DTB are
byte-identical, and FIT differences remain confined to `/images/uboot:data`.
The formal sparse-policy builder first stopped because disabling those defaults
also removed boot dependencies that the feasibility command had reselected.
Those retained dependencies are now explicit, and two fresh isolated builds
reproduce the exact feasibility bytes. The combined artifact shrinks from
556,977 to 518,369 bytes, saving 38,608 bytes (6.93 percent); full U-Boot shrinks
8.83 percent. A self-verifying production-successor authority and bounded
LZ4-to-parser installer now pass the full host transaction gate, including
predecessor rejection, sector-tail preservation, complete-prefix readback,
failure rollback and exact LZ4 recovery. This is a host size/load result, not a
hardware latency claim. Returned boot `07d80b9c` passed games, PSP, native
Ports, PortMaster, music, books, video, controls 29/29, networking, one complete
suspend/resume and orderly shutdown. Its detailed logs survived, but no
comparable initial usable-frame timestamp did, so no device speed claim is
made.

Why the previous parser boundary existed: it retained generic filesystem and
partition support so the returned hardware gate isolated only the parser
subtraction. Why change: the fixed RG34XX-SP command reads one extlinux file
through FAT on MBR and never invokes filesystem shell commands, EXT, GPT/EFI,
partition UUID or FAT-write paths. The next sparse policy retains exact MMC,
DOS/MBR, FAT-read, sysboot/PXE, raw-initramfs, LZ4 and `booti` dependencies and
removes only that unreachable surface. Two sealed networkless builds are
byte-identical at 478,033 combined bytes and 358,224 full-U-Boot bytes, saving
40,336 bytes against simple-parser (7.78 and 10.12 percent). SPL and control DTB
are exact; FIT scope remains U-Boot data only. The bounded installer accepts
only the reviewed simple-parser prefix, writes 934 complete sectors, preserves
the reviewed 175-byte sector tail, verifies all 16 MiB, rolls back on failure
and provides explicit exact simple-parser recovery. Focused authority tests,
the destructive-path simulator and all 79 workflow cases pass. This is a
host size result rather than a timing claim. The exact installation and
independent raw-prefix reread matched the reviewed identity. The returned broad
screen passed with Input Tester 29/29, complete suspend/resume and orderly
shutdown. Boot `e8129b34` recorded usable frame at 1,182 ms, input readiness at
1,173 ms and storage at 3,355 ms; the user's stopwatch result was about the same
as before. Detailed logs survived without a usability change. This physically
accepts the fixed MBR/FAT read-path boundary without claiming acceleration.

## Stage 11: fixed RAID6 PQ selection (complete)

Stage 11 was not part of the original numbered roadmap. It was added as an
opportunistic bounded extension after Stage 10 logs exposed a dominant fixed-
device kernel cost.

Why before: ROCKNIX's generic kernel benchmarks every available RAID6 PQ
implementation so one image can select the fastest algorithm on different
hardware. Why change: repeated RG34XX-SP boot logs always select `neonx8`, but
the selection sequence occupies about 510 ms inside Linux before userspace.
The candidate disables only `CONFIG_RAID6_PQ_BENCHMARK`; RAID6 PQ, Btrfs, the
selected NEON implementation, DTB, module archive and joypad module remain.
Two isolated kernel trees and two LZ4 frames are byte-identical. The Image is
`b1d5eba80c2a9b07d4c99057fa9817403bd5de4e8f1dfc4cfcc5064443b6386e`;
the 17,565,344-byte frame is
`2fb550062d3fbd69b433f0aa79d892b8b3a55ee048cf861874b90289a932d77a`.
The currently accepted fixed-command-closure U-Boot is preserved except for
the three ASCII bytes changing its exact bound from `0x10c080b` to
`0x10c06a0`. Its config, SPL and control DTB are byte-identical, and two formal
links reproduce combined SHA-256
`5352c2f635b1f741c8d1fcfb647e9ce2ea570311cbd8b476944d71338654f2f0`.
These were host identities and trace-attributed existing cost before the device
gate. The paired U-Boot successor and immutable release
`v6.23-20260830-233244` are now accepted from clean source
`017a69334936228a52973c9130ddd3e19215174d`, with canonical manifest
`4e56439f170dd15507bc594ae0a3bf6272dd82738bdff85e0c2efd66d67081d6`.
Three successful development boots recorded usable/input/storage medians of
675/664/2,836 ms versus about 1,185/1,174/3,384 ms before the change. The
returned canonical boot recorded 672/660/2,824 ms, passed the broad functional
screen and orderly shutdown, and left no watchdog failure. This establishes an
approximately 510 ms usable/input improvement and 548 ms storage-readiness
improvement for the returned samples without treating stopwatch reaction time
as a calibrated distribution.

## Stage 12 — Fastest-OS program (defined 2026-12-11)

Stage 12 replaces the former remaining-priority backlog. Its goal is the
operator's: the fastest OS, with minimal latency everywhere, then memory, then
battery, with neither of the last two allowed to cost latency. Every number
below names its source. "Unmeasured" means no current-release device sample
exists; estimates are labelled as estimates and are not claims.

The last backlog item that promoted is the fixed Wi-Fi SDIO deferral: release
`v6.23-20260831-011812` from clean source
`557eb377fdc3b881fb8bf6221879875d834eac6c` moved the controller's 200 ms power
sequence from synchronous MMC prescan to its queued rescan and improved launcher
start/input by 142 ms, usable frame by 150 ms and storage readiness by 171 ms
against the preceding Stage 11 boot. It is the starting baseline.

The [card lab](../../docs/CARD_LAB.md) now supports three simultaneous USB SSH
sessions. Three 2 GiB boards passed identity and FAT checks together.
Single bird-bench samples reached usable at Linux +205/+200 ms on two
v6.23-full cards and +201 ms on v6.23-packs1. These are connectivity
checks. Use paired cold boots on the same card and build for comparisons.

### 12.0 Metrics

All latency metrics form one tier. A candidate targeting one of them may promote
only if every other latency metric stays inside its frozen non-inferiority
margin.

| ID | Metric | Start | End |
|---|---|---|---|
| L1 | Power-to-usable | Power key edge (or SoC reset, see 12.1) | `usable_frame_ready` |
| L1a | Pre-kernel | SoC reset | Linux `start_kernel` |
| L1b | Kernel-to-usable | `start_kernel` | `usable_frame_ready` |
| L1c | Storage readiness | `start_kernel` | storage ready (gates early launches) |
| L1d | Application readiness | `start_kernel` | `999-export` publication timestamp, a prerequisite for L3c |
| L2 | Shutdown | Bird accepts the shutdown action | Last emitted kernel record before power-off |
| L2p | Perceived shutdown | Bird accepts the shutdown action | Backlight off |
| L3 | Content launch | evdev timestamp of the launching press | First content frame presented (DRM flip after the provider's first commit) |
| L3c | First launch after boot | as L3, first launch of the boot | as L3 |
| L4 | Return to menu | evdev timestamp of the exit chord | Bird regains responsive input on a correct frame |
| L5 | Navigation | evdev timestamp of a D-pad press | Launcher framebuffer commit barrier for that press |
| M1 | Menu-idle memory | `MemAvailable`, `Slab`, per-process PSS/USS at settled menu idle | |
| M2 | In-content memory | Same, during each provider's representative state | |
| M3 | Kernel footprint | Kernel `Memory:` line and reserved regions | |
| P1 | State energy | Battery-path average power per fixed state (menu idle, paused game, active game, audio, video, suspend) over ten-minute windows | |
| P2 | Wakeups | IRQs/s, context switches/s and per-task runtime from the Stage 5 sampler | |

Report median and spread per metric. L3 and L4 are reported per provider
(RetroArch with at least two cores, PPSSPP, DraStic, OpenBOR, MPV, one native
Port) and separately for cold (first after boot) and warm launches.

### 12.1 USB measurement harness

The harness runs on the Mac over the SSH-over-USB link from the separate USB
development work. Hold device-side work until that tooling is installed.

The host collector now supports a current boot sample, warm reboot loops, and
memory snapshots. Boot timings come from the early launcher log retained in
`/run` and use the kernel boot clock. The `boot-clock` probe observed a
24 MHz counter on two boot IDs on 2026-12-10. The raw counter-minus-boot-clock
offsets were approximately 2.782 s and 2.811 s. The independent reset-origin
check and cold-boot comparison are the next device measurements. See the
[USB commands and sample workflow](../../DEV_WORKFLOW.md#over-usb).

1. **One clock.** All device milestones use `CLOCK_BOOTTIME` and are written to
   `/run` during the run, then pulled over SSH. No card writes happen inside a
   measured interval.
2. **Power origin without a stopwatch.** If the arm64 architected counter starts
   at SoC reset and U-Boot retains its origin, `CNTVCT_EL0` read at
   `usable_frame_ready` gives reset-relative time with no instrumentation in
   U-Boot. First verify on hardware that the counter is not reset before Linux
   (compare against the retired bootstage trace). The power-key hold the PMIC
   requires before releasing reset is not visible to any clock and is measured
   once with 240 fps phone video.
3. **Reconcile the old pre-kernel trace first.** The August bootstage medians
   (603 + 305 + 77 + 1,420 + 225 ms = 2,630 ms from reset to `boot_jump_linux`)
   plus the then 1,180 ms kernel-to-usable exceed the 2.78 s stopwatch median
   for the same boots. Either the bootstage time base or the stopwatch is wrong.
   Relative shares are usable for ranking; absolute pre-kernel numbers are not
   trusted until step 2 agrees with video.
4. **Boot loops.** `bird-bench boot -n N` reboots over SSH, waits for the link,
   and collects milestones. Warm reboots cover everything after SoC reset; a
   small cold-boot block (power key) confirms they match.
5. **Shutdown.** Load netconsole on the USB network gadget for the run. The Mac
   timestamps every kernel record on receipt; the shutdown accept record and the
   last record before power-off are both on the Mac clock. A
   `system-shutdown` hook emits a final record just before the power-off
   syscall.
6. **Launch, return and navigation.** A profile-build input injector clones the
   H700 identity (bus `0019`, vendor `484b`, product `14df`, version `0100`,
   full capability bitmaps) through uinput, or the profile launcher accepts a
   second injection descriptor if the clone cannot be selected. The first
   content frame and launcher commits come from a dev-only ftrace session
   (`sched_process_exec`, DRM vblank/flip events) on the same clock as evdev
   timestamps. Photon latency is checked against video once per class; the
   ftrace end point is the routine instrument.
7. **Memory.** `bird-bench mem` snapshots `/proc/meminfo` and every process's
   `smaps_rollup` at the M1/M2 states, reusing the race-tolerant Stage 5 reads.
8. **Battery.** USB power invalidates battery measurement, so `bird-bench
   energy` arms a run, the cable is unplugged, the device logs fuel-gauge
   voltage/current to `/run` and flushes once after the window, and results are
   pulled after replugging. Fuel-gauge numbers are screening only; promotion
   still needs the battery-path shunt.
9. **Isolation.** The USB gadget, netconsole, ftrace and injector are dev-only
   and are never in the production boot path. Production timing is confirmed on
   the production image with the gadget loaded only after `usable_frame_ready`.

Sample sizes follow the existing policy: 20 for screening, 60 for promotion,
100 events per UI scenario, ABBA ordering. Automation makes those sizes routine
instead of exceptional.

### 12.2 Baselines

| Metric | Value | Source |
|---|---|---|
| L1 | Unmeasured. About 2.6 s by stopwatch on 2026-08-14, before LZ4 kernel, Stage 11 (−510 ms) and Wi-Fi deferral (−150 ms). Estimate now: about 1.9–2.1 s. | ROADMAP Stage 10/11 |
| L1a | Unreconciled (see 12.1 step 3). Raw-Image era shares: reset→`board_init_f` 603 ms, →`board_init_r` 305 ms, →`main_loop` 77 ms, kernel load from FAT 1,420 ms, `booti` setup 225 ms. Kernel payload has since shrunk from 30.9 MB to 17.6 MB (LZ4). | Stage 10 bootstage |
| L1b | 522 ms usable, 518 ms input | Canonical boot, 2026-08-31 |
| L1c | 2,653 ms | Canonical boot, 2026-08-31 |
| L2 | Unmeasured. Dispatch acknowledged in about 140 ms; power-off time unknown. | Stage 5 shutdown gate |
| L3 warm | Unmeasured end to end. Session start→Sway ready 460–470 ms; session→provider dispatch 680–690 ms. | Stage 4/5 gates, August |
| L3c | Unmeasured end to end. One August sample: launch request 7.56 s → session 10.09 s → app contract 12.21 s → Sway 14.04 s → provider 14.29 s (6.7 s before the provider even started). | ACTIVE_PATH MPV checkpoint |
| L4 | Unmeasured from the chord. Provider return→replacement launcher start 344 ms, →usable retained frame 397 ms. | Same checkpoint |
| L5 | Unmeasured. Buttons use 5 ms GPIO edge debounce. | Canonical release |
| M1 | Partial. Device has 2 GB. Launcher PSS 1,776 KiB; seatd about 1,556 KiB RSS; PipeWire/Pulse/WirePlumber 18,682 KiB PSS. | Stage 5 windows |
| M2 | Partial. RetroArch paused 204,267 KiB PSS; MPV video 120,127 KiB PSS. | Stage 5 windows |
| P1 | Unmeasured (no shunt). Menu idle instantaneous fuel-gauge current 437 mA, context only. | Stage 5 |
| P2 | Menu idle 0.289% CPU, 950 IRQ/s (ADC 300/s, arch timer 464/s). RetroArch paused menu 28.6% of four cores. 1080p video 2.28 cores on software decode. MP3 3.4%. | Stage 5 windows |

#### Warm USB screening on 2026-12-11 UTC

Release `v6.23-20261211-043852`, manifest
`3df3c483976d56b1f64a3c51e58ef65bfbbe18db3387c9e4bbd6133ebdde8c65`,
returned 20 distinct warm boots with all four milestones and no failed
systemd units. The times are relative to kernel boot.

| Milestone | Median (ms) | Range (ms) | Interquartile range (ms) |
|---|---:|---:|---:|
| Launcher start | 518.5 | 513–533 | 3.25 |
| Input ready | 519.5 | 514–534 | 3.25 |
| Usable frame | 529 | 519–537 | 7.25 |
| Storage ready | 2,703.5 | 2,658–2,798 | 47.25 |

One menu-idle sample on the same release had 1,837,756 KiB MemAvailable,
41,676 KiB Slab, and 1,320 KiB launcher PSS. Reset-origin timing, the
cold-boot comparison, and the full physical acceptance gate remain pending.

### 12.3 Ranked latency candidates

For the current measured priorities see [12.13](#1213-current-latency-priorities).
The estimates below predate the Tier 1 work.

Ranked by expected gain per unit of work. Gains are estimates from the numbers
above and become claims only after 12.1 measures them.

1. **Measure first (12.1).** No candidate below promotes without its metric.
   L3, L4, L2 and L1 power origin have never been measured end to end.
2. **Fixed-device kernel trim (L1a, L1b, M3).** The kernel is a generic ROCKNIX
   build: 30.9 MB raw, 17.6 MB LZ4. U-Boot read the raw Image at about
   21.8 MB/s, close to the 25 MB/s ceiling of the SD high-speed bus, so payload
   bytes are the lever, not bus tuning. Remove every driver, filesystem and
   subsystem the RG34XX-SP never uses; target 6 MB or less compressed. Estimate:
   −300 to −500 ms of kernel load, fewer initcalls in L1b, several MB of kernel
   RAM back. Same exact-restore U-Boot pairing as Stage 11, since U-Boot
   hardcodes the LZ4 size.
   Status 2026-12-11: first round built in the cloud, see
   `kernel/rocknix/trim/README.md`. Tier 1 (no birdOS feature loss, Wi-Fi as
   modules, no KASLR/relocation) with a pruned, uncompressed embedded
   initramfs is 11.8 MB LZ4 (−5.76 MB, about −264 ms of load, plus no
   boot-time gunzip). With USB host as modules for a configurator pack (USB
   core and MUSB dual-role stay built in for the USB-C gadget) it is 11.36 MB
   (−6.20 MB, about −285 ms). Tier 2 (no USB host or Bluetooth) is 11.2 MB.
   HDMI-off is the release default (`--hdmi` turns it on). The screened
   bootloaders retain the 17,563,981-byte LZ4 bound. See 12.9 for Tier 1
   hardware results and 12.11 for the release gate. The 6 MB target needs
   a second round (BPF, netfilter, IPv6 as modules or out).
3. **First launch after boot (L3c).** The early launch waited for storage
   (2.65 s) and then for session, app contract and Sway setup. Bring storage
   readiness forward (attribute the 2.1 s between usable and storage; skip work
   on clean mounts), and prepare the content session in the background right
   after usable so the first press finds it ready. Estimate: seconds for a fast
   first launch.
4. **Compositor-free RetroArch (L3, L4).** RetroArch can drive KMS/DRM directly.
   Skipping Sway for RetroArch content removes the 460–470 ms session→Sway step
   on launch and Sway teardown on return. Providers that need Wayland keep Sway.
   Estimate: −400 ms or more per RetroArch launch, also less memory.
5. **Menu first, cleanup after (L4).** Start the replacement launcher and
   publish its retained frame as soon as the provider's save-critical teardown
   ends; move scope, Sway and audio cleanup after the frame, as the transition
   policy already allows. Estimate: most of the 344 ms provider-return→launcher
   start.
6. **Kernel-to-usable profile (L1b).** Dev build with `initcall_debug` to
   attribute the 522 ms. Then defer non-display, non-input drivers (audio,
   USB, battery, ADC joystick) to after usable, and try asynchronous probing.
   Estimate: −100 to −250 ms.
7. **Fast shutdown path (L2, L2p).** Backlight off at accept. After the ordered
   config checkpoint and content save, sync and remount writable filesystems
   read-only, then power off directly instead of walking the whole
   `poweroff.target`. Estimate: shutdown in well under 1 s; current value
   unknown.
8. **SPL direct boot / falcon mode (L1a).** SPL loads the kernel, initramfs and
   DTB by raw sector and jumps to Linux, skipping full U-Boot,
   `board_init_f/r` (about 380 ms in the old shares) and FAT/extlinux parsing.
   High effort and high risk, but the largest remaining pre-kernel block after
   the kernel trim. Keep the exact-restore installer. Estimate: −300 to
   −500 ms.
9. **RetroArch start and exit trim (L3, L4).** Minimal config: no config save on
   exit, no achievements, playlists, core-info refresh, shader or overlay
   loading at start; plain ROMs instead of archives where the library allows.
   SRAM and save states stay correct. Estimate: −100 to −300 ms each way.
10. **Session setup trim (L3).** Attribute the 680–690 ms session→provider
    interval (scope creation, audio unmute and volume calls, checks) and remove
    or overlap what is not needed. Estimate: −100 to −300 ms.
11. **Power-key hold time (L1).** The PMIC's power-on key time adds directly
    to boot. Measure it; shortening it trades against accidental power-on in a
    bag, so it is the operator's call.
12. **Kernel compression choice (L1a).** After the trim, re-test LZ4 against
    zstd: fewer bytes against slower decompression. Promote only on L1a.

The U-Boot inherited-frame project stays deferred: it improves visual
continuity, not time to a usable menu.

### 12.4 Ranked memory candidates

Memory work also helps latency on this 2 GB device: more free RAM keeps more
page cache, which speeds repeat game loads.

1. The kernel trim (12.3 item 2) is the first memory candidate.
2. Compositor-free RetroArch (12.3 item 4) removes Sway from those sessions.
3. RetroArch's 204 MB paused PSS: audit rewind, run-ahead, threaded video,
   menu assets and audio buffers; keep any setting that measurably helps L3/L4.
4. Udevd, journald and remaining managers: trim configs and buffers, not
   residency. Warm seatd and the warm audio stack stay, because stopping them
   cost 20 ms and 60–70 ms of launch latency in the Stage 4 gates.

### 12.5 Ranked battery candidates

**USB input above the cap (2026-12-12).** Pausing the charger alone left
the battery in standby at 100% with a 70% limit. On the RG34XX-SP, limiting
input to 100 mA with the menu awake gave six consecutive `Discharging`
samples with USB online. Restoring input returned the battery to standby.
The updated device-local service restored 1.5 A on stop and reapplied
100 mA on restart. [Policy and checks](../../DEV_WORKFLOW.md#screen-off-charging)
are documented in the USB workflow. Verify the physical 70% transition,
screen-off load and unplug/replug separately. No change to early boot.

1. **Transition-boosted governor (P1).** The CPU runs the performance governor.
   Switch to an efficient governor between transitions and pin maximum
   frequency at the instant Bird accepts boot, launch, return or shutdown, so no
   transition waits for ramp-up. Promote only if every L metric is
   non-inferior.
2. **Paused RetroArch menu (P2).** 28.6% of four cores while paused. Throttle
   paused-menu redraw without slowing active menu response.
3. **Hardware video decode (P2).** 1080p H.264 fell back to software at 2.28
   cores. Check whether the kernel exposes the H700 decoder; if so, use it.
4. **ADC polling in menu (P2).** 300 IRQ/s from the 10 ms analog poll while the
   menu never reads analog sticks. Stop or slow it outside content.
5. **Core parking in menu idle.** Only if unparking stays inside L3 margins.
6. **Suspend reliability.** Diagnose the intermittent suspend-to-reboot with
   retained evidence; no guessed fix.

### 12.6 Order of work

1. Install the USB tooling, then build the 12.1 harness and verify the
   power-origin clock.
2. Acquire the 12.2 baselines on the canonical release, 20 samples each, and
   freeze A/A margins.
3. Work 12.3 in rank order, re-ranking whenever a measurement moves an
   estimate. Batch independent candidates per promotion as the policy allows.
4. Then 12.4, then 12.5, each held to every latency margin, and 12.5 also to
   memory.

### 12.7 Launch and return candidates in source (2026-12-11)

The fixed-XOR release was the first hardware baseline for these paths. The
consolidated Tier 1 release repeats provider and return checks below.

- **Compositor-free RetroArch (12.3 item 4).** `run-content.sh` now selects a
  `kms` display path for every RetroArch tuple. Sway is neither started on
  launch nor stopped on return; RetroArch's `glcore` driver falls through its
  Wayland context (no socket) to its built-in KMS/EGL context. Standalone
  providers, Ports, PortMaster and MPV use bird-kiosk. The session log records
  `display_path=` and stage `kms-direct`; RetroArch's `[KMS]` lines appear in
  the appended ROCKNIX application log. Touch
  `/storage/bird-data/Bird/dev/retroarch-sway` to restore Sway for RetroArch
  without a rebuild (ABBA runs). Volume and brightness popups reach RetroArch
  through its network command `SHOW_MSG` (UDP 127.0.0.1:55355, enabled in
  `retroarch.cfg` by the runner), because only the DRM master can draw.
- **Kiosk compositor for everything else.** `bird-kiosk` (source
  `stock-root/bird-kiosk.c`, built by `build-bird-kiosk.sh`, shipped as
  `/flash/bird/bird-kiosk`) is a ~600-line wlroots 0.19 compositor that
  replaces Sway for every non-RetroArch provider: one fullscreen app on DSI-1,
  popups, lazy Xwayland for X11 ports, and a built-in volume/brightness OSD fed
  over the abstract socket `@bird-kiosk-osd`. It runs as the transient unit
  `bird-kiosk.service` (nothing is installed in SYSTEM) and signals readiness
  with `/run/bird/kiosk-ready`. No per-port work: every Port, PortMaster
  title, PPSSPP, DraStic and MPV gets it by default. Touch
  `/storage/bird-data/Bird/dev/compositor-sway` to go back to Sway. If the
  binary is absent, the runner uses Sway. It links against the exact ROCKNIX
  libraries, cross-built from a pinned headers-only sysroot
  (`kiosk/bird-kiosk-sysroot-v1.tar.gz`, reproducible with
  `kiosk/make-sysroot.sh`). It ships only in full releases: its sources are
  full-release-only for the dev workflow, which cannot add release paths.
- **Overlapped session preparation (12.3 item 10).** On the Sway path the
  runner requests Sway, prepares D-Bus/PipeWire/volume while Sway starts, then
  waits for the socket, instead of doing the two in series.
- **First-launch prewarm probe (12.3 item 3).** With
  `/storage/bird-data/Bird/dev/prewarm-retroarch` present, `bird-autostart`
  pages RetroArch and Mesa into cache after the application contract. It is
  built to add no boot or menu latency: it runs in the background, waits 5 s
  for the menu to settle, reads at nice 19 in 1 MiB chunks, and stops at the
  next chunk once a launch is requested or a session exists. Off by default;
  keep it only if L3c improves while boot-to-usable and menu input latency are
  unchanged with it on versus off.

Device checks: a RetroArch game launches, shows video at full panel, takes
input, plays audio, shows the volume popup, saves SRAM on exit-chord return,
and the menu redraws correctly; then the same with the `retroarch-sway` flag.
Then PPSSPP, DraStic, MPV, a native Port, an X11 Port and a PortMaster title on
the kiosk (fullscreen, input, audio, popup, clean return), then the same with
the `compositor-sway` flag. Time L3/L4 ABBA with each flag.

### 12.8 Shutdown, return, navigation and boot-profile work in source (2026-12-11)

Host-tested only. Each item names its instrument; none is a timing claim
until that instrument has run on the device.

- **Fast shutdown (12.3 item 7, L2/L2p).** The menu's power-off and reboot
  turn the backlight off first (`bl_power` 4, saved level untouched), run the
  config checkpoint (`bird-save-config.sh`) in the supervisor, then ask for a
  single-force `systemctl --force poweroff|reboot`: no per-unit stops, but
  systemd-shutdown still kills, syncs, unmounts or remounts read-only and
  detaches the storage loop. A refused request relights the panel and
  resumes the launcher. `/storage/bird-data/Bird/dev/ordered-shutdown`
  restores the whole `poweroff.target` walk. Instrument:
  `bird-bench.py shutdown [--mode fast|ordered] [--action reboot|poweroff]`,
  request line over USB SSH to the last ICMP reply from the device kernel on
  the USB link, both on the Mac clock (`supervisor.sh --request-poweroff`
  runs only the request).
- **Return at full speed (12.3 item 5 and 12.5 item 1, L4).** The exit
  helper switches to the performance governor once a session is on record,
  `retroarch_direct` no longer restores the game's governor on exit, and the
  supervisor boosts around every launch and return, then restores
  `system.cpugovernor` in the background after the replacement launcher's
  first interactive frame. Previously the game's governor (ondemand by
  default) covered the save, cleanup and launcher start and then leaked into
  the menu. Instrument: `bird-return-latency.py` (chord evdev timestamp, or
  `--auto-exit` running the same helper, to the new first-frame marker, with
  the helper, provider, cleanup and supervisor steps).
- **Kernel-to-usable profile (12.3 item 6, L1b).** `bird-initcall-profile.py
  run` boots once with `initcall_debug log_buf_len=4M` (the device writes the
  selector and restores its exact bytes), then writes `report.md`: initcalls
  and probes ranked, by subsystem, silent gaps, and what the first frame does
  not need. Tier 1 omits initcall labels from kallsyms. Supply
  `--kernel-build kernel/work/rocknix-source-trim1-zstd-a/build` for
  `113827` or the matching build directory for another release. The profiler
  checks the selected KERNEL, decoded Image and System.map before touching
  the selector. Without the map the timing report still works without levels.
- **Navigation (L5).** `bird-nav-latency.py`: evdev timestamp of a D-pad tap
  to the first and last changed pixel in the scanned-out framebuffer. Not
  seen by it: the 5 ms trailing debounce before the timestamp and the
  0–16.7 ms panel scan after the pixels.
- **Leading-edge debounce (L5, L4, L3).** `LEADING_EDGE_BUTTONS=1` in
  `build-source-reference.sh` reports a button's first edge from the IRQ
  instead of after the 5 ms timer (bounce still ignored, settled level still
  re-read). Off until a device A/B shows the gain and no phantom presses.
- **Falcon mode (12.3 item 8).** `bird-bench.py boot` derives
  `falcon_skippable` (U-Boot proper start-up plus extlinux/FAT) from the
  fast U-Boot's ticks. Go only if its median is about 150 ms or more; see
  `kernel/uboot-fast/README.md`.
- **Boot initcall follow-ups.** Tier 1 trim now makes the jitter entropy
  RNG and DRBG modules (`jent_mod_init`, 69 ms). `FIXED_DW_UART=1` skips the
  8250 autoconfig FIFO probe (`mdelay(20)` on each of ttyS0/ttyS1, about
  40 ms; the device reports both ports as 16550A, which the fix keeps).
  Tier 1 also preallocates 2 loop devices instead of 8 (the boot uses
  loop0 and loop1). The consolidated release boots this combination. See
  `kernel/rocknix/trim/README.md` for the reproducible kernel and SYSTEM inputs.

### 12.9 Consolidated Tier 1 on-device screening (2026-12-11)

The previous immutable release, `v6.23-20261211-175710`, shipped the generic
source-built kernel and the fixed-XOR U-Boot pair. The device-written release
`v6.23-stage12-tier1` (clean `b598e89`, manifest `d6e95eb3…`) ships the
Tier 1 kernel and its matching modules, with the same fixed-XOR U-Boot for
this comparison. Two kernel builds and two SYSTEM repacks matched. The Linux
FAT writer applied the release and the on-device short-name check passed.

Each series used 20 warm reboots with a 5-second minimum settle interval. All
boot samples had distinct boot IDs, complete milestones and no failed units.
These are milliseconds from kernel start. Parentheses give the minimum and
maximum.

| Milestone | Previous | Tier 1 | Median change |
|---|---:|---:|---:|
| Launcher start | 505 (497–514) | 257 (253–261) | −248 |
| Input ready | 506 (498–515) | 258 (254–262) | −248 |
| Usable menu | 514.5 (505–528) | 266 (256–278) | −248.5 |
| Storage ready | 2209.5 (2155–2327) | 1953.5 (1897–2092) | −256 |

The LZ4 kernel is 11,336,758 bytes, down from 17,563,981. Both UARTs reported
16550A. Wi-Fi and Bluetooth used the release's modules and USB SSH worked.
One menu-idle snapshot per build recorded `Slab` at 43,212 → 32,916 KiB and
`MemAvailable` at 1,843,148 → 1,835,444 KiB. Repeat at matched idle ages
before drawing a conclusion about steady-state memory.

One Tier 1 reboot per shutdown mode measured 1,109.5 ms ordered and 988.7 ms
fast from acknowledgement to the last USB ICMP reply. One independent warm
reset measured 3,363.5 ms from the Mac-observed reset to Linux time zero.
The ARM counter reported 2,334.8 ms for that boot, a difference of 1,028.6 ms.
Keep the two time bases separate pending additional reset and cold-boot
measurements.

Injected evdev presses exercised Atari 2600 and GBA RetroArch, PPSSPP,
DraStic, MPV, a native PortMaster game and an X11 Port. RetroArch used the
panel's 720×480 KMS framebuffers, and `retroarch-sway` independently selected
Sway. PPSSPP, DraStic and MPV launched and returned under both bird-kiosk
and `compositor-sway`. Arx started Xwayland under bird-kiosk. The launch
screening recorded dispatch and return milestones. L3 first-frame timings,
save and audio checks, and the full physical acceptance gate remain open.
RetroArch prewarm was off.

A separate test library on BIRD-DATA converted an `sfc` folder to `SNES`,
reused both cached folders with no changes and listed just the GBA folder
after one file was added. The public configurator now sizes options from the
Tier 1 SYSTEM. A browser download assembled 11 verified packs with HDMI,
Bluetooth and PortMaster, including its Wi-Fi dependency. The device mounted
the Atari 2600 pack on `/dev/loop2` in a single 5.29 ms probe and the core
matched the installed file. Fresh-card base image and runtime pack
integration remain open.

Fast U-Boot was screened after the Tier 1 device tests. Two local builds
matched (`dd6732a1…`) and kept the fixed-XOR SPL, BL31 and control DTB.
The device verified the raw write but produced no new boot ID or USB gadget
within 120 seconds. Restoring the original 1 MiB bootloader through the Mac
card reader recovered `v6.23-stage12-tier1`. The handheld read back the same
SHA-256 as the saved copy, passed the BIRD short-name check and reached all
three readiness markers with zero failed systemd units. In one recovery boot,
the menu was usable at 268 ms and storage was ready at 1,910 ms from kernel
start. The DRAM-cache variant built twice and remains untested on hardware.
See the [recovery instructions](../../kernel/uboot-fast/README.md#recovery).

The follow-up changed only the accepted fixed-XOR bootloader's kernel load
address so the copy from the decompression buffer lands at Linux's existing
entry address. The candidate skipped one 21,954,560-byte copy and kept USB
SSH and all readiness markers across five warm boots of the same Tier 1
release. The matched control and candidate medians for the pre-Linux counter
offset were 2,293 and 2,162 ms. Kernel-to-usable medians were 266 and 262 ms,
and storage-ready medians were 1,965 and 1,949 ms from kernel start. The
candidate remains installed for testing. The cause of the earlier combined
build's failure and formal release acceptance remain open. See the
[one-copy candidate](../../kernel/uboot-fast/README.md#one-copy-candidate).

One full power-off and physical power-on per image on the same Tier 1 release
returned USB SSH with a distinct boot ID each time. The pre-Linux counter
offset was 2,321.5 ms on fixed-XOR and 2,221.9 ms on the one-copy build, a
99.6 ms difference. Linux-to-usable was 268 and 261 ms, respectively, and
Linux-to-storage-ready was 1,973 and 2,024 ms. The Power-button hold was
outside the measured interval. The one-copy bootloader remains installed.
The DRAM-cache build stayed on the host during this comparison.

The next test rebuilt SPL for the DRAM cache and kept the verified
one-copy FIT byte-for-byte. USB SSH returned after one full power-off and
power-on with each cache state. The pre-Linux counter offset was 2,122.9 ms
with an empty record and 2,131.7 ms with a populated record. Linux-to-usable
was 265 and 263 ms, respectively. Both boots detected 2,048 MiB and Linux
reported 2,038,716 kB of `MemTotal`. A 32 MiB memory test completed with the
record populated. Across four alternating warm boots per state, the pre-Linux
counter median fell from 2,182.9 to 2,116.5 ms. Counter-to-usable fell from
2,443.9 to 2,390.1 ms, while Linux-to-usable rose from 259.5 to 275.0 ms.
USB SSH returned in all eight warm boots. The populated cache remains on the
test unit. The single cold pair leaves cold latency and release promotion
open.

### 12.10 Application readiness and fixed hardware (2026-12-11)

ROCKNIX recompiles its hardware database into volatile storage on each
boot so local rule changes are always picked up. The Stage 12 candidate
reuses the compiled result for identical inputs (see [active path](../../ACTIVE_PATH.md)).
The boot report now times the actual application contract separately from
the menu and storage. It also surfaces individual autostart failures.
The control reported a healthy systemd unit despite failures in setup
and audio. Fixed setup now tolerates optional arguments and releases its
lock correctly. Boot audio restores the saved volume and mute state without
rewriting settings. The selected DTB determines whether HDMI routing code
is included.

USB reboot screening on the RG34XX-SP, kernel 7.0.11, installed
`v6.23-stage12-tier1`, manifest
`d6e95eb33c840fd4adc89812b3b28e7f17317534385691babb55c115b905b4ff`.
Temporary service overrides exercised the helpers, leaving the immutable
release unchanged. Each row uses distinct boots with a 13 s settle.
Medians in ms from kernel start, except hwdb which is service duration.
Application timestamps have 10 ms resolution.

| Scenario | n | Input | Usable | Storage | hwdb | Application (range) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Installed control | 10 | 258 | 264.5 | 1956 | 2417 | 9570 (9460–9770) |
| Warm hwdb alone | 5 | 260 | 265 | 1977 | 509 | 7860 (7750–7970) |
| Warm + setup and audio, runtime routing | 10 | 258.5 | 262 | 1962.5 | 540 | 7690 (7480–7960) |
| Warm + setup and audio, panel build | 5 | 257 | 265 | 1958 | 531 | 7700 (7470–7800) |

The initial miss, damaged cache and fresh panel fill reached application
readiness at 9670, 9510 and 9310 ms respectively. All 33 boots produced
the same 12,532,117-byte database and both expected tablet properties.
The cached blob occupied 2,246,296 bytes. The panel runs retained 80%
volume, mute, speaker and monitor, switch-on-connect and unchanged settings
bytes and mtime. No autostart step failed in those runs. Removed the test
overrides and cache and rebooted to the installed control.

This measures the prerequisite for early queued launches. First game
frame, return, shutdown, HDMI hardware and the canonical mount-time wiring
still need a separate physical gate. The new manifest path requires a
canonical release. No promotion or change in boot authority.

**SD boot slot.** Five distinct USB reboot samples on the installed
control after cleanup (same card) gave median controller initialization
at 208.510 ms, SDXC registration at 250.470 ms and partition listing
at 255.499 ms. The median paired interval was 47.309 ms (45.753–49.579).
The usable frame was at 262 ms, storage at 1935 ms and application
readiness at 9570 ms, all medians. `bird-bench.py` reads these SD
milestones from existing kernel messages after boot. The interval includes
required initialization and overlaps other kernel work.

The [host candidate](../../kernel/rocknix/trim/README.md#sd-only-boot-slot-experiment)
restricts TF1 to SD memory. Measure controller to partitions, usable,
storage and application times on both display trees and multiple cards
before admitting new DTB hashes. Keep live card initialization and verify
card replacement, second-slot access and Wi-Fi. No SD saving claimed.

### 12.11 RetroArch, incremental indexing and release verification (2026-12-11)

**Launch and return.** Tier 1 already shipped bird-kiosk and the direct
RetroArch runner from `6f3d7a7`. That runner keeps the result of ROCKNIX's
expensive `setsettings.sh` for subsequent games. It keyed on every byte
of system.cfg and shared one retroarch.cfg digest across all cores.
Volume changes therefore invalidated the cache and a refresh of one core
could incorrectly validate another.

- `8778f8f` keeps one entry per fixed platform and core, ignoring only the
  ordinary numeric audio.volume and display.brightness lines. The entry
  records the post-setup RetroArch config, including Gambatte and MAME
  side files where applicable. The digest is published last. Per-game
  overrides and special wrapper cases still use runemu.sh.
- `216325a` checks the four KMS settings in one read, reuses the parent
  scope's exported profile on hits and writes the fixed policy0 governor.
  It reaps the three-second governor change before boosting for return.
- A host fixture with the Tier 1 runner and ROCKNIX configs found two
  unnecessary recomputations after changing volume and one stale SNES hit
  after updating the shared config. All three decisions were corrected.
  A warm fixture with stub provider and governor counted 10 external
  commands for KMS and cached settings before and 3 after. The first
  launch per tuple still runs setsettings.sh. No device time inferred.
- The return probe now captures the session token and exact log while
  the runner is alive. Timed exits require that token under the session
  lock. Incomplete menu samples fail the run.

**Card library.** `180762e` skips path construction, sorting and encoding
when folder state and the catalogue agree. On a Mac fixture of 6,000
GBA files across 60 subfolders, the nine warm in-process scans went from
110.65 ms median (108.49–117.44) to 1.36 ms (1.29–1.70). Both reused
61 folders, listed zero and produced byte-identical catalogues. This
measures background indexing only. See [library recovery](../../docs/LIBRARY_INDEX.md).

**Release gate.** The previous installer required the fixed-XOR prefix
even on the 12.9 unit with a populated DRAM record. `2cbfcf6` verifies
the pinned Tier 1 kernel and permits the exact screened one-copy build
with the cache-enabled SPL. Both the empty and populated 1 MiB captures
passed when substituted into the known 16 MiB reference prefix. Two
clean panel builds at that commit had identical manifest SHA-256
`0b13df792bb806e342babb3bd71d3dc4c1a949e5dbd53cee5e0713cdf467fe47`.
Early and final launcher bytes matched Tier 1.

**Physical gate open.** USB SSH timed out and the Mac lost its DHCP
address during this session. No release, SD candidate or raw bootloader
was written. Recheck the installed prefix and release, repeat 12.7 on the
installed runner and a temporary bind, including volume changes, core
switches, a quick exit and the three-second boundary. Compare cold and
warm launches separately. Repeat the index test on a disposable card
tree. Keep prewarm off. Use the [Tier 1 release workflow](../../DEV_WORKFLOW.md#writing-the-card-from-the-device-no-card-mode-no-sudo)
and repeat the physical gate before promotion.

### 12.12 PortMaster recovery · 2026-12-11

Shipped `db2c33e` as Tier 1 `v6.23-20261212-010451`. On boot `4f31f6b3`
an SDIO firmware timeout left the Wi-Fi driver unbound. PortMaster waited
11.73 s for networking, returned to Tools before opening and left cleanup
retrying indefinitely. A direct launch now retries that function once.
If unavailable, verified teardown allows offline use. No new boot probe.
The [USB report](../../DEV_WORKFLOW.md) distinguishes startup failures and exits.

- Online recovery worked with a deliberately unbound radio and again
  after a real firmware timeout on boot `0f9e8faa`. Button to provider
  handoff took 4.25 s warm and 6.17 s cold. Forced offline startup passed
  on a temporary bind. IWD exited cleanly with its two-second drop-in.
- Select+Start to interactive menu measured 652 and 695 ms with the
  return probe. A separate exit took 4.58 s. Python outlived SIGTERM
  until the save grace period expired. Investigate that delay while
  preserving the grace period for games and active installs.
- Five post-install boots passed. Four warm reboots had a 267 ms median
  usable menu and 7.66 s application readiness. The bootloader was unchanged.
- [Fresh-card packs](../../configurator/README.md#portmaster-on-fresh-cards)
  now install the pinned July provider in a host fixture. Next, verify on
  a fresh card with pack activation. The wider 12.7 physical gate remains open.

### 12.13 Current latency priorities

**Optimize the wait that remains after the user starts navigating.** The
menu is interactive before storage. The six profile writers run alongside
D-Bus on configured cards. A queued launch requires the validated profiles.
Measure real audio readiness separately.

**Handoff to systemd.** ROCKNIX uses Bash for `/bin/sh`, including the
module and firmware setup script. `c9c5c95` runs the unchanged script with
the same SYSTEM BusyBox used by its utilities. `8a239ee` splits the
handoff using existing log messages. Base `140518`, 20 warm USB boots
per build, 13 s settle, medians in ms.

| Interval | Bash `0852d186` | BusyBox `278a56af` |
| --- | ---: | ---: |
| Linux to usable / storage | 204.5 / 908 | 205 / 905 |
| Last init step to systemd banner | 578.8 | 520.3 |
| Hardware database service duration | 593.9 | 674.7 |
| Storage ready to application ready | 3163 | 3107 |
| Linux to application / volume applied | 4070 / 4715 | 4020 / 4665 |

The handoff saved 58.5 ms (95% bootstrap interval 54.2–64.2 ms).
Five additional Bash boots localized most of it before base module setup
(218.2 → 161.0 ms). Overlay paths and targets matched on these five and
all 20 BusyBox boots. Later services overlap. Storage to application saved
56 ms (12–80.5 ms), while the Linux to application interval still includes
zero saving (0–80 ms). No clear menu or audio change. Investigate the
longer hardware database step before changing any service ordering.

**Dispatch from PID 1.** The early hook used a subshell to protect PID 1
from its variables and exit. `d71cfc6` scopes the hook to an ash function
and returns from the sourced path. The standalone start still exits.
The watchdog starts before the launcher. Both builds passed the packaged
QEMU checks. A separate guest with the native mount helper missing passed
the BusyBox fallback. The release overlay grew 138 compressed bytes.

20 warm USB boots per build on `140518`, 13 s settle, medians in ms.
Only the early overlay changed. `73b49d5` pairs /init and launcher times
per boot, using the existing logs. All 40 /init times matched dmesg.

| Interval | Subshell `c80c0bf8` | Function `aa33361e` |
| --- | ---: | ---: |
| /init to launcher start | 5.33 | 4.72 |
| /init to input ready | 6.00 | 5.64 |
| /init to usable | 7.89 | 7.61 |
| /init to first boot step | 15.63 | 14.73 |
| Linux to /init | 196.30 | 197.61 |
| Linux to usable | 204.5 | 205.5 |
| Linux to storage | 939 | 945.5 |
| Linux to application | 4090 | 4100 |

The 95% bootstrap interval for the dispatch saving was 0.30–0.87 ms.
Linux to usable was inconclusive (change −1.5 to +3.5 ms). All 40
retained the same menu pixels below the header, adopted the original
launcher, disarmed the watchdog and had no failed units or autostart steps.

**Recovery and storage.** Five instrumented boots put 34.6 ms in the
synchronous Volume Down check. `eda353d` publishes the sample before
evdev close. `3ffb342` overlaps data mount and image lookup with release
verification. Both must finish successfully before binding. Same base
and protocol as above, 20 warm USB boots per build, medians in ms.

| Interval | Serial `aa33361e` | Early sample `e4b677e6` | Parallel mount `0852d186` |
| --- | ---: | ---: | ---: |
| Recovery | 37.4 | 3.2 | 3.2 |
| Recovery start to FAT check, including TF1 wait | 47.3 | 42.4 | 44.4 |
| Release loader | 256.3 | 256.3 | 226.2 |
| Linux to usable | 205.5 | 205 | 204.5 |
| Linux to storage | 945.5 | 933 | 908 |
| Linux to application | 4100 | 4095 | 4070 |

Most of the recovery saving moved into TF1 wait. Parallel reads raised
hash time from 120.6 to 163.4 ms, leaving 0.2 ms at the join. The loader
saved 30.1 ms overall (95% bootstrap interval 28.6–31.5 ms). Neither
change established a menu or application win. Held recovery keys, cold
starts and game launches still need physical checks.

**Early init.** The upstream resolver filters network boot settings and
the font picker handles multiple displays. `29f2ebd` filters in the shell
and skips the geometry pipeline only for the fixed 720×480 buffer.
On base `140518`, 20 warm USB boots per build (`cdfc92d8` → `3ec3199e`),
median /init to the first boot step fell 17.8 → 15.3 ms and console font
setup 4.5 → 1.5 ms. The menu runs concurrently and remained at 206 ms.
Storage moved 947 → 943 ms with no clear end-to-end gain.

**GPU clock lock.** The 600 MHz cap could retune a clock gated by
Panfrost runtime suspend. The kernel waited up to 70 ms for lock and
warned in `ccu_helper_wait_for_lock`. `610d194` holds the GPU awake for
the write and restores automatic power management on exit. Five traced
boots per build showed 80 → 20 ms median for the GPU step, with warnings
on 5/5 → 0/5. The 648 MHz user option has host coverage only.

With tracing off, 20 warm boots per build (`3ec3199e` → `c80c0bf8`)
confirmed 20/20 → 0/20 warnings. Every updated boot retained 600 MHz,
returned to runtime suspend and had an untainted kernel. Median usable
menu 206 → 204.5 ms, storage 942.5 → 939 ms, application ready 4090 ms
on both. No measurable end-to-end change. Verify with a cold start and
an actual game before promotion.

**Launcher handoff.** The separate panel pre-start once set brightness.
It now only observes it. `b9b6e37` does that read in the stock supervisor
and preserves custom units. Same `140518` base, 20 warm USB boots each
(`9ffffacf` → `cdfc92d8`), 13 s settle. Median service start to adoption
fell from 247 to 172 ms (95% bootstrap saving 17–100 ms), Linux start to
adoption from 3965 to 3860 ms. All 40 adopted the original input-ready
launcher with brightness unchanged. No clear change in first usable frame
(205 → 206 ms) or application readiness (4100 → 4125 ms). The separate
`Bird/dev/serial-panel` path also booted and adopted the launcher.

Five additional early Reload requests per build each dispatched once.
Median service start to dispatch fell from 210 to 139 ms, and to the
replacement interactive frame from 270 to 213 ms. From Linux start that
frame moved only 3925 → 3915 ms. Game output still needs a separate test.

**Named audio output, 2026-12-12.** The old coordinator waited for the
volume write because accepting Pulse connections can precede route setup.
Three traces showed successful writes to `auto_null` 305–414 ms before
the speaker appeared. Skipping Bluetooth monitors did not reliably help.
`815fe9f` keeps the connection and routing steps, then sets saved volume
on a named output alongside profile validation. Three new traces showed
the speaker receiving the write 105–185 ms after its node appeared.

Same `140518` base and 13 s settle, 20 distinct warm boots per build.
Only bird-volume.sh changed in the runtime. Medians in ms from Linux.

| Milestone | Previous `4ae4dff2` | Named output `9ffffacf` |
| --- | ---: | ---: |
| Usable menu | 204 | 205 |
| Storage ready | 940 | 943 |
| Application ready | 4250 | 4110 |
| Saved volume applied to named output | unmeasured | 4690 |

Application readiness improved 140 ms (95% bootstrap interval 50–215 ms).
All 20 new boots had the speaker selected, 20% volume, mute, one switch
module, unchanged settings, matching menu pixels below the header and
no service or autostart failures. The volume write followed the application
marker by 420–830 ms. Early restore joins it, asynchronously for KMS.
The join was tested on the handheld with simulated mixer and Pulse calls.
Measure queued KMS and compositor launches through first video and audible
output next. Check headphones and the audio keys during that interval.

**Kernel randomness and audio.** Boot profiling found D-Bus and audio
clients in `try_to_generate_entropy`. Track `init_crng_ready` alongside
speaker availability and application readiness. Leave the kernel's
normal initialization in place. A background one-byte read of
`/dev/random` near the end of storage setup brought D-Bus readiness
forward by 231 ms, but audio retries rose from 10 to 18 boots out of 20.
Median application readiness went from 4250 to 4210 ms (95% bootstrap
interval for the change −190 to +40 ms). Same base and warm USB protocol
as below, `4ae4dff2` vs `b46764e3`. The read was removed. The known Wi-Fi
timeout (§12.12) occurred once during the trial and again on restoration.
All three subsequent boots had wlan0 and the benchmark matched the kernel
timestamps.

**Pulse connection on configured boots.** The original coordinator
started Pulse setup after rumble so the volume read followed any
suspend-policy repair of system.cfg. With prepared profiles and the early
codec unit, `1b396d6` connects and loads the switch module during those
settings. It joins before routing and reading volume. Missing preparation,
first setup and failed connections keep the original path.

Same `140518` base, 20 warm USB boots each with a 13 s settle, all boot
IDs distinct. Only bird-autostart and bird-volume.sh changed in the
payload. Medians in ms, measured from Linux unless marked.

| Milestone or interval | Serial `f9e02b8e` | Overlap `4ae4dff2` |
| --- | ---: | ---: |
| Usable menu | 206 | 204 |
| Storage ready | 944 | 940 |
| D-Bus ready | 3636.6 | 3617.8 |
| Autostart service duration | 715.4 | 603.1 |
| Application ready | 4365 | 4250 |
| Estimated wait after 2 s navigating | 2159 | 2045 |
| ARM counter to application | 6345.9 | 6205.9 |

Application readiness improved by 115 ms (95% bootstrap interval
40–200 ms). Earlier menu and storage differences precede this change.
All frames below the header matched, the watchdog disarmed, and no
units or autostart steps failed. All 20 overlap boots retained 20% volume,
mute, one switch module and unchanged settings bytes and mtime. Ten
logged a missing sink once and recovered. Check audible output, jack
transitions and actual first-game video separately.

The serial fallback retains the bounded 50 ms initial retry. An extra
immediate attempt did not establish a gain or prove speaker readiness.

**Recovery chord during the FAT check, 2026-12-12.** The original hook
sampled L2+R2 after mounting TF1 so it could honor a card-mode request
first. In 18 menu-idle samples on hardware the median gamepad open and
query each took under 0.05 ms, but close took 13.2 ms. On validated TF1,
`5c90053` samples during fsck. Only a confirmed negative skips the hook,
and only without a request. Hold both buttons from before power-on.
The hook reconfirms a held chord after mount. The physical rescue gesture
remains untested. The same-ID release overlay grew 70 compressed bytes.

20 warm USB boots per dev manifest on base `140518`, 13 s settle.
Only the early overlay and verification records changed. Medians in ms.

| Milestone or interval | Serial `eeb2eda9` | Overlap `f9e02b8e` |
| --- | ---: | ---: |
| Linux to /init | 195.96 | 198.17 |
| Linux to usable menu | 203.5 | 206 |
| ARM counter to usable menu | 2175.4 | 2180.4 |
| Disk selection and check | 217.77 | 217.80 |
| Post-mount card-mode check | 22.57 | 0.16 |
| Linux to storage | 960.5 | 944 |
| Linux to application | 4350 | 4365 |
| Estimated wait after 2 s navigating | 2146.5 | 2159 |

Storage improved 16.5 ms (95% bootstrap interval 9.5–20 ms). Most of
the later menu timing was already present at /init. Recheck this spread
before promotion. Application change was inconclusive (−50 to +55 ms).
All 40 frames matched, storage was acknowledged and no services or
autostart steps failed. All 20 overlap boots had wlan0. Bluetooth firmware
completion appeared in 9/20 traces with Bluetooth disabled. This is
development screening only.

**Terminal registration and launcher, device screening.** ROCKNIX preallocated
16 legacy PTY pairs and four 8250 ports. The pinned kernel's instrumented
`pty_init` and `serial8250_init` took 3.36 and 1.72 ms including work we
still need. The live device used ttyS0 and ttyS1 with slots 2 and 3
unpopulated. The selector now skips legacy pairs and starts two UARTs.
Both QEMU packages retained tty0, tty1 and tty9 and opened a Unix98
terminal through ptmx. Only extlinux.conf changed on the card image.
Three runs per selector in single-core Cortex-A53 QEMU with Linux
`initcall_debug` and QEMU `-icount shift=0`
gave 1,462 → 44 virtual µs for `pty_init` and 1,064 → 497 for
`serial8250_init`. The separate `chr_dev_init` stayed at 3,526.
These are guest instruction-clock intervals.

On `140518`, 20 warm USB boots per dev manifest, 13 s settle.
`1927a0ef` → `eeb2eda9` combines the selector and the two renderer
changes below. Median input ready 205.5 → 202 ms, usable 207.5 → 203.5,
input-to-usable 2 → 2, ARM counter to usable 2180.5 → 2175.4, storage
964.5 → 960.5, application 4415 → 4350. The usable-menu difference
has a 95% bootstrap interval of −7 to 0 ms. No isolated renderer or
cold-start gain established. All 40 menu framebuffer hashes matched.

The handheld retained tty0/1/9, both 16550A ports, USB SSH and a working
Unix98 PTY. UART1 bound the Bluetooth driver. With Bluetooth disabled,
only 8/20 traces reported firmware completion at sampling. Both low and
high transmit counts also occurred with four UART slots. Boot 15 had a
known RTL8821CS Wi-Fi firmware timeout despite no failed services. The
existing unbound-driver retry restored wlan0 with NetworkManager inactive.
Keep physical pairing, console recovery and scanout checks open.

**Pre-Linux kernel reads, offline.** The Tier 1 recovery archive is
already compressed. The [aligned LZ4 experiment](../../kernel/uboot-fast/README.md#aligned-kernel-frame-offline)
in `99951cb` stores most of it verbatim inside one standard frame.
The two clean inputs reproduced the same 10,204,913 bytes, down 4,238.
Linked decoder work in QEMU fell from 382.17 to 376.70 million guest
instructions with direct placement and rose from 48.40 to 48.76 million
with inline copies. Both launchers passed with both decoders. Keep the
existing release encoding. The actual one-copy boot time is unmeasured.

**TF1 read-ahead on hardware, 2026-12-12.** Runtime verification read
one file to EOF before opening the next. Commit `782e134` queues one
file ahead so TF1 can work while the kernel hashes the current file.
All bytes, sizes and ordered digests are still checked. A failed hint
leaves the normal read path intact.

On the running `140518` kernel, an in-RAM prototype checked both
release inventories with per-file cache eviction requested. Eight
randomized trials per window and inventory, 70 files per check.
Medians include process startup. These are isolated checks, not boots.

| Release files | Serial | One ahead | Read requests | 512-byte sectors |
| --- | ---: | ---: | ---: | ---: |
| `133209` | 129.64 ms | 118.75 ms | 86 → 73 | 3791 → 3791 |
| `140518` | 133.96 ms | 122.01 ms | 96 → 83 | 3747 → 3747 |

Larger windows gave no further median gain. The final worker passed
the 70-file ARM test with seven descriptors, including a nonzero tail
beyond 1 MiB. Three paired development guest boots read 137 → 124–125
requests over the same 3888 sectors through flash mount and verification.
Both packages rejected same-size corruption. Only the early overlay
(+94 compressed bytes) and verification records changed.

20 USB warm boots per `dev-current` manifest on the same `140518` base,
13 s settle, control then candidate. All 40 boot IDs were distinct,
the menu below the header matched, the watchdog disarmed and no units
or autostart steps failed. Medians in ms from Linux unless marked.

| Milestone or interval | Serial `207dc513` | One ahead `1927a0ef` |
| --- | ---: | ---: |
| Usable menu | 209 | 207.5 |
| ARM counter to usable menu | 2173.5 | 2180.5 |
| Runtime hashes | 123.37 | 117.12 |
| Release loader including hashes | 259.65 | 253.20 |
| Sysroot to loop0 / remainder | 2.18 / 21.06 | 2.17 / 20.93 |
| Storage ready | 968.5 | 964.5 |
| Application ready | 4400 | 4415 |
| Estimated wait after 2 s navigating | 2190.5 | 2208 |

The loader saved 6.45 ms (95% bootstrap interval 5.71–6.94 ms).
The change runs after the menu. Storage (−15 to +7 ms) and application
readiness (−25 to +70 ms) remain inconclusive. No game startup measured.

**Current hardware screen, 2026-12-12.** The installed candidate is
`v6.23-20261212-140518` from `7d379e7`. Linux powered both SD slots
in the host probes, which had to finish before /init. The
[queued power-up](../../kernel/rocknix/trim/README.md#sd-host-power-up) moves
that work to the normal card scan. It retains the physical delays, live
negotiation and repair. Same-ID builds differed only in KERNEL.

20 fresh warm USB boots per build on the same card with a 13 s settle.
Medians in ms from Linux unless marked otherwise. All outliers included.

| Milestone or interval | `133209` | `140518` |
| --- | ---: | ---: |
| Gamepad registration to /init | 6.68 | 2.02 |
| Linux to /init | 206.7 | 201.1 |
| Launcher input ready | 213 | 207 |
| Usable menu | 215 | 209 |
| ARM counter to usable menu | 2212.4 | 2196.7 |
| TF1 partition listing | 251.4 | 254.4 |
| Disk selection and check | 208.3 | 207.5 |
| Runtime hashes | 124.6 | 129.5 |
| Release loader including hashes | 261.5 | 268.9 |
| Sysroot mount | 15.1 | 23.3 |
| Storage ready | 963 | 974 |
| Application ready | 4400 | 4410 |
| Estimated wait after 2 s of navigation | 2184.5 | 2201 |

The Linux menu gain was 6 ms (95% bootstrap interval 4–8 ms).
The ARM counter and application differences are inconclusive. The
same control's earlier 217 ms menu median moved by 2 ms without a
build change. A separate instrumented boot placed both SD probes
before gamepad registration. Ten more ordinary boots after restoring
the original selectors gave a 208.5 ms menu and 977 ms storage median.
Across all 50 boots the menu framebuffer matched, Wi-Fi enumerated,
the watchdog disarmed and no services or autostart steps failed.

**Storage regression remains open.** The measured 11 ms delay needs
separate investigation before promotion. Four candidate boots started
disk selection before partition logging, but all 20 used TF1 directly.
On the same running kernel, 14 alternating checks per release of all
70 files took 129.9 vs 134.0 ms with per-file cache eviction requested.
Only the release ID in the supervisor differed. Ten isolated read-only
mounts per SYSTEM with loop devices already set up took 11.97 ms each
at median, five reads and 88 sectors every time. This did not reproduce
the boot mount gap. Five additional boots with the [loop0 split](../../DEV_WORKFLOW.md)
measured 2.18 ms to capacity detection and 20.96 ms from there to the
storage step. There is no matching split for the control. Capture both
intervals in the next comparison. The final FAT, manifest, selector and
policy checks passed. Retest physical cold power-on and TF2 insertion
with a card available.

**Fixed mount types.** Release `v6.23-20261212-133209` came from
`b582b99`. Generic ROCKNIX mounts support
multiple filesystems. For the release-bound SYSTEM and writable storage
image we know both types. Explicit SquashFS and ext4 avoid four read
requests and eight 512-byte sectors per guest boot in three paired QEMU
tests with sparse SYSTEM metadata and disposable ext4. Alternate SYSTEM
paths keep automatic detection. Both launchers and the kernel are unchanged.

20 USB warm boots per release on the same card, 13 s settle. Medians in
ms. The control is the final series from the TF1 comparison below.

| Milestone or interval | `131048` | `133209` |
| --- | ---: | ---: |
| Linux to /init | 206.5 | 208.8 |
| Linux to usable menu | 214 | 217 |
| ARM counter to usable menu | 2195.5 | 2213.1 |
| Disk selection and check | 207.8 | 208.5 |
| Release loader | 272.4 | 261.4 |
| Sysroot mount | 31.7 | 15.0 |
| Storage image mount | 40.1 | 42.0 |
| Linux to storage | 997 | 965.5 |
| Linux to application | 4435 | 4400 |
| Estimated wait after 2 s of navigation | 2221.5 | 2183 |

All 20 boots mounted read-only SquashFS and writable noatime ext4. Two
began selection about 5 ms before the partition message and completed
the disk step in 212 ms using TF1. The mount change alone cannot explain
the full storage gain. Loader time also fell, earlier builds had similarly
fast sysroot mounts, and ext4 timing still varies. Application timing
overlaps. The menu median was 4 ms later than `123836`, with 3 ms of
that difference before /init. The repeat control above checks this spread. The extra
10 boots of `131048` already had a 216.5 ms menu median.

All 90 distinct boots across these comparisons, including the extra 10,
had matching framebuffer hashes, watchdog disarm and no failed services
or autostart steps. The final FAT, manifest and policy checks passed.
Cold power-button timing remains open.

**TF1 selection and repair.** Release `v6.23-20261212-131048` came
from `455f456`. The stock filesystem dispatcher
probed the device again to choose a checker and avoid mounted volumes.
`125737` runs its exact FAT command after validating the TF1 label and
matching the five early mounts. Unexpected mounts retain `fsck -M`.
All paths keep repair, error handling and the read-only boot mount.
The [packaged guest check](../../kernel/rocknix/trim/README.md#packaged-boot-check)
measured 2,096 fewer 512-byte sectors per check.

On `125737`, two boots reached disk selection about 3.5 ms before the
partition announcement. The full label search cost about 112 ms extra.
`131048` watches /dev for up to 50 ms only when the fixed node is missing.
It rechecks the block node and FAT label and keeps the original lookup
on failure. Both changes run after the menu. With matching release IDs
only the overlay changed (+86 and +290 bytes respectively).

20 distinct USB warm boots per release on the same card. Medians in ms,
13 s settle, all outliers included. `123836` reuses the series below.

| Milestone or interval | `123836` | `125737` | `131048` |
| --- | ---: | ---: | ---: |
| Linux to usable menu | 213 | 215.5 | 214 |
| ARM counter to usable menu | 2209.9 | 2216.0 | 2195.5 |
| Disk selection and check | 265.7 | 205.1 | 207.8 |
| Slowest disk selection and check | 435.8 | 317.2 | 208.9 |
| Release loader | 259.6 | 265.0 | 272.4 |
| Sysroot mount | 15.9 | 24.2 | 31.7 |
| Linux to storage | 1021.5 | 985.5 | 997 |
| Linux to application | 4465 | 4440 | 4435 |
| Estimated wait after 2 s of navigation | 2250 | 2221 | 2221.5 |

All 20 final boots used TF1, including one that began selection 1.15 ms
before the partition message. The direct checker gave the median gain.
The wait targets the slow cases. Median disk time increased 2.7 ms on
the second update, mostly after selection. Slower loader and mount
phases offset some of the disk gain. No clear change in menu or application
timing. All 60 boots had matching framebuffer hashes and no failed units
or autostart steps. Device FAT, policy and watchdog checks passed.

On boots 8 and 13 the storage image step took 176.8 and 101.5 ms.
Ten separate confirmation boots all selected TF1 (207.0–208.4 ms disk
step). One reproduced a 112.1 ms storage image mount. Loop1 capacity to
writable ext4 mount took 109.0 ms that time versus 36.1 ms median.
The [benchmark](../../DEV_WORKFLOW.md) now separates these intervals. Physical
cold-start checks remain open.

**Runtime verification.** Release `v6.23-20261212-123836` from
`3fc28c6` changed runtime hashing. BusyBox verified the runtime in
one batch to avoid starting a process per file. The [initramfs helper](../../DEV_WORKFLOW.md)
now streams the same files through Linux SHA-256 and returns ordered
digests directly. The loader still checks sizes and digests before binding
the runtime. The helper matched both 70-file inventories on the handheld.
Both launcher builds rejected same-size damage in QEMU. The compressed
overlay grew by 551 bytes at the same release ID. No kernel change.

20 warm USB boots per release, same card and 13 s settle. Medians in ms.
The middle release is the same 20-boot series in both comparisons.

| Milestone or interval | `121707` | `123836` |
| --- | ---: | ---: |
| Linux to usable menu | 213.5 | 213 |
| ARM counter to usable menu | 2196.9 | 2209.9 |
| Runtime hashes | 151.0 | 123.7 |
| Release loader including hashes | 287.2 | 259.6 |
| Sysroot mount | 31.0 | 15.9 |
| Linux to storage | 1067 | 1021.5 |
| Linux to application | 4500 | 4465 |
| Estimated wait after 2 s of navigation | 2286.5 | 2250 |

Hash ranges separated (145.2–155.9 vs 122.7–127.6 ms). The separate
mount improvement also contributed to earlier storage. No clear menu
change. One 435.8 ms disk check on boot 9 pushed storage to 1204 ms
and application readiness to 4650 ms. That boot stayed in the sample.
All 60 unique boots across the three releases had matching framebuffer
hashes and no failed services or autostart steps. FAT, watchdog and policy
checks passed.

**Allocator diagnostics.** Release `v6.23-20261212-121707` from
`a3a18d5` changed kernel startup. Linux built a tree for inspecting
and tuning individual allocator caches. This ran on PID 1 immediately before
deferred probes (10.8 ms under instrumentation). The [trimmed kernel](../../kernel/rocknix/trim/README.md#allocator-diagnostics)
omits this unused tree and retains `/proc/slabinfo`. The matching
`slab-a` profile confirmed the call disappeared. The next largest
items were deferred probes (86.3 ms) and platform population (20.0 ms).

20 warm USB boots per release on the same card, 13 s settle with clock
sampling. Medians in ms from Linux unless marked otherwise.

| Milestone or interval | `113827` | `121707` |
| --- | ---: | ---: |
| PID 1 starts /init | 218.8 | 205.9 |
| Input ready | 225 | 212 |
| Usable menu | 226.5 | 213.5 |
| ARM counter to usable menu | 2226.6 | 2196.9 |
| SD partitions visible | 264.5 | 251.1 |
| Runtime hashes | 141.7 | 151.0 |
| Sysroot mount | 23.9 | 31.0 |
| Storage ready | 1065 | 1067 |
| Application ready | 4510 | 4500 |
| Estimated wait after 2 s of navigation | 2284.5 | 2286.5 |

The measured Linux gain was 13 ms. The pre-Linux offset varied by over
120 ms in each series, so the larger counter difference is inconclusive.
Neither later gate shows a clear gain. On the same running kernel, eight
alternating checks per release using SYSTEM BusyBox and per-file
`POSIX_FADV_DONTNEED` gave 228.7 vs 229.1 ms. The boot-time hash gap
did not reproduce there. Both batches cover 70 files and 1,925,113 bytes,
with only the supervisor release ID differing. Retain all verification.

All 40 boots had matching menu framebuffer hashes, watchdog disarm,
working slabinfo, no failed units or autostart steps and the existing
GPU clock warning. The device FAT and policy checks passed after normal
boot arguments were restored. Cold power-button timing remains open.

**Compressed early filesystem.** Release `v6.23-20261212-113827`
from `60e6311` changed the embedded archive. Storing the filesystem
raw avoided a second gzip pass but increased SD traffic and U-Boot decode
work. The [Zstandard kernel](../../kernel/rocknix/trim/README.md#compressed-embedded-archive)
keeps all 50 entries, including early ext repair, and lets Linux unpack
them alongside driver initialization. Both new kernels rebuilt identically.
KERNEL shrank by 712,130 bytes. The bootloader, device tree, modules,
SYSTEM and both launchers stayed the same.

20 warm USB boots per release on the same card, `bird-bench.py boot
--settle 13 --clock` with one display and kernel log snapshot per boot.
Medians in ms. Each counter milestone uses that boot's own clock offset.

| Milestone or interval | `110626` | `113827` |
| --- | ---: | ---: |
| ARM counter offset before Linux | 2127.3 | 1987.2 |
| ARM counter to usable menu | 2351.8 | 2213.7 |
| ARM counter to storage | 3176.5 | 3049.6 |
| ARM counter to application | 6606.3 | 6472.8 |
| Linux to external overlay start | 72.2 | 154.0 |
| Overlay start to freeing initrd | 31.8 | 26.7 |
| Freeing initrd to PID 1 | 109.7 | 36.3 |
| Linux to usable menu | 221 | 225.5 |
| Linux to storage | 1052 | 1070.5 |
| Linux to application | 4480 | 4510 |
| Estimated wait after 2 s of navigation | 2259.5 | 2287.5 |

Counter-to-menu ranges separated (2286.9–2417.0 vs 2154.0–2283.4 ms).
The 138 ms warm improvement includes the 4.5 ms increase after Linux
entry. The external overlay finished at least 32 ms before PID 1 in
every candidate boot. Check the remaining Linux slowdown and the extra
28 ms of estimated post-navigation wait separately. All 40 menu framebuffer
hashes matched with no failed units or autostart steps. On-device FAT and
watchdog checks passed. The GPU clock warning persisted. Cold starts,
physical power-button timing and the peripheral gate remain open.
Keep bootloader experiments offline until physical recovery is available.

**Display registration.** The RGB driver used to leave
orientation to mode enumeration, so the MIPI driver created and attached
an immutable property after connector registration. The [panel fix](../../kernel/rocknix/trim/README.md#panel-orientation-before-registration)
uses the same orientation callback at connector initialization. The
compressed kernel grew by 12 bytes. Same-ID builds differed only in KERNEL.

Fresh comparison on the same card, 20 warm USB boots per release,
`bird-bench.py boot --settle 13 --clock` with a post-boot display snapshot
matched by boot ID. Medians in ms unless marked otherwise.

| Milestone or interval | `103647` | `110626` |
| --- | ---: | ---: |
| Boots with both DRM property warnings | 20/20 | 0/20 |
| DRM initialized to fb0 log | 2.685 | 1.326 |
| Linux to input | 219 | 220 |
| Linux to usable menu | 221 | 221 |
| ARM counter to usable menu | 2335.4 | 2350.3 |
| Linux to storage | 1077 | 1045.5 |
| Linux to application | 4530 | 4465 |
| Estimated wait after 2 s of navigation | 2310 | 2244 |

All 40 framebuffer hashes matched for the full 720×480 menu. The DSI
connector retained normal orientation, preferred 60 Hz and optional 120 Hz.
The display interval ranges separated (2.463–3.243 vs 1.178–1.553 ms).
The menu median did not move. The counter offset before Linux rose 14.5 ms
with overlapping distributions. Repeat with calibrated cold boots before
claiming a power-on change. Sysroot mount and hash times also varied
between deployments. Keep those separate from the effect of orientation.

No failed units or autostart steps. Both releases passed the on-device
FAT check and storage watchdog check. The separate GPU clock lock warning
from applying the 600 MHz policy persisted on all 40 boots of those builds.

The previous SYSTEM used 1 MiB SquashFS blocks for compression density.
Tier 1 now uses [128 KiB blocks](../../kernel/rocknix/trim/README.md#building)
to reduce cold reads of shared libraries, daemon configuration and games'
runtime dependencies. Two clean builds matched byte for byte. The extracted
inventory, kernel, DTB and both launchers match the previous build. The
image grew from 388,919,296 to 414,867,456 bytes (+24.75 MiB on the card).
The bootloader and DRAM record were untouched.

RG34XX-SP warm reboot medians, five distinct boots per release, 13 s
settle, same card, USB connected, lid closed. Times start at Linux. The
last column estimates how much longer both gates take after two seconds
of navigation. It excludes the game's own startup.

| Tier 1 release | Usable ms | Storage ms | Application ms | Wait ms |
| --- | ---: | ---: | ---: | ---: |
| `v6.23-20261212-023505` | 265 | 1866 | 7400 | 5135 |
| `v6.23-20261212-030515` | 262 | 1864 | 6320 | 4058 |
| `v6.23-20261212-034013` | 263 | 1899 | 6120 | 3859 |

Use `bird-bench.py report --navigate-ms 2000` to compare paired milestones.
Storage contributed no remaining wait. Paired comparisons below use
`023505` and `030515` to isolate the block size change. The installed
`034013` also includes the handoff fix. Application readiness spanned
7030–7530 ms before and 6200–6480 ms after, with no failed steps. D-Bus
reported ready at 5799 → 4647 ms. Its own activation took 1336 → 787 ms.
Autostart took 1610 → 1667 ms. The service durations overlap. The first
boot after the update rebuilt the database in 2641 ms and reached the
application contract at 8590 ms. This one-time fill is separate.

**Fixed storage handoff.** An August diagnostics request was still armed
on the test card during the first two series. It took 2.86 s after autostart on one
boot. With that flag disarmed, three more boots on `030515` reached the
application contract at 6350 ms median. On one of the three, the vendor
MMC automount rule restarted storage and stopped essway while the
supervisor was adopting the launcher. The fixed path now shadows the
vendor rule and keeps the normal mount checks. User overrides still win.

Five warm boots on `v6.23-20261212-034013` with diagnostics off had exactly
one supervisor start and one adoption each. Medians were 263 ms usable,
1899 ms storage and 6120 ms application (5980–6330). A selection two
seconds after the menu still waited 3859 ms for application readiness,
zero for storage. One first-launch check took 2488 ms to the KMS log and
627 ms to return. State and selection were restored.

**Before the first input sample.** ROCKNIX used individual BusyBox calls
to create and mount its filesystems. The overlay supplies nine directories
and an initramfs-only fstab. One invocation mounts devtmpfs, proc, sysfs
and tmpfs with the original options. Only debugging and `@UID@` paths
request machine identity. The console loads recovery helpers on demand.
The first version used an isolated ash subshell so its exit could not end
PID 1. This saved one executable reload. The hook still creates the FIFO
and starts the independent watchdog before Bird. PID 1 parses storage
functions while the menu starts.

Against `ac3572b`, the script through dispatch shrank from 1,604 to 1,346
bytes. Across three paired Tier 1 guest boots, the system-wide task count
at FIFO readiness was 49/49/49 → 45/46/46. The guest uses a stand-in
launcher and panel. The [packaged boot check](../../kernel/rocknix/trim/README.md#packaged-boot-check)
passed on all three kernel candidates with direct LZ4 in QEMU.

The early hook used two BusyBox processes to create the runtime directory
and storage notification FIFO before the launcher could start. `bf0b8a5`
uses one 816-byte static helper on fresh tmpfs. A failed or repeated
start still runs the original cleanup and setup. The compressed overlay
grew 150 bytes. QEMU exercised the native, forced fallback and repeated
paths, verifying FIFO mode 0600 and watchdog startup before the stand-in
launcher. The physical boots confirmed storage acknowledgement.

On the RG34XX-SP, five valid `bird-bench boot --clock` USB reboots
per development build on base `083426`, medians in ms. Only the early
image changed in the runtime payload.

| Milestone or interval | `642c5ba` | `bf0b8a5` |
| --- | ---: | ---: |
| PID 1 to first boot step | 23.39 | 19.82 |
| Linux to launcher | 222 | 218 |
| Linux to input | 222 | 219 |
| Linux to usable menu | 224 | 221 |
| Linux to storage | 1638 | 1636 |
| Linux to application | 5170 | 5170 |

Menu ranges overlap (221–225 and 216–224 ms). The PID 1 intervals
did not overlap. Nearly 28 ms of the 32 ms counter-to-menu difference
preceded Linux and cannot be attributed to this change. A cold power
button measurement and canonical acceptance remain open.

**First mounts.** BusyBox used the stock mount options from the generated
fstab before starting the FIFO helper. In `be8e579` that helper mounts
devtmpfs, proc, sysfs and tmpfs before creating the FIFO. This saves one
process before input. The builder checks the four entries against ROCKNIX.
On failure the helper unwinds its mounts and PID 1 uses the fstab path.
QEMU covered success, failure on the last mount, failure creating the FIFO
and a missing helper. Each boot had exactly one of each mount and a mode
0600 FIFO. The matched release overlay grew 264 bytes.

Same card, kernel and `083426` base, 20 USB warm boots per development
manifest with `bird-bench.py boot -n 20 --settle 13 --clock`. Only the early
overlay changed. All 40 boot IDs were distinct, with no failed units or
autostart steps. Times are medians in ms.

| Milestone or interval | `8335292` | `be8e579` |
| --- | ---: | ---: |
| PID 1 to first boot step | 20.43 | 18.46 |
| Linux to launcher | 218.5 | 216.5 |
| Linux to input | 219 | 218 |
| Linux to usable menu | 221 | 220 |
| Linux to storage | 1621.5 | 1624 |
| Linux to application | 5175 | 5170 |

The usable ranges overlap (217–224 and 213–222 ms). The 1 ms shift
is small relative to boot variation. Repeat with cold starts before
claiming a power-button improvement.

**Native menu base.** The panel fill used to cover the divider before
painting it again. The two fills now meet at the edge. The packed backdrop
uses one shared loop with paired loads and continuous full-width bands.
Against the same baseline, host framebuffer writes fell from 1,393,920
to 1,382,400 bytes for the base and 526,820 to 515,300 for a viewport
change. A separate QEMU trace of the compiled AArch64 base draw with a
RAM framebuffer counted 461,012 → 288,909 instructions including the
same harness. All 1,382,400 output bytes matched. Each release launcher
shrank 3,872 bytes. With the same release ID the gzip overlay went from
597,015 to 595,995 bytes. The device comparison below combines
this change with other startup improvements.

**Paired framebuffer writes.** Separate volatile stores kept
the display writes ordered but left four store instructions per eight
pixels. Grouping them in pairs preserved both complete 1,382,400-byte
frames in a Cortex-A53 QEMU RAM framebuffer. Guest instruction estimates
with `-icount shift=0` fell from 289,040 to 203,216 for the base and
85,840 to 82,960 for the menu overlay. Each release launcher shrank
128 bytes and the same-ID gzip overlay shrank 77 bytes. See the combined
terminal and launcher measurements above.

**Menu text.** A compact linear glyph list kept the original
5×7 font simple. Indexing by byte and drawing contiguous ink in one
rectangle removed 383 scan iterations and reduced 139 rectangles to 90
for the same ten glyphs on a selection move. Against paired writes alone,
the QEMU overlay fell from about 82,960 to 62,320 guest instructions,
with the base at 203,520. Both frames matched. Sharing the scaled loop
cut each launcher by 1,008 bytes and gzip by 350 bytes. Physical D-pad
response still needs a separate measurement.

The launcher previously installed watches before opening the gamepad
and framebuffer to avoid losing creation events. Ready devices now skip
six syscalls. A miss costs one extra open per missing node and still
rechecks after watch registration. A fresh `/run` also skips two
checkpoint opens. Content returns retain both reads. Compare
launcher start, input ready and usable times on the same card and kernel.
Check reconnect, delayed input and exact selection on return.

**Storage recovery.** The card log confirms `041322` activated. A
watchdog capture shows input ready at 275 ms, both images mounted and
storage policy failing at 1.67 s. The watchdog fired at 30 s even on
idle boots. SYSTEM BusyBox ran before switch_root and needed the
library removed from the embedded archive. The lean guest reproduced
exit 127 for missing libm. The hook now uses SYSTEM libraries only
for its BusyBox children. The same lean kernel passed first and
configured storage policy runs with the release and profile overlays.
The watchdog and release checks remain enabled. The handheld applied
the verified `034013` selectors in recovery to restore USB deployment.

Tools used to hand off immediately because their resume file lives in
RAM. The early launcher must also acknowledge the storage mounts.
An early tool now occupies the same single cancellable slot as content.
The queue survives catalogue adoption. A failed marker write cannot
release a queued action. The release overlay grew 201 bytes for the
same local release ID.

**Repaired lean build on hardware.** Three distinct USB warm boots per
release, `bird-bench.py boot -n 3 --settle 13 --clock`, same SD card,
lid closed. Median milliseconds. These are whole releases with multiple
changes. Linux time starts at kernel entry. The ARM counter origin has
not been calibrated against the power button.

| Milestone or interval | `034013` | `081305` | Change |
| --- | ---: | ---: | ---: |
| Linux to usable menu | 263 | 224 | −39 |
| ARM counter to usable menu | 2440 | 2355 | −85 |
| Linux to storage | 1913 | 1787 | −126 |
| Linux to application | 6160 | 5300 | −860 |
| Disk check | 439 | 268 | −171 |
| Release loader | 676 | 717 | +41 |
| Storage policy | 94 | 163 | +69 |

The on-device updater activated `v6.23-20261212-081305` with the exact
`041322` kernel and unchanged boot prefix. Standby, resume, the storage
acknowledgement and USB worked. Two gamepad-input trials opened Battery
and returned to the highlighted Tools row. One held Battery open for
34 seconds. The display below the header matched byte for byte. The
device FAT check was clean. Early queue behavior was tested on the host.

**Configured boot.** SYSTEM BusyBox handled policy setup and repair but
loaded shared libraries even to compare the sleep policy and rewrote
swap.conf on every boot. Release `083426` uses a 960-byte static checker
for both files. Missing or mismatched copies still use SYSTEM for repair.
The deployed kernel, DTB and launchers were unchanged. The on-device
FAT check passed and both policy inodes and mtimes survived all five
reboots unchanged.

The verifier batched paths, sizes and hashes to avoid per-file processes.
Repeated shell pattern matching across this 70-file batch took 73.5 ms
in a warm handheld microbenchmark. A single field split took 1.6 ms
(six paired batches of four). The schema, size and SHA checks still run.

Five `bird-bench boot --clock` USB reboots per build, medians in ms.
The last column is `dev-current` at `64581f5` on the `083426` base.

| Milestone or interval | `081305` | `083426` | Single split |
| --- | ---: | ---: | ---: |
| Linux to usable menu | 224 | 223 | 223 |
| ARM counter to usable menu | 2335 | 2345 | 2345 |
| Release inventory | 83.6 | 85.9 | 15.0 |
| Release loader | 713 | 734 | 647 |
| Storage policy | 162.7 | 38.7 | 44.4 |
| Linux to storage | 1786 | 1702 | 1621 |
| Linux to application | 5260 | 5240 | 5170 |

Storage readiness improved across both changes. Menu and application
differences were small relative to run-to-run variation. The development
build used the same kernel and launcher binaries with a different selector
and shorter release paths.

**Batch directory reads on BIRD-DATA.** Three instrumented warm boots
split the mount phase into 103 ms mounting exFAT, 201 ms finding SYSTEM
and 134 ms finding STORAGE. The two library directories cost another
70 ms each. The four lookups issued 1,791 individual sector reads and
zero merges. The [kernel change](../../kernel/rocknix/trim/README.md#directory-reads-on-bird-data)
batches each existing read-ahead window. It preserves card discovery,
filesystem checks, directory contents and the interactive menu before storage.

Two canonical releases on the same RG34XX-SP and SD card, 20 distinct
USB warm boots each with `bird-bench.py boot -n 20 --settle 13 --clock`.
Medians in ms. No failed units or autostart steps. The second release
includes both early helper changes and the single inventory split.
The installed bootloader, DTB, SYSTEM and launcher binaries stayed fixed.

| Milestone or interval | `083426` | `103647` |
| --- | ---: | ---: |
| ARM counter to usable menu | 2330.6 | 2329.9 |
| Linux to input | 222.5 | 219 |
| Linux to usable menu | 224.5 | 221 |
| Disk checks | 266.9 | 266.9 |
| Mount and check runtime paths | 446.3 | 77.0 |
| Release inventory | 85.8 | 15.4 |
| Release loader including both phases | 724.5 | 283.5 |
| Library namespace | 160.4 | 37.6 |
| Linux to storage | 1687 | 1079 |
| Linux to application | 5220 | 4525 |
| Estimated wait after 2 s of navigation | 2998 | 2304 |

Storage ranges were 1642–1734 and 1064–1230 ms. Application ranges were
5050–5390 and 4350–4850 ms. The wait uses each boot's later gate and
excludes game startup. The counter-to-menu difference is within noise.
The sysroot mount took longer (23.5 → 33.2 ms) in the canonical comparison.
Keep measuring that phase. The on-device FAT check passed after deployment
and again after the timing series. Cold power and peripheral checks remain open.

**Audio and services.** WirePlumber's first codec probe paused 786 ms
on one debug boot. The driver waits 700 ms at speaker power-up. On
configured cards `bird-codec.service` now opens the fixed PCM with empty
input while other services start. WirePlumber retains routing and the
volume retry is unchanged. Confirm audible output and jack transitions.
Leave RetroArch prewarm off.

Before staging, temporary units on `034013` gave these warm medians in
ms. Trial rows include step tracing. The control is a fresh untraced
series. The wait starts two seconds after the interactive menu.

| Setup | Boots | Usable | Storage | hwdb | Application | Wait |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 5 | 263 | 1894 | 744 | 6220 | 3958 |
| Early codec | 2 | 263 | 1895 | 772 | 5430 | 3168 |
| Early codec + early D-Bus | 3 | 265 | 1890 | 818 | 5520 | 3256 |
| Early codec + smaller hwdb | 3 | 265 | 1907 | 645 | 5370 | 3105 |

The audio step took 280 ms with the early open, compared with 1220 ms
on the debug boot. The live unmuted volume matched the saved 20%.
Earlier D-Bus startup delayed application readiness and was removed. Excluding four
PCI, ACPI and FireWire tables reduced the compressed database from
2,246,296 to 1,404,201 bytes. Two new SYSTEM builds matched, with only
those four files removed. Repeat on the packaged image before promotion.

- **Power to menu.** The [smaller embedded archive](../../kernel/rocknix/trim/README.md)
  saved 412,102 compressed bytes. A separate FAT-only variant saves
  813,148 bytes total by keeping ext repair in SYSTEM only. Both variants
  built identically twice. Keep the FAT-only variant offline until
  early recovery is tested. The five control boots above measured
  a 2144 ms counter offset and 2413 ms counter-to-usable median using
  `bird-bench.py boot --clock`. The origin is uncalibrated. See the paired
  release comparison above for the latest warm timings. Keep
  [quiet SPL and BL31](../../kernel/uboot-fast/README.md) outside release pins.
  The screened one-copy U-Boot still copies the decoded Image back to
  the Linux entry address. The [direct LZ4 experiment](../../kernel/uboot-fast/README.md#direct-lz4-output-experiment)
  writes there directly, avoiding a 20,588,552-byte copy on lean.
  Inlining fixed-size copies in the decoder reduced lean QEMU guest
  instructions from 483,036,144 to 60,918,528. Both experiments
  remain offline. The guest executed the linked decoder and ARM64 placement
  routine with all three Tier 1 Images. Changing only the last reference
  byte stopped the guest before Linux entry. This leaves physical SD
  reads, board handoff and latency unverified. Keep the installed
  bootloader through the kernel trials and back it up before a separate
  matched cold and warm comparison.
- **Storage.** On `034013` the loader took 668 ms and filesystem checks
  437 ms (five-boot medians). The hook used to repeat the manifest and
  hook digests to verify the entire runtime independently. It now reuses
  the immutable loader's results on the same read-only release and builds
  the remaining file batch during schema validation. Every runtime file
  still gets checked. The [QEMU check](../../kernel/rocknix/trim/README.md)
  passed with both kernels and rejected same-size damage. With the
  `034013` kernel and runtime, guest task creation during loading fell
  from 34 to 19 in each of three pairs (system-wide `/proc/stat` delta).
  The whole-release comparison above includes a slower loader. Compare
  the same card and kernel using [the six loader phases](../../DEV_WORKFLOW.md)
  alongside usable, storage and application times. Retain live SD initialization and fsck.
  The generic label resolver also read unrelated volumes. For the fixed
  command line, validate the FAT label on TF1 partition 1 once and reuse
  its device for fsck and the read-only mount. Fall back to the original
  lookup on mismatch, missing partition or probe error. In three QEMU
  pairs with a populated BIRD volume and an empty FAT volume,
  reads during fsck and mount fell from 10,650 to 6,380 sectors of
  512 bytes, including 2,144 → 0 on the decoy. This is post-menu I/O.
  The hardware breakdown is in [12.13](#1213-current-latency-priorities).
  Before systemd, ROCKNIX read the mount table twice for removable-media
  warnings and searched for restore archives on every boot. One pass now
  covers both mounts. Restore lookup runs only with a restore directory,
  preserving BusyBox ordering. The two empty log removals share a call.
  Three paired QEMU runs of these handoff fragments produced 16 → 3 tasks
  without a restore directory. All retained the warning and selected
  the same file with two restore archives present.
- **RetroArch.** Injected A on the same Stella 2014 game with cached
  settings. Time to first KMS framebuffer log after a reboot was 3119 →
  2464 ms median over three boots per release. SYSTEM reads over this
  interval fell from 21,288 to 11,348 KiB on loop0. Three repeats within
  one boot took 1269 → 1257 ms with zero loop0 reads. The matching automated
  exits took 668 → 658 ms after first launches and 571 → 582 ms after
  repeats. All twelve saved state and restored the exact row. No clear
  warm or exit win. Measure physical selection, visible frames and the
  uncached settings path separately.
- **Kiosk.** Generic port setup overlaps compositor startup. Two PortMaster
  sessions on `023505` opened online and returned to the Tools row. One
  took 4.87 s with escalation after the save grace, the other 1.65 s without
  escalation. Both left the network and kiosk services inactive. Investigate
  the long exit in 12.12 without shortening save protection. A smoke test
  on `030515` opened online under bird-kiosk and returned in 1711 ms
  without escalation. The wider 12.7 hardware gate stays open.
- **Shutdown.** On `034013`, three fast reboots reached the supervisor's
  TERM handler 460–980 ms after dispatch. Four separate settled runs
  with three cores parked took 200–330 ms. Two of those ran `sync`
  before timing, costing 130–140 ms outside the measured interval.
  Save state also differed. Keep durable saves and sync unchanged.
  Compare matched checkpoints with `shutdown --settle 40` and verify
  actual power loss separately from the last USB reply.
- **Input.** Screen leading-edge debounce for false presses and releases.

### 12.14 Gaming, playback and app performance

**C/C, 14 December · [boot to game handoff](../../docs/BOOT_TO_GAME_HANDOFF.md).**
Original one-copy, packs1, USB warm. Seven quiet boots reached usable at
counter 2040 ms and apps at Linux +5260. Five staged verified hwdb hits
reached apps at +3710. Most of the difference comes from hitting the
cache. Keep the small SHA worker (ab1a0e1) and verified settings reuse
(305f803, f8a3ff8). The installed C control remains unchanged.

With staged hits, queued Gambatte selection to audio log and three KMS
buffers took 4978 ms (five settings generations) vs 4104 (four verified
reuses). Three original uncached boots timed out applying volume. Keep
that group separate. The A53 journey and pacing tools found pauses over
600 ms after the first dispatches. Next compare real content, input,
audio and exact return across the Stage 14 provider boundary and MPV.
Cold start and physical response remain open.

| Workload | Measure first | Experiments to prioritize |
|---|---|---|
| Play | Input event to affected frame, frame intervals (median, p95, p99), missed deadlines, audio underruns and emulation speed | Compare input polling and video queues, then audio buffering and core CPU hotspots across light and demanding systems. Check save/load and suspend. |
| Listen | Selection to sound, pause and seek response, track gaps and dropouts | Separate decoder startup from audio wake. Vary buffering and resampling. Compare sustained playback with display on and off. |
| Watch | First moving frame, seek to stable playback, dropped frames and A/V drift | Identify the actual decode path. Compare supported codecs, scaling, subtitles, copies and presentation cadence at fixed quality. |
| Read | Open to readable page, page-turn latency, resume position and memory growth | Compare reflow, rasterization and bounded caching on small and complex documents when a reader is available. |
| Ports and other apps | First usable interaction, input to present, idle wakeups and return | Trace shared bird-kiosk startup, frame queues and resource cleanup. Keep changes generic across ports. |

Use the same build, device, card, content, settings and power conditions
for controls. Record sample counts and stalls. Compare short runs with
sustained sessions to expose thermal throttling, memory pressure (M2)
and background interference. Tune latency first, then memory and energy
while preserving output quality, user state and responsive controls.
Investigate timing flags before deciding. Keep representative content local.

### Layout A bootloader readiness (2026-12-12)

Use experimental **inline 250f2996 on B/B for development**.
Keep the [live-probe one-copy control](../../kernel/uboot-fast/README.md#layout-a-development-baseline-and-isolated-limits)
`e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7`
on the other pairs and as B's recovery loader. The earlier combined
image failed on hardware. Isolating the limit, placement and decoder
changes yielded a faster warm candidate. Cold performance is unresolved.

**B/B, 2026-12-13.** The exact inline image matched two builds and
passed the installed kernel in all three guest maps. Verified both
loaders against the signed installed OS. The writer and restore
matched all 16 MiB on a RAM copy. The real USB write preserved every
byte outside the image, with both live backups matching B's saved
1 MiB area. Live RAM and SD negotiation stay. No production change.

Twenty valid warm boots each, full fc7b9924 alone, USB, lid closed,
Wi-Fi down, 70% policy, 15 s settle, no hwdb cache. Medians in ms.

| Milestone | Control | [Inline](../../kernel/uboot-fast/boot-baseline.json) |
|---|---:|---:|
| ARM counter minus Linux | 1768.59 | 1443.15 |
| Counter to usable, p25–p75 | 1971.63 (1968.36–1973.65) | 1647.30 (1646.60–1647.97) |
| Linux launcher / input / usable | 201 / 202 / 204 | 201 / 202 / 204 |
| FAT check / storage ready | 123.37 / 656 | 123.45 / 657.5 |
| Linux apps / counter to apps | 5245 / 7014.02 | 5275 / 6718.73 |

Keep the 324.33 ms warm gain and investigate both outliers in ordinary
development. Control and inline each had one long counter offset
(3448.77 / 3117.32) and late FAT check on the same boot (743 / 2573).
Counter to usable peaked at 3653.77 / 3322.32. The storage flag
(2426 / 3155) coincided with that check. Control also stalled in
STORAGE and systemd startup, with apps at 9700 vs 7640. Preserve
verification. Capture SD and loader stage evidence before attributing
the delay. No physical cold measurement.

Five more inline boots reached usable at 1646.20 ms median with no
stall. At Linux +15 s, p1 read 9316 sectors in 166–171 requests
(480–505 summed ms), FAT check 122.84–123.49 ms. On recurrence,
compare counts and times on the same boot via `--compare`.

**Inline and hwdb.** On the same B/B, a signed OS update for inline
reproduced d87923d4. First fill reached apps at 5330 ms. Over 20 hits,
hwdb took 635 vs 2485 ms, D-Bus was ready at 3205 vs 4829 and apps
at 3710 (3620–3870) vs 5275. Counter to apps fell from 6719 to
5155 ms. Modeled wait after 2 s navigation fell from 3070 to 1505.
Counter to usable was 1648.01 vs 1647.30, Linux usable 204 both.
Five signed return boots with both trees reached apps at 5290 and
FAT check at 131 ms, matching the trial's check. Three missed both
early lid flags on the original OS. Keep the startup fix below.

58 distinct warm inline boots, all input-ready at usable, no failed
units or autostart steps. On restored full, two GB sessions on one
boot with volatile state reached the first KMS log in 1984 and
1575 ms and returned to the same selection in 538 and 487 ms.
Reload succeeded. Original user files matched after reboot.

**Hardware tuning handoff.** B/B retains inline and the original
`v6.23-full` (fc7b9924) alone. Restored the missing directory
`/storage/.config/hwdb.d` for the stock helper. Left it empty with
the verified cache enabled. First fill took 5360 ms to apps. Five
USB warm hits at 15 s settle gave median counter to usable 1647.22 ms,
Linux input / usable 202 / 204, storage 661, hwdb 633, apps 3740
and volume 4280.
Use a fresh matched cached control. `bb-warm` is deliberately uncached.

Keep the first hit (2139 ms to menu, 1769 to storage, 6890 to apps).
Linux usable was 204 and FAT 123.5. The offset was 1935, then STORAGE
loop to ext4 took 304 ms and handoff to systemd 2543. At Linux +15 s,
p2 read 68,721 sectors in 7081 summed ms vs 68,530 in 3269 next boot.
Cause unresolved. Keep loader stage timing open.
Stock early suspend still needs the late USB guard after a closed-lid
reboot. The lid3 fix is in source only on this pair.

Isolated on B at 480 MHz, one core, tmpfs, eight alternating samples
each. BusyBox and bird-sha256 matched the 2,254,904-byte cache digest
in 187.62 and 27.75 ms median. Helper timings varied with order
(19–37 ms). No runtime change or boot claim. For Cortex-A53 tests
control frequency, core count, thermal state and linked code alignment.
Check identical output and whole boot, including the slow runs.

**H700 search and pre-Linux attribution (2026-12-13).** The fixed
loader and ordinary -O2 launcher kept one reproducible path. Earlier
one-off tests could mix a change in implementation with a change in
address. [Final-link reports and a separate B/B tuner](../../tools/a53/README.md)
now check both. Reports are advisory and bypassable. Five alternating
Mac builds per condition added median 50 / 58 / 98 ms for bird-sha256 /
early / final launcher. Identical bytes, including all four headroom images.
Two ten-block hardware searches took 250–259 s, reuse 37–38 s including
rebuilds. No search runs in production.

B/B inline 250f2996, full fc7b9924 alone, verified cache, USB, lid
closed, charge limit 70. Five warm bird-bench --clock boots per block,
15 s settle, ten distinct healthy returns. **Same installation** both
times. No measured improvement to whole boot.

| Milestone, median ms | Before | After |
|---|---:|---:|
| ARM counter minus Linux | 1444.18 | 1442.74 |
| Counter to usable | 1648.62 | 1646.74 |
| Linux input / usable | 202 / 204 | 202 / 204 |
| Storage / application | 660 / 3740 | 652 / 3730 |
| hwdb / release hashes | 648.47 / 91.51 | 634.82 / 89.37 |

Retain the 1684 storage / 7030 app outlier. Offset 1444.87, Linux
usable 204, FAT 123.61. By +15 s p2 had 66,297 sectors and 7359 summed
read ms vs 67,338–69,354 sectors and 2823–2948 ms on the four peers.
Time from init completion to systemd banner grew 2340 ms over median.
Investigate storage separately. The counter origin remains uncalibrated.

CPU0 at 480 MHz, warm, four retained per cell in reversing order, ms.
PMU changes absolute costs. Keep it separate from uninstrumented time.

| Workload | Hardware evidence and decision |
|---|---|
| Pinned LZ4 | No PMU, wide +0 → +4 took 867.98 → 793.27. Four paired savings 74.71–74.97, inline 114.09–114.81 across eight positions. With counters, wide saved ~35 M cycles despite more branch misses. Retain inline. |
| Wide memcpy | 1,048,576 unaligned 8-byte calls 169.58 → 133.89, 16-byte 311.59 → 242.19. Aligned 8-byte ~76 both. +8/+12 repeat the two groups. Consistent with a per-byte effect. Exact cause unresolved. |
| Verified hwdb hit | Stock applet 571.60 → SYSTEM OpenSSL 428.61 including copy, check, decode and publish to private tmpfs. Retain 06837f6 in source. AF_ALG 402.62 but the early helper is gone after switch_root. Verify real cached service and apps on a separately signed build. |
| 71-file hash batch | 20.74 → 20.78 with 64 KiB and -O3. Padded pair moved the other way. Keep 32 KiB, readahead and -Os. |
| Launcher RAM frames | Twelve full renders and 72 moves 21.86 → 20.59 with 40-pixel groups and compact -O3. Compact alone 20.51. Plain -O3 exceeded the final size budget. Keep -O2 until actual display and input checks. |

**Parallel loading.** Six warm samples per policy, one CPU, direct
Linux TF1 reads, real kernel, initramfs and DTB. Median load to checked
auxiliary headers and decoded Image 580.95 ms bulk, 562.13 overlapping
only auxiliary work, 597.21 serial chunks, 508.38 streaming, 503.07 both
(498.92–510.53). Including the independent output checks 842.37 → 768.40.
Process CPU rose 139.94 → 147.31. Read/decode windows overlapped 129.71
but only 77.88 came off elapsed time. Another four-sample block saved 84.02.
Keep its 654.15 ms bulk outlier, with decode wall 188.24 vs ~120, ordinary
process CPU and read time.

Matching traffic with RAM frames, n=6, level 9 B7 589.57 serial / 494.83
combined, level 12 590.80 / 494.94, favor decode 587.27 / 503.05, level
9 B6 590.75 / 537.93. Keep B7. Faster isolated decode lost its advantage.
Longer frames wrapped the read, so compare actual placements before
changing encoding. The polling U-Boot FIFO needs a different transfer
mechanism for overlap. Storage is the largest measured replay interval.
High Speed SDXC, four-bit bus. Payload-only floor 428.14 ms at 25 MB/s
vs 458.69 serial read time. Overlap beat even the theoretical read-only
saving in Linux. Median offset across ten B/B boots 1442.98 ms
(1441.62–1444.87). Clean firmware exports no ticks. `34b1ffb` and
`26c1bdb` preserved hot offsets modulo 64. The clean and diagnostic
decoder replays took 114.905 and 114.912 ms, eight samples each.
Guest checks passed on all three memory maps.

**Spare C hardware attribution and early I-cache.** The normal ARM64
startup leaves cache setup until after relocation. The original timing
build lacked visibility inside the 285 ms early phase. `cc2b474`,
`1407276` and `f4bce62` now split initialization and reads and test
the exact relocated export. `78270fd` adds an offline I-cache experiment
confined to board_init_f. Independent pinned builds matched. The
linked decoder and copy routines retain identical bytes and line offsets.
No change to the development loader, update contracts or installer.

[Critical path and reversal](../../kernel/uboot-fast/README.md#hardware-attribution-on-spare-c)
on 2 GiB C/C, packs1 b69dec7e, USB closed, Wi-Fi down, 70% policy,
uncached hwdb, 15 s settle. Clean inline before/return n=5 each
1509.63 / 1510.58 ms counter offset. Ten 0106 boots 1525.27 ms,
including 431.28 before proper (403.82–449.18), 398.58 startup
through selector, 483.65 in the three file intervals, 64.46 through
decode, 8.38 placement, 12.14 before fixup and 126.70 to Linux.
Proper entry through Linux varied by 1.08 ms. The absolute probe
cost is unresolved. Do not transfer these subtotals to B/B or assume
the counter starts at power-on.

Five matched boots per block, 0107 → early I-cache → restored 0107.
Early init 284.58 → 157.91 → 284.59, including driver discovery
164.07 → 87.79 → 164.08 and serial setup 104.28 → 55.41 → 104.28.
**Counter to usable 1704.61 → 1582.13 → 1720.16 ms** despite Linux
usable 200 → 205 → 201. First control had three late storage boots
(loop to ext4 ~404 vs ~23 ms). No storage saving credited.

Initialization beats the conditional ceilings for read/decode overlap
(64.45 ms) and for taking 23.80 MB/s to 25 at fixed bytes (21.80 ms).
Bypass still covers 271.89 ms gross after early I-cache. Deduct all
replacement work. Keep independent LZ4 B7, live probes and PIO.
Clean 0109 passed linked and guest checks (e39c057). Defer hardware
until independent recovery is available. Require matched cold, smaller
RAM, recovery, boundary and signed return checks before promotion.

Outside those samples C restarted unexpectedly during a software lid
wake and immediate resuspend on 0107. No panic record. Read-only FAT,
exFAT and ext4 checks passed after journal replay. Signed installation
and user hashes matched across export. Reproduce with external logging
before assuming reliability.

All 50 requested warm boots returned with distinct IDs, valid samples
and no failed units or autostart steps. The 10 original one-copy boots
(five before, five restored) gave 2039.55 ms median counter to usable
vs 1711.10 on 10 clean inline boots. Both had Linux input 204 and usable
205.5. Restored the original C boot area, verified the whole 16 MiB
prefix against the retained backup and matched the OS and user hashes.
B and the signed loader list were untouched. A final monitored wake,
20 s pause, sync and resuspend kept the same boot and USB guard.

**Overlap replication on restored C/C.** Same Linux replay code as
`dd2a38e` with the signed packs1 manifest and side-file hashes and
no hwdb cache. One warm-up, six retained per policy in reversing order.
CPU0 at 480 MHz, 40.6–42.0 °C. Load to ready ms bulk 589.02, auxiliary
overlap 569.72, serial chunks 595.66, stream 508.88, both 498.55
(495.31–503.72). Paired savings 85.55–93.51. Full oracle 849.30 →
761.31. Process CPU increased 137.74 → 145.37. Read/decode intersection
127.28 ms. The loader needs independent I/O to achieve any firmware overlap.

| Evidence | Result | Limit or next check |
|---|---|---|
| Three spares, matching TF1 pairs | All 2 GiB, 2,038,780 KiB Linux, 32 MiB memory pass each. Lid-closed Linux input/usable ms A 204/206, B 204/205, C 203/205. | [Restored Card C](../../docs/PROVISIONING.md#card-c-transfer-and-return-to-matching-installations) passed on B → A → C → A → B → C. All three returned to their original pairs and prefix hashes. Fourth unit pending. |
| Recovery and [ordinary updates](../../docs/OFFLINE_UPDATE.md#two-kernel-builds-on-layout-a) | Exact reader restore on C, 16 MiB matched, physical D-pad confirmed. Signed packs1 → slab → packs1 changed KERNEL, DTB, overlay and SYSTEM, preserved prefix and state. Usable 212/207 ms. | Same 7.0.11 ABI. [Reader change and restoration](../../docs/PROVISIONING.md#live-probe-decision-for-the-three-spares) passed. Held recovery worked on B at reboot and A from power-off. Physical power cuts and selector repair still need a separate trial. |
| [Separate RAM record](../../docs/PROVISIONING.md#live-probe-decision-for-the-three-spares) | Legacy MMC needs DRAM. SID and corruption checks passed in isolation. No writes to SPL. | Live detection and SD negotiation stay. Need bounded SRAM reader, training fallback and measured cold win. |
| Kernel headroom | 10,209,151 bytes loaded, 17,563,981 screened. Two matching builds and 21 ARM checks across 512/1024/2048 MiB, including 65,011,712-byte synthetic frames on three candidates. | Wide and inline booted the signed 62 MiB fixture on 2 GiB B and passed memory stress and signed return. Smaller devices remain simulated. Check live staging space and exact signed pairing. |

Card C in B (primary) and C, packs1, USB powered, Wi-Fi down, 99–100%
discharging under the 70% policy, lids closed. Twenty distinct warm
boots per board with
`bird-bench.py boot -n 1 --settle 15 --clock` and identity and power
checks between boots. No invalid samples, failed units or autostart
failures. All times in ms. The counter origin remains uncalibrated.

| B warm control | Median | p25–p75 | Range | Median 95% interval |
|---|---:|---:|---:|---:|
| ARM counter minus Linux | 1766.96 | 1766.73–1767.32 | 1765.71–1768.18 | 1766.78–1767.26 |
| Linux to input | 203 | 199–203 | 197–205 | 200.5–203 |
| Linux to usable | 204 | 201–205 | 199–207 | 202–205 |
| Linux to storage | 651 | 646–655.75 | 642–669 | 646.5–654.5 |
| Linux to application | 5240 | 5210–5285 | 5160–5400 | 5215–5270 |
| Counter to usable | 1971.22 | 1968.54–1971.99 | 1966.59–1975.18 | 1968.68–1971.84 |

| C warm control | Median | p25–p75 | Range | Median 95% interval |
|---|---:|---:|---:|---:|
| ARM counter minus Linux | 1837.4 | 1825.9–1848.8 | 1811.8–1862.6 | 1827.7–1846.5 |
| Linux to input | 203.5 | 200–204 | 199–206 | 201.5–204 |
| Linux to usable | 205 | 202–206 | 201–208 | 203.5–206 |
| Linux to storage | 650 | 649–654.25 | 642–660 | 650–652.5 |
| Linux to application | 5270 | 5240–5275 | 5200–5340 | 5245–5270 |
| Counter to usable | 2040.9 | 2030.9–2054.8 | 2017.8–2067.6 | 2031.7–2053.5 |

Descriptive bootstrap intervals, 20,000 resamples per metric, Python
Random(1212). Retained all 1.5 IQR outliers. B had two low offsets
(1765.71, 1765.73) and a 5400 ms application result. C had application
results of 5330 and 5340 ms. The 70.4 ms offset difference between
boards uses identical loader bytes. Keep measurements paired by board.
The first transfer boot on B gave Linux 199/201/651/5590 and offset
1856.58. It is separate from the warm series.
No externally timed cold pairs. Measure the control twice per pair
first, fix the tolerance from paired differences and instrument
resolution, then alternate in ABBA blocks on B with Card C. Keep
each board separate. Require a clear cold improvement or exclusion of
meaningful cold regression, plus 20 warm boots each, memory, recovery,
queued selection, cancellation, gameplay, return and shutdown checks.

**Matched-card warm screens on B.** Card C, packs1, same protocol
as above. Each row covers 20 distinct valid reboots, zero missed
markers, failed units or autostart failures. Each loader change had
a fresh Mac backup and a full prefix comparison before reboot. The
reader change to wide required power removal. Direct and inline used
the on-device lab procedure. Battery readings declined from 98% to
95% across these three blocks. Restored control ran at 98–99%.
Times in ms. Offset is ARM counter minus Linux. Input through app start at Linux. The last four columns
describe counter to usable with the same bootstrap as above.

| Build | Offset | Input | Usable | Storage | App | Median | p25–p75 | Range | Median 95% interval |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Wide 7b7ddd64 | 1811.66 | 202 | 204 | 648 | 5265 | 2016.07 | 2015.02–2016.62 | 2009.31–2018.16 | 2015.58–2016.59 |
| Direct c87e6cbd | 1792.23 | 201 | 202.5 | 650 | 5255 | 1994.77 | 1993.36–1996.22 | 1989.18–1998.57 | 1993.96–1996.05 |
| Inline 250f2996 | 1441.98 | 202 | 204 | 652.5 | 5255 | 1646.31 | 1645.19–1646.85 | 1641.86–1649.24 | 1645.58–1646.80 |
| Restored e739931c | 1767.02 | 202 | 204 | 650.5 | 5260 | 1970.78 | 1968.34–1972.00 | 1964.96–1973.26 | 1968.42–1971.71 |

Retained outliers for wide were input 196/198, usable 198/199 and
counter to usable 2009.31/2010.57. Direct had none. Inline had offset
1443.28, two input 198, two usable 200, storage 694 and counter to
usable 1641.86/1642.23/1642.68. Wide was 44.85 ms slower than the
first control, direct recovered 21.30 ms and inline another 348.46 ms.
These intervals describe within-block scatter. They exclude between-run
effects such as removing power or reseating the card. Keep all three
experimental. After reader restoration the single outlier was storage
at 672 ms. The two control medians differed by 0.44 ms. Inline was
324.47–324.91 ms faster across the two comparisons. No externally
timed cold start or repeatable memory benefit is established. A separate
[closed-lid game check](../../kernel/uboot-fast/README.md#closed-lid-checks-on-the-live-probe-builds)
on restored control had one unexpected restart after return. All
three filesystems and original data verified. With kernel events streamed
to the Mac, B passed three idle wake cycles. B and C each passed three
game cycles on their own cards, including immediate resuspend through
the original provider. The B with C repeat stopped before gameplay
when SSH declined the verified key. Recovery and filesystem checks
passed. SSH worked again on all three matching pairs. Capture server
logs during the next transfer. The restart remains unexplained.

[Isolated decoder tests](../../kernel/uboot-fast/README.md#separating-decoder-layout-from-the-limit)
on B at 480 MHz found less than 0.13 ms difference between limit pairs
on the same code. Shifting wide code by four bytes saved 74.71 ms.
Inline varied by less than 1 ms across eight placements. Recheck
alignment in instrumented builds before interpreting stage times.
The [offline timestamp build](../../kernel/uboot-fast/README.md#offline-control-with-stage-timestamps)
kept eight-byte alignment and passed all three guest maps. Stage
intervals in bird-bench still need an instrumented hardware trial.
These Linux CPU times cannot establish a boot gain. The
[signed interruption tests](../../docs/OFFLINE_UPDATE.md#two-kernel-builds-on-layout-a)
passed 162 worker exits across nine signed pairs, including 36 during
selector repair, 18 during reversion and 36 during accepted OS repair.
Lid3 passed all 18 again after private HTTPS and ZIP delivery.
Actual power loss and physical selector repair remain open.

The current kernel used about 382.2M guest decoder instructions on
control versus 45.7M inline. Direct placement removed a 17,637,384-byte
copy (13.23M guest instructions). The exact signed slab size fixture
passed all nine loader/map combinations, including first and configured
storage with extracted SYSTEM libraries. A separate private headless
check on packs1 held 192 MiB in tmpfs, loaded the local GB test through
its Gambatte pack, received 61 frames and 61 input polls, serialized and
restored 26,858 bytes in memory, then unloaded on each map. This bypassed
RetroArch, physical input and display. No game files are distributed.

Prioritize cold A/A then paired control versus inline with the same
card. Direct placement and inline copies both require loader maintenance.
Next measure SPL and BL31 success logging while retaining diagnostics. The serial estimate is
28.3 ms before overlap. Defer separate RAM caching until pre-training
reads and recovery are proven. Kernel trimming, LZ4 encoding, matched
DTB, overlay and SYSTEM changes can come through the OS path. Keep
post-Linux service work separate. No candidate is frozen or released.

### Layout A boot and update gate (2026-12-13)

On clean STORAGE the override symlink had no destination. The hwdb
helper conservatively rebuilt on every boot. Creating just that known
empty directory lets the existing verified cache work. Unknown inputs
still take the stock path. No launcher, loader, kernel, DTB, SYSTEM or
early service changes. First cache fill on the signed trial reached
applications at 5310 ms. The 2,254,904-byte cache restored the same
12,531,497-byte database. The stock OS with only the missing directory
created independently reached 3705 ms median on 20 hits.

B with B, e739931c, 2 GiB, Linux 7.0.11, USB powered and Wi-Fi down.
Twenty distinct warm reboots per column with bird-bench --clock and
15 s settle. Left is the installed v6.23-full (fc7b9924), right the
signed v6.23-hwdb lab derivative (d87923d4) after fill. Times in ms
from Linux unless specified. Brackets show p25–p75.

| Milestone | Original | Trial |
|---|---:|---:|
| ARM counter minus Linux | 1768.31 | 1770.29 |
| Counter to usable | 1970.61 [1967.81–1972.44] | 1973.66 [1971.02–1975.33] |
| Overlay start / unpack to free | 152.23 / 17.16 | 152.19 / 17.15 |
| Launcher / input / usable | 199.5 / 200.5 / 202.5 | 201 / 202 / 204 |
| PID 1 to usable | 7.34 | 7.46 |
| SD partitions / storage ready | 243.59 / 655.5 | 246.51 / 662 |
| hwdb duration / D-Bus ready | 2488 / 4826 | 634 / 3222 |
| Applications | 5275 [5258–5308] | 3730 [3698–3740] |
| Volume applied | 5925 | 4310 |
| Modeled wait after 2 s navigation | 3074 | 1526 |

Counter-to-menu ranges were 1966.24–1975.06 and 1967.79–1977.23.
Applications ranged 5200–5550 and 3640–3830. Kept the two slow
initial control samples with late entropy and D-Bus. The +3.05 ms
warm menu shift precedes hwdb. Do not count an interactive boot win.

Re-selecting full with both trees present (5 more boots) gave 1971.71
counter to menu, 204 Linux to menu and 3710 to applications. The BIRD
check took 123.02 ms originally, 130.82 on trial and 130.88 on full
with both trees. Keep the extra verification and recovery window.
After retirement and removal of the test cache, ten restored boots
gave 123.43 for that check, 1972.43 counter to menu (1966.41–1974.68),
204 from Linux and 5280 to applications. All 80 distinct warm samples
including handoffs and cache checks had input by the usable marker,
running systemd and no failed units or autostart steps.
The cause of the small pre-Linux shift is still unknown.
No LED, visible frame, physical button or cold timing was taken.

Single idle samples in KiB gave available 1,853,152 → 1,846,028,
summed process PSS/USS 75,396/49,808 → 76,739/51,976 and launcher
956/952 → 952/948. No repeatable memory or energy conclusion. Battery went
from 95% to 92% with the 70% policy active. The candidate passed a
32 MiB memory test and the ARM launcher harness with simulated input.
On return to full, four GB
sessions on B/B with volatile save paths kept the same boot ID and
selection, including three state reloads. Evdev to KMS log was 2633 ms
first and 1502–1607 on reload. Automatic exit to menu marker was 851 ms
then 487–531. Asleep input produced no launch. Used the existing
software wake path with the lid closed. B returned to its exact
original release, prefix, user hashes and empty cache state.

The signed update changed the helper, release bindings and inventories.
A trusted Mac fetched one direction over private HTTPS and imported
the return ZIP locally. B verified the OS signatures again over USB. Keep
the TUF cache and trust pins off-card. B reported June 2024 and lacked
the client dependencies. This does not establish unattended device OTA
or GitHub availability. Deterministic overlay timestamps now reproduce
the build manifest on repeated host builds. Keep gzip for now. A guest
Zstd overlay saved 43,178 bytes but requires changes to the release and
development paths and has no measured device benefit.

Process exits kept filesystem caches alive. Killing an ARM64 Linux
guest at activation exposed lost FAT chains and an exFAT directory
checksum error even with file and directory fsync. Flushing only at
tree boundaries still lost clusters. The installer now flushes each
affected volume around publication and retries failed flushes.
Each of packs1 ↔ slab and full ↔ lid1 passed 12 guest resets after
the normal FAT preen, retry and return. Each set had three stale
free counts, no lost chains and clean exFAT. Complete
8 GiB A images with 128 and 192 MiB BIRD passed two further activation
resets, signed round trips and final filesystem checks. B also passed
the round trip on isolated RAM-backed FAT32/exFAT with matching test
state. These checks cannot reproduce a card controller losing power.

On private HTTPS and browser ZIP, both pairs restored a torn
selector, missing kernel and corrupted SYSTEM after acceptance. The
reader used an external signed receipt to reacquire the exact variant
after TUF root rotation. Release, STORAGE and user files matched.

An earlier RAM rehearsal on B/B ended in an orderly shutdown at
936.81 s. The initial lid event at 1.64 s precedes the optional USB
policy bind near 5.5 s. Stock checks battery status and missed USB
while discharging above the charge cap. Its 900 s timer fits the
shutdown. The original caller was not logged. This does not explain
the earlier B/C restart.

Signed lid1 (92d4155e) used the verified USB policy during early
suspend. Five warm boots and five controls passed. The last trial
retained its boot ID, closed lid, blank panel and 70% policy at 967
and 1004 s. Both versions blocked in pactl before grabbing input.
One control missed /var/run/lid-closed.flag during tmpfiles setup.

On B/B, lid2 moved flags to /run, grabbed input and blanked before
waiting for real audio. Deferring the client's randomness wait moved
kernel readiness from 4552 to 5132 ms and apps from 5270 to 5660
(five warm boots each). Lid3 (d179a403) overlapped that wait with
blanking, targeted the user Pulse socket and bounded mute/unmute.
Wake cancels the pending suspend. Keep the original late provider.

Closed lid, same full OS, both trees present, warm bird-bench --clock.
Medians in ms from Linux unless specified. The last input grab is
the start time of the last evtest child, a proxy adjacent to blanking.

| Milestone | Restored full (5) | Signed lid3 (20) |
|---|---:|---:|
| ARM counter to usable | 1972.45 | 1973.73 |
| Input / usable / storage | 203 / 204 / 662 | 202 / 204 / 657 |
| Kernel randomness / applications | 4559 / 5290 | 4545 / 5300 |
| Volume applied | 5920 | 6095 |
| Last input grab (s) | 34.66 (34.56–34.78) | 2.36 (2.34–2.39) |
| Start of shutdown delay (s) | 34.96 | 6.45 |

All controls timed out in pactl. All trials had three grabs, mute,
panel off, one CPU online and a protected timer. Software wake
restored level 250 in 620 ms and resuspend worked. Isolated provider
checks covered wake during the wait and mute. With the same empty
hwdb override and five cache hits each, applications reached 3740
on both and volume 4290 vs 4470. Keep the later volume marker as a
cost to check at first audible output. No menu speed claim. Retain
boot 13 at 3393.75 ms counter to usable. Its counter offset was
3188.75 vs 1769.86 median with a 5.5 µs sample window. Linux reached
usable at 205, SD partitions at 243.23 and FAT check took 131.55.
Investigate the pre-Linux interval with stage ticks. The restored
full build retains its original early suspend behavior. Changing
the canonical control-path check requires a new verified release
before deriving dev-current. Darwin passed 108 host tests and 12
focused checks after integration, no skips.

**Review before provisioning users**

1. Keep live detection and exceptional reader-only loader maintenance.
   Screen inline and its 62 MiB windows on real smaller RAM before
   choosing a ceiling. The control permits only 17,563,981 compressed
   bytes. Prefer [192 MiB or larger for new BIRD volumes](../../docs/OFFLINE_UPDATE.md#two-kernel-builds-on-layout-a)
   if supporting consecutive maximum builds. The opt-in 192 MiB image
   trades 64 MiB of DATA for staging space and moves p2 from sector
   294912 to 425984. The loader and boot files matched. Verify boot,
   card mode and host readers. Never resize existing media in place.
2. Keep a single selected release with the old verified pair until
   explicit acceptance. A bad first boot can require an external reader.
   Decide whether this suffices or a device-resident recovery path is
   required. After retirement a reader can restore the same signed
   build with a matching installed manifest or marker and verified
   files. This cannot undo a bad release or fix filesystem damage.
   Keep DATA and shared ext4 STORAGE outside OS replacement.
   Gate future kernel/module ABI and schema changes on migration
   and recovery tests with both versions.
   Current trials cover 7.0.11 and schema 1 only.
3. Before public delivery resolve signing and trusted time below. Batch
   physical validation into one session. Measure LED to responsive pixels,
   first press, game video, return and shutdown on matching cards, then
   control versus inline with stage timestamps and transferred-card logs.
   Repeat B with C under monitoring. Use separately confirmed disposable
   media for actual power cuts, reader repair, held recovery, first use
   and post-update checks of settings, Favorites, saves and states.

### Pre-release architecture register

Difficulty is the cost of changing the decision after people install.
Effort is the size of the prerequisite. No publication is authorized.

| Decision and reason | Difficulty / effort | Evidence and next gate |
| --- | --- | --- |
| [Clean STORAGE](../../docs/STORAGE.md) to exclude identities and exhaustion | Critical / medium | 211.03 → 20.98 MiB allocated. Offline reclamation saved 114.4 MiB on 21 exact matches. Allocated PSP + DS and growth fixture retained 61.4% blocks and 91.8% inodes. Fresh A after 20 boots had 227.3 MiB and 16,183 inodes free. Confirm standalone setup and endurance. |
| [Use A for fresh media](../../docs/CARD_LAB.md) to avoid fixed SYSTEM ceilings | Critical / medium | Same spare, 20 valid boots each. A/B/C counter to usable 2037/2035/2042 ms. B cannot stage safely. C reached storage and apps 20.5/75 ms before A but added no selector recovery despite a successful physical p2 → p3 transition. Current-build control and fresh A both reached usable at Linux +205 ms. Verify power cuts and Windows/Linux readers. |
| [Provisioning and recovery](../../docs/PROVISIONING.md) preserve live SD negotiation | Critical / large | Spare e739931c used live DRAM detection. Matched kernel memory to controller and tested SID record in RAM. Power-off and restart confirmed, 623 ms to last USB reply, Linux usable 206 ms on restart. Reader restored exact control on spare C. Keep mutable records outside SPL. Verify cross-unit detection and recovery. |
| [Keep unavailable Favorites](../../docs/LIBRARY_INDEX.md) across edits | High / small | Missing paths, duplicates and interrupted reads tested. Physical removal and reindex of a title, edits and restoration preserved Favorites and recent files byte for byte. Verify with TF2 removal. |
| [Offline update](../../docs/OFFLINE_UPDATE.md) with a signed transition and one selector | Critical / medium | Two kernels booted on layout A. Physical A resumed after a staging refusal. A SYSTEM change preserved data and resumed retirement after disconnect and power cycle. Keep the previous verified pair through acceptance. Signed reader reversion and same-version restoration passed on copies. Need physical power cuts, reader repair and a decision on recovery without a reader. |
| Production signing, revocation and network OTA | Critical trust / large, medium delivery / large | [Host delivery](../../docs/OFFLINE_UPDATE.md#private-delivery-rehearsal) rejected retired signers after rotation and after cache loss with an independently restored current root. B lacks trusted UTC and the client. Decide host vs on-device delivery, provision roots, secure re-enrollment, quorum recovery and OS pin rotation. |
| [Pack selection](../../docs/COMPONENTS.md) keeps IDs and dependencies stable | High / medium | Verified 32 options from 23 available packs (125,591,552 B). Verified physical Gambatte and MPV first use and offline removal with retained state. KOReader correctly refused. Require pinned archive and wider provider coverage. |
| Split minimal SYSTEM and first-use providers | High / large | Separated 35 cores and MPV, reducing SYSTEM from 414,867,456 to 372,379,648 B. Split A reached menu at 2039 ms from counter, 206 ms from Linux over 20 boots. Single first launch +73 ms versus full A. Repeat before attributing. Keep shared Python. Trace standalone assets, firmware and radio startup before further stripping. Browser assembly deferred. |
| [Profile and rename repair](../../docs/DATA_V1.md) isolate saves and states | High / medium | Six import and rename tests. Verified state import, direct and full wrapper load/save and return on hardware. Verify SRAM and per-core serialization across versions, plus standalone formats. |
| Removable libraries, calibration and exports | High / medium | TF2 library UUID and on-demand read-only views tested with simulated removal. Verify physical mount, removal and re-index at idle. Controller calibration must follow the hardware. Preserve theme sources and settings on update and reset. |
| Keep fresh account and repair paths private and recoverable | Critical / medium | Password disabled in the seed and split SYSTEM, verified on device. Clean 8 GiB fixture without keys or games. Recovery-only eject and owner-key access passed. Require keyless cold start, physical recovery buttons and protected reset. |
| Measure cold boot and decoder changes before further tuning | Low / medium | Keep live probes and diagnostic failures. Separate SD reads, decode, display, input and first game video. See warm B results above. |
| Defer launcher polish, new apps, emulator features, graphics changes and public delivery | Low / small to large | No dependency for ownership or recovery. Require separate feature validation and explicit publication authority for downloads, browser deployment, marketing and presentation. |

Prioritize physical interruption and external repair on separately
confirmed disposable media, transferred cards, host interoperability
and standalone persistence. Repeat cold start, button response, first launch,
return and power-off on the same hardware. Trial media remain outside
production and development deployment. Integrate the new layout only
with matched identity checks, signed artifacts and separate acceptance.

## Stage 13 — Native emulation architecture

Begin during Stage 12 application readiness work. Make emulation a native
birdOS capability by progressively integrating RetroArch. Retain upstream
code and existing Libretro cores wherever they serve the device well.
Success means faster, reliable play with compatible saves. RetroArch can
remain the runtime indefinitely.

**First source milestone · 4cfec4f.** The [H700 recipe](../../tools/retroarch/README.md)
reproduced identical control bytes twice and matched installed features
and 27 direct libraries. A KMS trial without Wayland, FFmpeg or SSA had
17 direct libraries. On C all seven isolated Gambatte launches passed
state, input, PCM and exact return checks. Three warm repeats each
reached short continuous dispatch cadence in 1004 vs 987 ms. Ranges
overlap and the trial had a worse pacing tail. No promotion. Test native
config layers before replacing any part of the generator.

1. **Shorten the launch path now.** Use direct-KMS RetroArch and Gambatte
   as the control. Trace queued selection through provider checks, scripts,
   settings, core load, first content, input and audio. Identify which
   dependencies must be ready at each step. Compare verified settings reuse
   with first use and invalidation. Avoid moving waits into gameplay.
2. **Simplify the handoff.** Let birdOS own launch intent, settings policy,
   save locations and lifecycle. Keep emulation outside the launcher.
   Reuse the existing provider contract. Replace duplicate discovery or
   setup with explicit inputs where measured. Keep one owner for input,
   display and audio at each transition. Preserve exact return and recovery.
3. **Specialize incrementally.** Reproduce the current RetroArch build from
   pinned sources. Challenge inherited menus, assets, backends, discovery
   and dependencies. Compare configuration, patches and deeper changes.
   Use the A53 optimizer on measured hot paths and validate on
   the linked runtime. Test retained resources only if repeated setup costs
   justify the memory, idle power, crash isolation and state reset risks.
4. **Review every supported core.** Prioritize by measured cost. Investigate
   instruction dispatch, code generation, memory layout, NEON, rendering
   and audio. Keep a proven generic implementation where specialization
   offers no benefit. Record results per core and share findings across systems.
5. **Validate each change.** Use §12.14 and matched first and repeat
   launches. Verify accuracy, controls, overlays, pacing, audio, saves,
   states, suspend, reconnect, signed updates and rollback. Keep the prior
   path available for incompatible state. Consider a new host, component
   or core only when it solves a demonstrated limitation. Avoid title forks.

## Stage 14 — Independent birdOS system architecture

Start alongside Stages 12 and 13. Choose work by how well the whole
RG34XX-SP experience fits together, from power-on through content, sleep,
resume, updates and recovery. Keep the performance and promotion rules
above. Track costs across the full journey when work moves between layers.

Independence means birdOS can select, reproduce, assemble, update and
support its system without requiring an opaque prebuilt ROCKNIX SYSTEM.
Retain valuable upstream code, hardware support and patches with provenance.
Identify any unavoidable binary inputs and their redistribution constraints.

**Start from the [measured provider boundary](../../docs/BOOT_TO_GAME_HANDOFF.md#ownership-and-elimination-order).**
The rebuilt frontend still links against the extracted ROCKNIX SYSTEM.
Declare a matching SDK and runtime closure, including the dynamically
loaded core, Mesa and ALSA PipeWire modules. The game trial retained
Wayland client and X11 mappings. Prove a clean isolated root can boot
and launch without accidentally resolving files from the original image.

1. **Trace one working path.** Follow a game from selection through the
   source-built RetroArch control, play, save, suspend and return. Identify
   who builds, configures and runs each dependency. Verify the current build
   against [the historical audit](../../ROCKNIX_AUDIT.md) and the live manifest.
2. **Own one component end to end.** Reproduce its sources, patches, ABI,
   assets and runtime loads. Integrate through [component sets](../../docs/COMPONENTS.md)
   where applicable. Prove that a clean build can supply it independently.
   Keep the known-good provider available during comparison.
3. **Expand by shared dependency.** Define who controls device resources,
   service readiness and lifecycle transitions. Assemble a test root from
   declared inputs. Check it against the current system for Play, Listen,
   Read, Watch, connectivity and recovery. Expose remaining dependencies.
4. **Gate migration.** Prove signed upgrades, interrupted-update recovery
   and data compatibility on isolated media before changing installations.
   Keep the current layout and release process until separately accepted.

Stage 12 owns performance evidence. Stage 13 owns emulation behavior.
Stage 14 owns system composition and the interfaces between components.

## Candidate report gate

Before editing, inspect and state the active critical path. Acquire and seal a
baseline, add focused tests, compile release/profile final-root and early
launchers where applicable, and run affected launcher, catalog, boot-frame,
storage, supervisor, application, content, persistence, controls, brightness,
PortMaster, deployment and reproducibility tests. Run the retained fixed-
fallback tests when a candidate actually touches that deferred boot contract.

Report syscalls, framebuffer bytes, host dynamic instructions, ELF sections,
binary size, PSS/USS, tasks, wakeups and IRQs separately from RG34XX-SP timing
and calibrated energy. Preserve menu/navigation/paging/actions, Favorites,
asynchronous storage, exactly one pending selection, exact return state,
reconnect, foreground recovery, all providers, networking isolation, charging,
battery, brightness, suspend/resume, shutdown and verified host card recovery.
