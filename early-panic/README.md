# A kernel that panics before Linux's watchdog driver starts (proposal, not on main, no handheld trial)

For the owner of bird-init. Apply on main with `git apply early-panic.patch`.

**Fault.** The firmware's restart (TF-A v2.12.0, `sunxi_system_reset`) shortens the running watchdog without
reloading its counter. On A on 2026-12-23 a restart asked for with the loader's 16 s watchdog running left the
handheld dark until the reset button. `restart-bl31.py` mends it in 1c9d2aa6 (A) and da698e31 (final). It is
NOT in fe50103b (B, C, new cards), and that loader arms the 16 s watchdog too and hands it to Linux running.

**Where it can happen in 22.** Only in a panic before `sunxi_wdt_init` (late_initcall_sync), which stops the
watchdog: `panic=5` then calls the firmware's restart with it running. Every later restart finds it stopped.

**Why not the restart-priority patch (128 to 192).** Linux's watchdog driver isn't registered that early, so
its restart handler isn't either. The patch only helps when something opens /dev/watchdog. Nothing in 22 does.

**Change.** `panic=20` in the selector: the 16 s watchdog restarts first. bird-init sets the wait back to 5 s
when it runs. A panic between the driver and bird-init waits 20 s instead of 5. No cost to an ordinary start
but one small write in bird-init's list.

**Checked.** Host tests: 7 passed, 1 skipped (test-bird-update.py, needs Docker). Not run in the emulator or
on a handheld. The emulator can't show the freeze, since it has no such watchdog.
