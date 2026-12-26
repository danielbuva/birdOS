# MMC new-request reset (verified host; proposed upstream maintenance)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

[Linux dac0fab3a9](https://github.com/torvalds/linux/commit/dac0fab3a9dd36dfbae2d956176dd6a77e640ec8)
by Jonathan Schmid, GPL-2.0-only affected source, exact upstream patch
SHA-256 a50eb7ce5df8a06892e97a995557e1c1599dd81dadeac12c01c93fa15a350666.
Linux7.0.11 locked archive e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304,
normal source preparation from main b2ebed3, exact 23 vendor patches,
existing bird fixes and transforms, both panel hashes verified.
Source patch applies zero fuzz (six-line context offset). Not selected
by any recipe.

Reset request-private flags in the existing new-request preparation
path beside retries; keep already-prepared requeues unchanged.
Pinned queue.h only defines MQRQ_XFER_SINGLE_BLOCK in these flags.
No change to actual retry, error reporting, request ordering, or
card state. The upstream throughput numbers are not birdOS results.

`python3 tools/cloud/check-mmc-request-reset.py PREPARED_TREE`
copies and hashes exact queue.c, applies upstream patch in a temporary
directory, then compiles and runs actual new-request preparation block
against 128 ordinary authored reused-slot lifecycles apiece.
Control inherits the prior request's single-block flag in 128 cases;
candidate 0. Both retain all 128 intended already-prepared retry flag
and count observations; unrelated request flags unchanged.
Two runs; no hardware or controller error injection.

**Host source object:** GCC14.2 AArch64, prepared branch with tier1
config and olddefconfig SHA
7433134d4582ff4830943201450336be665b1487fdd6b65182e62f0955a14e0a,
actual queue.o compiled both control and candidate. 3055 text,
12 data, 0 BSS bytes in each. Not a full production image or
guest/device transfer measurement. Canonical owner should run ordinary
read/write and retry recovery on disposable media, confirm readback
integrity and that normal multiblock transfers resume after recovered
errors; no live user-data tests. No default change or throughput claim.
