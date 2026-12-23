# What the next screen actually waits for

**Analysis only, source snapshot [eeb5636](https://github.com/danielbuva/birdOS/tree/eeb5636).**
Numbers come from earlier linked trials, not this source review. A timeout
is a bound, not a measured delay. “Unmeasured” means no matching interaction
measurement was found. These are not claims about installed state.

Keep the first responsive frame, actual result, and durable completion
separate. A screen can say “saving”, “connecting”, or “preparing” early.
It must not say “saved”, imply network access, or signal that a card is safe
to remove until that is true. Background work must not harm input, audio,
frame pacing or wake.

## Games and applications

| Action | What waits now (source) | Evidence | What the next screen needs; safe boundary |
| --- | --- | --- | --- |
| Launch a game | [Launcher checks ROM and publishes request](../launcher/bird-launcher.c#L4738-L4769); [owner waits for selected readiness contract](../tools/system/bird-run.h#L378-L408), validates route/profile/pack and [orders kiosk and child](../tools/system/bird-run.h#L932-L974). | C warm Gambatte request-to-sound **813 → 439 ms** native vs script; separate queued boot trial **9.28 → 6.41 s** on one CPU, excluding loader/kernel. [Launch evidence](BOOT_TO_GAME_HANDOFF.md#glue-in-front-of-a-warm-game) | Keep verified ROM/provider, matching saves, input/display ownership and cancel. Run unrelated producers beside the menu. Wayland apps already start beside the compositor; don't drop the port display gate without testing its consumers. |
| Manual save state / battery save | RetroArch [captures before enqueue](../tools/system/bird-publish.patch#L950-L995), [queues write/Undo/thumbnail](../tools/system/bird-publish.patch#L714-L786); [publisher flushes, replaces and flushes parent](../tools/system/bird-save.h#L62-L138). PSP [writer](../tools/system/ppsspp.patch#L7-L40); DS [cartridge commit](../tools/system/drastic-save.c#L60-L85); OpenBOR [versioned write](../tools/system/bird-openbor.c#L290-L317). Ports can own their own formats. | C Gambatte manual compressed **26.6 ms**, raw **12.6 ms** to publication after safety changes (12 each, CPU0 at 480 MHz, null drivers, no thumbnail). [Save evidence](BOOT_TO_GAME_HANDOFF.md#mixed-save-generations) No matched total for the other providers. | Capture a coherent snapshot on the provider thread; write/thumbnail need not block play if handoff is proven. Acknowledge durability only after sync. Keep prior committed save, recoverable failures and same-slot order. |
| Manual load | RetroArch [allocates load task](../tools/system/bird-publish.patch#L1000-L1024), then applies on the game thread; PPSSPP [load and Undo](../tools/system/ppsspp.patch#L66-L85); OpenBOR [checks saved version](../tools/system/bird-openbor.c#L213-L244); DraStic [owns DS state reads](../tools/system/drastic-save.c#L350-L369). | No comparable end-to-end manual total found. | Correct bytes and successful apply gate the next playable frame. Off-thread read/decode can help only with the same owner, slot and generation. Use a pending same-title RAM snapshot where implemented; never silently restore stale or cross-provider state. Preserve Undo. |
| Leave RetroArch, including close during save | [Exit still waits for state tasks](../tools/system/bird-exit.patch#L84-L123); [scope extends live save grace](../tools/system/bird-scope.c#L590-L640). [Owner can start a detached writer](../tools/system/bird-run.h#L1118-L1131), but the frontend handoff is not in this snapshot. | B exit with/without resume state: N64 **3150 / 327 ms** (10 each); Dreamcast with state **4397 ms**, range **4333–5866** (3); PS1 **1286 ms** (2); GB **126 / 128 ms** (10 each). [Return traces](RETURN_PATH.md#where-retroarch-spends-its-exit) | Menu needs the display/input and a safe snapshot handoff, not compression or thumbnail. Keep cartridge-before-state order, atomic claim and one ordered writer. Relaunch sees newest RAM state, low RAM falls back to synchronous save, power loss before sync leaves last committed state. |
| Leave PSP | [Owner waits for process and remaining scope](../tools/system/bird-run.h#L975-L1007) before [kiosk cleanup](../tools/system/bird-run.h#L1118-L1131); [PSP owns separate paths](../tools/system/bird-run.h#L275-L301). [Slot/Undo writes](../tools/system/ppsspp.patch#L7-L40) and memory-stick saves are distinct. | No matched PSP exit split found. | After display/input release, unrelated log copies needn't gate menu. The [resume point](RECENT_GAMES.md#psp-games-go-on-too) goes through the same queue, other writes do not. Test close during explicit save, then immediate relaunch. |
| Leave DS | [Common scope wait](../tools/system/bird-run.h#L975-L1007); [starter reaps its mapper](../tools/system/start_drastic.sh#L145-L149); [DraStic retains dirty cartridge image if commit fails](../tools/system/drastic-save.c#L60-L85). | No matched exit split found; [C trial requested](RETURN_PATH.md#needs-c). | Mapper/panel/controls must be released; cartridge needs a verified commit or recoverable handoff. A process exiting or a state file staying unchanged is not cartridge durability evidence. |
| Leave OpenBOR | [Native provider](../tools/system/bird-run.h#L866-L888) ends before [scope/kiosk release](../tools/system/bird-run.h#L975-L1007); [OpenBOR owns versioned saves](../tools/system/bird-openbor.c#L290-L310). | No matched OpenBOR exit split found. | Release input/display without moving script-owned writes blindly. Preserve per-PAK identity, pinned archive descriptor and version checks before deferring anything. |
| Leave native ports / PortMaster | [Owner waits for scoped child/display](../tools/system/bird-run.h#L932-L1007). PortMaster already [hands ordinary radio teardown to background work](../kernel/rocknix/stock-root/run-content.sh#L2960-L2992); [ambiguous fallback retries synchronously](../kernel/rocknix/stock-root/run-content.sh#L1735-L1767). | No matched port exit split found. Retry intervals are not timings. | Keep scoped input/display drain and port-owned saves. A new network claimant must serialize behind the old token. Measure fallback before removing a wait that may be protecting ownership. |

## System and card

| Action | What waits now (source) | Evidence | What the next screen needs; safe boundary |
| --- | --- | --- | --- |
| Shutdown | [Supervisor blanks early, waits for active save jobs and rechecks unresolved claims](../kernel/rocknix/stock-root/supervisor.sh#L157-L202), [requests poweroff](../kernel/rocknix/stock-root/supervisor.sh#L261-L282). [PID 1](../tools/system/bird-init.c#L640-L708) still terminates, syncs and unmounts. | No matched request-to-dark and request-to-poweroff pair for this source. The host [2 ms writer launch](RETURN_PATH.md#saving-behind-the-menu) is not a shutdown time. | Can't move durability past poweroff. Keep early blank and relight/report failures; don't conflate “dark” with “safe to cut power”. Keep prior config checkpoint on failed replacement. |
| Restart | [Separate reboot client](../kernel/rocknix/stock-root/supervisor.sh#L211-L215) and [finish-saves gate](../kernel/rocknix/stock-root/supervisor.sh#L237-L258), then PID 1 as above. | No matched request-to-reset result; warm boot duration is not this wait. | Same save/config durability before reset. New boot must not read mixed configuration. Let the user know if reboot is refused. |
| Standby | [Backlight off before mute, CPU park and event wait](../tools/system/bird-standby.c#L725-L751); [timed shutdown waits in the dark for owner and writes](../tools/system/bird-standby.c#L694-L722). | C isolated software dispatch: **23 ms** to blank; **214 ms** to CPU0/GPU powersave. [Trial](BOOT_TO_GAME_HANDOFF.md#software-standby) | Keep blank early and foreground pause exact/cancellable. Waking cancels a shutdown wait, not a live writer. Keep HDMI/charge protection and refuse when ownership is unknown. |
| Wake | [Release grabs, unpark, restore sticks/app, panel and audio](../tools/system/bird-standby.c#L628-L658); low levels keep the 50 ms panel strike. | C isolated software dispatch: **262 ms** to panel on; **287 ms** ready. [Trial](BOOT_TO_GAME_HANDOFF.md#software-standby) Cold-start improvement of ~50–55 ms is a [different device trial](../DEVICE_PROFILE.md#launcher-menu). | Correct panel and input gate readiness. Don't resume unrelated jobs or remove the low-level strike for speed. Optional diagnostics can follow, not steps needed to regain controls. |
| Settings change | [Option processing and flush](../tools/system/settings.patch#L20-L62); [launch owner checks required settings](../tools/system/bird-run.h#L411-L443). [Battery settings handoff](../kernel/rocknix/stock-root/supervisor.sh#L498-L507) and [transactional config checkpoint](../kernel/rocknix/stock-root/bird-save-config.sh#L91-L129) are separate. | No matched setting-change time found. | Show edits immediately; preserve next-launch read-your-write, ordering, unexplained preference fields and failure status. Don't reapply a stale setting after a newer choice. |
| Favorites | [Draw first, then write on launcher input thread](https://github.com/danielbuva/birdOS/blob/8732aaed740e2fd8f9b49808e363b25a4df7b097/launcher/bird-launcher.c#L5358-L5413); [file sync, rename, directory sync](https://github.com/danielbuva/birdOS/blob/8732aaed740e2fd8f9b49808e363b25a4df7b097/launcher/bird-launcher.c#L3405-L3429). | No matched favorites sync or input-gap measurement yet; see [guest timing plan](#favorites-queued-input-experiment). | First feedback already precedes disk, but next input can wait. If quantified, one coalescing owner can use generations, dirty state and an exit boundary. Keep double-toggle, selection and rollback semantics. |
| Volume | [Controls dispatch helper and OSD](../kernel/rocknix/stock-root/bird-fixed-controls.c#L654-L669); [helper takes one lock, applies gain, persists setting](../kernel/rocknix/stock-root/bird-volume.sh#L99-L128); launch restore already [overlaps provider](../tools/system/bird-run.h#L960-L985). | No matched key-to-gain/OSD time. Hold-repeat is not response latency. | Keep actual gain, sink and key order correct. OSD mustn't advertise stale gain after device change. No need for additional foreground persistence wait; keep standby mute and the latest value through shutdown. |
| Brightness | [Direct live panel read/write, then OSD](../kernel/rocknix/stock-root/bird-fixed-controls.c#L702-L719). | No matched key-to-light number. | Panel write is the result. Keep low-end steps and order with standby; OSD and logging can run separately. Don't infer a card wait from the boot/wake path. |
| Wi-Fi / opening PortMaster | In source, not installed: PortMaster opens at once and Wi-Fi connects beside it (`start_network_behind_portmaster`); its first download waits (`tools/system/portmaster-sitecustomize.py`). Its compiled files are kept in `/storage/.cache/portmaster-pycache`. [Wi-Fi starts services/radio](../kernel/rocknix/stock-root/bird-network.sh#L252-L321), [then activation and optional retry](../kernel/rocknix/stock-root/bird-network.sh#L419-L492). No saved profile skips association wait. | C, build 13, four opens: Wi-Fi took **4.9, 10.5, 11.4 and 14.7 s** before PortMaster started, then about 7 s to its menu. Loading its Python code alone: **5.5 s** without kept files (n=1), **1.75 s** with (n=2, isolated). The new path as a whole is not timed yet. | Local UI does not need DHCP; downloads do. PortMaster checks for updates before its menu at most once an hour, and that open still waits for Wi-Fi, on its own screen. Preserve profile/no-link behavior, owned stop/retry and cancel. |
| Bluetooth / pairing | [On-demand D-Bus → BlueZ bus name → audio refresh → agent](../tools/system/bird-init.h#L198-L210), [readiness wait](../tools/system/bird-init.c#L274-L311). | No matched pairing/first-input number. Prior C attempt lacked an adapter; not a device pass. [Supervisor notes](SUPERVISOR.md) | Settings can say “starting”; reliable pairing needs the agent and connected input/audio before success. Preserve saved pairings, keep off boot path and don't fake readiness. |
| Library refresh after adding games | [Supervisor schedules idle I/O scan after nominal 8 s, waits out content](../kernel/rocknix/stock-root/supervisor.sh#L755-L786); [indexer publishes complete catalog and repairs/cache-matches the inventory](../bird-library-index.py#L583-L634). | Index logs elapsed and paused time; no matched add-to-visible device number found. 8 s is a deferral, not scanning time. | Already background. Old rows stay browseable; publish complete catalog and preserve selected paths/favorites across generations. Don't steal play-time I/O to make a cosmetic list fresher. |
| Install / Add to my card | [Configurator fetches missing packs, verifies bytes and emits ZIP only after complete](../site/index.html#L1216-L1254); [reader install stages and rechecks before activation](../kernel/rocknix/provision/offline.py#L835-L868). | Browser measurements cover checkbox CPU/pack memory, not install completion. [Configurator evidence](../configurator/README.md#browser-measurements) | UI can stay usable while work runs; a ZIP or installed status needs all verified bytes. Don't imply ZIP creation writes a card. Keep release compatibility, free space, verified pairs and user files. |
| Update, repair, accept / switch back | [Stage inactive files, verify, then publish selector](../kernel/rocknix/provision/offline.py#L835-L868); [accept/revert/repair flush or retire verified trees in order](../kernel/rocknix/provision/offline.py#L871-L936). | [QEMU replay](OFFLINE_UPDATE.md) shows recovery ordering, not user wait duration. | Acquisition/preflight can overlap normal use. Activation, safe removal and restart must wait for durable writes and valid selector. Keep rollback until accept and preserve saves/settings. No new raw loader write. |

## Priority by evidence and likely impact

1. **Largest measured removable wait: large RetroArch states on return.**
   N64's exit delta was **2.823 s**, not a predicted menu gain. Dreamcast's
   **4.397 s** is total with state, without a matched no-save control.
   On B measure chord → first accepted menu input and chord → durable state.
   Test immediate same-title relaunch, repeat exit, low RAM, full card,
   writer failure and power-off around publication.
2. **Largest unmeasured candidate: PortMaster startup/fallback.** Measure
   local menu and useful network separately with saved profile, no profile
   and no link. Rank a gain only after those runs.
3. **Already measured sub-second improvements: launch and wake.** The prior
   Gambatte launch gain was **374 ms**, the prior software resume gain
   **540 ms**. These are not additional savings to sum. Profile remaining
   waits on the integrated build and keep matched first input/picture/sound.
4. **Unmeasured tails:** exit log copy after display release, favorites'
   syncs, settings, and card acquisition/verification. Measure first
   feedback and actual completion on the same build and card. Move only
   work the immediate consumer does not need; reject higher input latency,
   lost saves or weaker recovery.

No handheld, card, release or build default was touched in this review.


## Favorites queued-input experiment

**Analysis / host compile verified, guest replay pending.** Source snapshot
[8732aae](https://github.com/danielbuva/birdOS/tree/8732aaed740e2fd8f9b49808e363b25a4df7b097).
The launcher handles a favorite as an H700 action boundary, flushing previous
navigation and synchronously returning through the same input handler. Its
[single-thread drain](https://github.com/danielbuva/birdOS/blob/8732aaed740e2fd8f9b49808e363b25a4df7b097/launcher/bird-launcher.c#L7379-L7499)
reads the next evdev record only after that call returns. The
[profile event start](https://github.com/danielbuva/birdOS/blob/8732aaed740e2fd8f9b49808e363b25a4df7b097/launcher/bird-launcher.c#L1938-L1962)
therefore does not capture queued time before read. The present
[host runtime fixture](https://github.com/danielbuva/birdOS/blob/8732aaed740e2fd8f9b49808e363b25a4df7b097/kernel/rocknix/tests/launcher-runtime-host.c#L3181-L3210)
checks draw-before-create through simulated storage calls, not a real sync.
The on-card favorites file is on exFAT DATA; VFAT is an additional qualifier.

The experimental `tools/cloud/check-favorites-wait.py` uses the existing guest
SDHCI/image/volume-check helpers and the real launcher catalogue generator.
The guest-only AArch64 fixture renders into memory, delegates actual file
operations to the guest filesystem, and runs one button then one navigation
record through the real batched input handler. An independent sender on a
second virtual CPU releases the second record when the first reaches file
sync. Both processes use guest CLOCK_BOOTTIME. No fake successful syscalls,
production binary, panel or physical input device.

With the existing ARM64 guest Image (SDHCI PCI, FAT/VFAT, exFAT, tmpfs,
devtmpfs, serial and poweroff) and static ARM64 BusyBox with mkfifo/date:

```sh
python3 tools/cloud/check-favorites-wait.py Image busybox --runs 1 --rates 0 20 --entries 2
python3 tools/cloud/check-favorites-wait.py Image busybox --runs 3 --rates 0 20 5 --entries 256 --unresolved
python3 tools/cloud/check-favorites-wait.py Image busybox --filesystem exfat --runs 3 --rates 0 20 5 --entries 256 --unresolved
```

Use the rootless guest tool PATH/LD_LIBRARY_PATH and QEMU_DATA if needed. Each
sample starts from the same seeded sparse card; use the same matched catalog,
CPU configuration and guest kernel. Report median/range of first read to
changed framebuffer (upper bound at create), temp create, writes, file sync,
close, rename, parent sync, total handler, second send-to-read and send-to-
navigation-batch-return. Framebuffer check overhead is separate; no claim of
vblank or key-to-photon latency. The synthetic input timestamp is rounded
down to a microsecond; only unambiguous overlap is counted. Sender scheduling
and measurement instrumentation are included, not hardware measurements.

Write-throttled QEMU uses writeback+flush, fixed 4096-byte I/O accounting and
the given write IOPS. This is a controlled workload, not a model of SD flash
or a guaranteed flush delay. Inspect actual phase times and overlap counts;
a throttled run with no overlap cannot complete the experiment. If write
throttle does not yield overlap, an alternate disposable guest may add the
Linux device-mapper delay target for explicit write/flush delay with identical
zero-delay control. Do not change any shipped kernel defaults. Compare exact
favorite bytes, including one absent-but-valid path in the larger fixture,
absence of the temporary file, clean unmount and both read-only filesystem
checks after every sample. Keep separate from task 50 abrupt-cut durability
and from real controller/panel validation.

**Proposed; needs-owner-review.** Only if a sizable wait is measured,
evaluate one ordered, coalescing publisher with immutable canonical path
snapshots (not indices tied to a mutable catalog), generation and mounted
volume identity. Retain unresolved paths; retain the temp-write, file-sync,
rename, parent-sync order. A prior generation's failure must not revert a
newer visible edit. Before rename preserve the last complete file; after
rename preserve visible state and distinguish directory-sync failure from
lasting success. Keep explicit dirty/error status and an accountable flush
boundary for launcher handoff, standby/shutdown and card removal. Recheck
double toggles, current selection, catalog adoption, storage loss, full
volume, retry and second cuts; an async completion must not claim success
before durability. Measure input/audio/frame responsiveness and memory with
the same workloads. No launcher change or physical evidence in this patch.

Host check: Clang 19.1.7 built the freestanding static AArch64 test fixture
(585,192 bytes, unstripped). Wrapper and guest shell syntax checked; actual
generator produced a 282-byte two-row catalogue and a 13,234-byte 256-row
catalogue. The latter expected 257 favorite lines (7,707 bytes), including
one retained unresolved path. These are fixture checks, not guest timings.

### Verified guest smoke (2026-12-22; task 37)

At `ab8c129`, using the existing pinned Linux 7.0.11 AArch64
guest-only configuration, Clang 19.1.7 and QEMU 10.0.13 TCG,
the two-entry VFAT control and 20 write-IOPS sample each passed
the normal save/readback and filesystem checks. The next synthetic
input was observed queued during file sync in both samples.

| Guest IOPS setting | First feedback before create (ms) | File sync (ms) | Directory sync (ms) | Next input send-to-read (ms) |
| --- | ---: | ---: | ---: | ---: |
| Unthrottled | 0.762 | 5.930 | 1.435 | 10.884 |
| 20 | 1.063 | 63.316 | 194.764 | 263.089 |

One sample per condition, two entries, memory-framebuffer probe.
This demonstrates the queue mechanism under controlled guest delay,
not a physical screen or handheld timing. The matched VFAT/exFAT
256-entry, unresolved-path and 5-IOPS cases remain pending.
No change to the launcher or durability ordering.

### Verified guest matched matrix (2026-12-22)

At `d28b81d` with the same guest config and the reviewed exFAT
correction, the 256-entry fixture retained its unresolved path,
completed every save/readback and passed both volume checks. All
18 samples passed (three per row); next synthetic input was queued
before handler return in all 18, while 16 overlapped file sync.

| Filesystem | Guest write IOPS | First feedback (ms) | File sync (ms) | Directory sync (ms) | Next send-to-read median [range] (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| VFAT | 0 | 0.937 | 10.721 | 1.618 | 15.911 [14.134, 17.197] |
| VFAT | 20 | 0.774 | 804.850 | 193.592 | 1004.963 [1004.576, 1006.298] |
| VFAT | 5 | 1.102 | 3644.354 | 800.029 | 4450.374 [4433.765, 4470.868] |
| exFAT | 0 | 0.908 | 8.817 | 1.626 | 15.713 [14.484, 15.933] |
| exFAT | 20 | 1.133 | 794.690 | 143.582 | 944.382 [943.310, 945.343] |
| exFAT | 5 | 0.768 | 3496.148 | 594.646 | 4096.869 [4096.145, 4097.196] |

Unthrottled is QEMU's unlimited setting, not infinite device speed.
This confirms the persistence wait dominates the next-input queue gap
under deliberately delayed virtual media while initial in-memory feedback
remains early. It does not measure controller, panel, actual SD latency,
or user-perceived motion. Evaluate the previously described coalescing
publisher only with the launcher/save owner, preserving ordered durable
writes, error visibility, retained paths and handoff flush. Network gate
work is separate and parked by the board.
