# Resident menu supervisor experiment (board 52)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Analysis / experimental host.** The map below is against `f72aa8d`
(2026-12-22; `supervisor.sh` 946 lines). The older [IDLE_MEMORY](IDLE_MEMORY.md#next-largest)
measurement was 1343 KiB on C with an 833-line script. Those numbers
are neither this source snapshot nor the host experiment below. This
change installs nothing and does not change the launcher, service table,
card layout, pack verification, power or save behavior.

## What is resident and what should own it

`essway.service` starts the supervisor at the storage/graphical boundary;
in the independent system `tools/system/units.sh:75-81` changes the dependency
and adds the `bird-scope recover` stop hook. `bird-init` is already PID 1,
not an additional systemd daemon. It owns service ordering, reaping and
shutdown but should **not** run the menu's potentially blocking I/O and
application policy directly in its event loop. Keep a small separate
menu owner so a faulty app/report/checkpoint cannot stall PID 1. The
owner can delegate existing operations; do not rewrite the updater,
recovery guards, save protocol or media/input tools.

The numbers below refer to `kernel/rocknix/stock-root/supervisor.sh` at the
snapshot above. **S** = `kernel/rocknix/tests/test-stock-root-supervisor.sh`;
**P** = `tools/cloud/check-menu-supervisor-prototype.py`; S currently passes
against the shell. P compares just the named actions and exact child wait,
not the effects that the shell currently implements. `Needs` is a future
behavioral parity gate, not a passing test against the prototype.

| Present duty (source lines) | Proposed owner/placement | Existing checks; remaining parity gate |
| --- | --- | --- |
| Constants, release identity, client/timeout paths; uptime/classified exits/strict line record (1–80) | Small menu owner keeps release/config inputs and log protocol; use one typed action table | S: strict terminating newline, four classification cases, truncated uptime; P: every exit status and completed handoff enum. Needs exact log-class and uptime output parity. |
| Bench-only `--request-*`; optional inline panel prep; ensure directories; boot ID log archival/rotation; trap signal and stop (82–135) | Existing startup/panel owner prepares display once; log owner retains boot-ID attribution and paths; explicit bench command or thin compatibility wrapper; signal termination remains menu owner | S: directory/bootstrap and panel prefix, bench flags; `test-crashlog-report.sh` menu log contract. Needs real fixture archive agreement (same vs new boot, previous shutdown preserved, failed copy), signal/log ordering and bench no-rotation. |
| Ordered and fast reboot/poweroff via bounded manager command (137–175, 200–218, 240–300): unresolved save claims refuse shutdown; dark panel, finish saved-state worker, fast config checkpoint, request PID 1; failure restores panel (177–199, 220–238) | Power owner (`bird-init` manager and save-config helper) keeps shutdown authority. Menu owner dispatches, notifies save worker and awaits result, restores screen on refusal. Never move the checkpoint behind irreversible poweroff. Keep the development ordered comparison distinct. | S: pending/failed/active save, checkpoint success/failure, backlight order, failed/ordered manager dispatch and governor restore. `test-stock-root-save-config.sh`, `test-save-queue.py`. Needs equivalent end-to-end fixture plus actual cut recovery, not just an action string. |
| Exact process identity (PID/start time, disappearance vs unreadable vs zombie), guard activity, network token and full foreground lease/background network exception (302–427) | `bird-scope` already owns native content scope and exact recovery. Consider a typed result from that owner (source-only proposal), retain validated legacy PortMaster path until parity; no weaker identity or trust check. | S: actual extracted helpers cover live/stale/malformed ownership, guard and numerous lease field/refusal cases; `test-stock-root-content-scope.sh` native boundary. Needs unchanged safe classifications for both, recovery races and script guarded path. |
| Foreground cleanup wait, recovery client and precise guard log; play native first when applicable, fallback once only on 75, boost in/out; preserve return status (429–481) | Menu owner invokes current `bird-scope run/recover`; fallback runner remains until all features handled natively. Do not let display/input reenter before foreground cleanup resolution. | S: actual function dispatch with native success, non-decline fail, decline/fallback, PortMaster, missing native and kill/recover. Needs identical launch and release effects; P compares names only. |
| Input tester; battery settings; update screen and status 10 reboot; Bluetooth and import saves optional presence; problem-report result; Wi-Fi screen and stop (483–566) | Keep dedicated helpers; route through one typed dispatch table. Missing optional component returns to menu. Update verification stays with update owner; pack mounting with task 44. | S: dispatch rows, tester logging, Bluetooth/import absent and failed screens, report saved/fail argument propagation; tool-specific tests (`test-input-tester-c.sh`, `test-import-os-saves.py`, `test-bird-bluetooth.py`, update/handheld tests). Needs full argv, failure/return, missing pack, update reboot and Wi-Fi teardown parity. P action mapping only. |
| Atomically published early action: consume before dispatch; reject torn/multi-line/unknown; early reload consume-only; completed action plus interactive marker (568–637) | Small menu owner, shared enum for early and final launcher. Consume and dispatch must remain one-shot; no permission to infer action from partial state. | S: line reader and enum, static dispatch contracts; P: accepted plus ordinary malformed records, consume/reinvoke. Needs failed-remove/real publication and marker/owner-race tests. |
| Archive early logs, load exact initramfs launcher identity, first frame/owner exit race, timeout/revalidation/retirement; pidfd-backed wait/historical fallback (639–757, 877–901) | Small owner may reuse `bird-pidwait`; PID 1 already owns reaping and general process tracking. Preserve actual early owner across switch-root and do not relaunch solely to simplify code. Retire only verified exact owner. | S static stale/retire/health hooks; boot/`check-system.py --handoff` and `test-bird-local-binary.sh` (pidwait contract) coverage where available. Needs early-frame after switch-root, completed action, stale PID/executable, timeout and adopted owner exit parity. P handles direct fixture child **only**. |
| Final-root readiness poll, early death/timeouts, stop then reap, remove stale marker, launch child, settle CPU only after first frame, wait final exit and restart on known action; on a crash restart, third in a row shows a message and powers off (759–817, 903–946) | Resident small owner (direct child wait and typed action) preserves no periodic wakeups while menu is healthy; check child liveness before/after marker. `bird-init` observes service failure, no automatic restart. | S: stale marker removal, no recovery-loop contract, governor sequence, fail stopped. P: exact shell health functions and 5 blocked ready+exit cases, early child exit with stale marker. Extended P: timeout/TERM/escalation and multiple-loop dispatch parity for explicit fixture children; integrated wakeup/race and full action parity still needed. |
| Background deferred adoption if saves-p2 not marked; once-per-boot idle index with pause on active content; log pruning only after application-ready, idle I/O available and no active content; cleanup before either job or early adoption (819–876) | `bird-scope adopt` owns save migration; index/prune existing programs under low priority; menu owner starts delayed one-shot jobs after storage and crash cleanup, or delegate to typed bird-init units only with same gating. No new mandatory discovery on launch/boot. | `test-save-adoption.py` supervisor once/marker test, `test-stock-root-compat-log-prune.py::test_supervisor_hook` verifies index/prune gate. Needs race with content and crash guard, delayed starts, missing ionice/disabled index, failure/marker behavior parity. |

There are therefore two separable parts: resident wait/action selection and
lifecycle operations. The prototype covers the resident nucleus only; the
longer-term design should reuse `bird-scope`, `bird-init`, the save worker
and app tools via tested narrow contracts, rather than copy their logic into
another service. The legacy shell remains authoritative. `exec`-ing the
launcher temporarily would lose the parent that owns its exit contract;
embedding everything in PID 1 increases its failure surface. Both are poor
tradeoffs for this prototype.

### Current contract delta (9292b2e, analysis)

The resident shell's action enums and readiness wait/exit logic have not
changed since the table above. The four-line net reduction is the idle
job change in `fee893a` (`supervisor.sh:840–865`): SYSTEM has no
`ionice`, so adoption and indexing use `nice -n 19`; log pruning no longer
requires that executable. The pruner itself enters SCHED_IDLE before
its work and stops on an OS error (`bird-log-prune.py:68–74`).
It independently checks the app-ready and content markers during scan
and before each deletion (21–65). Do not reproduce the previous
ionice prerequisite or introduce an idle-I/O claim for adoption/indexing.
Keep the current delay, absence/disable and no-content gates; if a game
appears as indexing finishes, skip pruning that boot. The existing
`test-stock-root-compat-log-prune.py::test_supervisor_hook` can also
exercise disabled/missing index and that late normal game transition.

Three adjacent responsibilities must not accidentally move into the
resident owner:

* **Readiness:** the first-frame marker is a menu-health observation, not
  the application contract. `bird-ready.c:321–339,422–460` owns the
  profile/app contracts; the asynchronous boot-volume lease is acquired
  before app readiness (394–419). The native launch gate reads those
  contracts (`bird-run.h:368` and nearby). The early storage-failure
  behavior in `16f06d2` is still owned by the initramfs before this
  supervisor: no successful menu handoff after a failed prerequisite.
  Preserve the separate complete-action/marker acceptance and actual
  owner checks; a usable first frame need not wait for all app setup.
* **Power mode:** launcher Tools reads and writes the selected
  persistent mode (`bird-launcher.c:5304–5338,5471–5493`), balanced
  represented by absence. The next launch owner reads it and keeps
  the restoration record before changing the CPU/GPU; settle is
  deferred (`bird-perf.h:188–245`). The resident supervisor's
  transition boost/settle and cleanup are not permission to apply
  the selected cap early or replace the recovery record.
  `test-launcher-runtime-c.sh` checks the Tools settings; use existing
  state and scope tests for the launch/recovery effects, not a new enum.
* **Optional Tools and import:** choices decide visible rows and preserve
  selection on refresh after drawing (`bird-launcher.c:5340–5382`).
  `7c3e2f1` adds an ordinary save-import addition with preserved selection
  and action-handoff case to the existing launcher tests. The supervisor's
  action 19 still calls the optional explicitly chosen import screen
  only when readable (`supervisor.sh:530–537,596,933`); this is separate
  from deferred profile adoption by `bird-scope adopt` (840–846)
  and targeted adoption during content preparation. Keep tool return,
  optional absence and failure behavior distinct; do not add import
  work to boot or assume visible menu rows prove a pack verified.

The nucleus still compares action names and direct-child lifecycle,
not these effects. None of this source comparison demonstrates a new
guest pass, device behavior or replacement permission.

## Host-only nucleus prototype

The C file is **only** a disposable fixture executable. It accepts a child
program and paths under the caller's explicit scratch directory and prints
an action *name*. It never executes production actions, adopts a foreign
PID, starts services, changes a device, saves data, mounts a pack or consumes
production handoff state. The Python driver extracts function definitions and
the normal exit table from the repository shell, replaces effects with
printed names, and runs both arms against temporary ordinary files and the
same small blocked child. The original regression test is unchanged.

```sh
python3 -B tools/cloud/check-menu-supervisor-prototype.py
bash kernel/rocknix/tests/test-stock-root-supervisor.sh
```

**Verified HOST** x86-64 Linux, GCC 14.2.0 (Debian 14.2.0-19), Bash 5.2.37,
Python 3.12.16. 256 exit codes, 21 ordinary one-shot handoff cases including
absent/truncated/multi-line/unknown and consumed re-check, five ready-child
exit cases and early-death/stale-marker matched both fixture arms. Existing
shell supervisor tests passed. Both resident fixture parents blocked
waiting for the same child after first frame; each was single-threaded and
we verified the known fixture child's PPid and one thread. The sandbox did
not expose the `/proc/PID/task/PID/children` enumeration, so we report two
observed fixture processes, not a system-wide count. `/proc/PID/status` and
`smaps_rollup` provided the following sets of five snapshots in each arm on two repetitions (KiB):

| Parent only | VmRSS range | PSS range | PSS median | Private clean+dirty median |
| --- | ---: | ---: | ---: | ---: |
| Bash fixture, parses all current shell function definitions but no hardware setup | 2448–2452 | 1035–1078 | 1037, 1074 | 832, 828 |
| Stripped static glibc x86-64 nucleus (692,680-byte file) | 724–728 | 716–720 | 716, 716 | 712, 712 |

Median PSS drops 321–358 KiB (31–33%) in these matched host fixtures; not the
historical C measurement, not evidence for the proposed 0.1 MB full program,
and the absolute number depends on allocator/runtime and shared pages. A
freestanding or musl AArch64 program may differ. No timing result: the fixture
waits on synthetic readiness, not a game or panel. Do not equate a smaller
parent RSS with lower startup latency or total system PSS.

## Host-only compiler checks (task 51, partial)

Use the very same fixture cases, not new workloads, with the host undefined
behavior sanitizer. Instrument both the prototype and its fixture child; no
size or memory comparison is meaningful with instrumentation. Ordinary
production code and device services are not part of this check.

```sh
gcc -std=gnu11 -Wall -Wextra -Wformat=2 -fanalyzer -c tools/cloud/menu-supervisor-prototype.c -o /tmp/menu-fixture.o
clang --analyze -std=gnu11 -Wall -Wextra -Wformat=2 tools/cloud/menu-supervisor-prototype.c -o /tmp/menu-fixture.plist
python3 -B tools/cloud/check-menu-supervisor-prototype.py --cc gcc --ubsan
rm -f /tmp/menu-fixture.o /tmp/menu-fixture.plist
```

**Verified HOST on c4e8d7e**, GCC 14.2.0 and Clang 19.1.7, x86-64
Linux: both compiler analysis commands completed with no diagnostics.
UBSan replayed the same 256 exit codes, 21 one-shot actions (including
rechecks), five ready-child cases and one early exit per arm with no
reports. The ordinary uninstrumented suite also passed. This is a checked
execution of a disposable fixture, not evidence about the broader launcher
or system runtime and not closure of task 51.

## Extended child lifecycle fixtures

```sh
python3 -B tools/cloud/check-menu-supervisor-prototype.py --extended
python3 -B tools/cloud/check-menu-supervisor-prototype.py --cc gcc --ubsan --extended
```

**Verified HOST** (same c4e8d7e base, GCC 14.2.0, x86-64 Linux): retain
the real 1,000 readiness polls and 50 termination polls at 20 ms; never
shorten the deadline in the extracted functions or the C arm. Each arm
passes a child that never publishes its first-frame marker and responds
to TERM (reaped exit status 143), then a child that never publishes it
and ignores TERM (reaped exit status 137 after KILL escalation). Both
stop without dispatching; the shell's timeout reason is also checked.
Four cases in independent scratch folders, not device timing.

A bounded fixture driver also runs two four-launch sequences in each
parent: content → reload → Wi-Fi → unexpected exit 0; import →
tester → update → unexpected exit 137. Every launch emits readiness,
uses a fresh fixture child and its own PID marker, and the exact shell
dispatch table or the C fixture emits the prior action name before the
next ready event. Both stop after the fourth launch; no stale marker or
automatic retry accepted. This gives 16 launches, 12 expected dispatches,
and four fail-stops across the two arms. All cases also passed the
UBSan-instrumented runner with no reports. The production actions are
still replaced by printed names; no adopted owner, service, storage
or device effects have been exercised. The ordinary cases remain
unchanged, and extended coverage is opt-in due to the actual wait.

## Remaining qualifications (not met)

1. Reuse/adapt the existing S assertions so that every proposed native or
   delegated operation has actual effect parity: logs, boot-ID archival,
   exact early process identity and pidfd adoption, foreground/recovery
   guard, fallback, all tool outcomes, checkpoint and save-aware poweroff,
   delayed indexing/adoption and application-ready gating. Reject stale
   actions and retain failure behavior before considering any resident change.
2. Run one guest with the actual built service table and matching early
   launcher on an integrated candidate, including killed runner, adopted
   owner, service restart/fail-stop, shutdown during a background save, and
   interrupted boot. Preserve complete user data and current rollback contract.
3. On C (owner only), alternate matched builds with cold and warm boot,
   game/PortMaster launch and return, reload, tool screen, forced failure,
   normal and ordered shutdown, before/after first frame, input-ready,
   request-to-sound, shutdown dispatch/poweroff and persistent saved state.
   Measure actual `bird-bench.py mem` 90 seconds after boot, PSS/private
   working set for **all** replacement and delegated processes, process count,
   wakeups and tail latencies. Compare fixed hardware/software config and
   reject any latency regression or lost recovery. Existing real C evidence
   remains untouched; this experiment does not close task 52.
