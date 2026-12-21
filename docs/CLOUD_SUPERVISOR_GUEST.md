# Minimal AArch64 supervisor guest

**Verified (guest / QEMU TCG), task 12.** The unmodified production
`bird-init` and `bird-dev` at `c47e247` ran on QEMU `virt`, Cortex-A53,
2 vCPUs and 2048 MiB. Compiler: Debian AArch64 GCC 14.2.0, binutils 2.44.
No Docker SYSTEM, card image, device, or latency measurement.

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
