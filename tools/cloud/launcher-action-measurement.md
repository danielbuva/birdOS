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

The default QEMU measurement counts one-instruction TB dispatch records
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

The streaming candidate reads QEMU stderr through a pipe rather than retaining
an exec log. It drains fixture stdout separately. Per action, the limits are
1 GiB of streamed bytes, 10 million records, 90 seconds, a 4 KiB line and
16 KiB of stdout. At any limit, on timeout, incomplete records, invalid marker
ordering, or nonzero child exit, no count is accepted. Even a complete marked
interval must finish the child and match the untraced fixture stdout and
framebuffer. Only one trace runs at a time; use `--action move` first, without
`--barrier-proxy`. The counter reports guest instruction dispatches, not
retired instructions; an instruction can fault after it is dispatched. See the
[QEMU user documentation](https://www.qemu.org/docs/master/user/main.html)
and [TCG plugin caveats](https://www.qemu.org/docs/master/devel/tcg-plugins.html).
Recheck the trace format when changing emulator versions. No physical timing,
cache bus, MMIO, kernel, input interrupt, or scanout result follows from these
synthetic measurements.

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
no compact-trace launcher instruction count is claimed either. Streaming
transport and marker bookkeeping have ordinary host mock tests and
the measured run below.

### Verified bounded streaming dispatch counts (task 54)

At `f32b283` with the test-only streaming change, rootless Debian
AArch64 GCC 14.2/binutils 2.44, static non-PIE fixture and QEMU-user
10.0.13. Five matched ordinary/traced actions completed within
the bounded reader; exact framebuffer output and fixture assertions
all passed. A separate move run returned the same count. GCC
ignores the Clang-specific minsize annotation; these are counts
for this GCC-built fixture, not canonical Clang or device timing.

| Action | Marked guest instruction dispatches | Framebuffer bytes | Mocked wrapper calls |
| --- | ---: | ---: | ---: |
| Move | 33,458 | 96,580 | 2 |
| Wrap | 31,515 | 95,536 | 2 |
| Page | 242,382 | 515,300 | 2 |
| Select | 186,974 | 617,468 | 2 |
| Back | 198,735 | 621,624 | 2 |

Exactly one commit per action, all five framebuffer SHA-256
comparisons matched ordinary output. No giant trace file, no
accepted partial record/limit. Counts describe marked guest
dispatch, not retired hardware instructions or time. Mocked wrapper
calls are not an actual device syscall/interrupt trace. A real
before/after optimization, physical barrier cost and user/device
latency remain separate; no optimization or default change here.

### Verified per-instruction plugin dispatch counts (task 54)

At `f23a066` plus the test-only plugin, built the **official signed**
QEMU 10.0.13 source in a named cloud scratch directory (not the static
Debian user package). Source SHA-256
`4a59b74dac7ead8b162a7c4595dcbbeebe989b90c89cfe6bb4dec5447342f6fa`;
signature verified against the [official release-manager fingerprint](https://www.qemu.org/download/)
`CEACC9E15534EBABB82D3FA03353C9CEF108B584`. Native GCC 14.2, signed
Debian GLib 2.84.4/zlib 1.3.1, bundled Meson 1.5.0 and Ninja 1.12.1.
Configured only `aarch64-linux-user`, with plugins enabled and optional
features, system, tools, docs, guest agent and downloads disabled.
The resulting dynamically linked QEMU advertised `-plugin` and
SHA-256 `a23a4965d87ac68df24ac631cf3771f93fd2efb74f4897226e0f6a62c68a8a85`.
An original tiny static loop with a known 11-dispatch marked interval
and barrier at dispatch 10 returned exactly those counts and exited
normally.

The optional fixture plugin records a callback per dispatched guest
instruction, not translated-block lengths. It excludes the two marker
entries exactly as the earlier trace parser does; accepts exactly one
interval on one vCPU, bounded output/count and normal child exit; then
the runner requires identical fixture pixels and stdout. The old
streaming trace and its original limits remain available and unchanged.
There is no fallback on a failed plugin result. See [QEMU TCG plugin
semantics](https://qemu.readthedocs.io/en/stable-10.0/devel/tcg-plugins.html):
dispatch before execution does not imply successful retirement.

```sh
# $qemu is the verified source directory; $scratch is disposable output.
cc -O2 -std=c11 -Wall -Wextra -Werror -shared -fPIC -fvisibility=hidden \
    -I"$qemu/include/qemu" $(pkg-config --cflags glib-2.0) \
    tools/cloud/launcher-action-dispatch.c -o "$scratch/launcher-action-dispatch.so"
python3 -B tools/cloud/check-launcher-actions.py \
    --cc 'clang --target=aarch64-linux-gnu --sysroot=/path/to/cross --gcc-toolchain=/path/to/cross/usr -fuse-ld=lld' \
    --nm aarch64-linux-gnu-nm --qemu "$qemu_build/qemu-aarch64" \
    --dispatch-plugin "$scratch/launcher-action-dispatch.so" --barrier-proxy
```

Two complete independently compiled static non-PIE Clang/LLD 19.1.7
rootless ARM64 fixture runs matched every report line, with no accepted
partial trace or raised cap. GCC 14.2 separate move control gave 33,458
dispatches, matching the prior bounded streaming GCC count. Clang:

| Action | Marked guest instruction dispatches | Instrumented noinline to-barrier proxy | Framebuffer bytes | Mocked wrapper calls |
| --- | ---: | ---: | ---: | ---: |
| Move | 31,685 | 63,776 | 96,580 | 2 |
| Wrap | 30,183 | 59,515 | 95,536 | 2 |
| Page | 215,953 | 526,459 | 515,300 | 2 |
| Select | 181,041 | 357,217 | 617,468 | 2 |
| Back | 188,795 | 387,221 | 621,624 | 2 |

One render commit each, zero mocked wrapper calls before the barrier,
and all five framebuffer hashes exactly match the earlier ordinary
fixture output. The proxy deliberately includes profiling and noinline
overhead; its count must not be compared as if it were the unprofiled
normal action. Clang emitted the benign unused `-no-pie` command-line
warning; the static fixture marker checks and normal exit still passed.
Counts apply to the named host-built guest fixture, not hardware
retirement, memory-bus time, physical syscalls or screen latency. No
new cut or visual/launcher change proposed. The plugin facility is
verified; exact full frontend/core workloads and device confirmation
remain separate.

### Q8: ordinary page movement budgets (guest only)

`--page-moves` inventories every generated page through the actual menu
table and page-opening code. In the ordinary empty-catalogue fixture, 19
pages are reachable; six additional pages require installed app rows, so
the same fixture supplies ten invented app rows through `read_app_rows`
without opening any app. Each case starts again at row zero, sends Down
once, checks the expected selection (including a one-row wrap), and
requires one profiled render/barrier and exact full-redraw, ordinary,
profiled and traced framebuffer equivalence. No setting is selected or
changed; no real files or devices are used. The 25 generated-page limits
are in `kernel/rocknix/tests/launcher-page-budgets.tsv`. The inventory
must match that table exactly: new or removed pages need explicit review.
Catalog-backed list views and alternate selections are separate coverage,
not measured by this generated-page fixture.

The baseline uses Clang/LLD 19.1.7, Debian ARM64 cross libc 2.41-11cross1
and GCC cross runtime 14.2.0-19cross1, QEMU-user 10.0.13, the runner's
static `-O1` flags, and bounded one-instruction-per-TB streaming. The
limits are each observed dispatch count (range 23,730 to 81,690), not
retired instructions, host elapsed time or RG34XX-SP timing. Run with the
same compiler, sysroot and emulator; don't silently increase the limit.

```sh
export BIRD_Q8_CC='clang --target=aarch64-linux-gnu --sysroot=/path/to/cross/usr/aarch64-linux-gnu --gcc-install-dir=/path/to/cross/usr/lib/gcc-cross/aarch64-linux-gnu/14 -fuse-ld=lld'
export BIRD_Q8_QEMU=/path/to/qemu-aarch64
python3 -B kernel/rocknix/tests/test-launcher-page-budgets.py
```

Without these explicit tools the host runner reports a skip. Native
`--page-moves` exercises the same pages and pixel comparisons but does not
claim an instruction count. No tool downloads are performed by the test.

### Q8: ordinary library view budgets (guest only)

`--library-moves` builds a separate fixture using the existing
`made-up-library.py` catalogue generator. Fifteen cases start at an
ordinary selectable row (or the first Search keyboard key): Systems,
Games, Favorites, Recent, Collections, an open collection, Listen/Read/Watch
shelves and their entry lists, Search, Add to and emulator choices. The
catalogue consists only of original fictional names and metadata; no media
or game images are opened. Add to and Choices are entered through the
existing mocked launcher harness, with **only Down** measured, not selecting
an action, applying settings or writing to a card. The Search and Choices
direct paint paths call the framebuffer barrier without starting a batched
render; the profile-only fixture marks that render separately. The release
instruction measurement does not include this instrumentation. All cases
retain the exact full-redraw and release/profile/trace framebuffer checks.

The matched tools and flags are the same as the generated-page fixture.
The limits in `kernel/rocknix/tests/launcher-library-budgets.tsv` are the
observed counts (25,208–205,427 dispatches), not hardware or elapsed time:

```sh
# BIRD_Q8_CC and BIRD_Q8_QEMU as above
python3 -B kernel/rocknix/tests/test-launcher-library-budgets.py
```

The catalogue is generated in the runner's own temporary directory and
removed at exit. Neither a physical catalogue nor an external service is
used. These two suites cover one ordinary directional press per generated
page and selected catalogue-backed views, not every action or combination.
