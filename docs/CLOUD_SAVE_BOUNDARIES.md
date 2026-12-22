# Save durability boundaries (task 39)

**Host/experimental:** `tools/cloud/check-save-boundary.c` calls the real
`bird_save_begin`, `bird_save_chunk` and `bird_save_publish` in RAW mode.
Only the test translation unit wraps the file syscalls. It creates a named
fixture subdirectory from scratch and refuses to publish in an unseeded
directory. It writes an 8 KiB synthetic cartridge save first and a 64 KiB
synthetic state second. Each consists of two deterministic distinct chunks.
The checker reads exact complete bytes, rejects missing/partial files, and
rejects a new state with an old battery. The caller passes the minimum
expected generations from the last observed `SAVE_*_COMMITTED` markers
(0 = old, 1 = new). A visible rename is not a promised commit.

Compile the test-only fixture without `NDEBUG`:

```sh
cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror \
    tools/cloud/check-save-boundary.c -o /tmp/save-boundary
```

A clean normal run emits the number of observable before/after boundaries.
This host replay kills the publisher rather than a guest, so does not lose
the filesystem's page cache or establish media durability:

```python
import re, subprocess, tempfile
exe = "/tmp/save-boundary"
with tempfile.TemporaryDirectory() as directory:
    subprocess.run([exe, directory, "seed"], check=True)
    log = subprocess.check_output([exe, directory, "publish"], text=True)
steps = len(re.findall(r"^SAVE_STEP ", log, re.M))
assert steps > 0
for stop in range(steps):
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([exe, directory, "seed"], check=True)
        with subprocess.Popen([exe, directory, "publish", str(stop)],
                              stdout=subprocess.PIPE, text=True) as proc:
            observed = []
            for line in proc.stdout:
                observed.append(line.strip())
                if line.strip() == "SAVE_CUT":
                    proc.kill()
                    break
            assert "SAVE_CUT" in observed
            proc.wait(timeout=5)
        b = int("SAVE_BATTERY_COMMITTED" in observed)
        s = int("SAVE_STATE_COMMITTED" in observed)
        subprocess.run([exe, directory, "verify", str(b), str(s)], check=True)
```

**Guest plan, unverified:** reuse the task 47/35 pinned ARM64 guest
kernel and BusyBox, enabling `CONFIG_EXT4_FS=y` in that disposable kernel
configuration (verify resolved setting). Cross-compile the same helper
with `aarch64-linux-gnu-gcc -static` and the host flags above. Put it into
the existing small initramfs, not the production SYSTEM. The guest mounts a
regular-file-backed 64 MiB virtual SD on its fixture mountpoint; format
separate fresh sparse files with mkfs.exfat and mkfs.ext4. Never format a
physical disk or mount a host path.

1. Seed each filesystem in the guest, unmount and shut down. Make a
   private sparse copy for each trial. On a normal publish run capture
   the actual boundary count and both commit markers.
2. For each boundary on that filesystem start from its seeded copy and
   pass the numeric stop to `publish`. Kill **QEMU**, not just the
   publisher, when the serial console emits `SAVE_CUT`. Record the two
   commit markers seen before the stop; do not drain/shutdown/sync the VM
   after the cut.
3. On a fresh guest mount the same copy and run
   `verify B S` (where B/S are the last observed commit generations).
   Ext4 normal kernel journal replay belongs before the readback. Record
   any mount/readback failure rather than performing an unknown repair.
   Unmount, then check the disposable image read-only with fsck.exfat -n
   or e2fsck -fn. Keep the initial fsck result distinct from the final
   check. The checker is not permission to generalize fsck repairs to a
   user's card.

**Real exit writer remains open.** The RAW fixture above is not RZIP,
RetroArch, the battery/state derivation, immediate relaunch or the low-RAM
fallback. Use the existing actual Gambatte fixture and `check-handover.py`
(`Game`, `steps_of`, `plain`, `battery`, `coherent`) instead of inventing a
new emulator. For the real system guest, `check-behind-menu.py` already
freezes the state filesystem, restarts the menu service, relaunches the
game from RAM, and drains two writer claims in order.

Extend those tests in their disposable guest so Saves and States are on
the selected exFAT/ext4 SD volume. Adapt the existing test-only
`check-stop.c` checkpoint (currently SIGKILLs the process at CHECK_STOP)
to optionally signal a serial-console checkpoint and pause; the host then
kills QEMU. This needs coordination and a real source-built frontend, not a
parallel save implementation. Cover a normal exit, relaunch while the first
claim is waiting, two claims in order, and the low-memory synchronous path.
On restart, the RAM queue is gone: only states committed before the power
cut are owed. Validate battery/state correspondence through the existing
Game helpers, keep the user's old committed state or the whole newer one,
and do not claim an uncommitted RAM claim can survive total VM power loss.
Report every missing boundary, filesystem error and guest-only vs
hardware-only limitation. No production implementation or defaults changed.
