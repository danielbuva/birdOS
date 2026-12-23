# Host-only function link sizing

See [the measured review](../../../docs/KERNEL_SPLIT_LINK_REVIEW.md).
Requires pyelftools, zstd 1.5.7, and a disposable prepared ARM64 kernel
source tree already built with nameless=1 and KCFLAGS=-ffunction-sections.
Do not run on a production checkout or use the reordered Image to boot
a device. No new runtime or boot protocol is implemented.

From the birdOS root, set K to the absolute **scratch** kernel source
tree, W to a newly created scratch output directory. Use the same
cross compiler, build environment and flags for both link arms.

    R=$PWD
    S=$R/tools/kernel-split/link-review
    cp "$K/arch/arm64/boot/Image" "$W/control.Image"
    cp "$K/.config" "$W/control.config"
    python3 "$S/classify.py" "$K" "$R/tools/kernel-split/ran.txt" "$W/lists"
    python3 "$S/reorder.py" "$K" "$W/lists"
    make -C "$K" -j7 KCFLAGS=-ffunction-sections Image
    cmp "$K/.config" "$W/control.config"
    python3 "$S/measure.py" "$W/control.Image" "$K/arch/arm64/boot/Image"       "$K/vmlinux" "$R/kernel/bird-boot/branch.py" "$R/tools/kernel-split/ran.txt"

The reorder tool saves the original linker script in the measurement
directory before writing the scratch plan. Dispose of the entire scratch
tree when done. The three scripts produce a conservative link-size test,
not a runtime safety proof. No image or archive belongs in Git.
