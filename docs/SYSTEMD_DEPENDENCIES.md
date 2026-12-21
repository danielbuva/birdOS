# SYSTEM dependency inventory

**Verified (host), task 18.** Scan an unpacked SYSTEM or a SquashFS
image without executing its programs:

```sh
python3 tools/system/check-systemd-users.py SYSTEM > systemd-users.json
./run-host-tests.sh systemd-users
```

The JSON separates direct ELF `DT_NEEDED` entries for libsystemd,
undefined dynamic symbols for `sd_notify*` / `sd_pid_notify*`,
`sd_journal_*` and syslog, literal file references to `/run/systemd`
or `systemctl`, D-Bus activation files and systemd units. It includes
unit symlink paths without walking their targets. The image path uses
`unsquashfs` and needs temporary space for the extracted files.

An import or literal is a lead, not proof that the code executes.
An empty list does not rule out static code, constructed paths,
dynamic symbol lookups, or missing files from a partial input.

## Cloud evidence

The pinned ROCKNIX test-input subset had 512 regular files and
70,936,930 bytes. `usr/lib/libseat.so.1` directly needed libsystemd;
BusyBox and libgcrypt imported syslog. Twelve files contained
`/run/systemd` and five contained `systemctl`, including the
PipeWire unit. The subset contained 329 unit paths. It exposed no
undefined notify/journal import and no D-Bus activation file at the
scanned paths; neither finding applies to a full distribution.

Three warm scans took **0.27–0.30 s** on the subset, and
**1.62–1.73 s** on six nested copies of it (425,621,580 logical
bytes; 3,072 files). The nested layout measures scanning and ELF
work, not the real SYSTEM's activations. These are cloud host
tool timings, not handheld latency; no source or filesystem cache
purge was attempted. A synthetic fixture passed with GNU readelf
2.44 and LLVM 19 using GCC 14.2.0, including directory/SquashFS parity.

**Needs Mac:** Run against the current multilib SYSTEM and review
the results against the [supervisor's open questions](SUPERVISOR.md#open-questions)
before retiring compatibility components. No active service or
SYSTEM changed.
