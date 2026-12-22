# Launcher action measurement (host / virtual experiment, task 54)

The fixture exercises the existing launcher host-test harness, the production
navigation decoder, the normal batched input handler and explicit batch flush.
No change to the active launcher. Each action starts in a fresh process with a
synthetic 720x480 XRGB framebuffer and the committed catalog. The fixture reads
no actual input device or installed state. It checks the exact post-action
selection, one render and one interactive barrier in the profile build, then
compares all framebuffer bytes against the production full-redraw oracle.
The runner also requires exact release/profile framebuffer equality.

From the repo root:

    python3 tools/cloud/check-launcher-actions.py --cc clang

**Host, c1aa4ab, Debian Clang 19.1.7, x86-64, -O1.** Wrapper calls are
launcher profile counters (fake syscalls), not kernel calls. Memory-byte counts
are logical render instrumentation for the single mapped 32-bit test page,
not DRAM bus transactions. Setup, full-redraw comparator and output-file writes
are excluded from the measurements.

| action | rendered bytes | syscall wrappers | before barrier wrappers |
| --- | ---: | ---: | ---: |
| D-pad down (main) | 96,580 | 2 | 0 |
| D-pad up wrap (main) | 95,536 | 2 | 0 |
| shoulder page-down (systems) | 515,300 | 2 | 0 |
| A/select (main to Play) | 617,468 | 2 | 0 |
| B/back (Play to main) | 621,624 | 2 | 0 |

All five full-redraw and release/profile comparisons passed byte-for-byte.
The existing four-variant test-launcher-runtime-c.sh also passed on this VM.

**Proposed virtual measurement (not yet run):** provide an AArch64 static
cross-toolchain and QEMU user executable that supports one instruction per TB.
The runner builds a non-PIE static guest so nm's marker addresses equal
execution addresses:

    python3 tools/cloud/check-launcher-actions.py --cc 'clang --target=aarch64-linux-gnu --sysroot=/path/to/sdk -fuse-ld=lld' --qemu qemu-aarch64 --nm llvm-nm --barrier-proxy

The default QEMU measurement counts one-instruction executed TB records
strictly between two fixed marker PCs in the unprofiled launcher fixture.
This is **whole dispatch-to-return work**, including mocked post-barrier
persistence, plus fixed marker call boundary overhead. It excludes fixture setup,
full redraw oracle, and pixel file writing. The optional additional no-inline
profile build counts to entry of the existing bird_profile_note_barrier
function; that number includes profiling instrumentation and is a **proxy**,
not the uninstrumented production path or a hardware framebuffer barrier.
BIRD_HOST_TEST deliberately suppresses the physical AArch64 store barrier.
The parser rejects incomplete, malformed, duplicate or missing markers.
QEMU -strace would count actual libc and harness kernel calls, not the
launcher wrappers, which are intentionally mocked.

Run exactly the same compiler/version, flags, catalog/theme hashes and QEMU
version before and after any proposed cut. Require identical pixels_sha256
for each action and maintain full-redraw and state assertions. Compare actual
counts, not QEMU wall time. No proposed optimization yet; avoid an assumption
that reducing bytes implies a latency saving.

One trace is kept at a time, with a 128 MiB per-file limit, 90 s command timeout,
256 MiB free-space precheck and temporary-directory cleanup even on failures.
No trace at the limit or with missing markers is accepted. The integer counter
does not wrap; every trace record represents one attempted guest instruction
under the required QEMU one-insn-per-TB setting. Recheck the trace format when
changing emulator versions. No physical timing, cache bus, MMIO, kernel,
input interrupt, or scanout result follows from these synthetic measurements.

### Verified AArch64 fixture, bounded trace limitation

On QEMU user 10.0.13 and a static AArch64 Clang 19.1.7/Linux glibc
cross-sysroot build, the ordinary actions all ran and each framebuffer
SHA-256 matched the corresponding native host fixture exactly. The
one-instruction-per-TB exec-log experiment reached the 128 MiB output
ceiling on the first move (SIGXFSZ); the temporary incomplete log and
frames were removed. No instruction count is accepted from the
truncated run, and the trace ceiling was not raised. A bounded counter
inside the QEMU instrumentation interface, if supported by this
user-mode build, could count the marked interval without persisting
every instruction. Normal AArch64 output and native byte counts are
verified; measured dynamic instruction counts remain open.

The verified Debian static-PIE QEMU user 10.0.13 package also does
not expose its plugin API (`-plugin` is unsupported). An independent
tiny ordinary AArch64 loop produced a 1,200-byte compact
`in_asm,exec,nochain` log establishing 13 decoded instructions for
that particular known interval. That does not establish exact
retirement or partial-block behavior for the actual launcher, so
no compact-trace launcher instruction count is claimed either.
