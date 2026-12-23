# Native early entry — experimental, unselected

Board item 1 / boot roadmap step 7. Review branch only; no loader, installed
image, trust policy, card write or production release changed. The current
experiment owns only Linux's initial mounts, FIFO, display setup, watchdog
and early menu dispatch. It is **not** yet a smaller archive or a complete
native implementation of the card-to-SYSTEM path.

The source overlay builder may explicitly select
`BIRD_NATIVE_EARLY_INIT=1`; no environment setting selects it for the normal
production path. The pinned shell rewrite is still generated and checked
first, then a four-anchor transformation makes it the immutable
`/bird-init-shell`. No change after startup dispatch: existing FAT gate,
release verification, L2+R2 rescue, storage repair/failure screens and
switch-root sequence remain shell-owned. The original BusyBox and fsck.fat
remain in the early archive. Moving the latter to BIRD would be circular:
it must work even when BIRD itself cannot be mounted or needs repair.

The native code checks the fixed platform hook shape, reuses the same
four-mount/FIFO table, unwinds a failed mount pass, and hands alternate
platforms back to the full shell path. When already mounted, a failed
native dispatch returns to the shell without mounting a second time.
Child publication uses a pipe: the owner writes the PID record before
allowing each child to execute. An exec-status pipe closes on successful
exec and reports failure before fallback. In a failure path the parent
retires its own child before starting any replacement. An incomplete mount
unwind or failure to enter the trusted continuation stops without accessing
the card. Existing watchdog/failure screen behavior remains in the shell;
full physical display and failure parity still require the integration
guest and A. The native child status checks add work; only a measured
comparison can select this candidate.

## Evidence (host / guest only)

- Exact input init template SHA-256
  `3473415af0cf5df44e70259c3392817b1df421a12a617ec083ec018ff51dbc48`.
  Production rewrite followed by native continuation transformation,
  syntax checked. The complete remainder from `bird_console()` through
  FAT, verification, recovery and handover is byte-identical.
- Host GCC 14.2.0: 19 modeled ordinary dispatch/fallback cases (no host
  mounts or device writes); existing marker, source-system and doc-link
  suites pass. Debian Clang/LLD 19.1.7 exact existing arm64 worker recipe
  produces a stripped static 5,088-byte native executable (SHA-256
  `b234392b0de2082d1fcc972943acf82b1d1291cff373b76b741887912dc8fe2b`).
  The old/new shared FIFO helper is 1,432/1,480 bytes. Debian archive
  signatures and selected package hashes verified; not canonical SDK.
- Guest: QEMU 10.0.13 TCG Cortex-A53, Debian arm64 Linux 6.12.117
  (`0c57da85c644612106cba32d3528151c73b752ad72eb0f20b898f677406e5e65`),
  static BusyBox 1.37.0
  (`7d93682be37cf6ed46699f6fff546b80bf133cf8ec342c2d04bc23387f78bc34`).
  Two independent real PID1 starts passed: normal native and a nonempty
  device hook forcing legacy startup. Actual generated prefix, original
  watchdog, native /init and real mounts/FIFO/PID records used. An
  independent stand-in launcher checks PID ownership; no card or SYSTEM
  attached, no FAT mount, release, physical display or final handover.
  The existing full guest oracle can use the native ELF plus its
  continuation; it requires native dispatch rather than silent fallback.

| Isolated changed-file subset | Prior shell | Native candidate |
| --- | ---: | ---: |
| Regular file bytes | 44,604 | 50,102 |
| newc padded bytes | 45,056 | 50,688 |
| gzip -9 equivalent (zero time) | 13,366 | 15,359 |

This is not the full archive, not a compression prediction, and not a
latency improvement. It costs 1,993 compressed bytes in this subset.
The candidate aims to move the first menu earlier by avoiding shell parse
and a helper exec before dispatch. Removing unused BusyBox functionality
only after measuring actual normal/rescue paths is a later step. Retain
the repair tool and shell until dependency/recovery coverage proves a
smaller self-contained trusted archive.

