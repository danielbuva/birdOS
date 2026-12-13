"""Validate direct LZ4 placement against the screened one-copy bootloader."""

import argparse
from importlib import import_module
from pathlib import Path

one = import_module("build-one-copy")
quiet = import_module("assemble-quiet")
fit = quiet.fit
SLOT = quiet.dram.SPL_SLOT
STAGING = 0x44000000
BOUND = 17_563_981
PROPER_SHA = "2b39c47ba33e320bf9ad4ecdaca6d6f34b03022b9590f9824b577dc0b383d4ca"
INLINE_SHA = "867999318df49b18997d7876ea2f11c04153060d22d7594fa587dd998cf2190a"


def validate_layout(env, frame):
    if env["kernel_comp_addr_r"] != one.LINUX_LOAD or env["kernel_addr_r"] != STAGING:
        raise ValueError("unexpected direct LZ4 addresses")
    if env["kernel_comp_size"] != BOUND or not 0 < len(frame) <= BOUND:
        raise ValueError("unexpected compressed kernel bound or frame size")
    if STAGING + BOUND > env["fdt_addr_r"]:
        raise ValueError("compressed staging window overlaps FDT")
    image = one.lz4.parse_lz4_frame(frame, output_limit=STAGING - one.LINUX_LOAD).output
    # The ARM64 Image reservation can be larger than the bytes booti copies.
    one.validate_image(image, STAGING)
    return len(image)


def assemble(control, direct, frame, *, inline=False):
    if fit.sha256(control) != quiet.CONTROL_SHA:
        raise ValueError("expected the screened one-copy control with an empty DRAM record")
    base = control[SLOT:]
    original = fit.parse_fit(base)
    proper = fit.parse_fit(direct)["/images/uboot"]["data"]
    old = original["/images/uboot"]["data"]
    fit.verify_fit(direct, proper, original["/images/atf"]["data"], original["/images/fdt-1"]["data"])
    if base.count(old) != 1 or base.replace(old, proper) != direct:
        raise ValueError("FIT bytes changed outside U-Boot proper")
    expected = one.lz4.parse_environment(old)
    expected.update(kernel_addr_r=STAGING, kernel_comp_addr_r=one.LINUX_LOAD)
    if one.lz4.parse_environment(proper) != expected:
        raise ValueError("unexpected U-Boot environment")
    if fit.sha256(proper) != (INLINE_SHA if inline else PROPER_SHA):
        raise ValueError("unexpected inline decoder rebuild" if inline else "unexpected U-Boot proper rebuild")
    copied = validate_layout(expected, frame)
    return control[:SLOT] + direct, copied


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("kernel", type=Path)
    parser.add_argument("--inline", action="store_true")
    args = parser.parse_args()
    out, kernel = args.out, args.kernel
    variant = "inline" if args.inline else "direct"
    firmware, saved = assemble((out / "bird-uboot-one-copy-dram.bin").read_bytes(),
                               (out / f"{variant}.itb").read_bytes(), kernel.read_bytes(),
                               inline=args.inline)
    target = out / f"bird-uboot-{variant}-lz4.bin"
    with target.open("xb") as f:
        f.write(firmware)
    print(f"{fit.sha256(firmware)}  {target.name}")
    print(f"Image copy removed: {saved} bytes")
