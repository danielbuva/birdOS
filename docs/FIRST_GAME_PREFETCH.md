# P1: First game after power-on (analysis, host, guest-slice)

**Closed.** Main now reads the first game's files by exact list and unpacks them, after a game
can start ([SD_CARD](SD_CARD.md#needs-c)). This page keeps the trial of an earlier read of
SYSTEM's first 20 MB, which was rejected.

[Board P1](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7978701102),
review branch `dot/first-game` based on `c14b54f`. Main's next build is
frozen; the loader, panel and production kernel memory settings stay out
of this experiment. [PAPERPLANE_BOOT](PAPERPLANE_BOOT.md) reports 1.535 s
until a game could start on C (one build-13 log) vs about 0.79 s worked out
on PaperPlane B. Those endpoints are not equivalent and neither is the
first gameplay picture. No cloud measurement can establish victory.

## Treat this as one path

| Boundary | Current owner / evidence | Decision |
|---|---|---|
| Kernel and early archive | [BOOT_STAGES](BOOT_STAGES.md), [early overlay recipe](../kernel/rocknix/build-stock-root-early-initramfs.sh) | Build on the already-integrated zstd kernel, FAT gate and native release check; don't redo or relax them. |
| Select, mount SYSTEM and storage, release check | Early init, [release contract](ONE_BUILD_UPDATE.md) | Unknown, foreign, interrupted and damaged releases still require existing checks, update and recovery. No speculative pack mounting or trust shortcut. |
| Last early mark through switch-root | [pinned ROCKNIX init](https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/sysutils/busybox/scripts/init#L1330-L1378) and our rewrite | `step=done` is before the removable/restore checks, early handoff, mount moves, overlay chroot and actual exec. The 0.29 s is not proven switch_root cost. Add independent kernel marks + absolute PID1 marks. |
| PID1 setup and service start | [bird-init.c](../tools/system/bird-init.c), [service table](../tools/system/bird-init.h) | No removal of seed, machine ID, mounts or control setup. Buffer timing marks in memory; emit only after first schedule. |
| Storage/menu/input | `rocknix-automount` needs userconfig/mounts; early menu can already accept a pending request | Do not make menu later, release it from existing dependencies only with proof. No claim that moving mount checks is safe. |
| Profile and application readiness | [bird-ready.c](../tools/system/bird-ready.c), [bird-run.h contracts](../tools/system/bird-run.h) | Native profile prepare is already on main; RetroArch may start on profile contract. Other routes still need exact outputs or application contract. Keep owner checks for settings, profile files and audio. |
| First provider files and game | [existing SYSTEM sort order](../tools/system/system-boot-order.txt), [SD_CARD](SD_CARD.md) | Add missing bird-ready file to prioritized order. Experiment with moving existing bounded warmup earlier, not adding unrestricted work. Existing save ownership and verification stay unchanged. |

## Rejected candidate (historical experiment, not the service on this branch)

The shipped warmup already reads the first 20 MiB of SYSTEM after
coldplug with nice 19 and idle I/O. A request before coldplug finishes can
miss it. The candidate begins at PID1's first scheduler opportunity,
after selected SYSTEM and storage are established. Use the same byte cap
and read-only file, refuse the optional warmup if nice 19/idle I/O cannot
be verified, install inotify before checking pending requests and leases.
On a matching event, stop before the next 128 KiB userspace read. This
does not guarantee cancellation of an already-issued kernel read or
readahead. It never publishes or gates readiness, touches saves or opens
game paths. Failure/absence is logged; no fallback to normal-priority IO.
No additional cache reservation and no new long-lived process.

The current SYSTEM boot order prioritized bird-init's executable but
omitted new `usr/bin/bird-ready`; add it at existing priority. A
last-game path does not authenticate a provider/pack, so do not guess or
warm arbitrary unselected content. The existing 20 MiB scan is not a
claim all games live in that span. Page cache is reclaimable, I/O can
nevertheless compete; the candidate must be rejected if matched menu or
first-launch latency gets worse.

Next **proposed, not implemented**: if the new markers show appreciable
overlay chroot cost, compare direct guarded creation of the exact existing
base link in early init for the ordinary no-override case, using already
resident BusyBox. Preserve the original chroot fallback on unknown
namespace, user firmware or module overrides and every failure. Avoid
pre-switch orphan workers or deferring random seed/release checks. Equal
readback of GPU effective max frequency does not prove its requested
PM-QoS limit is installed; don't skip its write. No unproven shortcut is
selected here.

## Measurement

Host GCC 14.2.0: worker fixture bounds/EOF/all launch markers and
transient event, unavailable/nonregular source, no device writes.
72 offline bird-bench tests pass, including exact independent profile
contract and complete uniquely ordered early handoff markers; old captures
are still accepted with optional profile field absent. The existing
early-initramfs rewrite fixture and compiled bird-init pass. Focused suite
6 passed, 0 failed, 2 facility skips (host AF_UNIX datagram refused,
LeakSanitizer control unavailable); the latter bird-ready fixture ran
all six assertions successfully with ASan/UBSan, reporting the leak-only skip. PID1 control
setup marks record attempted setup, not proof the socket bound.

An owner on the next complete build can collect the
[same-boot baseline trace](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7978836224),
adding `bird-handoff mark=` to the dmesg filter on this review candidate.
Match the boot ID and source/build hash. Kernel monotonic early marks and
PID1 CLOCK_BOOTTIME marks have the same origin on a fresh start without
suspend; compare only such boots. Read profile, app and storage timestamps,
usable menu/input, plus press-to-first-distinct-picture for a fixed game.
Use at least five starts per arm, alternating, same unit/card/game/settings
and early queued vs fixed delayed-choice cohorts. Audio and save/load plus
return-to-menu ownership unchanged. KMS flips are not emitted photons.
No gain if menu gets later or latency worsens outside matched spread.

### Narrow slow-block synthetic guest (measured; not full SYSTEM proof)

```sh
python3 -B tools/cloud/check-first-game-prefetch.py IMAGE AARCH64_STATIC_BUSYBOX --runs 3
```

The script constructs a disposable ext4 image containing authored sorted
SquashFS bytes. QEMU TCG, Cortex-A53, two vCPUs, 256 MiB, read-only block
bandwidth 23.8 MB/s. This approximates bandwidth only; it does not model
the [SD_CARD](SD_CARD.md) sequential/nonsequential NBD command costs.
Mount the exact image and use the current idle dd vs actual candidate
worker with the same read priority/cap. The synthetic boot-files and
provider-files checks are fixed group hashes. Mark mount-ready, completion
of boot fixture reads, selection, completion of provider fixture reads.
New QEMU boot each observation, alternate late/early and 0/500 ms choice
delay. Input image hash stays unchanged; no source or signed release
data. This is not the service graph, actual first game or proof of a
full slow-card boot. The full guest remains pending the canonical
sanitized SYSTEM/early archive/fixture plus actual NBD harness; 
see [requested owner inputs](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7978789378).

**Guest results:** pinned Linux 7.0.11 archive SHA-256
`e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304`.
Clang 19.1.7 built the guest Image (7,366,664 bytes, SHA-256
`562928b0c39b9d65e1f2256b7b1c05cf4fc39bccf25b5865faa8e3b8f82494c9`,
resolved config `e8b121311e72b647a6542d765ce1f2b17c04cdf2adbdb07951f0429be7e3c938`).
QEMU 10.0.13, AArch64 GCC 14.2.0, Debian static BusyBox 1.37.0.
The guest configuration adds SMP, cgroups, virtio-blk, loop, ext4,
inotify, SquashFS/zstd with direct decompression and the deadline scheduler
to the existing grow-guest configuration. Not a production kernel.
Replayed the [combined config fragment](../tools/cloud/first-game-guest.config)
with `allnoconfig` and got the exact measured config SHA-256 again:
```sh
cat tools/cloud/grow-guest.config tools/cloud/first-game-guest.config > /tmp/p1-guest.config
# In the source-verified Linux 7.0.11 tree, with Clang/LLVM 19 on PATH:
make ARCH=arm64 LLVM=1 KCONFIG_ALLCONFIG=/tmp/p1-guest.config allnoconfig
make -j6 ARCH=arm64 LLVM=1 Image
```
Image bytes depend on the build environment; only the resolved config was
independently reproduced in this run. With the same guest kernel, existing
[supervisor guest fixture](../tools/cloud/check-bird-init-guest.sh) using
Debian static AArch64 BusyBox and glibc (not the production early archive)
also passed: all nine ordered absolute boot marks, two readiness cycles,
scope lifecycle/cleanup, shutdown post-hook and power down. No production
service graph, device or latency claim.

Five interleaved pairs per delay and per strategy, 40 total cold guest
observations; all verified authored file hashes and unchanged card image.

Median [min–max] ms. Boot reads start at mounted-ready; provider reads
start at synthetic request; total is mounted-ready to provider-file
completion (not first picture). Distinct runs have their own controls.

| Delay / strategy | Boot-file reads | Provider-file reads | Total |
|---|---:|---:|---:|
| Immediate / late dd control | 440 [440–440] | 200 [190–200] | 640 [630–650] |
| Immediate / early cancel | 290 [270–310] | 330 [330–350] | 620 [620–640] |
| 500 ms / late dd control | 440 [440–440] | 160 [140–450] | 1110 [1090–1400] |
| 500 ms / early cancel | 290 [280–290] | 160 [140–240] | 960 [940–1030] |
| Immediate / late dd control | 440 [440–450] | 180 [170–190] | 620 [620–630] |
| Immediate / early continuing dd | 300 [290–300] | 340 [330–500] | 640 [630–800] |
| 500 ms / late dd control | 440 [430–450] | 160 [140–190] | 1110 [1100–1130] |
| 500 ms / early continuing dd | 300 [290–520] | 160 [140–170] | 970 [950–1200] |

`--runs 5` selects the first experiment; `--runs 5 --candidate early-dd`
isolates placement without cancellation. In the immediate cancellation
arm all five stopped early; in the delayed arm four hit 20 MiB and one
cancelled. Initial setup/compilation failure was resolved before any
measurement (LLVM binutils missing, stale empty generated VDSO header;
rebuilt with the correct tools).

**Decision: reject both earlier warming schedules.** Although boot-file
read completion moved earlier, the immediate press-to-provider-files
interval regressed substantially; cancel-on-launch is not the cause alone,
because continuing dd regressed too. The 500 ms cohort gains do not justify
moving the immediate wait onto the player. The recommended branch restores the exact existing late dd
schedule and removes the experimental command from bird-init. The worker
is now a cloud-only helper for repeatable guest evidence. The original
measured production-mode experiment is retained in the preceding commit;
relocating it does not turn it into a production change. The remaining bird-ready sort
placement is a proposal pending matched complete SYSTEM/device acceptance.

**Final branch smoke:** relocated cloud-only helper, one pair per delay
(four new guest starts), all hashes unchanged. Immediate provider read
200 ms control vs 320 ms early (total 640 vs 620); delayed 170 vs 150 ms
(total 1140 vs 940). Same direction, not a new five-pair comparison.
The shipping service table is byte-identical to the frozen base. Only
the timing markers and the separately reviewable sort placement affect
the candidate build; no earlier readahead schedule is selected.
The final branch also repeated the supervisor fixture: nine ordered boot
marks, two readiness cycles, scope kill/cleanup, stop-post and powerdown
all passed after the experimental command was removed.

**Pinned early-input replay:** after restoring the official test-input trees
(digest `0068e64e1eef61646535f6be6fc242b55bf4a95078e5352e9a19a398aa4c66ca`),
the production rewrite ran against the exact original init SHA-256
`3473415af0cf5df44e70259c3392817b1df421a12a617ec083ec018ff51dbc48`.
Shell syntax and all five handoff marks validated, with the original
chroot and switch_root calls still in order. Success-path storage fixture
now explicitly expects the two pre-move markers; its existing failure and
success topology assertions remain unchanged. This is not an early archive
or canonical SYSTEM boot.

## A4: attribute overlap before changing the replay (experimental, host)

Current main already limits `bird-coldplug` to eleven subsystems;
`bird-dev` restores verified device records and owns live USB/hotplug
fallback. The actual pinned systemd 256.17 enumerator filters at the
subsystem directory before scanning its entries and includes matching
parents ([source](https://github.com/systemd/systemd/blob/v256.17/src/libsystemd/sd-device/device-enumerator.c#L743-L789)).
A fixed sysfs list is therefore not an equivalent shortcut. Bluetooth
restoration and crashlog also depend on the completed replay. Keep
these, the existing module/recovery/USB/RTC pathways and the user
hardware database. The existing coldplug check sees a lease only once;
a pending launch action without a lease is a possible gap but does
not prove that a four-second delay is safe for that application.

**Measurement first.** The existing bird-bench parser already retains
successful `bird-coldplug` and `bird-readahead` start/exit relative to
native PID 1. It now bounds PID 1's clock origin from the absolute
buffered boot marks and their millisecond-floor print offsets, rather
than adding main-entry as an exact offset. A diagnostic clock sample
bounds accumulated suspend by reading CLOCK_BOOTTIME around
CLOCK_MONOTONIC. No boot worker or service changes. `tune.py journey`
uses the existing same-boot first observed selection and buffer
observation, only if the diagnostic sample is afterward, suspend gap
is bounded to 1 ms, and the service has a unique successful start and
exit. It reports conservative lower/upper possible overlap of each
**logged service lifetime**, not actual CPU/IO contention, not first
photon/PCM. No row for old, suspended, partial, malformed, or failed
samples; a zero lower bound with positive upper is inconclusive. An
actual zero upper only says the logged interval did not overlap.

**Host:** 76 bird-bench tests passed; focused journey overlap and join
fixtures passed (edge/uncertain, no overlap, missing/suspended/early
capture and legacy behavior). Full A53 test file had 37 passes, two
facility skips and one existing clang-not-installed error in the fresh
managed VM. No target latency result or selection.

**Next owner capture:** copy a new `bird-bench` clocked boot sample
*after* the first observed game buffer, same boot/release and matching
launch record, alongside exactly the current subsystem-filtered
`udevadm trigger --dry-run --verbose` list from a separate diagnostic
boot; dry-run only, no real trigger added by this measurement. Compare
immediate queued and deliberately delayed choices, at least five
alternating starts per arm with identical card/game/settings. Measure
service-event counts, daemon/trigger CPU separately, menu/app/profile
readiness and request→first picture/audio; verify USB/BT input and
recovery, save/resume, removal/return. A distinct unexplored IO arm
keeps the current late position after coldplug and compares the already
bounded cancel worker with the late `dd` control, not an early scan.
Include a matched 128 KiB `dd` control to isolate cancellation from
chunk size; current shipped 256 KiB `dd` remains the baseline. Reject
if any earlier gate or immediate/delayed provider interval regresses.

### Distinct late cancellation trial harness (experimental, host)

```sh
python3 -B tools/cloud/check-first-game-prefetch.py IMAGE AARCH64_STATIC_BUSYBOX --candidate late-cancel --runs 6
```

The existing disposable guest harness now has three late arms: shipped
256 KiB dd, 128 KiB dd (same 128 KiB user-space chunk as the worker), and
the existing cancellation-aware worker. All use the same idle I/O and
nice priority and 20 MiB cap after the same boot-files gate. Four cohorts
(queued before worker, immediate, delayed 500 ms, and no selection)
rotate the three arms across six groups each (72 cold guest starts).
No-selection has no request or provider timing; integrity is checked
after the warmup interval. `late_wait_observed_ms` measures the time
until the guest observes the completed wait, potentially after provider
reads, not the precise background process exit. Worker status/bytes,
pre-existing marker zero-byte cancellation and idle full cap are
required. All guest input hashes must match; no card writes. Historical
early arms are retained only to reproduce previous rejected results.

**Host:** same real inotify worker tests pass, plus balanced cohort,
strict duplicate/missing/out-of-order serial rejection, expected queued
and idle worker status, and synthetic old-arm parser cases. No new guest
numbers yet; build and run the above before a performance conclusion.

### Late cancellation result (guest, Dec 23)

Actual pinned Linux 7.0.11 virt-only kernel linked with Debian GCC14.2
(rootless, not canonical SDK), config SHA-256
`1dbcdbfc6d1dc95ef7170f520e86a06a579e227fbc08563b7a9ae1ef3e9fb69c`,
Image 7,677,960 bytes SHA-256
`75e4af47ca36ed4751ac2cf2bcd70abb218b2af826fb540a9240d981a0240fc5`.
Authenticated Debian QEMU 10.0.13 and ARM64 static BusyBox 1.37.0,
BusyBox SHA-256 `7d93682be37cf6ed46699f6fff546b80bf133cf8ec342c2d04bc23387f78bc34`.
Matched all arms within this run; different environment from the earlier
TCG experiments. All 72 fresh guests passed authored file hashes and
unchanged read-only image digest, strict endpoints/worker results.

Median [minimum–maximum] ms; each row has 6 runs. `Wait observed` is
not the background completion time, just when the guest's wait returns.

| Choice / arm | Boot reads | Provider reads | Total to provider | Late wait observed |
| --- | ---: | ---: | ---: | ---: |
| queued / 256K dd | 450 [440–550] | 205 [180–300] | 680 [630–780] | 215 [190–310] |
| queued / 128K dd | 440 [440–490] | 190 [170–210] | 635 [620–680] | 190 [170–210] |
| queued / cancel | 440 [440–460] | 215 [190–340] | 665 [630–790] | 220 [190–340] |
| immediate / 256K dd | 440 [270–470] | 190 [160–350] | 635 [630–670] | 195 [170–360] |
| immediate / 128K dd | 440 [440–450] | 190 [170–210] | 630 [630–660] | 195 [180–220] |
| immediate / cancel | 440 [440–510] | 190 [170–200] | 640 [630–690] | 190 [180–210] |
| delayed / 256K dd | 440 [440–440] | 160 [140–170] | 1110 [1090–1120] | 670 [650–680] |
| delayed / 128K dd | 440 [440–450] | 155 [140–170] | 1110 [1100–1120] | 670 [650–680] |
| delayed / cancel | 440 [440–440] | 155 [140–180] | 1105 [1090–1140] | 665 [650–700] |
| idle / 256K dd | 440 [440–440] | — | — | 165 [160–210] |
| idle / 128K dd | 450 [440–460] | — | — | 150 [140–170] |
| idle / cancel | 440 [440–450] | — | — | 170 [170–170] |

All 6 queued and all 6 immediate worker arms cancelled before reading
(0 bytes); all 6 delayed and all 6 idle completed 20 MiB. The actual
mid-read race is not exercised by these timings; the existing host
short-lived marker fixture remains separate. Paired groups, candidate
minus 128 KiB control, provider intervals (ms): queued `[80, 0, 130,
30, 30, 20]` (median +30), immediate `[-20, 0, 0, 20, -20, 0]`
(median 0), delayed `[-10, 0, 40, 0, -30, 0]` (median 0). Against
shipped 256 KiB dd, paired provider medians +5, 0, 0 respectively.
Idle observed wait median delta +20 ms versus 128 KiB, +5 versus shipped.
Raw 72-row JSONL SHA-256
`e86211d3fce013d81185268e8aaa32b0c4b9cd2f7dbc148a36241569620ee24a`;
summarized here, disposable binary and card fixtures not retained.

**Decision: retain shipped late dd.** The zero-byte cancellation is
functional but the queued cohort shows no provider-read benefit and
is slower than the chunk-matched control; neither immediate nor delayed
shows a robust win. No early work was intentionally moved, but measured
boot-read spread is noisy. Do not choose 128 KiB dd from this synthetic
experiment alone either. No canonical first-game, real SD controller,
physical timing, power, or device capability is established. Collect
the actual same-boot overlap evidence above before reconsidering.
