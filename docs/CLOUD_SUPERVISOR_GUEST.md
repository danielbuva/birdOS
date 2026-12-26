# Minimal AArch64 supervisor guest

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Verified (guest / QEMU TCG), task 12.** The unmodified production
`bird-init` and `bird-dev` at `c47e247` ran on QEMU `virt`, Cortex-A53,
2 vCPUs and 2048 MiB. Compiler: Debian AArch64 GCC 14.2.0, binutils 2.44.
No Docker SYSTEM, card image, device, or latency measurement.
The full SYSTEM is covered by the [release guest](SUPERVISOR.md#milestones).

## Reproduction

- Build Linux 7.0.11 as in [kernel specialization](KERNEL_SPECIALIZATION.md),
  using the combined trim config. For this guest only, enable
  `SERIAL_AMBA_PL011` and `SERIAL_AMBA_PL011_CONSOLE` and rebuild Image.
  The guest Image is not the size-control artifact.
- Use the source-built early archive tree (its compressed rootless base is
  371,283 bytes, SHA-256
  `9a5c5013180d049fec551f72021ecf35246c994bf8c7ca8b90527d49e0e564e5`).
  Keep its musl BusyBox; add Debian AArch64 glibc 2.41-11cross1's
  `libc.so.6` and loader under `/usr/lib` in the disposable copy.
  Build `tools/system/bird-init.c` and `bird-dev.c` dynamically against
  that ABI; install under `/usr/sbin` and `/usr/bin` respectively, with
  `/usr/bin/systemctl` linking to `../sbin/bird-init`.
- Use a test-only `/init` shell to mount devtmpfs, start a background
  observer, and `exec /usr/sbin/bird-init`. Pack as gzip-compressed
  newc cpio. Boot with `rdinit=/init console=ttyAMA0`. The observer reads
  `/proc/1/comm`, records `/run/bird/log/init` and service logs, then
  uses `systemctl --no-block start poweroff.target`.

On two boots the observer saw `bird-init` as PID 1, `/dev/null`, cgroup v2
controllers and `/run/bird/init.sock`, followed by guest poweroff. The
second boot also got a successful `systemctl is-active bird-dev` reply.

## Deliberately absent services

| Observed | Cause in this guest |
| --- | --- |
| `userconfig`, `bird-mounts`, `dbus`, `seatd`, `pipewire` exit 127 | No `userconfig-setup`, standalone `mount`, `dbus-daemon`, `seatd` or `pipewire` installed. BusyBox is still available as a multicall binary. |
| `rocknix-automount`, `powerstate`, `bird-prepare-profiles` exit 127 | No `/flash/bird` payload: `fixed-storage.sh`, `bird-powerstate` and `bird-autostart` are absent. |
| `essway` skips after a failed requirement | The storage preparation above did not succeed. |
| `bird-dev` requests udev fallback; `systemd-udevd` exits 127 and retries without delay | QEMU does not match the production H700 codec record; the minimal root also contains no udevd. A successful supervisor status on the restore unit is not a successful device restore. |

**Analysis:** This covers minimal process-1 startup, a control request and
guest poweroff, not the normal service graph, storage/recovery, scope
drain or udev parity. The rapid missing-daemon retry was visible in this
minimal root; whether to bound this for broken images belongs to the
supervisor owner. Task 3 still needs a matched guest service fixture and
a comparison against real udev records for the same guest devices.
Nothing installed changed.

## Service contract on trimmed kernels (task 3, first slice)

**Verified (guest / QEMU TCG):** Reuse the AArch64 minimal guest above
with Debian GCC 14.2.0, binutils 2.44 and the same source-built early
archive. The unchanged `bird-init.c` runs as PID 1 with the existing
[host test service table](../kernel/rocknix/tests/bird-init/table.h)
adapted for this guest. Both the AUTOFS_FS-off and combined trim
kernels passed the following in separate boots:

- A oneshot finishes before its dependent starts; the next service
  waits for that start, not for its first write.
- A requested oneshot waits for its still-running predecessor. A failed
  requirement, unmet condition and mask do not run their units.
- The restart-on-failure fixture starts three times and stays active
  on its third invocation. The on-demand service starts only after a
  control request, writes a marker, then becomes inactive on stop.
  The client also rejects an unknown unit.
- The guest observer requests poweroff. The TERM-ignoring service
  reaches the test table's stop deadline and is killed, its post hook
  reports to the serial console, and the guest powers down.

**Fixture notes:** Stock early BusyBox lacks fractional `sleep` and
`touch`; the guest uses a small `nanosleep` helper and shell
redirections. The marker directory must live outside `/run` because
PID 1 mounts that directory. Wait for the on-demand marker rather
than assuming an active status means the child has already written
it. These are fixture adaptations, not changes to supervisor code.

The follow-up below turns this disposable observer into a repository
test and exercises native `bird-scope` and the device-record comparison.

### Repeatable readiness and shutdown check

**Verified (guest / QEMU):** The opt-in
[`check-bird-init-guest.sh`](../tools/cloud/README.md#arm64-supervisor-guest)
uses the shared host service table with guest-only marker and timing
adaptations. On the combined trim kernel it passed two boots with
Debian AArch64 GCC 14.2.0 and the same pinned early archive. The guest
holds the synthetic bus at a barrier until it has checked that the
consumer has not started. It then releases the ready marker, waits for
the consumer, stops both services, clears the markers and repeats.
Ordering alone does not pull the bus in. The test also checks a
disposable cgroup v2 kill and the TERM-ignoring service's post hook
and poweroff. Removing just the fixture's ready path made the test
fail at the first pre-readiness check.

The same check exercised `systemd-run` at `812b28c`: the transient
received its supplied environment; the scope placed the child under
`system.slice` and refused a duplicate live name. This checks the
readiness contract, not real D-Bus, networking or Bluetooth.

**Verified (guest / QEMU), native scope:** Build the real
`bird-scope.c` with the normal `content-tuples.sh` output and Debian
AArch64 libsystemd 257.13 (GCC 14.2.0). With the optional scope binary
installed, the guest ran a TERM-ignoring child in a known invocation.
A stale invocation did not affect it. The matching stop sent TERM then
used cgroup kill, collected the group, and left a separate process
untouched. This checks the native stop path, not game launch or saves.

**Verified (guest / QEMU), udev readback:** On the same trimmed kernel,
Debian systemd-udevd 257.13 handled actual guest add events for
`/dev/null` (`c1:3`) and `/dev/zero` (`c1:5`). Test-only rules
assigned an `ID_BIRD_GUEST` property, the `bird_guest` tag, and one
symlink per node. An independently prepared table compiled with
`generate-dev-table.py` supplied equivalent expected fields to
AArch64 `bird-dev` (GCC 14.2.0). After stopping udevd and clearing
its temporary database and links, `bird-dev restore` recreated both
records; sorting and excluding each run's initialization timestamp
left identical E/G/Q/S/V fields. The tag files existed and each
symlink resolved to its intended node on both passes. This checks
the record-writing mechanism on identical virtual devices, not the
production H700 table, real hotplug, or full SYSTEM parity.
