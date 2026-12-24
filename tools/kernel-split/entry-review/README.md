# Version A: early fault-entry feasibility probe

**Host + guest, experimental, 2026-12-24.**
After the [revised real-menu mapping gate](../../../docs/KERNEL_SPLIT_MENU_REVIEW.md#revised-alias-mapping-probe),
this is a separate **non-returning** disposable emulator probe.
It is not the real unpack worker, not an exception recovery mechanism,
and is never selected by a build recipe. Do not use it on a device.
It handles one direct-call-only known test target, not an arbitrary
fault address. Ordinary Linux faults still go through their original
handlers.

## Evidence

Current matched f612f18 kernel, same configuration/toolchain and
revised unselected alias patch. The exact three-file additional
[probe patch](guest-entry.patch) is zero-fuzz against that prepared
source. The control is the matched current real-menu source; this
variant halts during boot, so it does not repeat menu test a.

The actual compiled EL1h vector path saves its exception frame, calls
the early noinstr handler, examines ESR/PC/FAR before el1_abort and
branches to the dedicated-stack diagnostic only for the exact
synthetic instruction translation abort. Disassembly of the matching
path has no lock operation, allocation, scheduler invocation or
logging call. Before the marker, the assembly diagnostic selects
one of four preallocated 4 KiB stacks from the fixed H700 core ID,
masks interrupts, checks the stack pointer and verifies a store/read
on the private stack. It makes no further call. The marker is
non-returning; no code is unpacked, made executable or resumed.

The normal settled classifier retained the artificial target in the
front. For this **forced miss only**, move that one direct-call-only
four-byte ret section out of the front list into the existing late
range, using the scratch relink below. Do not move production names.
The linked diagnostic Image SHA-256 is
`b15b4a8a2b204ccb251814cfb4da8895ac853a0cc74cee3054de42d2fb02b522`.
Exact linked-record audit: zero late destinations of 12,593
alternatives, 1,025 switches, 20 runtime constants.

**12/12** runs (two panels, three card speeds, two rounds; controlled
boot CPU context). For each guest QEMU reports one intentional EL1
instruction translation abort with the expected target PC/FAR,
the dedicated-stack marker executes before ordinary Linux fault
handling, and the plugin exits with zero late instruction/read/write
observations and no breakpoint or data abort. This verifies the
narrow entry feasibility gate, not multi-CPU, IRQ, a held lock,
owner flag, deadline, decoder, checksum, permission publication,
cache, restart or resumed application behavior. Those remain
the actual step 3 and b/c gates. No device or release claim.

## Reproduce the diagnostic

Apply the revised alias patch and then this separate unselected
patch to the disposable matched kernel tree. Build Image/modules
using the exact configuration and toolchain from the menu study,
then use the existing order.py settled link. Let K be that tree,
L that ordinary settled output folder, O a fresh disposable folder,
Q matched QEMU, INC QEMU include/qemu, A static fixture initrd,
D1/D2 matched DTBs. Copy the linker script, moving **only**
the exact synthetic section from its early list to immediately
after bird_late's start (one occurrence asserted). Do not use this
for normal functions or shipped kernels.

    mkdir "$O"
    python3 - "$L/vmlinux.lds" "$O/vmlinux.lds" <<'PY'
    from pathlib import Path
    import sys
    text = Path(sys.argv[1]).read_text()
    target = "*(.text.bird_entry_probe_target)\n"
    start = "bird_late = .;\n"
    assert text.count(target) == text.count(start) == 1
    Path(sys.argv[2]).write_text(text.replace(target, "").replace(start, start+target))
    PY
    (cd "$K" &&
      aarch64-linux-gnu-ld -EL -maarch64elf -z noexecstack \
        --no-warn-rwx-segments --no-undefined -X --pic-veneer \
        --fix-cortex-a53-843419 -o "$O/vmlinux" -T "$O/vmlinux.lds" \
        --whole-archive vmlinux.o .vmlinux.export.o init/version-timestamp.o \
        --no-whole-archive &&
      aarch64-linux-gnu-objcopy -O binary -S -R .modinfo "$O/vmlinux" "$O/Image")
    python3 -B tools/kernel-split/audit-settled.py "$O/vmlinux"
    cc -shared -fPIC -O2 -fvisibility=hidden -Wall -Wextra -Werror \
      -DBIRD_STOP_AT_ENTRY=1 -I"$INC" tools/kernel-split/delay-review/preinit-trace.c \
      -o "$O/trace.so"
    python3 -B tools/kernel-split/entry-review/check-entry.py \
      "$Q" "$O/Image" "$O/vmlinux" "$A" "$D1" "$D2" "$O/trace.so" "$O/test"

The checker rejects a target not linked in late code, incomplete
trace, a wrong or additional exception, or failure to reach the
marker. A blank regular-file card is used; nothing mounts.
The probe intentionally cannot continue, by design.
