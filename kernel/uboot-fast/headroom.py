"""Assemble offline live-probe trials. Never writes a card."""
from importlib import import_module
from pathlib import Path
import sys

direct = import_module("assemble-direct")
one = direct.one
fit = direct.fit
CONTROL = "e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7"
WINDOW = direct.STAGING - one.LINUX_LOAD
DIGESTS = {
    "control": CONTROL,
    "wide": "7b7ddd64b450d6122ea498cefa932887b75fab73a80a3f52cb496a8f8290b582",
    "direct": "c87e6cbd76cc3ce7e5abc0c02723b057912cd71cb7c80c19725c762f150d25a2",
    "inline": "250f2996c801ab470a0b7c45c35d0f2ec8cbbfc83b908ee17d724af33afbb3cd",
}


def check_map(env, ram_mib, *, dtb, initrd, selector, reserved=()):
    """Conservative peak windows for the pinned TF1 path, end exclusive.

    Keep both work buffers disjoint for either direction. Budget the larger
    of compressed input, expanded bytes and the ARM64 reservation. SPL's
    relocated stack and BSS are dead by the time extlinux loads files.
    """
    if ram_mib not in (512, 1024, 2048):
        raise ValueError("unsupported RAM map")
    if {env["kernel_addr_r"], env["kernel_comp_addr_r"]} != {one.LINUX_LOAD, direct.STAGING}:
        raise ValueError("unexpected buffers")
    if not 0 < env["kernel_comp_size"] <= WINDOW:
        raise ValueError("compressed window overlaps adjacent buffer")
    top = 0x40000000 + (ram_mib << 20)
    # Model a 96 MiB high exclusion for the 64.125 MiB malloc pool,
    # 16 MiB stack, relocation and tables. Also covers the high Linux
    # reservations observed on 2 GiB. Smaller maps remain simulated.
    regions = [
        (0x40000000, 0x40040000, "BL31 / secmon"),
        (one.LINUX_LOAD, direct.STAGING, "low buffer"),
        (direct.STAGING, direct.STAGING + WINDOW, "high buffer"),
        (0x47fff000, 0x48000000, "Linux reserved page"),
        (0x4a000000, 0x4a100000, "initial U-Boot"),
        (top - (96 << 20), top, "high exclusion"),
        *reserved,
    ]
    for name, size in (("fdt_addr_r", dtb + 0x3000), ("scriptaddr", 1 << 20),
                       ("pxefile_addr_r", selector + 1), ("fdtoverlay_addr_r", 1 << 20),
                       ("ramdisk_addr_r", initrd)):
        regions.append((env[name], env[name] + size, name))
    if min(dtb, initrd, selector) <= 0:
        raise ValueError("invalid handoff size")
    end = 0x40000000
    for start, stop, name in sorted(regions):
        if not end <= start < stop <= top:
            raise ValueError(f"overlap or out-of-RAM region at {name}")
        end = stop
    return regions


def assemble(out, control, mode):
    if fit.sha256(control) != CONTROL or mode not in DIGESTS:
        raise ValueError("unexpected control or trial")
    spl = control[:direct.SLOT]
    if (out/"control-spl.bin").read_bytes().ljust(direct.SLOT, b"\0") != spl:
        raise ValueError("live-detection SPL changed")
    original = control[direct.SLOT:]
    trial = (out/f"{mode}.itb").read_bytes()
    before = fit.parse_fit(original)
    after = fit.parse_fit(trial)
    proper = after["/images/uboot"]["data"]
    fit.verify_fit(trial, proper, before["/images/atf"]["data"], before["/images/fdt-1"]["data"])
    old = before["/images/uboot"]["data"]
    if original.count(old) != 1 or original.replace(old, proper) != trial:
        raise ValueError("unexpected FIT change")
    expected = one.lz4.parse_environment(old)
    if mode != "control":
        expected["kernel_comp_size"] = WINDOW
    if mode in ("direct", "inline"):
        expected.update(kernel_addr_r=direct.STAGING, kernel_comp_addr_r=one.LINUX_LOAD)
    if one.lz4.parse_environment(proper) != expected or (mode == "control" and trial != original):
        raise ValueError("unexpected trial environment")
    for ram_mib in (512, 1024, 2048):
        check_map(expected, ram_mib, dtb=49090, initrd=128 << 20, selector=(1 << 20) - 1)
    if fit.sha256(spl + trial) != DIGESTS[mode]:
        raise ValueError(f"unexpected {mode} rebuild")
    return spl + trial


if __name__ == "__main__":
    out, base, kernel = map(Path, sys.argv[1:])
    control = base.read_bytes()
    one.validate_kernel(kernel.read_bytes(), direct.STAGING, WINDOW)
    for mode in DIGESTS:
        firmware = assemble(out, control, mode)
        with (out/f"{mode}.bin").open("xb") as dst:
            dst.write(firmware)
        print(mode, len(firmware), fit.sha256(firmware))