## Reproduce and accept

Host from the review checkout:

```sh
./run-host-tests.sh native-early-init early-initramfs-markers source-system doc-links
```

The disposable guest harness uses the pinned generated **unmodified shell**
as input (it performs the native transformation itself); compile both
workers with the existing binary builder and run:

```sh
sh kernel/rocknix/build-bird-local-binary.sh --build bird-early-init --object /tmp/native-init.o --output /tmp/native-init
sh kernel/rocknix/build-bird-local-binary.sh --build bird-early-fifo --object /tmp/native-fifo.o --output /tmp/native-fifo
python3 -B tools/cloud/check-native-early-init.py KERNEL /tmp/native-init /tmp/native-fifo ARM64_BUSYBOX GENERATED_SHELL
```

The full existing source-built guest, once each profile's volumes exist on
the owner Mac, should compare shell/native with **four fresh directories**:

```sh
BIRD_NATIVE_EARLY_INIT=0 BIRD_PROFILE=console-full BIRD_GUEST_DIR=/tmp/bird-early-full-shell tools/system/build.sh boot-test
BIRD_NATIVE_EARLY_INIT=1 BIRD_PROFILE=console-full BIRD_GUEST_DIR=/tmp/bird-early-full-native tools/system/build.sh boot-test
BIRD_NATIVE_EARLY_INIT=0 BIRD_PROFILE=console-multilib BIRD_GUEST_DIR=/tmp/bird-early-multi-shell tools/system/build.sh boot-test
BIRD_NATIVE_EARLY_INIT=1 BIRD_PROFILE=console-multilib BIRD_GUEST_DIR=/tmp/bird-early-multi-native tools/system/build.sh boot-test
```

Verify each source fixture's normal start through real SYSTEM, final
bird-init, storage and USB; compare the overlay and joined archive bytes
with `wc -c` (do not raise the current budget to hide an overrun). Run the
existing handoff and update/recovery oracles on the candidate, including
2048 MiB, damaged FAT, wrong/failed release, L2+R2, FIFO/watchdog and
rescue. The physical acceptance is alternating from-memory tests on A:
light with picture, usable menu, storage readiness, first-game and failure
screen correctness, including poweroff/restart. No new installed loader
or card state is required. Reject if slower or any repair/rescue path
regresses. The complete native migration and archive reduction remain open.

## Boot audit follow-up: source release inventory (host)

The [Build 15 audit](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7986011042)
observed that an otherwise ordinary source-build release selected the
complete shell verifier rather than the native fast path. The shell
continued to verify it. The source overlay now selects a separately built
native worker whose immutable input inventory header is generated from
the same tracked `tools/system/card.py::INPUT_PATHS` that binds the
existing shell and emits the manifest. Legacy mode stays unchanged.
Schema, file validation, digest checks, hook/runtime sequencing and
the shell fallback are unchanged. No inventory is taken from the card
to configure the verifier, and there is no new trust authority.

Host GCC 14.2: the actual source recipe's extracted manifest-row emitter
creates an ordinary source-shaped fixture. Python manifest validation,
the shell-only path, native hook/runtime and combined path all accept it;
both native operations return success in the observed combined path.
Each of the ten ordinary missing-input cases is refused by both checks.
The existing legacy verifier regression and focused source-system,
native-entry and marker checks also pass (6/6 wrappers). This is a
generated real-recipe shape, not a canonical full SYSTEM build.
Clang/LLD 19.1.7 built both static ARM64 worker variants using the
production worker build entrypoint; the legacy executable is byte-identical
to its pre-change build (8,472 B, SHA-256
`01797982cb32c9285130dc7ad8717b88b1c3f3036e39e218f7bded9bb5f0b410`).
The source worker is 7,696 B, SHA-256
`fd34d0ed1796eaca7974867fd0f836f0fa49db81b86f0b3d787427f5771c330e`.
No device execution or new timing. Owner canonical boot guest and
release acceptance on both profiles remain required; confirm the native
worker actually selects the fast path and the normal verified recovery
fallback still works before timing A.

