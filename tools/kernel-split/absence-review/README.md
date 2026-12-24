# Version A negative-only mapping probe (historical)

**Historical experiment at commit 9f93a21, superseded by the [revised alias/menu proof](../../../docs/KERNEL_SPLIT_MENU_REVIEW.md#revised-alias-mapping-probe).** The earlier patch and old pre-init checker must be used from that exact commit if reproducing this historical result; the unselected patch on this branch now preserves the NX linear alias.

**Experimental host + guest, 2026-12-24.** Not a usable boot, not an
installer, not a runtime fault handler. This unselected patch is for
the same disposable fixed 4 KiB, strict-RWX ARM64 kernel in
[the matched link study](../../../docs/KERNEL_SPLIT_A_REVIEW.md).
Never apply to a device, build recipe, release or ordinary update.
It intentionally cannot publish its late pages; the test emulator
exits before the first user instruction and any storage setup.

## Results

The patch applies with zero fuzz to the exact prepared kernel (six
files). The initial identity and high text map omit the aligned
late span; the linear alias also omits it, and the later linear
permission update skips it. The initial table reserves extra space
for the new segment edges. The linker has equal bounds for an
ordinary link, so a no-hole patched control starts normally.
The source guard rejects relocatable/SCS or non-4KiB/non-strict-RWX
configurations. In the probe's paging initialization a read-only
translation diagnostic checks mapped control addresses, then
requires translation faults (not permission failures) in the high
and linear map for every late page. It emits a serial marker only
after all addresses pass. No executable writable mapping for late code,
new fault path, decoder, watchdog or publication is implemented.

First settled mapping link, same matched GCC14.2/ld2.44, compressed
3,330,559 B front, 1,814,535 B late. The first original-panel negative
guest timed out with no serial output. A single bounded three-second
QEMU exception-log observation attributed the first spontaneous late
prefetch abort to the verbose diagnostic's `vt_console_print`, then
recursive `do_bad_area` (no independent built-in miss handler exists
in this experiment). The patched `none` control booted and ran the
ordinary UHID fixture. Profiled both fully loaded verbose controls
and moved the 20 observed/exception-fallback names forward. No
fault was deliberately forced and no fault-handling rule relaxed.

The refreshed mapping link (SHA-256
`57e868efc0a4cc549b11dd787fd9dec7fbd4e5f94d27b6b4e2d25cc98b873d57`)
packs front **3,332,312 B**, late **1,813,224 B**; matched `none`
5,011,913 B. Estimated card read saving **70.57 ms** versus that
control (70.50 ms versus native 5,010,310 B). Same actual linked
record gate: zero late destinations of 12,590 alternatives,
1,023 switches and 20 runtime constants. No runtime decoding
cost, measured latency or cache assertion is included.

After the focused relink: **12/12** (both panel DTBs, speeds 1, 5, 40,
two rounds). All late high/linear translations absent at the
diagnostic, with mapped control addresses confirmed. Zero late
instruction/read/write hits until the synthetic /init entry. Exit
from the trace plugin at that marker; no guest user instruction
or storage mount performed. This is a negative mapping preflight
only: initial physical identity mapping omission is source-verified;
the translation check observes the later high and linear maps, not
an independent hardware or all-CPU initial ID map test.

## Repeat

Prepare the same matched kernel and inputs as in the previous study.
From the repo root with (K) the disposable prepared tree, (W)
scratch output, (Q) matched QEMU, (INC) its include/qemu directory,
(B) the static fixture BusyBox and (D1)/(D2) the two matched DTBs:

    patch -d "$K" -p1 --dry-run --fuzz=0 < tools/kernel-split/absence-review/guest-map.patch
    patch -d "$K" -p1 --fuzz=0 < tools/kernel-split/absence-review/guest-map.patch
    make -C "$K" -j8 ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
      KCFLAGS=-ffunction-sections Image modules
    python3 -B tools/kernel-split/order.py "$K" "$W/map" none settled
    python3 -B tools/kernel-split/audit-settled.py "$W/map/settled/vmlinux"
    S=$PWD/tools/kernel-split/delay-review
    cc -shared -fPIC -O2 -fvisibility=hidden -Wall -Wextra -Werror \
      -DBIRD_STOP_AT_ENTRY=1 -I"$INC" "$S/preinit-trace.c" -o "$W/absence.so"
    python3 -B "$S/check-absence.py" "$Q" "$W/map/settled/Image" \
      "$W/map/settled/vmlinux" "$B" "$K/drivers/hid/uhid.ko" \
      "$W/absence.so" "$D1" "$D2"

Set the same deterministic build metadata as the link study. The
diagnostic logging is intentionally not the normal quiet boot and
is not included in an end-to-end timing comparison.

## Do not promote

Version A **step 2 is a guest pre-init partial result**, not test a,
which requires the real usable menu with pages absent and then
verified publication. The canonical boot archive/SYSTEM is still
unavailable in the VM. No loader coordination, expected digest
binding, per-block work, flag ownership, timeout, restart,
W^X publication or game path was executed. The owner model's
new named-flag/self-miss and background-deadline rules are required
for later work; no duplicated model is added here. The separate
publication experiment on main remains its owner's work.
