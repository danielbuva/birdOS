# Kernel split A: settled front measurement

**Host + guest, experimental (2026-12-24).** Branch `dot/kernel-split-a`;
no runtime page-table, fault, handoff, watchdog, release or default build
changes. Nothing installed. The version A assignment is
[board #5](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8016399079).
The full usable-menu and game gates are not passed.

## Exact inputs and first measurement

Source preparation at `424b622` (same kernel inputs through
`0861dd9`; later `2f09f59` adds another owner's publish experiment,
not a kernel recipe change). Exact pinned Linux 7.0.11 and vendor tar hashes
from `boot.sources` and `sources`; normal recipe preparation, default
panel flags, `nameless=1`, `KCFLAGS=-ffunction-sections`, Debian
GCC 14.2.0-19cross1 / binutils 2.44-3, zstd 1.5.7 single thread.
Signed Debian package index and pinned source hashes verified.
Both final overlay DTBs match the recipe. Native Image SHA-256
`5bca509490d436fae1c6985af15acc8af60711a3687d59b563de0ad9202b7bff`
is byte-identical to the previous closure experiment. QEMU 8.2.2 archive
`847346c1b82c1a54b2c38f6edbd85549edeb17430b7d4d3da12620e2962bc4f3`,
signature verified against [published release key](https://www.qemu.org/download/),
matched H700 patch, both panel models, static signed Debian ARM64 BusyBox
1.37 fixture and matched UHID module.

| Actual link | Packed front (B) | Packed late (B) | Saved relative to native (ms E) |
|---|---:|---:|---:|
| Native unsplit | 5,010,310 | 0 | — |
| order.py none | 5,011,472 | 0 | -0.05 |
| Initial settled, existing ran.txt | 3,328,118 | 1,816,229 | 70.68 |
| First trace supplement | 3,329,841 | 1,815,122 | 70.61 |
| Both trace supplements | 3,330,258 | 1,814,507 | 70.59 |

All size numbers are host measurements using the existing branch transform
and order.py's zeroed late span, including its 16-byte framing allowance.
Time is a transfer-only estimate at 23,800 bytes/ms, not reset-to-menu,
unpack or hardware timing. The final preflight has 4,530,176 bytes of
late address span, Image SHA-256
`95ce96eec3eb71379e90fe9fffbbce543af94d89bddd3448e6e21766ba9135e0`.
It retains 70.64 ms E against the matched `none` relink before any runtime
implementation overhead; the 60 ms gate has 10.64 ms E margin.

The order.py relocation classifier reports zero late destinations in
11,566 alternatives, 978 switches, and 20 runtime constants. The independent
final ELF audit checks actual linked records including the nonordinary
sections (12,590 alternatives, 1,023 switches, 20 runtime constants):
**zero late destinations in each group**, including the addresses of three
zero-length alternatives whose cache-clean loop still runs. Five host
record-decoding tests pass. This is a patch-destination check, not all
possible code readers or control flow.

## Actual profile, not a menu claim

The existing whole-start `ran.txt` is retained, not replaced by a
smaller synthetic list. Replayed the actual native kernel to the first
instruction of the exact static BusyBox /init (both panel DTBs, bus speed 5).
6,353 and 6,357 attributed names (6,335 normalized names in the union);
269 and 364 instruction addresses unattributed. The union adds 37 names
to the existing normalized list. The first full settled relink then
actually reached eight additional late names across both panel models
and three speeds (scheduler and modeset helpers). Moved all eight into
the front. Final relink repeated at speeds 1, 5 and 40, twice per panel:
**12/12 fully loaded guests**, zero late instruction, read or write hits
before synthetic /init; no unattributed late hits. The explicit zero gate
was rerun on both panels at speed 5 with the same result. UHID fixture reaches its
ordinary completion on every trace, but this is not the actual SYSTEM,
a usable rendered menu, a missing page or an interrupt-driven fault.

The read-only trace helper is reused at the previous delay-review path,
with whole-control profiling and late-address attribution; no guest
memory contents are copied. To repeat, see
[pre-init trace helper](../tools/kernel-split/delay-review/check-preinit-trace.py)
and the example below. `K` is the prepared matched kernel tree after
Image/modules build, `Q` the H700 QEMU binary, `B` static ARM64 BusyBox,
`D1`/`D2` the exact overlay-applied panel DTBs, `INC` the QEMU include/qemu
directory, `W` disposable output (absolute paths).
From repository root:

    S=$PWD/tools/kernel-split/delay-review
    cc -shared -fPIC -O2 -fvisibility=hidden -Wall -Wextra -Werror \
      -I"$INC" "$S/preinit-trace.c" -o "$W/trace.so"
    python3 -B "$S/check-preinit-trace.py" "$Q" "$K/arch/arm64/boot/Image" \
      "$K/vmlinux" "$B" "$K/drivers/hid/uhid.ko" "$W/trace.so" "$W/control" "$D1" "$D2"
    python3 -B tools/kernel-split/order.py "$K" "$W/order" none settled
    python3 -B tools/kernel-split/audit-settled.py "$W/order/settled/vmlinux"
    for speed in 1 5 40; do
      H700_SLOW=$speed python3 -B "$S/check-preinit-trace.py" --require-zero \
        "$Q" "$W/order/settled/Image" "$W/order/settled/vmlinux" \
        "$B" "$K/drivers/hid/uhid.ko" "$W/trace.so" "$W/settled-$speed" "$D1" "$D2"
    done

## Independent device numbering preflight

The existing strict check-boot-order.py compared the fully loaded control
and settled image at all three speeds, three repeats per panel: **36/36**
guest starts, 23 fixed device numbers and complete reported sysfs mappings
matched in each paired run. Emulated timing does not establish handheld
latency. This does not satisfy test d's future missing-page path or game.

## Outstanding gate

**Needs owner review:** the VM cannot reproduce the full canonical independent
SYSTEM or the matched boot archive (no Docker or available canonical input).
A fresh profile through the actual usable-menu marker and complete game
launch still needs those exact inputs, with the boot audit's matched launcher
marker. Pre-init traces cannot prove that a late page isn't needed between
/init and menu. Keep the old whole-start traces as conservative input, not
evidence that this build has the same whole-start profile. Do not infer
permission to use the Mac or devices. The newly linked front has not changed
mapping or permissions; absent pages, checksum-gated publication, independent
progress during misses, watchdog/fallback and cache behavior remain untested.

**Analysis for step 2:** both the identity map (`create_init_idmap`) and the
first high kernel mapping (`map_kernel`) cover the late range today;
the initial map sizing assumes contiguous image extents.
`map_mem` then restores a non-executable linear alias across the full
kernel extent, and `mark_linear_text_alias_ro` updates that full range.
The exact matched configuration has 4 KiB pages, STRICT_KERNEL_RWX,
JUMP_LABEL and ARM64_PTR_AUTH_KERNEL; relocatable and dynamic ftrace
are not enabled. A version A runtime experiment has to preserve the
existing protection policy and independently test every alias and
early mapping size, not merely remove the high executable mapping.
No modification to these paths or to other owners' publication work
is made by this preflight.
