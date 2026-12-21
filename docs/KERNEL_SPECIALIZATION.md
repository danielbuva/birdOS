# Kernel specialization: size controls

**Verified (host)** — Cloud task 11, size only. Linux 7.0.11 from
`tools/system/boot.sources`, with the patches and H700 config in
`tools/system/kernel.sh` at `23892cc`. Built rootlessly with Debian AArch64
GCC 14.2.0 and binutils 2.44, not the pinned Buildroot SDK. The unmodified
control's Image and Image.lz4 digests match the earlier rootless build at
`d528e1d`. Compress each variant with `lz4 -9 -T1`; start each row from the
control config, disable only the named options, then run `make olddefconfig`
and build Image. Byte deltas below are relative to the control.

| Option disabled | Image bytes | Δ Image | Δ Image.lz4 | Δ vmlinux .text | Δ .data | Δ .bss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 15,927,304 | 0 | 0 | 0 | 0 | 0 |
| AUTOFS_FS | 15,859,720 | −67,584 | −13,550 | −20,480 | −192 | 0 |
| FHANDLE | 15,927,304 | 0 | −2,637 | −8,192 | 0 | 0 |
| CGROUP_BPF | 15,859,720 | −67,584 | −26,351 | −45,056 | −768 | −448 |
| AUDIT | 15,927,304 | 0 | 0 | 0 | 0 | 0 |
| UEVENT_HELPER | 15,927,304 | 0 | 0 | 0 | 0 | 0 |
| All five | 15,859,720 | −67,584 | −40,186 | −57,344 | −960 | −448 |

Control: 8,450,323 compressed bytes; ELF .text 11,022,336,
.data 951,704, .bss 353,056. Combined: 8,410,137 compressed bytes.
`AUDIT` and `UEVENT_HELPER` were already off; their unchanged control bytes
are reported rather than rebuilding an identical configuration. Kconfig also
drops `SOCK_CGROUP_DATA` with `CGROUP_BPF`. `SECCOMP` and its filters stay on:
the control still supports services that declare syscall filters.

**Analysis — what the sizes don't establish.** These are output sizes, not
resident memory or latency. This experiment changes no default. Init reaching
userspace is not enough to establish that autofs-triggered mounts, file-handle
callers, or BPF-based cgroup network/device policy are unused. Cgroup BPF and
the supervisor's use of `cgroup.kill` are separate; test both the applicable
policy and the process-scope lifecycle. Check accessory, accessibility, offline
and recovery paths before proposing any removal.

**Needs-device / open (task 2):** Measure modules and the early archive with
the matched kernel, boot the driver candidates in the guest, and test real
peripheral and recovery paths before choosing a budget ceiling or a minimum
supported kernel. No installed state changed.