## Boot audit follow-up: direct base overlay (experimental)

The [Build 15 audit](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7986011042)
identified the usual overlay setup as expensive system shell startup for one
link. Only source overlays now try the immutable early helper, before the
unchanged original chroot fallback. Normal fast-path target is the same
`/usr/lib/kernel-overlays/base/lib` at `/run/kernel-overlays`. The early
helper reads kernel release through the moved proc mount, verifies the exact
reviewed SYSTEM overlay script's digest, requires real directory ancestors
and existing base modules/firmware, refuses a pre-existing runtime target,
checks both ordinary user override locations, and creates only the expected
link (no force). Symlinked, unreadable, changed/unknown or otherwise
ambiguous paths and any failed operation go through the original chroot
builder. Do not assume an overlay or firmware override is unnecessary.
Nothing about card verification, rescue or storage has changed.

Verified source: ROCKNIX 3e4ee585 pinned
[script](https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/sysutils/busybox/scripts/kernel-overlays-setup)
Git blob `3d03414a730b3f81de857bfb9c6654ec32f5d4ed`; exact console recipe
insertion of `overlay-base.sh` produces SHA-256
`b115765a044add3a0fd707a6e6179bcdac8c963420218accb60367e2712f2d7f`.
If a newer SYSTEM has different script bytes, leave it to that script.
No new card-supplied contract.

Host: 18 ordinary path cases with synthetic fixture and with exact reviewed
script digest, including actual Debian BusyBox 1.37.0 ash and applets
(not the canonical early binary); generated source branch optional shortcut retains all
handoff markers and original fallback; default legacy rewrite unchanged.
`overlays-direct` is emitted only when the shortcut succeeds, between
existing `overlays-enter` and `overlays-exit`. The expected actual
kernel version 7.0.11 and real directory policy are deliberate conservative
admission requirements. No cloud device timing. Needs complete
source-built SYSTEM boot guest for both profiles, one normal source case
and real configured module/firmware overrides (fallback); then A matched
warm/cold handoff intervals, preserve USB/accessory and recovery
functionality. The audit's time saving remains an estimate.

## Boot audit: native storage anchor wait (experimental, host)

The board's remaining 153 shell operations have no supplied per-process
CSV in this environment. Do not infer that the current opt-in native
initial dispatch replaced all of them. One independently testable
follow-up is `bird-early.sh root-ready`, since 2026-12-23 started after
mount_storage and awaited before prepare_sysroot, which init follows by
disarming the watchdog.
It used one external BusyBox usleep per iteration of a 500 × 1 ms
storage acknowledgement loop. In the opt-in native archive only, the
existing /init binary now accepts a read-only non-PID1 operation:
statx on the same fixed storage marker, nanosleep between checks, no
mount, card writes, new service, process killing or disarm authority.
The shell still owns the FIFO (including keeping its descriptor open
through acknowledgement), ready signal, the exact watchdog disarm
text, and all timeout diagnostics/retirement. Legacy/default start
still takes its original shell wait; lack of native helper support
or a wait failure falls back to it. The native timeout returns to the
same shell timeout handling, without a second readiness dispatch.
This is the same nominal 500-poll budget, not an assertion that the
old per-process overhead and new wall-clock deadline are identical;
owner must check delayed acknowledgement and failure recovery before
promoting the option.

**Host:** exact C model covers immediate/delayed acknowledgement,
last eligible poll, timeout, unavailable/incomplete statx, interrupted
or failed wait and empty marker. Four real BusyBox ash shell cases
with a private FIFO verify a single ready signal and exact disarm
on native, legacy and fallback success, and no disarm on timeout.
Existing 19 startup model cases and the markers/brightness/storage
host wrappers remain green; the storage test's AWK extraction now
recognizes the source-overlay variable added by finding 2. Static
ARM64 executable built with Debian Clang/LLD 19.1.7, 5,472 bytes
(SHA-256 `d03800fb2b29b502531a7cb5ae1d425e8a222f834d9a3b3c281ccb6af5ed1a3a`).
This is +384 bytes vs the earlier 5,088-byte native worker, not the
compressed archive cost. We did not demonstrate lower latency on A,
or boot the complete canonical SYSTEM.

