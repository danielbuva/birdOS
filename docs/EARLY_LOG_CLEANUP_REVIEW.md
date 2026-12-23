# Final init log cleanup — experimental host review

Evening board task 2, source `343933b8` / latest reviewed `c233e5a9`.
The exact per-program audit CSV is not in the repository. This is one
narrow independent candidate, **not** a claim that every replace row has
been handled, nor a production build change.

The generated init combines the old two `rm -f` calls after output
redirection into one. With no tee writer, no logs and ordinary accessible
parent directories, there is no cleanup work. A guarded branch can avoid
that one applet dispatch. The pinned ROCKNIX `busybox-init.conf` at
`3e4ee585` (SHA-256 `e143f7eb22d76b45a2cdffd93dc10707de684f5f1612a9e4d93cc099ba52bd81`)
selects standalone ash and prefers applets but does not select SH_NOFORK.
The candidate is deliberately conservative: a nonempty source still moves;
zero-length logs, prior destination, links (including dangling links),
uncertain parents, active/previous tee and all failed operations retain
the original branch. Do not use only `test -e`: a dangling link must
still be removed. Do not change the preceding tee cleanup or any mount,
watchdog, verification, rescue or final handoff.

**Host evidence:** `tools/cloud/check-early-log-cleanup.py` extracts the
exact generated block and models only the additional guard. Debian signed
BusyBox 1.37.0 x86-64 (SHA-256 `7ae95c260622412ceba6eb9f45d68f616cdc091a1d71d6c0a08b5875bb2c31dd`),
source-overlay generated shell `0c58377d…`. All 14 ordinary fixture cases
have equal file/link inventories, output, diagnostics and return status;
only absent logs dispatch `rm` 1→0. In three independent warm host
repetitions (eight alternating 300-iteration groups per arm), median
per-iteration old 162, 242, 191 μs versus guarded 15, 19, 19 μs.
These intentionally repeated warm directories are **not** a handheld
boot or a cold card measurement. A host ptrace probe was refused, so
there is no syscall trace; the counts are actual wrapper dispatches,
not inferred instruction counts. The guard adds metadata checks and must
not be selected based on the host microbenchmark alone. Confirm the
ordinary no-tee/no-log condition and cold application-ready latency in a
canonical integrated guest/device comparison; preserve exact diagnostic
handling and reject any regression.

```sh
python3 -B tools/cloud/check-early-log-cleanup.py GENERATED_SHELL BUSYBOX --measure
```

**Disposition:** review only until the exact audit rows are available and
the full Linux host suite is runnable: the current VM's full attempt
encountered unavailable facilities/dependencies and stalled at the phone
host test; no build script has been changed. Other obvious apparent cuts
already return before doing work in ordinary startup (`load_modules` when
its file is absent; empty update folder). Keep FAT diagnostic byte copying,
console readability and recovery echo, real mount moves, final root switch,
and all verification. Do not batch partly successful mount transactions.
