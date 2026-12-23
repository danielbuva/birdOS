# Safe delayed-availability preflight

[Results and limitations](../../../docs/KERNEL_SPLIT_DELAY_REVIEW.md).
These are ordinary fully loaded kernel guest tests and a read-only
instruction/access profile. **Not a missing built-in code fault or menu test.**
No runtime mapping, permissions, verification, or module-loader changes.
Do not run on real hardware.

Use the exact disposable nameless=1 ARM64 build, module and two DTBs from
the normal recipe, and QEMU 8.2.2 with the existing H700 model. Use the
[prior link helpers](https://github.com/danielbuva/birdOS/tree/040b9367139db6d62fe55121417b21ba0102781c/tools/kernel-split/link-review)
for classification and genuine relink with identical function-section
flags. The reviewed module is the build's own `drivers/hid/uhid.ko`,
not a downloaded or external module. The test's digest is only a fixture
identity check, not a production trust policy.

From the birdOS root, set `K` to prepared scratch kernel, `Q` to patched
QEMU executable, `B` to fixed-entry static ARM64 BusyBox, `D1` and `D2`
to matching overlay-applied panel DTBs, `W` to named scratch output,
`INC` to QEMU's include/qemu directory, and `LATE` to the prior
classifier's late.txt. Use pyelftools and cpio.

    S=$PWD/tools/kernel-split/delay-review
    python3 "$S/check-critical-closure.py" "$K" "$LATE"
    python3 "$S/check-delay-module.py" "$Q" "$K/arch/arm64/boot/Image" \
      "$B" "$K/drivers/hid/uhid.ko" "$D1" "$D2"
    cc -shared -fPIC -O2 -fvisibility=hidden -Wall -Wextra -Werror \
      -I"$INC" "$S/preinit-trace.c" -o "$W/preinit-trace.so"
    python3 "$S/check-preinit-trace.py" "$Q" "$K/arch/arm64/boot/Image" \
      "$K/vmlinux" "$B" "$K/drivers/hid/uhid.ko" "$W/preinit-trace.so" \
      "$W/trace" "$D1" "$D2"

Trace uses the same physical Image base as the existing H700 trace study;
the virtual base and bounded section offsets come from the matched linked
ELF, with KASLR disabled. Single-threaded TCG. The end marker is the
first instruction of the exact static BusyBox interpreter, not a user
menu. It records access metadata to the known late span without reading
guest contents. The optional module fixture delays relative to its /init start
using ordinary process-context work, not reset or card-read timestamps.
No raw trace or linked bytes go in Git. The 58 observed function names
are a matched profile supplement, not a production selection list.