Remaining safe slices before any whole-native transition: consider
batching the four committed storage namespace mounts after the
existing namespace check (stop on the first failure, never replay
a partially completed batch); then the exact pinned final mount-move
sequence. Keep FAT gate, device discovery, rescue/update/restore,
signed release verification, overlays fallback, failed-card watchdog,
and BusyBox switch_root until each actual implementation and failure
path is independently covered. Owner canonical guest in both profiles
plus recovery/power-cut tests and matched A from-memory runs remain
required. No changes to the menu program or early archive piece
boundaries.

### ARM64 disposable guest follow-up (guest)

The same source-built native worker and FIFO helper now also passed
the existing independent dispatcher guest with `--storage-anchor`.
Use Debian ARM64 Linux 6.12.117, verified signed package metadata
(`73805585385c78e048e63fdfba66da36bab724c2cdebd96a3055a8a4f1ae287a`
package SHA-256) and BusyBox 1.37.0
(`c833be48abfa16bc19c4966ec93e289ff1ce5d2f1476cad3a57bd105378cd15c`
package SHA-256). QEMU 8.2.2 built from the signed upstream tarball and
existing project H700 patch; this particular guest uses its **virt**
machine, not the handheld model. The pinned ROCKNIX template matched
the recipe's `3473415a…` hash, and both exact overlay AWK rewrites
produced the shell consumed by the harness. Native dispatch and
intentional legacy-dispatch fallback both passed: stand-in launcher
opens the actual FIFO, writes an empty marker, then a nonempty
acknowledgement after 20 ms; shell writes the exact disarm text, and
actual ARM64 native wait returns timeout on an empty marker without
changing it or disarm. This is a real kernel/ARM64 executable and
ordinary readiness fixture, not complete SYSTEM, H700 display,
or user-facing timing. The existing owner acceptance still applies.

```sh
python3 -B tools/cloud/check-native-early-init.py KERNEL NATIVE FIFO ARM64_BUSYBOX GENERATED_SHELL --storage-anchor --qemu QEMU
```

### Two ordinary applet-launch paths eliminated (host / guest)

Rather than grow the native executable again, eliminate the work the
existing BusyBox ash already implements:

* At handoff, the canonical single positive PID line can be read by
  ash and checked with its built-in signal-0 observation. Read a second
  line/EOF before taking the shortcut; unreadable, dead or noncanonical
  records follow the existing cat/kill/diagnostic path. No signal or
  new ownership is introduced.
* Read the ordinary single newline-terminated /proc/cmdline with ash.
  Retain the same stock unquoted tokenization and unchanged parser body;
  multiple lines, partial/failed reads take the original cat path.
  Unset the temporary variables when the parser exits.

**Host:** actual BusyBox ash records zero extra applet calls for an
ordinary live handoff, verifies the original fallback for trailing blank
line and no newline, and the original missing-owner diagnostic for
invalid text. Six command-line tokenization cases match the old loop
(normal parameters, whitespace, multiple lines, no newline, empty).
Four focused early-init/markers/brightness/storage wrappers pass.
**Guest:** the exact regenerated pinned shell passes actual ARM64
virt native and deliberate legacy-dispatch paths with the existing
storage-anchor fixture, plus expected boot/disk parameters and live
handoff. The static native binary SHA remains `d03800fb…` and 5,472 B;
these are eliminated shell applet launches, not a claimed device
latency reduction or the entire audit's 153 replacements. The owner
integrated findings 1–2 and independently corrected the mount-storage
AWK extraction, so keep their precise test anchor.

The next major native transfer is the storage mount batch; wait for
the owner canonical SYSTEM/failure guest material before changing
mount or switch-root authority. No card or verification changes.

### Regression and next ownership boundary (host / analysis)

Full serial Linux wrapper on `282264e` using authenticated rootless
Clang, GCC14, QEMU user 10.0.13/system 8.2.2 and FAT/exFAT/ext4,
DTC and SquashFS tools: **157 passed, 1 failed, 29 facility skips
in 603 seconds**. The only failure is `test-uboot-panel.sh` because
LeakSanitizer cannot inspect processes in this cloud host; isolated
unmodified retry reproduced it. Diagnostic retry with leak detection
disabled passed, not a replacement for the original sanitizer run.
No fixture was weakened. The native, stock-root storage, migration,
FAT, release/source and documentation tests passed.

Independent read-only review confirms the exact final sequence in
the regenerated pinned init: move /dev, /proc, /sys, /run to the
matching /sysroot paths, remove /tmp, then overlay setup, remaining
handoff flags/logging and the original switch_root. Today the four
moves are separate unchecked BusyBox commands. A native batch must
not silently replay a partial move, skip later moves on interruption,
or change this existing failure policy without owner review. A
disposable guest can test exact MS_MOVE sequence, mountinfo, retained
descriptors and bounded failure handling; only complete canonical
SYSTEM then tests the actual final owner and recovery paths.
The nominal native anchor 500 × 1 ms loop likewise needs a delayed
real-guest/owner case near the boundary, because removal of fork
overhead may reduce elapsed wait vs the old process-per-poll loop.
Await the audit's 153 exact program list before claiming coverage.

### Live kernel release comparison (experimental, host)

The 153 grouped audit entries are now available on board #5 (comment
7990558408): 131 userspace program runs and 22 CPU/kernel entries, not
153 replaceable shell processes. In particular the `systemd` program
name is the source system's bird-init entry, and `switch_root` retains
its real root and archive disposal duties. The already accepted direct
handoff removes the cold SYSTEM shell, `uname`, and symlink applets on
its guarded ordinary path. The 57 `init` and 15 `exe` rows lack the
arguments needed to assign each occurrence to a source command; do
not claim they are gone. The proposed native mount batch remains held.
The three update listing pipelines remain the updater owner's work.

The remaining `prepare_sysroot` `uname -r` call can be avoided for the
ordinary live Linux personality, without replacing the module tree
compatibility check. Linux 7.0.11 `kernel/utsname_sysctl.c` reads the
current UTS namespace's release; `kernel/sys.c` `newuname` obtains the
same release but `override_release` can transform it for UNAME26.
Only the exact ordinary personality and a complete simple release
line use shell builtins; all other personality/failed/malformed reads
use the original `uname -r`, including its output on failure. The
same path comparison and warning/countdown remain; no verification,
update, mount or storage authority changes.

**Host:** Debian BusyBox 1.37.0 (exact authenticated package
`busybox-static_1.37.0-6+b9_amd64.deb`, SHA-256
`598a3fd92bdafc34cd81196b2952ad36e910e47a4ecf162f8ce5e8e262598e53`).
22 new generated-shell cases cover match/mismatch, marker absent,
UNAME26, missing/empty/multiple/unterminated/invalid proc reads and
failed uname output. The prior 42 native and shell cases also pass.
The live host UTS test compared 100 calls per arm over 10 alternating
rounds, identical outputs; median total wall 20.398 to 3.878 ms and
CPU 23.011 to 3.662 ms. This is a host microbenchmark, not handheld
latency; one ordinary applet evaluation is avoided. The pinned
ROCKNIX source init (`3e4ee585`, raw template SHA-256
`d5a8231197ec84594c238a92ca5fde177686e6daa3ce506d13360231e5f7222d`)
matched the actual AWK rule exactly once and the generated shell
parsed in BusyBox ash. The official packed-init hash is distinct;
its existing exact input check and a new exact generated comparison
count must pass. No guest evidence for this revision: cloud VM
reprovisioned before the actual official inputs could be restored.

**Needs owner review:** build the actual pinned archive, exercise both
source profiles including a mismatching kernel module tree, and run
complete native/legacy handoff and update/recovery guests before a
normal recipe integration. Measure actual first-app stage on the same
hardware if choosing the change; no timing projection from cloud.


## Current storage handoff parity (guest; board evening queue item 1)

Against `343933b8` and the current generated early shell after
`0b766b4b` / `8e04ef6c`, the native dispatcher already enters the exact
same boot-step body as the shell. The menu takes `/storage` concurrently
with the next init steps; the generated loop joins the acknowledgement
before `prepare_sysroot` and owns the disarm. The native helper alone
cannot disarm. No runtime logic, verification, mount sequence, release
policy or production selection changed in this review.

The previous isolated guest called `root-ready` synchronously and wrote
its own disarm marker. That did not test the current contract. The revised
`tools/cloud/check-native-early-init.py --storage-anchor` runs the exact
rewritten loop body with fixture-only mount/storage/update functions.
A real tmpfs mount is moved into the disposable guest's `/sysroot/storage`;
a stand-in launcher opens the original file before acknowledgement,
waits for the intermediate update step, and reads the same open fd after
the move. The actual PID1 loop, not the fixture, writes the disarm. Four
fresh cases per mode cover successful overlap/move, no acknowledgement
(timeout and launcher retirement), an actual failed mount move, and a
`prepare_sysroot` success result without the expected moved directory.
The last three must leave the watchdog armed. Run all three modes: native
entry, intentional native-to-shell fallback, and plain shell without the
native helper. No image or physical card is involved.

**Host:** five focused wrappers passed (native early init, early markers,
stock-root storage, source system, documentation links), GCC 14.2 with
actual BusyBox 1.37.0. **Guest:** 12/12 fresh QEMU 10.0.13 TCG ARM64 `virt`
Cortex-A53 starts passed (4 per mode). Debian signed archive packages,
Linux 6.12.117 (`0c57da85…`), BusyBox 1.37.0 (`7d93682b…`), exact pinned
ROCKNIX template `3473415a…` and source-overlay rewrite `0c58377d…`.
The existing Clang/LLD 19.1.7 worker remains byte-identical at 5,472 B
(`d03800fb…`), FIFO helper 1,480 B (`6ffa74a9…`). This is neither a
complete source SYSTEM boot nor a latency measurement.

**Recommendation (needs-owner-review):** keep one shell-based production
path and retire the opt-in native experiment rather than ship a second
switch. It shares the expensive continuation, currently adds a native
worker and a second dispatch/fallback path, and still has no matched
physical end-to-end latency win. This guest establishes the storage
contract, not a reason to replace the shell. If the owner wants one
last comparison before deleting the experiment, perform the existing
full-source guest on both profiles (including recovery/update failure)
and matched from-memory A application-ready/first-game intervals; require
an actual improvement with no failure or latency regression. Keep the
existing shared improvements that eliminate applet processes separately.
Neither the switch nor the normal recipe is changed here, pending owner
selection.

### Current source overlay dispatch (verified host, 2026-12-23)

The evening audit's seven remaining overlay rows refer to the older
SYSTEM shell path. At main `9754925`, the independent build and trial
entry points already pass `--source-overlay`; the generated /init sources
the helper in its **existing** ash process and invokes no new SYSTEM shell
or chroot in the ordinary case. Legacy and any configured module/firmware
overlay still go through the full existing script. Keep the digest,
directory/ambiguity checks and no-overwrite link.

The existing direct-overlay test now exercises the actual generated AWK
dispatch, not only the helper. 20 host path cases, synthetic fixture and
the pinned ROCKNIX script plus console insertion (exact digest above) with
BusyBox 1.37.0. Ordinary absent optional dirs dispatch only sha256sum
and ln; ordinary present dirs dispatch sha256sum, two ls and ln. No
chroot or new SYSTEM shell observed on those paths. Configured modules,
firmware, ambiguous paths, missing helper and failed link each dispatch
exactly one original chroot command; the test records that command
without running a privileged chroot. Existing destination is preserved.
The two focused host wrappers pass. This is an actual generated-path
dispatch count, not a device latency or full fallback integration
measurement. No production path, verification or build script change.
